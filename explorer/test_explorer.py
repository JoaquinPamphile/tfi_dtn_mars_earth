import csv
from hashlib import sha256
import io
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from streamlit.testing.v1 import AppTest

from evidence import SCENARIOS, campaign, contact_plan, delivery, family_summary, load_family, relative_byte_savings
from exports import evidence_csv

ROOT = Path(os.environ.get("DTN_EVIDENCE_ROOT", "/evidence"))

# Huellas capturadas con el lector integral anterior al refactor.
BASELINE = {
    "Alessi": {
        "contacts": "deeb2c183aa4fd1f959ed1768741d27b6f82e7c9791fd76d38c1697b44c30927",
        "plan": "alessi-baseline",
        "rows": {
            "e1": "6bdf52ccd722a838095831c4de1991381ec76eba10fea59b0e3cd7b1e8439d67",
            "e2": "827d839563e8693e088d352b40abcb83e216fb10e09f948a0fd1282721022a7b",
            "e3": "6a1659244b0a9edf37f44596b2c22b1dfe5e051b5b4dfeecc1284143634539d2",
        },
        "episodes": "7c55b0400ba8e9ef210d8825cc5ba440a08445bcc33e4dcf65ec480944bfa1f1",
        "capacity": [675000000, 0, 81900],
    },
    "ORBIT-A": {
        "contacts": "10f8225e4b1decec81ca03117e70f8426d0eb459aba33bba80ffe2f3381fa8ed",
        "plan": "cpd-orbit-a-fcp-rx-e847f046",
        "rows": {
            "e1": "cbcbe08d97be6bc1ca4d6b4f8b37ce30da65fae4ee5024f852260759af4b22fd",
            "e2": "797283fbc48dad15ce1f5dbd0c41eec44f3f9fc0c97f398a702fd5de138638eb",
            "e3": "a35c7121f2863347a5c22d96a60245083dac60d0ecbbec054e26403bc7d79ab7",
        },
        "episodes": "f1fa5b51fbbcc79f6c8d4566a3e7d51f602ac6b8dc02e3d06b70d49e3a7b730c",
        "capacity": [4068620109.5581055, 0, 53175.14236450195],
    },
}


def digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def episode_result(episode):
    context = {point["hito"]: point["tiempo_s"] for point in episode["context"]}
    ack = episode.get("ack")
    return {
        "status": episode["status"], "configured": episode["configured"], "event_id": episode.get("event_id"),
        "sequence": episode.get("sequence"), "trigger": episode.get("trigger"),
        "timeline": {point["hito"]: point["tiempo_s"] for point in episode["timeline"]},
        "fin": context["Fin de ejecución"], "horizonte": context["Horizonte configurado"],
        "sender_retries": episode.get("sender_retries"), "receiver_repairs": episode.get("receiver_repairs"),
        "bytes_ACK": [ack["bytes_earth_relay"], ack["bytes_relay_mars"]] if ack else None,
    }


class AdapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.info = {name: campaign(ROOT, name) for name in SCENARIOS}
        cls.families = {(name, family): load_family(info, family) for name, info in cls.info.items()
                        for family in ("e1", "e2", "e3")}

    def test_academic_treatment_counts_and_metric_tables(self):
        for name, info in self.info.items():
            self.assertEqual([entry["Tratamientos"] for entry in family_summary(info)], [4, 12, 4])
            for family, expected in BASELINE[name]["rows"].items():
                with self.subTest(scenario=name, family=family):
                    # E2 conserva fracción y estrategia. RC1 publica sus propias etiquetas.
                    omitted = {"tratamiento"} if family == "e2" else {"recuperación"}
                    rows = [{key: value for key, value in row.items() if key not in omitted}
                            for row in self.families[name, family]["rows"]]
                    self.assertEqual(digest(rows), expected)

    def test_contact_plans_and_reference_capacity(self):
        for name, info in self.info.items():
            with self.subTest(scenario=name):
                plan = contact_plan(info)
                self.assertEqual(plan["id"], BASELINE[name]["plan"])
                self.assertEqual(digest(plan["rows"]), BASELINE[name]["contacts"])
                capacity = self.families[name, "e2"]["capacity"]
                self.assertEqual([float(capacity[key]) for key in (
                    "serialized_capacity_bytes", "interval_start_sim", "interval_end_sim",
                )], BASELINE[name]["capacity"])
                derived = sum(row["capacidad_B"] for row in plan["rows"] if row["enlace"] == "Marte → Relé"
                              and row["inicio_s"] >= float(capacity["interval_start_sim"])
                              and row["fin_s"] <= float(capacity["interval_end_sim"]))
                self.assertAlmostEqual(derived, float(capacity["serialized_capacity_bytes"]), delta=0.01)

    def test_e3_states_times_and_counts(self):
        for name in self.info:
            with self.subTest(scenario=name):
                episodes = [episode_result(row["recuperación"]) for row in self.families[name, "e3"]["rows"]]
                self.assertEqual(digest(episodes), BASELINE[name]["episodes"])
        alessi = self.families["Alessi", "e3"]["rows"][1]["recuperación"]
        orbit = self.families["ORBIT-A", "e3"]["rows"][3]["recuperación"]
        self.assertEqual(alessi["status"], "Confirmación conocida en Marte")
        self.assertEqual(orbit["status"], "Persistencia recuperada en Tierra")
        self.assertEqual(orbit["ack"], {"bytes_earth_relay": 323, "bytes_relay_mars": 0})
        points = {point["hito"]: point for point in orbit["context"] + orbit["timeline"]}
        self.assertEqual(points["Generación"]["origen"], "Reconstrucción")
        self.assertAlmostEqual(points["Generación"]["tiempo_s"], 10240, places=3)
        self.assertEqual(points["Confirmación en Marte"]["origen"], "Sin evidencia")
        self.assertIsNone(points["Confirmación en Marte"]["tiempo_s"])

    def test_csv_uses_actually_consulted_document(self):
        for name in self.info:
            with self.subTest(scenario=name):
                data = self.families[name, "e3"]
                row = data["rows"][3]
                point = row["recuperación"]["timeline"][0] | {"tratamiento": row["tratamiento"]}
                sources = data["sources"]
                raw = evidence_csv([point], {"tiempo_s": "Tiempo simulado"}, "e3", {name: sources})
                record, = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
                source = Path(record["fuente"])
                expected = "official/e3/" if name == "Alessi" else "science-e3.json"
                self.assertIn(expected, source.as_posix())
                self.assertEqual(record["sha256"], sha256(source.read_bytes()).hexdigest())
                self.assertEqual(record["campaña_identidad"], sources["Manifiesto embebido"]["campaign_identity"])
                self.assertEqual(record["configuración_id"], sources["Tratamientos"][3]["configuration_hash"])
                self.assertEqual((record["unidad"], record["origen"]), ("s", "Manifiesto"))

    def test_missing_family_artifact_is_reported_cleanly(self):
        with TemporaryDirectory() as folder, self.assertRaisesRegex(FileNotFoundError, "science-e2.json"):
            load_family(self.info["ORBIT-A"] | {"directory": Path(folder)}, "e2")


class DerivationTests(unittest.TestCase):
    def test_relative_savings_with_signed_changes_and_missing_baseline(self):
        rows = [{"estrategia": "Individual", "bytes_red": 200},
                {"estrategia": "a", "bytes_red": 150}, {"estrategia": "b", "bytes_red": 220},
                {"estrategia": "c", "bytes_red": None}]
        self.assertEqual([p["ahorro_pct"] for p in relative_byte_savings(rows)], [0, 25, -10, None])
        self.assertTrue(all(p["ahorro_pct"] is None for p in relative_byte_savings(rows[1:])))
        rows[0]["bytes_red"] = 0
        self.assertTrue(all(p["ahorro_pct"] is None for p in relative_byte_savings(rows)))

    def test_delivery(self):
        self.assertEqual(delivery(100, 80, 50),
                         {"G": 100, "P": 80, "C": 50, "B": 50, "M": 20, "U": 30, "P/G": 80, "C/G": 50})
        self.assertIsNone(delivery(0, 0, 0)["P/G"])

    def test_missing_campaign_is_reported(self):
        with TemporaryDirectory() as folder, self.assertRaises(FileNotFoundError):
            campaign(Path(folder), "Alessi")


class InterfaceTests(unittest.TestCase):
    def test_academic_pages_and_comparison(self):
        app = AppTest.from_file(str(Path(__file__).with_name("app.py")), default_timeout=45).run()
        pages = ("Resumen", "ContactPlans", "E1 · Agrupamiento", "E2 · Carga", "E3 · Recuperación", "Comparar")
        self.assertEqual(tuple(app.sidebar.radio[0].options), pages)
        for name in SCENARIOS:
            app.sidebar.selectbox[0].set_value(name)
            for page in pages[:-1]:
                with self.subTest(scenario=name, page=page):
                    app.sidebar.radio[0].set_value(page).run()
                    self.assertFalse(app.exception)
                    self.assertFalse(app.warning)
                    if page == "Resumen":
                        self.assertEqual([item.value for item in app.metric].count("20"), 2)
                    else:
                        if page == "E3 · Recuperación":
                            next(widget for widget in app.radio if widget.label == "Tratamiento").set_value("D").run()
                        self.assertFalse(app.exception)
                        self.assertTrue(app.get("plotly_chart"))
        app.sidebar.radio[0].set_value("Comparar").run()
        for family in ("e1", "e2", "e3"):
            with self.subTest(family=family):
                next(widget for widget in app.radio if widget.label == "Protocolo").set_value(family).run()
                self.assertFalse(app.exception)
                self.assertFalse(app.warning)
                self.assertTrue(app.dataframe)
                self.assertTrue(app.get("plotly_chart"))
                if family == "e2":
                    self.assertTrue(any("248.328" in widget.value for widget in app.info))


if __name__ == "__main__":
    unittest.main()
