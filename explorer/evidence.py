"""Lectura acotada de la publicación integral y sus proyecciones auditadas."""

import gzip
import json
import zlib
from decimal import Decimal
from hashlib import sha256
from pathlib import Path, PurePosixPath
from uuid import UUID

from core.earth.node import _ack_id
from experiments.workload import Workload, event_id_for
from experiments.contact_plan import contact_plan_definition_fingerprint, contact_plan_fingerprint
from experiments.experiment_bank_run_index import validate_bank_run_index
from experiments.experiment_campaign_loader import bank_from_text, read_contact_plan
from experiments.json_input import reject_duplicate_keys

CATALOG = json.loads(Path(__file__).with_name("catalog.json").read_text(encoding="utf-8"))
SCENARIOS = {name: item["directory"] for name, item in CATALOG.items()}
LINKS = {
    ("MARS", "RELAY"): "Marte → Relé",
    ("RELAY", "EARTH"): "Relé → Tierra",
    ("EARTH", "RELAY"): "Tierra → Relé",
    ("RELAY", "MARS"): "Relé → Marte",
}
TRACE_MILESTONES = {
    "loss_at_sim": ("Pérdida", "SILENT_FORWARD_DELIVERY_DROPPED"),
    "gap_observed_at_sim": ("Detección del hueco", "GAP_OBSERVED"),
    "recovery_triggered_at_sim": ("Disparador", None),
    "earth_recovered_at_sim": ("Persistencia en Tierra", "EARTH_EVENT_PERSISTED"),
    "origin_confirmed_at_sim": ("Confirmación en Marte", "MARS_EVENT_CONFIRMED"),
}
READ_ERRORS = (OSError, ValueError, KeyError, TypeError, IndexError, EOFError, zlib.error)


def parse(raw):
    return json.loads(raw, object_pairs_hook=reject_duplicate_keys)


def check(condition, message):
    if not condition:
        raise ValueError(message)


def source(path, digest):
    return {"ruta": str(path), "sha256": digest}


def read_small(path):
    with path.open("rb") as stream:
        raw = stream.read(4 * 1024 * 1024 + 1)
    check(len(raw) <= 4 * 1024 * 1024, f"Se excedió el límite de lectura: {path}")
    return parse(raw), source(path, sha256(raw).hexdigest())


def read_header(path):
    """El escritor V2 sitúa el manifiesto antes del array monolítico."""
    marker = b'  "run_results": [\n'
    prefix = bytearray()
    with path.open("rb") as stream:
        while len(prefix) <= 16 * 1024 * 1024:
            line = stream.readline(16 * 1024 * 1024 - len(prefix) + 1)
            if line == marker and prefix.endswith(b",\n"):
                header = json.loads(prefix[:-2] + b"\n}", parse_float=Decimal,
                                    object_pairs_hook=reject_duplicate_keys)
                return header, sha256(prefix + line).hexdigest()
            if not line:
                break
            prefix.extend(line)
    raise ValueError(f"Encabezado V2 ausente o fuera del límite: {path}")


def campaign(root, scenario):
    directory = (root / SCENARIOS[scenario]).resolve()
    check(directory.is_relative_to(root.resolve()), f"Ruta de campaña fuera de la publicación: {directory}")
    path = directory / "publicacion/bank-index.json"
    document, index_source = read_small(path)
    index = validate_bank_run_index(document)
    result = {"directory": directory, "index": index, "sources": {"Índice final": index_source},
              "warnings": [], "availability": {}, "historical": {}, "consultation": "Esquema y huella del índice leídos"}
    try:
        closure, closure_source = read_small(directory / "index-closure.json")
        check(index["snapshot"]["kind"] == "final" and closure["status"] == "verified"
              and closure["snapshots"][-1] == {
                  "file": path.name, "sha256": index_source["sha256"], "state": "complete",
              } and closure["entries"] == index["entries"], "El índice y el cierre histórico difieren")
        result["sources"]["Cierre histórico"] = closure_source
        report, report_source = read_small(directory / "bank-index-verification.json")
        check(report["document_integrity"] == "valid" and report["set_publication"] == "complete",
              "El verificador del índice no registró un conjunto válido y completo")
        expected = [entry["artifact"] for entry in index["entries"]]
        check(all(row["status"] == "valid" for row in report["files"])
              and [row["observed"] for row in report["files"]] == expected,
              "El inventario verificado difiere del índice")
        result["sources"]["Verificación documental archivada"] = report_source
        result["historical"]["documental"] = "complete"
    except READ_ERRORS as exc:
        result["warnings"].append(str(exc))
    for entry in index["entries"]:
        name = entry["experiment_id"]
        try:
            artifact = entry["artifact"]
            check(artifact is not None, f"Publicación de {name.upper()} no disponible")
            path = directory / "publicacion" / artifact["relative_path"]
            check(path.stat().st_size == artifact["size_bytes"], f"Tamaño distinto del índice: {path}")
            check((directory / f"science-{name}.json").is_file(), f"Proyección auditada de {name.upper()} ausente")
        except READ_ERRORS as exc:
            result["availability"][name] = str(exc)
    try:
        gate_file = CATALOG[scenario]["gate"]
        gate, gate_source = read_small(directory / gate_file)
        check(gate["status"] == "PASS", f"{gate_file} no registra PASS")
        result["sources"]["Contraste científico archivado"] = gate_source
        result["historical"]["científica"] = gate["status"]
    except READ_ERRORS as exc:
        result["warnings"].append(str(exc))
    return result


def frozen_path(root, reference):
    relative = PurePosixPath(reference).relative_to("/frozen/inputs")
    inputs = (root / "inputs").resolve()
    path = (inputs / relative).resolve()
    check(path.is_relative_to(inputs), f"Ruta fuera de inputs: {reference}")
    return path


def contact_plan(root, index):
    configuration = index["configuration_source"]
    cfg_path = frozen_path(root, configuration["path"])
    raw = cfg_path.read_bytes()
    digest = sha256(raw).hexdigest()
    check(digest == configuration["sha256"], f"SHA-256 de configuración distinto del índice: {cfg_path}")
    bank_from_text(raw.decode("utf-8"), cfg_path)
    reference = index["contact_plan"]
    path = frozen_path(root, reference["source_path"])
    plan_source = {}
    plan = read_contact_plan(path, source=plan_source)
    check(plan_source["sha256"] == reference["sha256"]
          and contact_plan_fingerprint(plan) == reference["contact_plan_fingerprint"]
          and contact_plan_definition_fingerprint(plan) == reference["contact_plan_definition_fingerprint"],
          f"Identidad del ContactPlan distinta del índice: {path}")
    rows = [{
        "contacto": item.contact_id, "enlace": LINKS[(item.source, item.destination)],
        "inicio_s": item.start_time_sim, "fin_s": item.end_time_sim,
        "duración_s": item.duration_seconds, "tasa_bps": item.data_rate_bps,
        "capacidad_B": item.nominal_capacity_bits / 8, "propagación_s": item.propagation_delay_s,
    } for item in plan.to_runtime_contact_plan().contacts]
    return {"id": plan.contact_plan_id, "type": plan.source_type.value, "rows": rows,
            "sources": {"escenario_id": index["configuration"]["scenario"]["id"],
                        "Comprobación local del plan": "SHA-256 de configuración y plan, y huellas del plan cotejados.",
                        "Configuración congelada": source(cfg_path, digest),
                        "ContactPlan congelado": source(path, plan_source["sha256"]),
                        "Huellas del plan": reference}}


def delivery(g, p, c):
    """Partición por estado al cierre y proporciones sobre la misma G."""
    return {"G": g, "P": p, "C": c, "B": g - c, "M": g - p, "U": p - c,
            "P/G": 100 * p / g if g else None, "C/G": 100 * c / g if g else None}


def number(value):
    return None if value is None else float(value)


def project_run(family, run):
    desc = run["manifest"]
    m = desc["metrics"]
    counts = delivery(m["generated"], m["earth_persisted_unique"], m["confirmed"])
    check((counts["B"], counts["M"], counts["U"]) == (
        m["final_backlog"], m["not_persisted_on_earth"], m["persisted_on_earth_but_unconfirmed"]),
        f"Partición contradictoria: {run['label']}")
    size = desc["batch_size_events"]
    row = {"tratamiento": run["label"], "estrategia": f"Batch {size}" if size else "Individual", **counts,
           "convergencia_s": number(m.get("converged_at_sim"))}
    if family == "e1":
        row.update(syncunits=m.get("sync_units_created"), bytes_red=(m.get("traffic") or {}).get("total_transport_application_bytes"),
                   p50_s=number(m.get("freshness_p50_seconds")), p95_s=number(m.get("freshness_p95_seconds")))
    if family == "e2":
        row["fracción_pct"] = round(100 * float(desc["workload"]["offered_load_fraction"]), 8)
    if family in {"e3", "e3_sensitivity"}:
        row.update(política={"sender-driven": "Emisor", "receiver-driven": "Receptor"}[desc["recovery_policy"]],
                   reintentos=m.get("retry_attempts_total"))
    return row


def trace_milestones(path, audit, episode=None, *, include_ack=False):
    """Selecciona hechos del evento dirigido y coteja el flujo gzip con su huella canónica."""
    digest = sha256()
    milestones = {}
    kinds = {kind: field for field, (_, kind) in TRACE_MILESTONES.items() if kind}
    trigger = {"SENDER_ACK_TIMEOUT": "ACK_TIMEOUT", "RECEIVER_GAP_REQUEST": "GAP_REQUEST_CREATED"}
    if episode:
        event_id, sequence, source_id = (episode[key] for key in ("event_id", "sequence_number", "source_id"))
        trigger_kind = trigger.get(episode["recovery_trigger"])
        if trigger_kind:
            kinds[trigger_kind] = "recovery_triggered_at_sim"
    milestones.update(attempts=[], ingests=[], receipts=[])
    count = 0
    with gzip.open(path, "rb") as stream:
        for count, raw in enumerate(stream, 1):
            digest.update(raw)
            event = json.loads(raw)
            kind = event["event_type"]
            if kind == "SCENARIO_HORIZON_REACHED":
                milestones["horizon"] = event
                continue
            extra = kind in {"TELEMETRY_GENERATED", "RETRY_SUBMITTED", "GAP_REPAIR_SUBMITTED"}
            ack_ingest = include_ack and kind in {"EARTH_EVENT_PERSISTED", "EARTH_DUPLICATE_RECEIVED"}
            if episode is None or (kind not in kinds and not extra and not ack_ingest):
                continue
            details = event["details"]
            if kind in {"GAP_OBSERVED", "GAP_REQUEST_CREATED"}:
                matches = details["source_id"] == source_id and any(
                    span["start_sequence"] <= sequence <= span["end_sequence"]
                    for span in details["missing_ranges"]
                )
            else:
                matches = (event["entity_id"] == event_id or details.get("event_id") == event_id
                           or event_id in details.get("event_ids", ()))
            if not matches:
                continue
            if ack_ingest:
                milestones["ingests"].append(event)
            if include_ack and kind == "MARS_EVENT_CONFIRMED":
                milestones["receipts"].append(event)
            if kind == "TELEMETRY_GENERATED":
                milestones.setdefault("generation", event)
            elif extra and event["simulation_time"] >= number(episode["loss_at_sim"]):
                milestones["attempts"].append(event)
            elif kind in kinds:
                field = kinds[kind]
                if event["simulation_time"] == number(episode[field]):
                    milestones.setdefault(field, event)
    check(digest.hexdigest() == audit["sha256"] and count == audit["records"],
          f"Huella canónica o conteo de la traza distintos de la auditoría: {path}")
    return milestones


def point(name, time=None, origin="Sin evidencia", event=None):
    return {"hito": name, "tiempo_s": event["simulation_time"] if event else time,
            "origen": "Traza" if event else origin, "registro": event["event_type"] if event else None,
            "índice_traza": event["sequence_index"] if event else None}


def scheduled_generation(run, episode):
    workload = Workload.model_validate(run["manifest"]["workload"])
    identity = run["dataset_identity"]
    profile = workload.generation_profile(dataset_identity=identity)
    sequence = episode["sequence_number"]
    if workload.source_id != episode["source_id"] or not 0 <= sequence < profile.expected_event_count():
        return None
    time = profile.event_time(sequence)
    event_id = event_id_for(workload, dataset_identity=identity, sequence_number=sequence, generated_at_sim=time)
    return time if str(event_id) == episode["event_id"] else None


def recovery(run, audit, directory, *, include_ack=False):
    desc = run["manifest"]
    episodes = desc["metrics"]["recovery"]["episodes"]
    intended = desc["failure_plan"]["silent_forward_delivery_losses"]
    trace = audit["trace"]
    check(len(episodes) == len(trace["targeted_losses"]), "El episodio y la pérdida auditada difieren")
    path = directory / "traces" / Path(trace["file"]).name
    episode = None
    if episodes:
        episode, = episodes
        observed = trace["targeted_losses"][episode["event_id"]]
        for field in ("loss_at_sim", "earth_recovered_at_sim", "origin_confirmed_at_sim"):
            check(observed[field] == number(episode[field]), f"El episodio y la auditoría difieren en {field}")
    warning = None
    try:
        matches = trace_milestones(path, trace, episode, include_ack=include_ack)
    except READ_ERRORS as exc:
        matches = {}
        warning = str(exc)
    contextual = []
    if episode:
        generation = matches.get("generation")
        time = None
        if not generation and desc.get("workload"):
            time = scheduled_generation(run, episode)
        contextual.append(point("Generación", time, "Reconstrucción" if time is not None else "Sin evidencia", generation))
        for event in matches.get("attempts", []):
            contextual.append(point("Reintento / envío de reparación", event=event))
        if not matches.get("attempts"):
            contextual.append(point("Reintento / envío de reparación"))
    else:
        contextual.append(point("Pérdida dirigida", origin="No activada" if intended else "No configurada"))
    ending = number(desc["metrics"].get("time_sim"))
    contextual.append(point("Fin de ejecución", ending, "Manifiesto" if ending is not None else "Sin evidencia"))
    horizon_event = matches.get("horizon")
    horizon = number(desc["specification"]["scenario"].get("horizon_seconds"))
    contextual.append(point("Horizonte configurado", horizon, "Manifiesto" if horizon is not None else "Sin evidencia",
                            horizon_event if horizon_event and horizon_event["simulation_time"] == horizon else None))
    if horizon_event and horizon_event["simulation_time"] != horizon:
        contextual.append(point("Cierre observado", event=horizon_event))
    if not episode:
        return {"status": "Pérdida no activada", "configured": bool(intended), "timeline": [], "context": contextual,
                "warning": warning}
    timeline = []
    for field, (name, _) in TRACE_MILESTONES.items():
        time = number(episode[field])
        if time is not None:
            event = matches.get(field)
            origin = "Manifiesto"
            if event is not None:
                origin = "Traza"
            elif field == "gap_observed_at_sim" and warning is None:
                origin = "Inferencia"
            timeline.append(point(name, time, origin, event))
        else:
            contextual.append(point(name))
    states = {"UNRECOVERED": "Pérdida activada sin reparación",
              "EARTH_RECOVERED_UNCONFIRMED": "Persistencia recuperada en Tierra",
              "RECOVERED_AND_CONFIRMED": "Confirmación conocida en Marte"}
    result = {"status": states[episode["episode_status"]], "configured": bool(intended),
            "event_id": episode["event_id"], "sequence": episode["sequence_number"],
            "trigger": episode["recovery_trigger"], "timeline": timeline, "context": contextual, "warning": warning,
            "bytes_red": episode.get("policy_recovery_network_bytes")}
    if include_ack:
        result["ack"] = ack_evidence(matches, episode, individual=desc["strategy_type"] == "individual")
        result["sender_retries"] = episode.get("sender_retry_attempt_count")
        result["receiver_repairs"] = episode.get("receiver_repair_attempt_count")
    return result


def ack_evidence(matches, episode, *, individual):
    """Vincula observaciones por identidad y deja el transporte agregado por episodio."""
    ingest_titles = {"EARTH_EVENT_PERSISTED": "Persistencia en Tierra", "EARTH_DUPLICATE_RECEIVED": "Duplicado en Tierra"}
    ingests = []
    for record in matches.get("ingests", []):
        details = record["details"]
        ingested_at = details.get("ingested_at_sim")
        # Individual permite usar la membresía unitaria en el identificador nativo.
        candidate = (_ack_id([UUID(episode["event_id"])], ingested_at)
                     if individual and ingested_at is not None else None)
        ingests.append(point(ingest_titles[record["event_type"]], event=record) | {
            "sync_unit_id": details.get("sync_unit_id"), "candidate_ack_id": candidate,
        })
    receipts = []
    for record in matches.get("receipts", []):
        details = record["details"]
        ack_id = details.get("ack_id")
        correlated = [row for row in ingests if ack_id and row["candidate_ack_id"] == ack_id]
        match = correlated[0] if len(correlated) == 1 else {}
        receipts.append(point("ACK aplicado en Marte", event=record) | {
            "ack_id": ack_id, "sync_unit_id": details.get("sync_unit_id"),
            "ingest_trace_index": match.get("índice_traza"),
            "ingest_kind": match.get("hito"),
        })
    return {
        "ingests": [{key: value for key, value in row.items() if key != "candidate_ack_id"} for row in ingests],
        "receipts": receipts,
        "bytes_earth_relay": episode.get("recovery_ack_bytes_earth_relay"),
        "bytes_relay_mars": episode.get("recovery_ack_bytes_relay_mars"),
    }


def load_family(directory, index, family):
    entry = next((e for e in index["entries"] if e["experiment_id"] == family), None)
    check(entry and entry["publication_status"] == "published", f"Publicación de {family.upper()} no disponible")
    artifact = entry["artifact"]
    path = directory / "publicacion" / artifact["relative_path"]
    check(path.stat().st_size == artifact["size_bytes"], f"Tamaño distinto del índice: {path}")
    header, digest = read_header(path)
    audit, audit_source = read_small(directory / f"science-{family}.json")
    manifest = header["campaign_manifest"]
    # Las proyecciones históricas serializan los Decimal como cadenas. Normalizar
    # solamente las posiciones donde el manifiesto original contiene un float.
    check(matches_projection(manifest, audit["manifest"])
          and matches_projection(header.get("reference_capacity"), audit["reference_capacity"]),
          f"El encabezado publicado difiere de la proyección auditada de {family.upper()}")
    check(header["artifact_type"] == f"{family}_configurable_bank_result"
          and header["bank_result_schema_version"] == 1
          and all(header[key] == index["contact_plan"][key] for key in (
              "contact_plan_fingerprint", "contact_plan_definition_fingerprint")),
          f"Tipo o ContactPlan del resultado incompatible: {path}")
    keys = ("index", "label", "dataset_identity", "dataset_fingerprint", "execution_identity", "configuration_hash")
    check(all(manifest[key] == entry[key] for key in ("campaign_id", "campaign_identity"))
          and manifest["completed_count"] == manifest["run_count"] == len(entry["runs"])
          and manifest["failed_count"] == 0, f"Manifiesto incompatible con el índice: {path}")
    rows, identities = [], []
    for run, indexed, record in zip(manifest["runs"], entry["runs"], audit["runs"], strict=True):
        trace = record["trace"]
        body = record["body"]
        check(all(run[key] == indexed[key] for key in keys) and run["completed"]
              and trace["index"] == run["index"] and trace["family"] == family
              and body["dataset_fingerprint"] == run["dataset_fingerprint"]
              and body["events"] == run["manifest"]["dataset_event_count"],
              f"Tratamiento incompatible con índice o auditoría: {run['label']}")
        row = project_run(family, run)
        if family in {"e3", "e3_sensitivity"}:
            row["recuperación"] = recovery(run, record, directory, include_ack=family == "e3")
        rows.append(row)
        identities.append({key: run[key] for key in keys} | {
            "sha256_cuerpo_archivado": body["sha256"],
            "traza": str(directory / "traces" / Path(trace["file"]).name),
            "sha256_traza_canónica_archivado": trace["sha256"],
            "sha256_gzip_archivado": trace["gzip_sha256"],
        })
    return {"rows": rows, "capacity": header.get("reference_capacity"), "sources": {
        "escenario_id": index["configuration"]["scenario"]["id"],
        "Comprobación local": "Tamaño del archivo, encabezado, manifiesto y tratamientos cotejados.",
        "Publicación": {"ruta": str(path), "bytes": artifact["size_bytes"],
                        "sha256_archivado": artifact["sha256"], "sha256_encabezado": digest},
        "Proyección científica archivada": audit_source,
        "Manifiesto embebido": {key: manifest[key] for key in ("campaign_id", "campaign_identity")},
        "Tratamientos": identities,
    }}


def relative_byte_savings(rows):
    """Ahorro porcentual frente a una referencia Individual única y positiva."""
    baselines = [row for row in rows if row["estrategia"] == "Individual"]
    base = baselines[0].get("bytes_red") if len(baselines) == 1 else None
    return [{
        **row, "ahorro_pct": 100 * (base - row["bytes_red"]) / base
        if base is not None and base > 0 and row.get("bytes_red") is not None else None,
    } for row in rows]


def sensitivity_rows(rows):
    return [{
        "tratamiento": row["tratamiento"], "política": row["política"],
        "secuencia": episode.get("sequence"), "activada": bool(episode.get("event_id")),
        "estado": episode["status"], "bytes_red": episode.get("bytes_red"),
        **{field: next((point["tiempo_s"] for point in episode["timeline"] if point["hito"] == name), None)
           for field, (name, _) in TRACE_MILESTONES.items()},
    } for row in rows for episode in (row["recuperación"],)]


def matches_projection(original, projection):
    if isinstance(original, dict):
        return (isinstance(projection, dict) and original.keys() == projection.keys()
                and all(matches_projection(value, projection[key]) for key, value in original.items()))
    if isinstance(original, list):
        return (isinstance(projection, list) and len(original) == len(projection)
                and all(matches_projection(a, b) for a, b in zip(original, projection)))
    if isinstance(original, Decimal):
        return str(original) == projection
    return type(original) is type(projection) and original == projection
