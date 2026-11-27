from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from xml.etree import ElementTree
import csv
import json
import os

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


def test_read_publication_header_keeps_decimal_precision_and_skips_body(tmp_path):
    path = tmp_path / "e2.json"
    path.write_bytes(b'{\n  "capacity": 4068620109.558123456,\n  "run_results": [\n' + b'\xff')
    header, digest = figures.read_publication_header(path)
    assert header == {"capacity": Decimal("4068620109.558123456")}
    assert len(digest) == 64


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
    campaigns = {scenario: SimpleNamespace(family=lambda _: {}, provenance={
        "software": {}, "frozen_source_inventory_sha256": "sample", "python": "3.12", "packages": [],
        "docker_image_id": "sample",
    }) for scenario in figures.SCENARIOS}
    assert figures.generate(campaigns, tmp_path) == 1
    manifest = json.loads((tmp_path / "figures_manifest.json").read_bytes())
    assert manifest["aborted"][0]["name"] == "conflict"
    assert "86.43" in manifest["aborted"][0]["error"]
    assert [entry["name"] for entry in manifest["products"]] == ["independent"]
    assert sorted((tmp_path / "data").iterdir()) == [tmp_path / "data/independent.csv"]


@pytest.mark.skipif(not os.environ.get("TFI_FIGURE_OUTPUT"), reason="requiere la salida de la campaña integral")
def test_exported_figures_and_support_data():
    output = Path(os.environ["TFI_FIGURE_OUTPUT"])
    manifest = json.loads((output / "figures_manifest.json").read_bytes())
    assert manifest["aborted"] == []
    assert manifest["png_dpi"] == 300
    counts = [2, 8, 24, 24, 4, 4, 6]
    for product, expected, count in zip(manifest["products"], figures.PRODUCTS, counts, strict=True):
        assert product["name"] == expected.name
        extensions = {Path(record["path"]).suffix for record in product["files"]}
        assert extensions == ({".csv"} if expected.plot is None else {".csv", ".svg", ".png"})
        for record in product["files"]:
            path = output / record["path"]
            assert sha256(path.read_bytes()).hexdigest() == record["sha256"]
            if path.suffix == ".png":
                with Image.open(path) as image:
                    assert image.width == 1890
                    assert image.info["dpi"] == pytest.approx((300, 300), abs=0.01)
                    image.verify()
            elif path.suffix == ".svg":
                assert ElementTree.parse(path).getroot().tag == "{http://www.w3.org/2000/svg}svg"
            else:
                with path.open(encoding="utf-8", newline="") as stream:
                    rows = list(csv.DictReader(stream))
                assert len(rows) == count
                if product["name"] == "fig_e3_recovery_timeline":
                    assert rows[2]["earth_recovered_at_sim"] == ""
                    assert rows[2]["origin_confirmed_at_sim"] == rows[3]["origin_confirmed_at_sim"] == ""
