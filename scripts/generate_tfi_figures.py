"""Regenera las figuras de la memoria desde Alessi RC1 y ORBIT-A final."""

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
from experiments.offered_load import reference_mars_to_relay_capacity
from experiments.scenario import Scenario
from experiments.workload import Workload

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter, PercentFormatter


SCENARIOS = ("Alessi", "ORBIT-A")
LEVELS = (25, 50, 75, 90, 100, 120)
POLICIES = ("sender-driven", "receiver-driven")
FAMILY_COUNTS = {"e1": 4, "e2": 12, "e3": 4}
RC1 = "86597493672d2ebd445993999e1940b5471222b2"
RC1_SCENARIO = "research-alessi-baseline"
RC1_CAMPAIGNS = {
    "e1": "efe47dd9-61f4-50d5-a2ba-11144c800493",
    "e2": "d66bf23b-6392-5e01-b9c5-c0531c098d9d",
    "e3": "b0228a7c-cd9a-515a-b799-96aaed75841a",
}
ORBIT_SCENARIO = "orbit-a-scientific"
ORBIT_PLAN = "cpd-orbit-a-fcp-rx-e847f046"
CONTACT_HORIZON = 86400
CONTACT_LINKS = (
    ("MARS", "RELAY", "Marte→Relé", "///"),
    ("RELAY", "EARTH", "Relé→Tierra", ""),
    ("EARTH", "RELAY", "Tierra→Relé", "\\" * 3),
    ("RELAY", "MARS", "Relé→Marte", "xxx"),
)
ORBIT_CAMPAIGNS = {
    "e1": "4e8a1c74-a5f3-5bcf-829c-7f702bf53fbd",
    "e2": "c2ebf4fd-4ca8-521b-9116-3eb77d472aeb",
    "e3": "4299b796-ae7e-5d4b-9ff2-c6bbb83f6486",
}
RUN_KEYS = ("index", "label", "execution_identity", "configuration_hash", "dataset_fingerprint", "dataset_identity")
DPI = 300
WIDTH = 6.3
BLUE, OCHRE, INK = "#34566b", "#8a6242", "#222222"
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


def decimal(value):
    result = Decimal(value)
    require(result.is_finite(), f"métrica no finita: {value}")
    return result


def checkpoint(value, expected, places, context):
    actual = None if value is None else decimal(value).quantize(Decimal(1).scaleb(-places))
    check(actual, None if expected is None else Decimal(str(expected)), context)


def campaign_runs(manifest, records, family, identity, scenario, software):
    count = FAMILY_COUNTS[family]
    check(manifest["campaign_identity"], identity, family)
    check(manifest["status"], "COMPLETED", family)
    check(tuple(manifest[key] for key in ("run_count", "completed_count", "failed_count")),
          (count, count, 0), family)
    check(len(records), count, family)
    runs = {}
    for ordinal, (run, record) in enumerate(zip(manifest["runs"], records, strict=True)):
        description = run["manifest"]
        context = f"{scenario} · {family} · {run['label']}"
        check(run["index"], ordinal, context)
        check(tuple(run[key] for key in RUN_KEYS), tuple(record[key] for key in RUN_KEYS), context)
        check((run["completed"], run["failed"]), (True, False), context)
        terminal = description["terminal"]
        check((terminal["engine_status"], terminal["completed"]), ("COMPLETED", True), context)
        check(description["scenario_id"], scenario, context)
        for key, value in software.items():
            check(description[key], value, context)
        for key in RUN_KEYS[2:]:
            check(description[key], run[key], context)
        label = run["label"]
        require(label not in runs, f"{context}: tratamiento duplicado")
        runs[label] = {"description": description, "identifiers": {key: run[key] for key in RUN_KEYS}}
    return runs


@dataclass
class AlessiRC1:
    directory: Path

    @property
    def provenance(self):
        return {"release": "v1.0.0-rc1", "source_revision": RC1, "scenario_id": RC1_SCENARIO}

    def official_package(self, name):
        identity = RC1_CAMPAIGNS[name]
        package_path = self.directory / f"official/{name}/{identity}.json"
        package, digest = read_json(package_path)
        check((package["role"], package["family"], package["campaign_identity"]),
              ("official", name, identity), package_path)
        check(package["reproducibility"]["source_revision"], RC1, package_path)
        return package, {"path": str(package_path), "sha256": digest}

    def family(self, name):
        identity = RC1_CAMPAIGNS[name]
        manifest_path = self.directory / "manifests" / f"{identity}.json"
        package, package_source = self.official_package(name)
        order, order_hash = read_json(manifest_path)
        check((order["role"], order["family"], order["campaign_identity"]), ("official", name, identity), name)
        check(order["reproducibility"]["source_revision"], RC1, name)
        check(order["evidence_file"], f"official/{name}/{identity}.json", name)
        manifest = package["campaign_manifest"]
        check(package["campaign_id"], manifest["campaign_id"], name)
        check(order["campaign_id"], manifest["campaign_id"], name)
        software = {"source_revision": RC1, "source_state": "clean", "software_version": "1.0.0-rc1"}
        runs = campaign_runs(manifest, order["run_order"], name, identity, RC1_SCENARIO, software)
        capacity = None
        if name == "e2":
            first = next(iter(runs.values()))["description"]
            scenario = Scenario.model_validate(first["specification"]["scenario"])
            start = first["workload"]["start_time_sim"]
            end = max(contact.end_time_sim for contact in scenario.contacts
                      if contact.source == "MARS" and contact.destination == "RELAY")
            capacity = reference_mars_to_relay_capacity(
                scenario, interval_start_sim=start, interval_end_sim=end
            ).serialized_capacity_bytes
        return {"runs": runs, "capacity_bytes": capacity, "source": {
            "scenario": "Alessi", "family": name, "campaign_id": manifest["campaign_id"],
            "campaign_identity": identity, "official_package": package_source,
            "official_manifest": {"path": str(manifest_path), "sha256": order_hash},
        }}

    def first_contact(self, run):
        scenario = Scenario.model_validate(run["description"]["specification"]["scenario"])
        return first_forward_contact(scenario.contacts), {"field": "manifest.specification.scenario.contacts"}

    def executed_contacts(self):
        package, source = self.official_package("e1")
        run = package["campaign_manifest"]["runs"][0]
        check(run["label"], "individual", source["path"])
        scenario = Scenario.model_validate(run["manifest"]["specification"]["scenario"])
        check(scenario.scenario_id, RC1_SCENARIO, source["path"])
        check(scenario.horizon_seconds, CONTACT_HORIZON, source["path"])
        return scenario.contacts, {"official_package": source,
                                   "field": "campaign_manifest.runs[0].manifest.specification.scenario.contacts"}


@dataclass
class OrbitA:
    directory: Path
    index: dict
    provenance: dict

    @classmethod
    def load(cls, directory):
        path = directory / "publicacion/bank-index.json"
        raw, digest = read_json(path, native_floats=True)
        index = validate_bank_run_index(raw)
        check(index["snapshot"]["kind"], "final", path)
        check(index["configuration"]["scenario"]["id"], ORBIT_SCENARIO, path)
        check({entry["experiment_id"]: entry["campaign_identity"] for entry in index["entries"]},
              ORBIT_CAMPAIGNS, path)
        return cls(directory, index, {"final_index": {"path": str(path), "sha256": digest},
                                     "software": index["software_provenance"], "scenario_id": ORBIT_SCENARIO})

    def family(self, name):
        entry, = (entry for entry in self.index["entries"] if entry["experiment_id"] == name)
        check((entry["publication_status"], entry["campaign_status"]), ("published", "COMPLETED"), name)
        path = self.directory / f"science-{name}.json"
        compact, digest = read_json(path)
        manifest = compact["manifest"]
        check(manifest["campaign_id"], entry["campaign_id"], name)
        runs = campaign_runs(manifest, entry["runs"], name, ORBIT_CAMPAIGNS[name],
                             ORBIT_SCENARIO, self.index["software_provenance"])
        for run, audit in zip(runs.values(), compact["runs"], strict=True):
            body = audit["body"]
            check(body["dataset_fingerprint"], run["identifiers"]["dataset_fingerprint"], name)
            check(body["events"], run["description"]["dataset_event_count"], name)
            run["body"] = body
        capacity = compact["reference_capacity"]
        return {"runs": runs, "capacity_bytes": None if capacity is None else capacity["serialized_capacity_bytes"],
                "source": {"scenario": "ORBIT-A", "family": name, "campaign_id": manifest["campaign_id"],
                           "campaign_identity": manifest["campaign_identity"], "indexed_publication": entry["artifact"],
                           "scientific_projection": {"path": str(path), "sha256": digest}}}

    def executed_contacts(self):
        path = self.directory.parent / "inputs/orbit-a/contact-plan.json"
        source = {}
        plan = read_contact_plan(path, source=source)
        check(plan.contact_plan_id, ORBIT_PLAN, path)
        check(source["sha256"], self.index["contact_plan"]["sha256"], path)
        check(self.index["configuration"]["scenario"]["horizon_seconds"], CONTACT_HORIZON, path)
        return plan.contacts, source | {"contact_plan_id": plan.contact_plan_id}

    def first_contact(self, run):
        contacts, source = self.executed_contacts()
        scenario = Scenario.model_validate(run["description"]["specification"]["scenario"])
        require({contact.contact_id: contact for contact in contacts}
                == {contact.contact_id: contact for contact in scenario.contacts},
                "ORBIT-A: los contactos difieren de la especificación publicada")
        return first_forward_contact(contacts), source


def first_forward_contact(contacts):
    return min((contact for contact in contacts if contact.source == "MARS" and contact.destination == "RELAY"),
               key=lambda contact: (contact.start_time_sim, contact.contact_id))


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
        contact, plan_source = campaigns[scenario].first_contact(run)
        opening, closing = contact.start_time_sim, contact.end_time_sim
        check(len(times), counts["G"], scenario)
        if scenario == "ORBIT-A":
            body = run["body"]
            check((decimal(str(times[0])), decimal(str(times[-1]))),
                  (decimal(body["generation_first_sim"]), decimal(body["generation_last_sim"])),
                  f"{scenario} · auditoría del dataset")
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
            # El CSV conserva el identificador por fracción y estrategia; el manifest registra la etiqueta de origen.
            arm_slug = "individual" if arm == "Individual" else "fixed_batch"
            rows.append({"scenario": scenario, "treatment": f"load_{LEVELS.index(level)}_{arm_slug}",
                         "offered_load_percent": level,
                         "strategy": arm, **counts,
                         "nominal_mars_relay_capacity_bytes": family["capacity_bytes"]})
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


def contact_windows(campaigns, _):
    rows, provenance = [], []
    links = {(origin, destination) for origin, destination, _, _ in CONTACT_LINKS}
    for scenario in SCENARIOS:
        contacts, source = campaigns[scenario].executed_contacts()
        for contact in sorted(contacts, key=lambda item: (item.start_time_sim, item.contact_id)):
            require((contact.source, contact.destination) in links,
                    f"{scenario} · {contact.contact_id}: enlace fuera de la topología del anexo")
            require(0 <= contact.start_time_sim < contact.end_time_sim <= CONTACT_HORIZON,
                    f"{scenario} · {contact.contact_id}: ventana fuera del horizonte nominal")
            rows.append({"scenario": scenario, **contact.model_dump(mode="json")})
        provenance.append({"scenario": scenario, "horizon_seconds": CONTACT_HORIZON, **source})
    return rows, provenance


def plot_contact_windows(rows):
    # A.1 es un cronograma: tasa y retardo se conservan en el CSV, fuera de la escala visual.
    with matplotlib.rc_context({"axes.edgecolor": "black", "axes.spines.top": True, "axes.spines.right": True,
                                "axes.linewidth": 0.5, "grid.linewidth": 0.5, "hatch.linewidth": 0.65}):
        fig, ax = plt.subplots(figsize=(2048 / DPI, 1093 / DPI))
        fig.subplots_adjust(left=0.149, right=0.992, bottom=0.088, top=0.948)
        labels = []
        for scenario in SCENARIOS:
            if labels:
                labels.append("")
            for origin, destination, label, hatch in CONTACT_LINKS:
                ranges = [(row["start_time_sim"], row["end_time_sim"] - row["start_time_sim"])
                          for row in rows if (row["scenario"], row["source"], row["destination"])
                          == (scenario, origin, destination)]
                ax.broken_barh(ranges, (8 - len(labels) - 0.27, 0.54), facecolors="#1f77b4",
                               edgecolors="black", linewidth=0, hatch=hatch)
                labels.append(f"{scenario} · {label}")
        ax.set(xlim=(0, CONTACT_HORIZON), ylim=(-0.7, 8.7), xticks=range(0, CONTACT_HORIZON, 10000),
               yticks=range(8, -1, -1), yticklabels=labels)
        ax.set_title("Distribución temporal de los contactos dirigidos: Alessi y ORBIT-A", fontsize=7)
        ax.set_xlabel("Tiempo de simulación [s]", fontsize=6)
        ax.tick_params(axis="both", labelsize=6, length=2, width=0.5)
        ax.grid(axis="x", alpha=0.6)
    return fig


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


def plot_e2(rows):
    fig, axes = plt.subplots(2, 2, figsize=(WIDTH, 4.15), sharex=True, sharey=True, layout="constrained")
    fig.suptitle("E2 — Persistencia y confirmación a igual presión relativa")
    for idx, scenario in enumerate(SCENARIOS):
        for col, arm in enumerate(("Individual", "Batch25")):
            ax = axes[idx, col]
            panel = [row for row in rows if row["scenario"] == scenario and row["strategy"] == arm]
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
    fig.legend(handles, labels, loc="outside lower center", ncols=2)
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


@dataclass(frozen=True)
class Product:
    name: str
    purpose: str
    family: str | None
    scenarios: tuple
    extract: object
    plot: object
    metrics: tuple
    figure_labels: tuple = ()


PRODUCTS = (
    Product("fig_6_2_e1_generation_contacts", "Generación y primera oportunidad Marte → relé",
            "e1", SCENARIOS, e1_schedule, plot_schedule,
            ("generation_start_s", "generation_last_s", "contact_open_s", "contact_close_s",
             "events_before", "events_during", "events_after"), ("6.1",)),
    Product("fig_6_1_e2_persistence_confirmation", "Persistencia y confirmación a igual presión relativa",
            "e2", SCENARIOS, e2_delivery, plot_e2, ("offered_load_percent", "p_over_g", "c_over_g"), ("6.2",)),
    Product("fig_e3_recovery_timeline", "Cronología de recuperación con hitos absolutos",
            "e3", SCENARIOS, e3_timeline, plot_timeline, tuple(MILESTONES), ("6.3",)),
    Product("figura_A1_contactplans_alessi_orbit_a", "Disponibilidad temporal de los enlaces dirigidos",
            None, SCENARIOS, contact_windows, plot_contact_windows, ("start_time_sim", "end_time_sim"), ("A.1",)),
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
                if product.family is None:
                    break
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
            "figure_labels": product.figure_labels,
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
    parser.add_argument("--alessi", required=True, type=Path, help="Directorio evidence/ con los paquetes y manifests de Alessi RC1.")
    parser.add_argument("--orbit-a", required=True, type=Path, help="Directorio orbit-a del cierre integral.")
    parser.add_argument("--output", required=True, type=Path, help="Directorio nuevo o vacío para SVG, PNG y CSV.")
    args = parser.parse_args()
    try:
        output = args.output.resolve()
        for source in (args.alessi, args.orbit_a.parent):
            require(not output.is_relative_to(source.resolve()),
                    f"la salida debe quedar fuera del árbol de evidencia: {output}")
        campaigns = {"Alessi": AlessiRC1(args.alessi), "ORBIT-A": OrbitA.load(args.orbit_a)}
        return generate(campaigns, output)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"Evidencia o destino inválido: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
