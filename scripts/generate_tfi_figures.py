"""Regenera las figuras de la memoria a partir del cierre integral publicado."""

import argparse
import csv
from dataclasses import dataclass
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from experiments.experiment_bank_run_index import validate_bank_run_index
from experiments.experiment_campaign_loader import read_contact_plan
from experiments.json_input import reject_duplicate_keys
from experiments.workload import Workload

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter, PercentFormatter


SCENARIOS = ("Alessi", "ORBIT-A")
LEVELS = (25, 50, 75, 90, 100, 120)
STRATEGIES = ("Individual", "Batch10", "Batch25", "Batch50")
POLICIES = ("sender-driven", "receiver-driven")
SEQUENCES = (1, 5000, 9998)
FAMILY_COUNTS = {"e1": 4, "e2": 12, "e3": 4, "e3_sensitivity": 6}
RC1 = "86597493672d2ebd445993999e1940b5471222b2"
DPI = 300
WIDTH = 6.3
BLUE, OCHRE, GREY, INK = "#34566b", "#8a6242", "#dedede", "#222222"
MILESTONES = {
    "loss_at_sim": "Pérdida",
    "gap_observed_at_sim": "Hueco en Tierra",
    "recovery_triggered_at_sim": "Disparo de recuperación",
    "earth_recovered_at_sim": "Recuperación en Tierra",
    "origin_confirmed_at_sim": "Confirmación en Marte",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check(actual, expected, context):
    require(actual == expected, f"{context}: evidencia={actual!r}, esperado={expected!r}")


def read_json(path, *, native_floats=False):
    raw = path.read_bytes()
    return parse_json(raw, native_floats=native_floats), sha256(raw).hexdigest()


def parse_json(raw, *, native_floats=False):
    return json.loads(raw, parse_float=float if native_floats else Decimal,
                      object_pairs_hook=reject_duplicate_keys)


def read_publication_header(path):
    """Lee los metadatos V2 anteriores a run_results, sin recorrer los eventos."""
    marker = b'  "run_results": [\n'
    max_header_bytes = 16 * 1024 * 1024
    with path.open("rb") as stream:
        prefix = stream.read(max_header_bytes)
    header, found, _ = prefix.partition(marker)
    require(found and header.endswith(b",\n"), f"encabezado V2 no reconocido en {path}")
    return parse_json(header[:-2] + b"\n}"), sha256(header + found).hexdigest()


def decimal(value):
    result = Decimal(value)
    require(result.is_finite(), f"métrica no finita: {value}")
    return result


def checkpoint(value, expected, places, context):
    actual = None if value is None else decimal(value).quantize(Decimal(1).scaleb(-places))
    check(actual, None if expected is None else Decimal(str(expected)), context)


@dataclass
class Campaign:
    scenario: str
    directory: Path
    index: dict
    provenance: dict

    @classmethod
    def load(cls, scenario, directory):
        index_path = directory / "publicacion/bank-index.json"
        raw_index, digest = read_json(index_path, native_floats=True)
        index = validate_bank_run_index(raw_index)
        closure_path = directory / "index-closure.json"
        closure, closure_hash = read_json(closure_path)
        check(index["snapshot"]["kind"], "final", index_path)
        check(closure["status"], "verified", closure_path)
        check(closure["snapshots"][-1], {
            "file": index_path.name, "sha256": digest, "state": "complete",
        }, closure_path)
        require(closure["entries"] == index["entries"], f"{scenario}: entradas de cierre distintas del índice")
        counts = FAMILY_COUNTS if scenario == "Alessi" else {
            family: FAMILY_COUNTS[family] for family in ("e1", "e2", "e3")
        }
        check({entry["experiment_id"]: len(entry["runs"]) for entry in index["entries"]},
              counts, f"{scenario} · tratamientos por familia")
        for entry in index["entries"]:
            check(entry["publication_status"], "published", f"{scenario} · {entry['experiment_id']}")
            check(entry["campaign_status"], "COMPLETED", f"{scenario} · {entry['experiment_id']}")
        preflight_path = directory / "preflight.json"
        preflight, preflight_hash = read_json(preflight_path)
        docker_path = directory / "docker-state.json"
        docker_state, docker_hash = read_json(docker_path)
        check((docker_state["Status"], docker_state["ExitCode"], docker_state["OOMKilled"]),
              ("exited", 0, False), docker_path)
        image_path = directory / "image-inspect.json"
        images, image_hash = read_json(image_path)
        image, = images
        gate_path = directory / ("rc1-gate.json" if scenario == "Alessi" else "pilot-differential.json")
        gate, gate_hash = read_json(gate_path)
        check(gate["status"], "PASS", gate_path)
        provenance = {
            "final_index": {"path": str(index_path), "sha256": digest},
            "index_closure": {"path": str(closure_path), "sha256": closure_hash},
            "preflight": {"path": str(preflight_path), "sha256": preflight_hash},
            "docker_state": {"path": str(docker_path), "sha256": docker_hash},
            "docker_image_inspect": {"path": str(image_path), "sha256": image_hash},
            "docker_image_id": image["Id"],
            "scientific_gate": {"path": str(gate_path), "sha256": gate_hash},
            "software": index["software_provenance"],
            "frozen_source_inventory_sha256": preflight["frozen_source_inventory_sha256"],
            "python": preflight["python"],
            "packages": preflight["packages"],
        }
        if scenario == "Alessi":
            revision_path = directory.parent / "rc1-revision.txt"
            revision = revision_path.read_bytes()
            check(revision.decode("utf-8-sig").strip(), RC1, revision_path)
            provenance["rc1_reference"] = {
                "release": "v1.0.0-rc1", "revision": RC1,
                "path": str(revision_path), "sha256": sha256(revision).hexdigest(),
            }
        return cls(scenario, directory, index, provenance)

    def family(self, name):
        entry, = [entry for entry in self.index["entries"] if entry["experiment_id"] == name]
        artifact = entry["artifact"]
        publication = self.directory / "publicacion" / artifact["relative_path"]
        context = f"{self.scenario} · {name}"
        check(publication.stat().st_size, artifact["size_bytes"], f"{context} · bytes publicados")
        header, header_hash = read_publication_header(publication)
        check(header["bank_result_schema_version"], 1, context)
        check(header["artifact_type"], f"{name}_configurable_bank_result", context)
        for key in ("contact_plan_fingerprint", "contact_plan_definition_fingerprint"):
            check(header[key], self.index["contact_plan"][key], f"{context} · {key}")
        compact_path = self.directory / f"science-{name}.json"
        compact, compact_hash = read_json(compact_path)
        manifest = header["campaign_manifest"]
        # verify_science.py escribe los decimales de la proyección como cadenas.
        projected = json.loads(json.dumps(manifest, default=str))
        require(projected == compact["manifest"], f"{context}: el manifiesto publicado difiere de {compact_path}")
        require(json.loads(json.dumps(header.get("reference_capacity"), default=str))
                == compact["reference_capacity"], f"{context}: capacidad de referencia contradictoria")
        for key in ("campaign_id", "campaign_identity"):
            check(manifest[key], entry[key], f"{context} · {key}")
        for key in ("run_count", "completed_count"):
            check(manifest[key], len(entry["runs"]), f"{context} · {key}")
        check(manifest["failed_count"], 0, context)
        runs = {}
        for run, indexed, audit in zip(manifest["runs"], entry["runs"], compact["runs"], strict=True):
            label = run["label"]
            for key in ("index", "label", "dataset_identity", "dataset_fingerprint",
                        "execution_identity", "configuration_hash"):
                check(run[key], indexed[key], f"{context} · {label} · {key}")
            description = run["manifest"]
            for key, expected in self.index["software_provenance"].items():
                check(description[key], expected, f"{context} · {label} · {key}")
            check(description["experiment_identity"], indexed["experiment_identity"], context)
            check(run["completed"], True, context)
            check(indexed["terminal"]["completed"], True, context)
            check(description["terminal"]["engine_status"], indexed["terminal"]["engine_status"], context)
            body = audit["body"]
            check(body["dataset_fingerprint"], run["dataset_fingerprint"], context)
            check(body["events"], description["dataset_event_count"], context)
            require(label not in runs, f"{context}: tratamiento duplicado {label}")
            runs[label] = {
                "description": description, "body": body,
                "identifiers": {key: run[key] for key in (
                    "label", "index", "execution_identity", "configuration_hash", "dataset_fingerprint"
                )} | {"body_sha256_recorded": body["sha256"], "trace_sha256_recorded": audit["trace"]["sha256"]},
            }
        return {
            "runs": runs,
            "reference_capacity": header.get("reference_capacity"),
            "source": {
                "scenario": self.scenario, "family": name,
                "campaign_id": manifest["campaign_id"], "campaign_identity": manifest["campaign_identity"],
                "publication": {"path": str(publication), "sha256_recorded": artifact["sha256"],
                                "header_prefix_sha256": header_hash, "size_bytes": artifact["size_bytes"]},
                "scientific_projection": {"path": str(compact_path), "sha256": compact_hash},
            },
        }

    def first_contact(self):
        reference = self.index["contact_plan"]
        relative = Path(reference["source_path"]).relative_to("/frozen/inputs")
        inputs = (self.directory.parent / "inputs").resolve()
        path = (inputs / relative).resolve()
        require(path.is_relative_to(inputs), f"ruta de plan fuera de inputs: {relative}")
        source = {}
        plan = read_contact_plan(path, source=source)
        check(source["sha256"], reference["sha256"], path)
        contact = min(
            (item for item in plan.contacts if item.source == "MARS" and item.destination == "RELAY"),
            key=lambda item: (item.start_time_sim, item.contact_id),
        )
        return contact, source


def delivery(run, context):
    description = run["description"]
    metrics = description["metrics"]
    g, p, c = (metrics[key] for key in ("generated", "earth_persisted_unique", "confirmed"))
    require(all(type(value) is int for value in (g, p, c)), f"{context}: conteos no enteros")
    require(g > 0 and 0 <= c <= p <= g, f"{context}: G={g}, P={p}, C={c}")
    check(description["dataset_event_count"], g, f"{context} · tamaño del dataset")
    m, u, b = (metrics[key] for key in (
        "not_persisted_on_earth", "persisted_on_earth_but_unconfirmed", "final_backlog"
    ))
    check((m, u, b), (g - p, p - c, g - c), f"{context} · identidades de M, U, B")
    check(b, m + u, f"{context} · B=M+U")
    check(metrics["backlog"], b, f"{context} · backlog")
    for key, numerator in (("completeness", p), ("confirmation_ratio", c), ("confirmed_ratio", c),
                           ("not_persisted_ratio", m), ("persisted_unconfirmed_ratio", u)):
        check(float(decimal(metrics[key])), numerator / g, f"{context} · {key}")
    fractions = {column: decimal(metrics[key]) for column, key in (
        ("p_over_g", "completeness"), ("c_over_g", "confirmation_ratio"),
        ("u_over_g", "persisted_unconfirmed_ratio"), ("m_over_g", "not_persisted_ratio"),
    )}
    return {"G": g, "P": p, "C": c, "M": m, "U": u, "B": b} | fractions


def strategy(run):
    description = run["description"]
    method, size = description["strategy_type"], description["batch_size_events"]
    require((method, size) == ("individual", None) or
            (method == "fixed_batch" and type(size) is int and size > 0),
            f"estrategia inválida: {method}, lote={size}")
    return "Individual" if size is None else f"Batch{size}"


def sources(data, labels):
    return data["source"] | {"treatments": [data["runs"][label]["identifiers"] for label in labels]}


def e1_schedule(campaigns, data):
    rows, provenance = [], []
    for scenario in SCENARIOS:
        family = data[scenario]
        run = family["runs"]["individual"]
        check(strategy(run), "Individual", scenario)
        counts = delivery(run, scenario)
        profile = Workload.model_validate(run["description"]["workload"])
        times = profile.generation_timestamps()
        contact, plan_source = campaigns[scenario].first_contact()
        opening, closing = contact.start_time_sim, contact.end_time_sim
        body = run["body"]
        check(len(times), counts["G"], scenario)
        check((decimal(str(times[0])), decimal(str(times[-1]))),
              (body["generation_first_sim"], body["generation_last_sim"]), f"{scenario} · auditoría del dataset")
        observed = [item for item in run["description"]["metrics"]["contacts"]["items"]
                    if item["contact_id"] == contact.contact_id]
        item, = observed
        check((item["source"], item["destination"]), ("MARS", "RELAY"), scenario)
        check((item["planned_start_sim"], item["planned_end_sim"]),
              (decimal(str(opening)), decimal(str(closing))), f"{scenario} · ventana en el manifiesto")
        before = sum(time < opening for time in times)
        during = sum(opening <= time < closing for time in times)
        after = len(times) - before - during
        if scenario == "Alessi":
            checkpoint(str(times[-1]), "20477.952", 3, f"{scenario} · última generación")
            check(opening, 27000, f"{scenario} · primer contacto")
            check(before, len(times), f"{scenario} · observaciones antes del contacto")
        else:
            checkpoint(str(opening), "7066.741", 3, f"{scenario} · primer contacto")
            check((before, during, after), (3451, 426, 6123), f"{scenario} · observaciones por intervalo")
        rows.append({"scenario": scenario, "treatment": "individual", **counts,
                     "generation_start_s": times[0], "generation_last_s": times[-1],
                     "generation_rate_per_s": profile.rate_events_per_second, "contact_id": contact.contact_id,
                     "contact_open_s": opening, "contact_close_s": closing,
                     "events_before": before, "events_during": during, "events_after": after})
        provenance.append(sources(family, ("individual",)) | {"frozen_contact_plan": plan_source})
    return rows, provenance


def e1_grouping(_, data):
    rows, provenance = [], []
    links = ("mars_to_relay_bytes", "relay_to_earth_bytes", "earth_to_relay_bytes", "relay_to_mars_bytes")
    expected_units = {"Alessi": (10000, 1000, 400, 200), "ORBIT-A": (10000, 1385, 810, 619)}
    labels = ("individual", "fixed_batch_10", "fixed_batch_25", "fixed_batch_50")
    for scenario in SCENARIOS:
        family = data[scenario]
        check(set(family["runs"]), set(labels), f"{scenario} · E1 · tratamientos")
        scenario_rows = []
        for label, expected_strategy, expected_count in zip(labels, STRATEGIES, expected_units[scenario], strict=True):
            run = family["runs"][label]
            context = f"{scenario} · E1 · {label}"
            check(strategy(run), expected_strategy, context)
            counts = delivery(run, context)
            metrics = run["description"]["metrics"]
            traffic = metrics["traffic"]
            total = traffic["total_transport_application_bytes"]
            check(total, sum(traffic[key] for key in links), f"{context} · tráfico de los cuatro enlaces")
            units = metrics["sync_units_created"]
            check(units, expected_count, f"{context} · SyncUnit")
            scenario_rows.append({"scenario": scenario, "treatment": label, "strategy": expected_strategy,
                                  **counts, "sync_units_created": units, "total_network_bytes": total,
                                  "initial_telemetry_syncunit_bytes": traffic["telemetry_initial_syncunit_bytes_created"],
                                  **{key: traffic[key] for key in links}})
        if scenario == "Alessi":
            for field, expected in (("total_network_bytes", "9.11"), ("initial_telemetry_syncunit_bytes", "4.78")):
                start, end = scenario_rows[0][field], scenario_rows[-1][field]
                checkpoint(Decimal(100 * (start - end)) / start, expected, 2, f"Alessi · E1 · {field}")
        rows.extend(scenario_rows)
        provenance.append(sources(family, labels))
    return rows, provenance


E2_CHECKPOINTS = {
    "Alessi": {
        75: ((100, 100), (100, 100)), 90: ((100, 86.42), (100, 90.66)),
        100: ((100, 77.78), (100, 81.60)), 120: ((83.33, 64.81), (87.41, 67.99)),
    },
    "ORBIT-A": {
        75: ((100, 88.28), (100, 90.82)), 100: ((96.52, 75.40), (99.45, 77.30)),
        120: ((83.33, 65.74), (87.23, 68.77)),
    },
}


def e2_delivery(_, data):
    rows, provenance = [], []
    arms = ("Individual", "Batch25")
    keys = [(level, arm) for arm in arms for level in LEVELS]
    for scenario in SCENARIOS:
        family = data[scenario]
        indexed = {}
        for label, run in family["runs"].items():
            workload = run["description"]["workload"]
            key = decimal(workload["offered_load_fraction"]) * 100, strategy(run)
            require(key not in indexed, f"{scenario} · E2: tratamiento duplicado {key}")
            indexed[key] = label, run
        require(set(indexed) == set(keys), f"{scenario} · E2: niveles o estrategias inesperados {tuple(indexed)}")
        labels = []
        for level, arm in keys:
            label, run = indexed[level, arm]
            context = f"{scenario} · E2 · {level} % · {arm}"
            counts = delivery(run, context)
            check(run["description"]["workload"]["max_events"], counts["G"], context)
            check(counts["C"] + counts["U"] + counts["M"], counts["G"], context)
            expected = E2_CHECKPOINTS[scenario].get(level)
            if expected:
                for field, value in zip(("p_over_g", "c_over_g"), expected[arms.index(arm)], strict=True):
                    checkpoint(counts[field] * 100, value, 2, f"{context} · {field}")
            rows.append({"scenario": scenario, "treatment": label, "offered_load_percent": level,
                         "strategy": arm, **counts,
                         "nominal_mars_relay_capacity_bytes": family["reference_capacity"]["serialized_capacity_bytes"]})
            labels.append(label)
        provenance.append(sources(family, labels))
    return rows, provenance


def episode(run, sequence, policy, context):
    description = run["description"]
    check(description["recovery_policy"], policy, context)
    loss, = description["failure_plan"]["silent_forward_delivery_losses"]
    check(loss["sequence_number"], sequence, context)
    event, = description["metrics"]["recovery"]["episodes"]
    check((event["sequence_number"], event["source_id"]), (sequence, loss["source_id"]), context)
    check(event["recovery_policy"], policy.upper().replace("-", "_"), context)
    check(event["recovery_trigger"], {
        "sender-driven": "SENDER_ACK_TIMEOUT", "receiver-driven": "RECEIVER_GAP_REQUEST",
    }[policy], context)
    times = {key: None if event[key] is None else decimal(event[key]) for key in MILESTONES}
    check(event["earth_recovered"], times["earth_recovered_at_sim"] is not None, context)
    check(event["origin_confirmed"], times["origin_confirmed_at_sim"] is not None, context)
    require(all(times[key] is not None for key in tuple(MILESTONES)[:3]), f"{context}: falta un hito inicial")
    require(not event["origin_confirmed"] or event["earth_recovered"], f"{context}: confirmación sin persistencia")
    observed = [time for time in times.values() if time is not None]
    check(observed, sorted(observed), f"{context} · orden de hitos")
    return event, times


E3_CHECKPOINTS = {
    ("Alessi", "B"): (28543.889, 28543.922, 35413.873, 37680.016, 73200.003),
    ("Alessi", "D"): (28543.889, 28543.922, 28543.922, 35893.099, 73200.003),
    ("ORBIT-A", "B"): (48240.108, 48240.116, 53580.876, None, None),
    ("ORBIT-A", "D"): (48208.347, 48208.355, 48208.355, 55303.623, None),
}


def e3_records(data):
    for scenario in SCENARIOS:
        family = data[scenario]
        check(set(family["runs"]), set("ABCD"), f"{scenario} · E3 · tratamientos")
        for label, policy in zip(("B", "D"), POLICIES, strict=True):
            context = f"{scenario} · E3-{label}"
            run = family["runs"][label]
            yield scenario, label, policy, context, run


def e3_timeline(_, data):
    rows = []
    for scenario, label, policy, context, run in e3_records(data):
        counts = delivery(run, context)
        event, times = episode(run, 5000, policy, context)
        for (key, value), expected in zip(times.items(), E3_CHECKPOINTS[scenario, label], strict=True):
            checkpoint(value, expected, 3, f"{context} · {key}")
        rows.append({"scenario": scenario, "treatment": label, "policy": policy, **counts,
                     "sequence": event["sequence_number"], "event_id": event["event_id"],
                     "trigger": event["recovery_trigger"], "episode_status": event["episode_status"], **times})
    return rows, [sources(data[scenario], ("B", "D")) for scenario in SCENARIOS]


def e3_state(_, data):
    rows = []
    for scenario, label, policy, context, run in e3_records(data):
        check(run["description"]["recovery_policy"], policy, context)
        counts = delivery(run, context)
        if scenario == "ORBIT-A":
            expected = (9999, 9999, 1, 0, 1) if label == "B" else (10000, 9999, 0, 1, 1)
            check(tuple(counts[key] for key in ("P", "C", "M", "U", "B")), expected, context)
        rows.append({"scenario": scenario, "treatment": label, "policy": policy, **counts})
    return rows, [sources(data[scenario], ("B", "D")) for scenario in SCENARIOS]


def e3_sensitivity(_, data):
    family = data["Alessi"]
    labels = [f"{sequence}-{policy}" for sequence in SEQUENCES for policy in POLICIES]
    check(set(family["runs"]), set(labels), "Alessi · sensibilidad · tratamientos")
    rows = []
    for sequence, delta in zip(SEQUENCES, (-16, 80, 80), strict=True):
        pair = []
        for policy in POLICIES:
            label = f"{sequence}-{policy}"
            run = family["runs"][label]
            counts = delivery(run, label)
            event, times = episode(run, sequence, policy, label)
            require(times["origin_confirmed_at_sim"] is not None, f"{label}: falta confirmación")
            pair.append({"scenario": "Alessi", "treatment": label, "sequence": sequence, "policy": policy,
                         **counts, "event_id": event["event_id"], **times,
                         "loss_to_trigger_s": event["loss_to_trigger_seconds"],
                         "loss_to_earth_recovery_s": event["loss_to_earth_recovery_seconds"],
                         "policy_recovery_network_bytes": event["policy_recovery_network_bytes"]})
        difference = (pair[1]["origin_confirmed_at_sim"] - pair[0]["origin_confirmed_at_sim"]) * 10**6
        checkpoint(difference, delta, 0, f"Alessi · sensibilidad · secuencia {sequence} · receptor menos emisor (µs)")
        for row in pair:
            row["receiver_minus_sender_confirmation_us"] = difference
        rows.extend(pair)
    return rows, [sources(family, labels)]


def integer_es(value, _=None):
    return f"{value:,.0f}".replace(",", ".")


def plot_schedule(rows):
    fig, axes = plt.subplots(2, 1, sharex=True, figsize=(WIDTH, 3.25), layout="constrained")
    fig.suptitle("E1 — Generación y primera oportunidad Marte → relé")
    for ax, row in zip(axes, rows, strict=True):
        ax.set_title(row["scenario"], loc="left")
        ax.broken_barh([(row["generation_start_s"], row["generation_last_s"] - row["generation_start_s"])],
                       (0.88, 0.24), facecolors=BLUE, zorder=3)
        ax.plot(row["generation_last_s"], 1, "o", color=BLUE, markersize=4)
        ax.broken_barh([(row["contact_open_s"], row["contact_close_s"] - row["contact_open_s"])],
                       (-0.12, 0.24), facecolors="white", edgecolors=OCHRE, hatch="///", zorder=3)
        cohort = " · ".join(f"{integer_es(row[f'events_{key}'])} {label}" for key, label in (
            ("before", "antes"), ("during", "durante"), ("after", "después"),
        ))
        ax.text(0.99, 0.92, cohort, transform=ax.transAxes, ha="right", va="top", fontsize=8)
        ax.set(yticks=(0, 1), yticklabels=("Primera ventana", "Generación"), ylim=(-0.45, 1.8),
               xlim=(0, 30500))
        ax.tick_params(axis="y", length=0)
        ax.grid(axis="x")
    axes[-1].xaxis.set_major_formatter(FuncFormatter(integer_es))
    axes[-1].set_xlabel("Tiempo simulado (s)")
    return fig


def plot_grouping(rows):
    fig, axes = plt.subplots(1, 2, figsize=(WIDTH, 3.05), layout="constrained")
    fig.suptitle("E1 — Efecto del agrupamiento por escenario")
    for ax, ylabel, metric in zip(axes, ("Cantidad de SyncUnit", "Tráfico total de red (B)"),
                                 ("sync_units_created", "total_network_bytes"), strict=True):
        for i, (scenario, color, hatch) in enumerate(zip(SCENARIOS, (BLUE, OCHRE), ("", "///"), strict=True)):
            values = [row[metric] for row in rows if row["scenario"] == scenario]
            ax.bar([x + (i - 0.5) * 0.36 for x in range(len(STRATEGIES))], values, width=0.36,
                   color=color if i == 0 else "white", edgecolor=color, hatch=hatch, label=scenario, zorder=3)
        ax.set(ylabel=ylabel, xticks=range(len(STRATEGIES)), xticklabels=STRATEGIES)
        ax.tick_params(axis="x", labelsize=8, length=0)
        ax.yaxis.set_major_formatter(FuncFormatter(integer_es))
        ax.grid(axis="y")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="outside lower center", ncols=2)
    return fig


def plot_e2(rows, *, composition=False):
    title = ("E2 — Composición del estado final" if composition else
             "E2 — Persistencia y confirmación a igual presión relativa")
    fig, axes = plt.subplots(2, 2, figsize=(WIDTH, 4.45 if composition else 4.15),
                             sharex=True, sharey=True, layout="constrained")
    fig.suptitle(title)
    for idx, scenario in enumerate(SCENARIOS):
        for col, arm in enumerate(("Individual", "Batch25")):
            ax = axes[idx, col]
            panel = [row for row in rows if row["scenario"] == scenario and row["strategy"] == arm]
            if composition:
                bottom = [0.0] * len(LEVELS)
                segments = (
                    ("c_over_g", "C · Confirmadas en Marte", BLUE, ""),
                    ("u_over_g", "U · Persistidas en Tierra sin confirmar", OCHRE, "///"),
                    ("m_over_g", "M · Pendientes de persistir en Tierra", GREY, ".."),
                )
                for metric, label, color, hatch in segments:
                    height = [float(row[metric]) for row in panel]
                    ax.bar(LEVELS, height, bottom=bottom, width=7, label=label, color=color,
                           edgecolor=INK, hatch=hatch, linewidth=0.5, zorder=3)
                    bottom = [base + value for base, value in zip(bottom, height, strict=True)]
            else:
                ax.plot(LEVELS, [row["p_over_g"] for row in panel], "o-", color=BLUE, markersize=4.5,
                        label="P/G · Persistencia en Tierra", zorder=3)
                ax.plot(LEVELS, [row["c_over_g"] for row in panel], "x--", color=OCHRE, markersize=5,
                        label="C/G · Confirmación en Marte", zorder=4)
            ax.set(title=f"{scenario} · {arm}", ylim=(0, 1.045), yticks=(0, 0.25, 0.5, 0.75, 1),
                   xticks=LEVELS, xticklabels=[f"{level}\u202f%" for level in LEVELS])
            ax.tick_params(axis="x", labelsize=7, pad=2)
            ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0, symbol="\u202f%"))
            ax.grid(axis="y")
            if idx == len(SCENARIOS) - 1:
                plt.setp(ax.get_xticklabels(), rotation=27, ha="right", rotation_mode="anchor")
                ax.set_xlabel("Carga ofrecida relativa")
    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="outside lower center", ncols=1 if composition else 2)
    return fig


def plot_timeline(rows):
    fig, ax = plt.subplots(figsize=(WIDTH, 3.65), layout="constrained")
    fig.suptitle("E3 — Cronología de recuperación")
    styles = (("o", INK), ("s", INK), ("^", OCHRE), ("D", BLUE), ("P", BLUE))
    positions = range(len(rows) - 1, -1, -1)
    for idx, (y, row) in enumerate(zip(positions, rows, strict=True)):
        observed = [float(row[key]) for key in MILESTONES if row[key] is not None]
        ax.hlines(y, min(observed), max(observed), color="#999999", linewidth=0.8)
        for ordinal, (key, (marker, color)) in enumerate(zip(MILESTONES, styles, strict=True)):
            if row[key] is None:
                continue
            x = float(row[key])
            offset = (ordinal - 2) * 0.13
            ax.vlines(x, y, y + offset, color=color, linewidth=0.6)
            ax.plot(x, y + offset, marker=marker, color=color, markersize=4.5, linestyle="none",
                    label=MILESTONES[key] if idx == 0 else None)
        if row["earth_recovered_at_sim"] is None:
            absent = "Tierra y Marte:\nno observado"
        elif row["origin_confirmed_at_sim"] is None:
            absent = "Marte:\nno observado"
        else:
            absent = ""
        if absent:
            ax.text(0.985, y, absent, transform=ax.get_yaxis_transform(),
                    va="center", ha="right", fontsize=8)
    ax.set(yticks=positions, yticklabels=[f"{row['scenario']} · E3-{row['treatment']}\n{row['policy']}" for row in rows],
           ylim=(-0.55, 3.55), xlabel="Tiempo simulado absoluto (s)")
    ax.set_xlim(23000, 79500)
    ax.xaxis.set_major_formatter(FuncFormatter(integer_es))
    ax.tick_params(axis="y", length=0, labelsize=8)
    ax.grid(axis="x")
    handles, labels = ax.get_legend_handles_labels()
    fig.legend(handles, labels, loc="outside lower center", ncols=3, fontsize=8)
    return fig


def plot_state(rows):
    fig, ax = plt.subplots(figsize=(WIDTH, 2.65), layout="constrained")
    fig.suptitle("E3 — Estado final de la telemetría")
    ax.set_axis_off()
    cells = []
    for row in rows:
        label = f"{row['scenario']} · E3-{row['treatment']}\n{row['policy']}"
        cells.append([label] + [integer_es(row[key]) for key in ("P", "C", "M", "U", "B")])
    table = ax.table(cellText=cells, colLabels=("Escenario y tratamiento", "P", "C", "M", "U", "B"),
                     colWidths=(0.37, 0.135, 0.135, 0.12, 0.12, 0.12), cellLoc="center",
                     bbox=(0, 0.02, 1, 0.95))
    table.auto_set_font_size(False)
    table.set_fontsize(9)
    for (row, col), cell in table.get_celld().items():
        cell.visible_edges = "B" if row in (0, 2, 4) else ""
        cell.set_edgecolor("#888888")
        cell.set_linewidth(0.5)
        if row == 0 or (row >= 3 and col >= 3 and cells[row - 1][col] == "1"):
            cell.set_text_props(weight="bold")
    return fig


def plot_composition(rows):
    return plot_e2(rows, composition=True)


@dataclass(frozen=True)
class Product:
    name: str
    purpose: str
    family: str
    scenarios: tuple
    extract: object
    plot: object
    metrics: tuple


PRODUCTS = (
    Product("fig_6_2_e1_generation_contacts", "Generación y primera oportunidad Marte → relé",
            "e1", SCENARIOS, e1_schedule, plot_schedule,
            ("generation_start_s", "generation_last_s", "contact_open_s", "contact_close_s",
             "events_before", "events_during", "events_after")),
    Product("fig_e1_grouping_network_traffic", "Agrupamiento y tráfico total de red",
            "e1", SCENARIOS, e1_grouping, plot_grouping, ("sync_units_created", "total_network_bytes")),
    Product("fig_6_1_e2_persistence_confirmation", "Persistencia y confirmación a igual presión relativa",
            "e2", SCENARIOS, e2_delivery, plot_e2, ("offered_load_percent", "p_over_g", "c_over_g")),
    Product("fig_e2_final_state_composition", "Composición del estado final del modelo de aplicación",
            "e2", SCENARIOS, e2_delivery, plot_composition, ("offered_load_percent", "c_over_g", "u_over_g", "m_over_g")),
    Product("fig_e3_recovery_timeline", "Cronología de recuperación con hitos absolutos",
            "e3", SCENARIOS, e3_timeline, plot_timeline, tuple(MILESTONES)),
    Product("fig_e3_final_state_matrix", "Estado final de los episodios con pérdida dirigida",
            "e3", SCENARIOS, e3_state, plot_state, ("P", "C", "M", "U", "B")),
    Product("e3_sensitivity_alessi", "Sensibilidad de E3 en Alessi, tabla de soporte",
            "e3_sensitivity", ("Alessi",), e3_sensitivity, None,
            ("sequence", "loss_to_trigger_s", "loss_to_earth_recovery_s", "policy_recovery_network_bytes",
             "receiver_minus_sender_confirmation_us")),
)


def write_product(product, rows, output):
    names = [f"data/{product.name}.csv"]
    with TemporaryDirectory(dir=output) as stage:
        stage = Path(stage)
        (stage / "data").mkdir()
        with (stage / names[0]).open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        if product.plot is not None:
            fig = product.plot(rows)
            for extension, metadata in (("svg", {"Date": None}), ("png", None)):
                name = f"{product.name}.{extension}"
                fig.savefig(stage / name, dpi=DPI, metadata=metadata)
                names.append(name)
            plt.close(fig)
        files = [{"path": name, "sha256": sha256((stage / name).read_bytes()).hexdigest()} for name in names]
        for name in names:
            (stage / name).replace(output / name)
    return files


def generate(campaigns, output):
    for field in ("software", "frozen_source_inventory_sha256", "python", "packages", "docker_image_id"):
        check(campaigns["ORBIT-A"].provenance[field], campaigns["Alessi"].provenance[field],
              f"composición efectiva · {field}")
    output.mkdir(parents=True, exist_ok=True)
    require(not any(output.iterdir()), f"la salida debe estar vacía: {output}")
    (output / "data").mkdir()
    matplotlib.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": 9, "figure.titlesize": 12,
        "axes.titlesize": 10, "axes.spines.top": False, "axes.spines.right": False,
        "axes.linewidth": 0.65, "axes.axisbelow": True, "axes.edgecolor": INK, "text.color": INK,
        "grid.color": "#dddddd", "grid.linewidth": 0.5, "lines.linewidth": 1.2,
        "figure.facecolor": "white", "legend.frameon": False, "svg.hashsalt": "tfi-figures-v1",
        "svg.fonttype": "path",
    })
    published, failures, cache = [], [], {}
    for product in PRODUCTS:
        try:
            data = {}
            for scenario in product.scenarios:
                key = scenario, product.family
                if key not in cache:
                    try:
                        cache[key] = campaigns[scenario].family(product.family)
                    except (OSError, ValueError, KeyError, TypeError) as error:
                        cache[key] = error
                if isinstance(cache[key], Exception):
                    raise ValueError(f"{scenario} · {product.family}: {cache[key]}")
                data[scenario] = cache[key]
            rows, source_records = product.extract(campaigns, data)
            files = write_product(product, rows, output)
        except (OSError, ValueError, KeyError, TypeError, ArithmeticError) as error:
            print(f"ABORTADO {product.name}: {error}", file=sys.stderr)
            failures.append({"name": product.name, "error": str(error)})
            continue
        published.append({
            "name": product.name, "purpose": product.purpose, "scenarios": product.scenarios,
            "campaigns": source_records, "metrics": product.metrics, "files": files,
            "kind": "table" if product.plot is None else "figure",
        })
        print(f"GENERADO {product.name}")
    manifest = {
        "schema_version": 1, "matplotlib_version": matplotlib.__version__, "png_dpi": DPI,
        "evidence": {name: campaigns[name].provenance for name in SCENARIOS},
        "products": published, "aborted": failures,
    }
    with (output / "figures_manifest.json").open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(manifest, stream, indent=2, ensure_ascii=False)
        stream.write("\n")
    return int(bool(failures))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--alessi", required=True, type=Path, help="Directorio alessi del cierre integral.")
    parser.add_argument("--orbit-a", required=True, type=Path, help="Directorio orbit-a del cierre integral.")
    parser.add_argument("--output", required=True, type=Path, help="Directorio nuevo o vacío para SVG, PNG y CSV.")
    args = parser.parse_args()
    try:
        output = args.output.resolve()
        for source in (args.alessi, args.orbit_a):
            require(not output.is_relative_to(source.resolve().parent),
                    f"la salida debe quedar fuera del árbol de evidencia: {output}")
        campaigns = {name: Campaign.load(name, path) for name, path in
                     zip(SCENARIOS, (args.alessi, args.orbit_a), strict=True)}
        return generate(campaigns, output)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"Evidencia o destino inválido: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
