from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from shutil import copyfile
from types import SimpleNamespace
from xml.etree import ElementTree
import csv
import json

from PIL import Image
import pytest

import generate_tfi_figures as figures


def delivered_run():
    return {"description": {"dataset_event_count": 10, "metrics": {
        "generated": 10, "earth_persisted_unique": 9, "confirmed": 7,
        "not_persisted_on_earth": 1, "persisted_on_earth_but_unconfirmed": 2,
        "final_backlog": 3, "backlog": 3, "completeness": Decimal("0.9"),
        "confirmation_ratio": Decimal("0.7"), "confirmed_ratio": Decimal("0.7"),
        "not_persisted_ratio": Decimal("0.1"), "persisted_unconfirmed_ratio": Decimal("0.2"),
    }}}


def test_delivery_preserves_counts_and_reported_fractions():
    counts = figures.delivery(delivered_run(), "prueba")
    assert counts == {"G": 10, "P": 9, "C": 7, "M": 1, "U": 2, "B": 3,
                      "p_over_g": Decimal("0.9"), "c_over_g": Decimal("0.7"),
                      "u_over_g": Decimal("0.2"), "m_over_g": Decimal("0.1")}


@pytest.mark.parametrize(("field", "value", "diagnostic"), (
    ("confirmed", 10, "C=10"),
    ("persisted_on_earth_but_unconfirmed", 1, "identidades"),
    ("confirmation_ratio", Decimal("0.71"), "confirmation_ratio"),
))
def test_delivery_rejects_contradictions(field, value, diagnostic):
    run = delivered_run()
    run["description"]["metrics"][field] = value
    with pytest.raises(ValueError, match=diagnostic):
        figures.delivery(run, "prueba")


def test_missing_episode_milestones_remain_none():
    event = {
        "sequence_number": 5000, "source_id": "Mars", "recovery_policy": "SENDER_DRIVEN",
        "recovery_trigger": "SENDER_ACK_TIMEOUT", "earth_recovered": False,
        "origin_confirmed": False, "loss_at_sim": Decimal("1.01"),
        "gap_observed_at_sim": Decimal("1.02"), "recovery_triggered_at_sim": Decimal("2.03"),
        "earth_recovered_at_sim": None, "origin_confirmed_at_sim": None,
    }
    run = {"description": {"recovery_policy": "sender-driven", "failure_plan": {
        "silent_forward_delivery_losses": [{"source_id": "Mars", "sequence_number": 5000}],
    }, "metrics": {"recovery": {"episodes": [event]}}}}
    _, times = figures.episode(run, 5000, "sender-driven", "prueba")
    assert times["earth_recovered_at_sim"] is None
    assert times["origin_confirmed_at_sim"] is None
    event["earth_recovered_at_sim"] = 0
    with pytest.raises(ValueError, match="evidencia=False"):
        figures.episode(run, 5000, "sender-driven", "prueba")


def test_checkpoint_aborts_only_affected_product(tmp_path, monkeypatch):
    def contradictory(_, __):
        figures.checkpoint(Decimal("86.43"), "86.42", 2, "Alessi · 90 % · Individual")

    def independent(_, __):
        return [{"P": 9}], []

    products = (
        figures.Product("conflict", "Conflicto", "e2", figures.SCENARIOS, contradictory, None, ("C/G",)),
        figures.Product("independent", "Independiente", "e3", figures.SCENARIOS, independent, None, ("P",)),
    )
    monkeypatch.setattr(figures, "PRODUCTS", products)
    campaigns = {scenario: SimpleNamespace(family=lambda _: {}, provenance={}) for scenario in figures.SCENARIOS}
    assert figures.generate(campaigns, tmp_path) == 1
    manifest = json.loads((tmp_path / "figures_manifest.json").read_bytes())
    assert manifest["aborted"][0]["name"] == "conflict"
    assert "86.43" in manifest["aborted"][0]["error"]
    assert [entry["name"] for entry in manifest["products"]] == ["independent"]
    assert sorted((tmp_path / "data").iterdir()) == [tmp_path / "data/independent.csv"]


def test_exported_figures_from_minimal_canonical_evidence(tmp_path, monkeypatch):
    repo = Path(__file__).resolve().parents[1]
    integral = repo / "workspace/runs/alessi-orbit-a-integral-20261122"
    if not (integral / "orbit-a/publicacion/bank-index.json").is_file():
        pytest.skip("requiere el índice y las proyecciones locales del cierre ORBIT-A")

    evidence = tmp_path / "evidence"
    orbit = tmp_path / "integral/orbit-a"
    for family, identity in figures.RC1_CAMPAIGNS.items():
        for relative in (f"official/{family}/{identity}.json", f"manifests/{identity}.json"):
            target = evidence / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            copyfile(repo / "evidence" / relative, target)
    for relative in ("orbit-a/publicacion/bank-index.json", "orbit-a/science-e1.json",
                     "orbit-a/science-e2.json", "orbit-a/science-e3.json", "inputs/orbit-a/contact-plan.json"):
        target = orbit.parent / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        copyfile(integral / relative, target)

    output = tmp_path / "figures"
    monkeypatch.setattr("sys.argv", ["generate_tfi_figures.py", "--alessi", str(evidence),
                                     "--orbit-a", str(orbit), "--output", str(output)])
    assert figures.main() == 0
    manifest = json.loads((output / "figures_manifest.json").read_bytes())
    assert manifest["aborted"] == []
    assert manifest["png_dpi"] == 300
    assert manifest["evidence"]["Alessi"]["release"] == "v1.0.0-rc1"
    assert manifest["evidence"]["ORBIT-A"]["scenario_id"] == "orbit-a-scientific"
    expected = {
        "fig_6_2_e1_generation_contacts": ("e1", ["6.1"], 2),
        "fig_6_1_e2_persistence_confirmation": ("e2", ["6.2"], 24),
        "fig_e3_recovery_timeline": ("e3", ["6.3"], 4),
        "figura_A1_contactplans_alessi_orbit_a": (None, ["A.1"], 48),
    }
    assert {product["name"] for product in manifest["products"]} == set(expected)
    for product in manifest["products"]:
        family, labels, count = expected[product["name"]]
        assert product["figure_labels"] == labels
        alessi, orbit_a = product["campaigns"]
        if family is None:
            assert alessi["horizon_seconds"] == orbit_a["horizon_seconds"] == 86400
            assert alessi["official_package"]["path"].endswith(f"{figures.RC1_CAMPAIGNS['e1']}.json")
            assert orbit_a["contact_plan_id"] == figures.ORBIT_PLAN
        else:
            assert alessi["campaign_identity"] == figures.RC1_CAMPAIGNS[family]
            assert orbit_a["campaign_identity"] == figures.ORBIT_CAMPAIGNS[family]
        assert {Path(record["path"]).suffix for record in product["files"]} == {".csv", ".svg", ".png"}
        for record in product["files"]:
            path = output / record["path"]
            assert sha256(path.read_bytes()).hexdigest() == record["sha256"]
            if path.suffix == ".png":
                with Image.open(path) as image:
                    assert image.width == (2048 if family is None else 1890)
                    assert image.info["dpi"] == pytest.approx((300, 300), abs=0.01)
                    image.verify()
            elif path.suffix == ".svg":
                assert ElementTree.parse(path).getroot().tag == "{http://www.w3.org/2000/svg}svg"
            else:
                with path.open(encoding="utf-8", newline="") as stream:
                    rows = list(csv.DictReader(stream))
                assert len(rows) == count
                if family is None:
                    official = json.loads(Path(alessi["official_package"]["path"]).read_bytes())
                    specification = official["campaign_manifest"]["runs"][0]["manifest"]["specification"]
                    plan = json.loads((orbit.parent / "inputs/orbit-a/contact-plan.json").read_bytes())
                    for scenario, contacts, expected_counts in (
                        ("Alessi", specification["scenario"]["contacts"], (4, 12, 12, 4)),
                        ("ORBIT-A", plan["contacts"], (3, 5, 5, 3)),
                    ):
                        observed = [row for row in rows if row["scenario"] == scenario]
                        assert len(observed) == len(contacts) == sum(expected_counts)
                        assert {row["contact_id"]: {k: v for k, v in row.items() if k != "scenario"}
                                for row in observed} == {
                            contact["contact_id"]: {k: str(v) for k, v in contact.items()} for contact in contacts
                        }
                        links = (("MARS", "RELAY"), ("RELAY", "EARTH"), ("EARTH", "RELAY"), ("RELAY", "MARS"))
                        assert tuple(sum((r["source"], r["destination"]) == link for r in observed)
                                     for link in links) == expected_counts
                else:
                    reference = repo / "workspace/report_figures" / record["path"]
                    assert path.read_bytes() == reference.read_bytes()
                if family == "e3":
                    assert rows[2]["earth_recovered_at_sim"] == ""
                    assert rows[2]["origin_confirmed_at_sim"] == rows[3]["origin_confirmed_at_sim"] == ""
