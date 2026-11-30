import os
import csv
import gzip
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from streamlit.testing.v1 import AppTest

from evidence import (
    LINKS, SCENARIOS, campaign, contact_plan, delivery, load_family, read_header, read_small, recovery,
    relative_byte_savings, sensitivity_rows,
)
from exports import evidence_csv

ROOT = Path(os.environ.get("DTN_EVIDENCE_ROOT", "/evidence"))


class AdapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.info = {name: campaign(ROOT, name) for name in SCENARIOS}
        cls.families = {
            (name, entry["experiment_id"]): load_family(info["directory"], info["index"], entry["experiment_id"])
            for name, info in cls.info.items() for entry in info["index"]["entries"]
        }

    def test_closures_and_treatment_counts(self):
        for name, expected in (("Alessi", 26), ("ORBIT-A", 20)):
            self.assertEqual(self.info[name]["warnings"], [])
            self.assertEqual(sum(len(data["rows"]) for (scenario, _), data in self.families.items()
                                 if name == scenario), expected)

    def test_frozen_contacts(self):
        for name, info in self.info.items():
            with self.subTest(name=name):
                plan = contact_plan(ROOT, info["index"])
                self.assertEqual(set(row["enlace"] for row in plan["rows"]), set(LINKS.values()))
                for row in plan["rows"]:
                    self.assertAlmostEqual(row["capacidad_B"], (row["fin_s"] - row["inicio_s"]) * row["tasa_bps"] / 8)
                e2 = self.families[name, "e2"]["capacity"]
                derived = sum(row["capacidad_B"] for row in plan["rows"] if row["enlace"] == "Marte → Relé"
                              and row["inicio_s"] >= float(e2["interval_start_sim"])
                              and row["fin_s"] <= float(e2["interval_end_sim"]))
                self.assertAlmostEqual(derived, float(e2["serialized_capacity_bytes"]), delta=0.01)

    def test_e1_traffic_freshness_and_grouping(self):
        for name, units, traffic, p95 in (("Alessi", 400, 80549608, 27372.851),
                                           ("ORBIT-A", 810, 80887356, 39239.235)):
            row = next(r for r in self.families[name, "e1"]["rows"] if r["estrategia"] == "Batch 25")
            self.assertEqual((row["syncunits"], row["bytes_red"], row["P"], row["C"]), (units, traffic, 10000, 10000))
            self.assertAlmostEqual(row["p95_s"], p95, places=3)

    def test_e2_alignment_and_partitions(self):
        for name, g, p, c in (("Alessi", 164794, 164794, 128173), ("ORBIT-A", 993315, 958699, 748975)):
            rows = self.families[name, "e2"]["rows"]
            self.assertEqual({r["fracción_pct"] for r in rows}, {25, 50, 75, 90, 100, 120})
            self.assertEqual({r["estrategia"] for r in rows}, {"Individual", "Batch 25"})
            for row in rows:
                self.assertEqual(row["G"], row["C"] + row["U"] + row["M"])
                self.assertEqual(row["B"], row["U"] + row["M"])
            row = next(r for r in rows if (r["fracción_pct"], r["estrategia"]) == (100, "Individual"))
            self.assertEqual((row["G"], row["C"]), (g, c))
            self.assertAlmostEqual(row["P/G"], (100 if name == "Alessi" else 96.52), delta=0.005)
            self.assertEqual(row["P"], p)

    def test_e3_distinguishes_inference_and_recorded_events(self):
        orbit = {r["tratamiento"]: r["recuperación"] for r in self.families["ORBIT-A", "e3"]["rows"]}
        alessi = {r["tratamiento"]: r["recuperación"] for r in self.families["Alessi", "e3"]["rows"]}
        self.assertEqual([orbit[key]["status"] for key in "ABCD"], [
            "Pérdida no activada", "Pérdida activada sin reparación", "Pérdida no activada",
            "Persistencia recuperada en Tierra",
        ])
        self.assertEqual(alessi["B"]["status"], "Confirmación conocida en Marte")
        for episode in (orbit["B"], orbit["D"], alessi["B"], alessi["D"]):
            self.assertIsNone(episode["warning"])
        self.assertEqual({p["registro"] for p in orbit["B"]["timeline"]},
                         {"SILENT_FORWARD_DELIVERY_DROPPED", None, "ACK_TIMEOUT"})
        self.assertEqual({p["registro"] for p in orbit["D"]["timeline"]}, {
            "SILENT_FORWARD_DELIVERY_DROPPED", "GAP_OBSERVED", "GAP_REQUEST_CREATED", "EARTH_EVENT_PERSISTED",
        })
        point = next(p for p in orbit["D"]["timeline"] if p["registro"] == "EARTH_EVENT_PERSISTED")
        self.assertAlmostEqual(point["tiempo_s"], 55303.623, places=3)
        self.assertIn("MARS_EVENT_CONFIRMED", {p["registro"] for p in alessi["B"]["timeline"]})

    def test_ack_receipts_match_distinct_earth_ingests_by_id(self):
        for treatment, count in (("B", 2), ("D", 1)):
            row = next(r for r in self.families["Alessi", "e3"]["rows"] if r["tratamiento"] == treatment)
            ack = row["recuperación"]["ack"]
            self.assertEqual(len(ack["receipts"]), count)
            self.assertEqual(len({p["ack_id"] for p in ack["receipts"]}), count)
            self.assertEqual([p["ingest_trace_index"] for p in ack["receipts"]],
                             [p["índice_traza"] for p in ack["ingests"]])
            self.assertEqual([p["ingest_kind"] for p in ack["receipts"]],
                             ["Persistencia en Tierra", "Duplicado en Tierra"][:count])
            self.assertTrue(all(p["registro"] == "MARS_EVENT_CONFIRMED" for p in ack["receipts"]))

    def test_directed_sends_are_distinct_from_run_retries(self):
        for scenario, label, expected in (
            ("Alessi", "B", (2, 2, 0)), ("Alessi", "D", (1, 0, 1)),
            ("ORBIT-A", "B", (3877, 0, 0)), ("ORBIT-A", "D", (1, 0, 1)),
        ):
            row = next(r for r in self.families[scenario, "e3"]["rows"] if r["tratamiento"] == label)
            episode = row["recuperación"]
            self.assertEqual((row["reintentos"], episode["sender_retries"], episode["receiver_repairs"]), expected)

    def test_missing_and_unreadable_trace_do_not_turn_manifest_into_observations(self):
        published = self.info["ORBIT-A"]["directory"]
        manifest, _ = read_header(published / "publicacion/e3.json")
        audit, _ = read_small(published / "science-e3.json")
        run, record = manifest["campaign_manifest"]["runs"][3], audit["runs"][3]
        with TemporaryDirectory() as folder:
            temp = Path(folder)
            for failure in ("ausente", "gzip inválido", "huella distinta"):
                with self.subTest(failure=failure):
                    if failure != "ausente":
                        trace = temp / "traces" / record["trace"]["file"]
                        trace.parent.mkdir(exist_ok=True)
                        trace.write_bytes(b"not gzip" if failure == "gzip inválido" else gzip.compress(b""))
                    result = recovery(run, record, temp, include_ack=True)
                    self.assertTrue(result["warning"])
                    self.assertEqual({point["origen"] for point in result["timeline"]}, {"Manifiesto"})
                    self.assertEqual(result["ack"]["ingests"], [])
                    self.assertEqual(result["ack"]["receipts"], [])
                    self.assertEqual(result["ack"]["bytes_earth_relay"], 323)

    def test_missing_family_artifact_is_reported_cleanly(self):
        with TemporaryDirectory() as folder, self.assertRaisesRegex(FileNotFoundError, "e2.json"):
            load_family(Path(folder), self.info["ORBIT-A"]["index"], "e2")

    def test_uplink_bytes_do_not_create_receipts_or_ack_ids(self):
        rows = {r["tratamiento"]: r["recuperación"]["ack"] for r in self.families["ORBIT-A", "e3"]["rows"]
                if r["tratamiento"] in {"B", "D"}}
        self.assertEqual(rows["B"]["ingests"], [])
        self.assertEqual(rows["B"]["receipts"], [])
        self.assertEqual(len(rows["D"]["ingests"]), 1)
        self.assertEqual(rows["D"]["receipts"], [])
        self.assertEqual((rows["D"]["bytes_earth_relay"], rows["D"]["bytes_relay_mars"]), (323, 0))

    def test_e2_large_publication_is_read_only_to_the_manifest(self):
        info = self.info["ORBIT-A"]
        path = info["directory"] / "publicacion/e2.json"
        limit = 16 * 1024 * 1024

        class ProbedPath:
            def open(self, mode):
                self.stream = path.open(mode)
                return self

            def __enter__(self):
                return self

            def __exit__(self, *args):
                self.position = self.stream.tell()
                self.stream.close()

            def readline(self, size):
                return self.stream.readline(size)

        probe = ProbedPath()
        self.assertEqual(read_header(probe)[0]["campaign_manifest"]["run_count"], 12)
        self.assertGreater(path.stat().st_size, 30_000_000_000)
        self.assertLess(probe.position, limit)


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

    def test_header_ignores_the_body(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "result.json"
            path.write_bytes(b'{\n  "campaign_manifest": {},\n  "run_results": [\nnot JSON')
            self.assertEqual(read_header(path)[0], {"campaign_manifest": {}})
            path.write_bytes(b'{"missing": "marker"}')
            with self.assertRaises(ValueError):
                read_header(path)

    def test_missing_campaign_is_reported(self):
        with TemporaryDirectory() as folder, self.assertRaises(FileNotFoundError):
            campaign(Path(folder), "Alessi")


class SecondIterationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        alessi = campaign(ROOT, "Alessi")
        orbit = campaign(ROOT, "ORBIT-A")
        cls.sensitivity = load_family(alessi["directory"], alessi["index"], "e3_sensitivity")
        cls.e3 = load_family(orbit["directory"], orbit["index"], "e3")

    def test_generation_repair_and_horizon_share_the_published_clock(self):
        rows = {row["tratamiento"]: row["recuperación"] for row in self.e3["rows"]}
        self.assertEqual(rows["A"]["context"][0]["origen"], "No configurada")
        points = {point["hito"]: point for point in rows["D"]["context"] + rows["D"]["timeline"]}
        self.assertEqual(points["Generación"]["origen"], "Reconstrucción")
        self.assertAlmostEqual(points["Generación"]["tiempo_s"], 10240.000, places=3)
        self.assertEqual(points["Reintento / envío de reparación"]["registro"], "GAP_REPAIR_SUBMITTED")
        self.assertLess(points["Reintento / envío de reparación"]["tiempo_s"], points["Persistencia en Tierra"]["tiempo_s"])
        self.assertEqual(points["Confirmación en Marte"]["origen"], "Sin evidencia")
        self.assertIsNone(points["Confirmación en Marte"]["tiempo_s"])
        self.assertAlmostEqual(points["Fin de ejecución"]["tiempo_s"], 59460.026, places=3)
        self.assertEqual(points["Horizonte configurado"]["tiempo_s"], 86400)

    def test_sensitivity_keeps_its_independent_manifest_and_both_policies(self):
        rows = sensitivity_rows(self.sensitivity["rows"])
        self.assertEqual(len(rows), 6)
        middle = {row["política"]: row for row in rows if row["secuencia"] == 5000}
        self.assertEqual(set(middle), {"Emisor", "Receptor"})
        self.assertTrue(all(row["activada"] and row["bytes_red"] > 0 for row in rows))
        self.assertLess(middle["Receptor"]["earth_recovered_at_sim"], middle["Emisor"]["earth_recovered_at_sim"])
        self.assertNotEqual(self.sensitivity["sources"]["Manifiesto embebido"]["campaign_id"],
                            self.e3["sources"]["Manifiesto embebido"]["campaign_id"])

    def test_csv_keeps_filter_units_and_trace_checksum(self):
        row = self.e3["rows"][3]
        episode = row["recuperación"]
        repair = next(p for p in episode["context"] if p["registro"] == "GAP_REPAIR_SUBMITTED")
        rebuilt = next(p for p in episode["context"] if p["hito"] == "Generación")
        selected = [p | {"tratamiento": row["tratamiento"]} for p in (repair, rebuilt)]
        raw = evidence_csv(selected, {"tiempo_s": "Tiempo simulado"}, "e3", {"ORBIT-A": self.e3["sources"]})
        direct, reconstructed = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
        identity = self.e3["sources"]["Tratamientos"][3]
        self.assertEqual(direct["unidad"], "s")
        self.assertEqual(direct["configuración_id"], identity["configuration_hash"])
        self.assertEqual(direct["sha256"], identity["sha256_traza_canónica_archivado"])
        self.assertEqual(direct["origen"], "Traza")
        self.assertEqual(reconstructed["sha256"], self.e3["sources"]["Publicación"]["sha256_archivado"])
        self.assertEqual(reconstructed["origen"], "Reconstrucción")
        self.assertEqual(reconstructed["escenario_id"], "orbit-a-scientific")

    def test_sensitivity_controls_and_empty_scenario(self):
        app = AppTest.from_file(str(Path(__file__).with_name("app.py")), default_timeout=45).run()
        app.sidebar.radio[0].set_value("E3 · Sensibilidad").run()
        self.assertFalse(app.exception)
        app.multiselect[0].set_value([5000]).run()
        self.assertEqual(len(app.dataframe[0].value), 2)
        app.sidebar.selectbox[0].set_value("ORBIT-A").run()
        self.assertIn("Sensibilidad E3 sin publicación", [widget.value for widget in app.subheader])
        self.assertFalse(app.exception)


class InterfaceTests(unittest.TestCase):
    def test_navigates_and_loads_both_scenarios(self):
        app = AppTest.from_file(str(Path(__file__).with_name("app.py")), default_timeout=45).run()
        self.assertFalse(app.exception)
        self.assertFalse(app.warning)
        self.assertEqual(len(app.metric), 5)
        app.sidebar.selectbox[0].set_value("ORBIT-A").run()
        for page in ("ContactPlans", "E1 · Agrupamiento", "E2 · Carga", "E3 · Recuperación", "Comparar"):
            with self.subTest(page=page):
                app.sidebar.radio[0].set_value(page).run()
                self.assertFalse(app.exception)
                self.assertFalse(app.warning)
                if page == "E3 · Recuperación":
                    next(widget for widget in app.radio if widget.label == "Tratamiento").set_value("D").run()
                self.assertTrue(app.get("plotly_chart"))
                self.assertFalse(app.exception)
        next(widget for widget in app.radio if widget.label == "Protocolo").set_value("e2").run()
        self.assertFalse(app.exception)
        self.assertIn("248.328", app.info[0].value)


if __name__ == "__main__":
    unittest.main()
