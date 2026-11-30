"""Lee las fuentes académicas compactas de Alessi RC1 y ORBIT-A final."""

import json
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path

from experiments.contact_plan import contact_plan_definition_fingerprint, contact_plan_fingerprint
from experiments.experiment_bank_run_index import validate_bank_run_index
from experiments.experiment_campaign_loader import read_contact_plan
from experiments.json_input import reject_duplicate_keys
from experiments.offered_load import mars_to_relay_contacts, reference_mars_to_relay_capacity
from experiments.scenario import Scenario
from experiments.workload import Workload, event_id_for

CATALOG = json.loads(Path(__file__).with_name("catalog.json").read_text(encoding="utf-8"))
SCENARIOS = {name: item["directory"] for name, item in CATALOG.items()}
COUNTS = {"e1": 4, "e2": 12, "e3": 4}
RUN_KEYS = ("index", "label", "dataset_identity", "dataset_fingerprint", "execution_identity", "configuration_hash")
LINKS = {
    ("MARS", "RELAY"): "Marte → Relé",
    ("RELAY", "EARTH"): "Relé → Tierra",
    ("EARTH", "RELAY"): "Tierra → Relé",
    ("RELAY", "MARS"): "Relé → Marte",
}
MILESTONES = {
    "loss_at_sim": "Pérdida",
    "gap_observed_at_sim": "Detección del hueco",
    "recovery_triggered_at_sim": "Disparador",
    "earth_recovered_at_sim": "Persistencia en Tierra",
    "origin_confirmed_at_sim": "Confirmación en Marte",
}
READ_ERRORS = (OSError, ValueError, KeyError, TypeError, IndexError)


def check(condition, message):
    if not condition:
        raise ValueError(message)


def read_small(path):
    with path.open("rb") as stream:
        raw = stream.read(4 * 1024 * 1024 + 1)
    check(len(raw) <= 4 * 1024 * 1024, f"Se excedió el límite de lectura: {path}")
    return json.loads(raw, object_pairs_hook=reject_duplicate_keys), {
        "ruta": str(path), "sha256": sha256(raw).hexdigest(),
    }


def rc1_campaign(directory, catalog):
    release, revision = catalog["release"], catalog["source_revision"]
    inventory, inventory_source = read_small(directory / "validation/rc1-inventory.json")
    check((inventory["release_tag"], inventory["source_revision_required"], inventory["integrity_ok"])
          == (release, revision, True), "El inventario no corresponde a Alessi RC1")
    families, parameters = {}, {}
    for family, identity in catalog["campaigns"].items():
        relative = f"official/{family}/{identity}.json"
        package, source = read_small(directory / relative)
        order, order_source = read_small(directory / "manifests" / f"{identity}.json")
        for document in (package, order):
            check((document["family"], document["role"], document["campaign_identity"],
                   document["reproducibility"]["source_revision"]) == (family, "official", identity, revision),
                  f"Identidad oficial de Alessi {family.upper()} incompatible")
        check(order["evidence_file"] == relative, f"Ruta del manifest RC1 incorrecta: {family}")
        manifest = package["campaign_manifest"]
        check(package["campaign_id"] == order["campaign_id"] == manifest["campaign_id"]
              and manifest["source_revision"] == revision, f"Procedencia RC1 incompatible: {family}")
        check_treatments(manifest, order["run_order"], family, identity, catalog["scenario_id"])
        families[family] = {"manifest": manifest, "sources": {
            "Fuente consultada": source, "Manifiesto oficial": order_source,
        }}
        parameters[family] = [
            {"tratamiento": run["label"], "especificación": {
                key: value for key, value in run["manifest"]["specification"].items() if key != "scenario"
            }}
            for run in manifest["runs"]
        ]
    first = families["e1"]["manifest"]["runs"][0]["manifest"]
    scenario = first["specification"]["scenario"]
    return {
        "scenario_id": catalog["scenario_id"], "families": families, "scenario_spec": scenario,
        "summary": {"description": scenario["description"], "horizon": scenario["horizon_seconds"],
                    "seed": first["seed"], "event_interval": 1 / first["workload"]["rate_events_per_second"],
                    "parameters": parameters},
        "sources": {"Release histórica": release, "Revisión fuente": revision, "Inventario RC1": inventory_source,
                    **{family.upper(): data["sources"] for family, data in families.items()}},
    }


def campaign(root, scenario):
    catalog = CATALOG[scenario]
    directory = root / catalog["directory"]
    if scenario == "Alessi":
        return rc1_campaign(directory, catalog)
    document, index_source = read_small(directory / "bank-index.json")
    index = validate_bank_run_index(document)
    configuration = index["configuration"]
    check(configuration["scenario"]["id"] == catalog["scenario_id"], "Escenario ORBIT-A incompatible")
    check({entry["experiment_id"]: entry["campaign_identity"] for entry in index["entries"]} == catalog["campaigns"],
          "Identidades de campaña ORBIT-A incompatibles")
    closure, closure_source = read_small(directory / "index-closure.json")
    check(index["snapshot"]["kind"] == "final" and closure["status"] == "verified"
          and closure["snapshots"][-1] == {
              "file": "bank-index.json", "sha256": index_source["sha256"], "state": "complete",
          } and closure["entries"] == index["entries"], "El índice y el cierre archivado difieren")
    report, report_source = read_small(directory / "bank-index-verification.json")
    check(report["document_integrity"] == "valid" and report["set_publication"] == "complete"
          and all(row["status"] == "valid" for row in report["files"])
          and [row["observed"] for row in report["files"]] == [entry["artifact"] for entry in index["entries"]],
          "El control documental archivado difiere del índice")
    for entry in index["entries"]:
        check(entry["publication_status"] == "published" and entry["campaign_status"] == "COMPLETED"
              and len(entry["runs"]) == COUNTS[entry["experiment_id"]],
              f"Campaña final incompleta: {entry['experiment_id']}")
    return {
        "scenario_id": catalog["scenario_id"], "directory": directory, "index": index,
        "summary": {"description": configuration["scenario"]["description"],
                    "horizon": configuration["scenario"]["horizon_seconds"], "seed": configuration["seed"],
                    "event_interval": configuration["experiments"]["e1"]["event_interval_seconds"],
                    "parameters": {family: configuration["experiments"][family] for family in COUNTS}},
        "sources": {"Índice final": index_source, "Cierre archivado": closure_source,
                    "Verificación documental archivada": report_source, "Software": index["software_provenance"]},
    }


def contact_plan(info):
    if "families" in info:
        plan = Scenario.model_validate(info["scenario_spec"]).contact_plan
        consulted = info["families"]["e1"]["sources"]["Fuente consultada"]
        plan_sources = {"Fuente consultada": consulted, "Campo": "campaign_manifest.runs[0].manifest.specification.scenario.contacts"}
        plan_id, plan_type = "alessi-baseline", "Reconstrucción histórica RC1"
    else:
        directory = info["directory"]
        index = info["index"]
        _, config_source = read_small(directory / "inputs/bank-v2.json")
        check(config_source["sha256"] == index["configuration_source"]["sha256"],
              "SHA-256 de configuración distinto del índice")
        reference = index["contact_plan"]
        path = directory / "inputs/contact-plan.json"
        consulted = {}
        definition = read_contact_plan(path, source=consulted)
        check(definition.contact_plan_id == "cpd-orbit-a-fcp-rx-e847f046"
              and consulted["sha256"] == reference["sha256"]
              and contact_plan_fingerprint(definition) == reference["contact_plan_fingerprint"]
              and contact_plan_definition_fingerprint(definition) == reference["contact_plan_definition_fingerprint"],
              f"Identidad del ContactPlan distinta del índice: {path}")
        plan = definition.to_runtime_contact_plan()
        plan_id, plan_type = definition.contact_plan_id, definition.source_type.value
        plan_sources = {"Fuente consultada": consulted, "Configuración congelada": config_source,
                        "Huellas del plan": reference}
    rows = [{
        "contacto": item.contact_id, "enlace": LINKS[(item.source, item.destination)],
        "inicio_s": item.start_time_sim, "fin_s": item.end_time_sim,
        "duración_s": item.duration_seconds, "tasa_bps": item.data_rate_bps,
        "capacidad_B": item.nominal_capacity_bits / 8, "propagación_s": item.propagation_delay_s,
    } for item in plan.contacts]
    return {"id": plan_id, "type": plan_type, "rows": rows,
            "sources": {"escenario_id": info["scenario_id"], **plan_sources}}


def check_treatments(manifest, records, family, identity, scenario_id):
    count = COUNTS[family]
    check(manifest["campaign_identity"] == identity and manifest["status"] == "COMPLETED"
          and manifest["completed_count"] == manifest["run_count"] == len(manifest["runs"]) == len(records) == count
          and manifest["failed_count"] == 0, f"Campaña incompleta o incompatible: {family}")
    for ordinal, (run, archived) in enumerate(zip(manifest["runs"], records, strict=True)):
        check([run[key] for key in RUN_KEYS] == [archived[key] for key in RUN_KEYS]
              and run["index"] == ordinal and run["completed"] and not run["failed"]
              and run["manifest"]["scenario_id"] == scenario_id,
              f"Tratamiento incompatible con el registro archivado: {run['label']}")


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
    if family == "e3":
        row.update(política={"sender-driven": "Emisor", "receiver-driven": "Receptor"}[desc["recovery_policy"]],
                   reintentos=m.get("retry_attempts_total"))
    return row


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


def recovery(run):
    """Muestra tiempos publicados y conserva los hitos ausentes como tales."""
    desc = run["manifest"]
    episodes = desc["metrics"]["recovery"]["episodes"]
    intended = bool(desc["failure_plan"]["silent_forward_delivery_losses"])

    def point(name, time=None, origin="Manifiesto"):
        return {"hito": name, "tiempo_s": number(time), "origen": origin if time is not None else "Sin evidencia"}

    context = [point("Fin de ejecución", desc["metrics"].get("time_sim")),
               point("Horizonte configurado", desc["specification"]["scenario"].get("horizon_seconds"))]
    if not episodes:
        return {"status": "Pérdida no activada", "configured": intended, "timeline": [], "context": context}
    episode, = episodes
    context.insert(0, point("Generación", scheduled_generation(run, episode), "Reconstrucción"))
    timeline = []
    for field, name in MILESTONES.items():
        value = point(name, episode[field])
        (context if value["tiempo_s"] is None else timeline).append(value)
    states = {"UNRECOVERED": "Pérdida activada sin reparación",
              "EARTH_RECOVERED_UNCONFIRMED": "Persistencia recuperada en Tierra",
              "RECOVERED_AND_CONFIRMED": "Confirmación conocida en Marte"}
    return {"status": states[episode["episode_status"]], "configured": intended,
            "event_id": episode["event_id"], "sequence": episode["sequence_number"],
            "trigger": episode["recovery_trigger"], "timeline": timeline, "context": context,
            "sender_retries": episode.get("sender_retry_attempt_count"),
            "receiver_repairs": episode.get("receiver_repair_attempt_count"),
            "ack": {"bytes_earth_relay": episode.get("recovery_ack_bytes_earth_relay"),
                    "bytes_relay_mars": episode.get("recovery_ack_bytes_relay_mars")}}


def load_family(info, family):
    if family not in COUNTS:
        raise ValueError(f"Protocolo fuera del Explorer académico: {family}")
    capacity = None
    if "families" in info:
        entry = info["families"][family]
        manifest, sources = entry["manifest"], entry["sources"]
        if family == "e2":
            first = manifest["runs"][0]["manifest"]
            scenario = Scenario.model_validate(first["specification"]["scenario"])
            capacity = asdict(reference_mars_to_relay_capacity(
                scenario, interval_start_sim=first["workload"]["start_time_sim"],
                interval_end_sim=max(c.end_time_sim for c in mars_to_relay_contacts(scenario)),
            ))
    else:
        entry, = (entry for entry in info["index"]["entries"] if entry["experiment_id"] == family)
        projection, consulted = read_small(info["directory"] / f"science-{family}.json")
        manifest = projection["manifest"]
        check(manifest["campaign_id"] == entry["campaign_id"], f"Identidad de campaña incoherente: {family}")
        check_treatments(manifest, entry["runs"], family, entry["campaign_identity"], info["scenario_id"])
        capacity = projection["reference_capacity"]
        sources = {"Fuente consultada": consulted, "Publicación primaria registrada": entry["artifact"]}
    rows = [project_run(family, run) for run in manifest["runs"]]
    if family == "e3":
        for row, run in zip(rows, manifest["runs"], strict=True):
            row["recuperación"] = recovery(run)
    return {"rows": rows, "capacity": capacity, "sources": {
        **sources, "escenario_id": info["scenario_id"],
        "Manifiesto embebido": {key: manifest[key] for key in ("campaign_id", "campaign_identity")},
        "Tratamientos": [{key: run[key] for key in RUN_KEYS} for run in manifest["runs"]],
    }}


def family_summary(info):
    if "families" in info:
        return [{"Familia": family.upper(), "Tratamientos": data["manifest"]["run_count"],
                 "Publicación": "RC1 oficial", "Identidad de campaña": data["manifest"]["campaign_identity"]}
                for family, data in info["families"].items()]
    return [{"Familia": entry["experiment_id"].upper(), "Tratamientos": len(entry["runs"]),
             "Publicación": "Final indexada", "Identidad de campaña": entry["campaign_identity"]}
            for entry in info["index"]["entries"]]


def relative_byte_savings(rows):
    """Ahorro porcentual frente a una referencia Individual única y positiva."""
    baselines = [row for row in rows if row["estrategia"] == "Individual"]
    base = baselines[0].get("bytes_red") if len(baselines) == 1 else None
    return [{
        **row, "ahorro_pct": 100 * (base - row["bytes_red"]) / base
        if base is not None and base > 0 and row.get("bytes_red") is not None else None,
    } for row in rows]
