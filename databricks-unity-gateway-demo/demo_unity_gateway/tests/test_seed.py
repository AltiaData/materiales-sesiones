"""Pruebas locales del seed: sin Spark, credenciales ni llamadas a Databricks."""
import ast
import json
import re
import unittest
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SEED_NOTEBOOK = REPO_ROOT / "notebooks" / "01_cargar_datos_demo.ipynb"
VIEW_NOTEBOOK = REPO_ROOT / "notebooks" / "02_publicar_vistas_demo.ipynb"


def source_text(cell):
    value = cell.get("source", "")
    return "".join(value) if isinstance(value, list) else value


def load_pure_seed():
    notebook = json.loads(SEED_NOTEBOOK.read_text(encoding="utf-8"))
    namespace = {}
    executed = 0
    for cell in notebook["cells"]:
        if cell["cell_type"] != "code":
            continue
        source = source_text(cell)
        tree = ast.parse(source)
        imports_spark = any(
            (isinstance(node, ast.ImportFrom) and (node.module or "").startswith("pyspark"))
            or (isinstance(node, ast.Import)
                and any(name.name.startswith("pyspark") for name in node.names))
            for node in ast.walk(tree)
        )
        if imports_spark:
            break
        exec(compile(tree, str(SEED_NOTEBOOK), "exec"), namespace)
        executed += 1
    if executed != 1 or "build_demo" not in namespace:
        raise AssertionError("Se esperaba una celda pura antes del primer import de PySpark.")
    return namespace


class SeedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.seed = load_pure_seed()
        cls.property_ids = [11, 22, 33]
        cls.source_ids = [5, 9]
        cls.data = cls.seed["build_demo"](cls.property_ids, cls.source_ids)

    def test_notebooks_parse_and_have_no_saved_execution(self):
        for path in (SEED_NOTEBOOK, VIEW_NOTEBOOK):
            notebook = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(notebook["nbformat"], 4)
            ids = []
            for cell in notebook["cells"]:
                ids.append(cell["id"])
                if cell["cell_type"] == "code":
                    self.assertIsNone(cell["execution_count"])
                    self.assertEqual(cell["outputs"], [])
                    ast.parse(source_text(cell), filename=str(path))
            self.assertEqual(len(ids), len(set(ids)))

    def test_seed_code_preserves_the_reviewed_annex(self):
        annex = (REPO_ROOT / "docs" / "Anexo_carga_datos_demo_Mallorca.md").read_text(encoding="utf-8")
        blocks = re.findall(r"~~~python\n(.*?)\n~~~", annex, re.S)
        notebook = json.loads(SEED_NOTEBOOK.read_text(encoding="utf-8"))
        actual = [source_text(c).strip() for c in notebook["cells"] if c["cell_type"] == "code"]
        self.assertEqual(actual, [block.strip() for block in blocks])
        self.assertEqual(len(actual), 3)

    def test_generation_is_deterministic_and_counts_are_exact(self):
        self.assertEqual(self.data, self.seed["build_demo"](self.property_ids, self.source_ids))
        self.assertEqual(
            {table: len(rows) for table, rows in self.data.items()},
            {
                "reservation.cancellation_policy": 6,
                "reservation.reservation_rate_plan": 6,
                "reservation.reservation_booking": 446,
                "revenue.performance_actuals": 42,
            },
        )

    def test_primary_keys_are_unique_in_reserved_namespace(self):
        for table, rows in self.data.items():
            key = self.seed["PK"][table]
            values = [row[key] for row in rows]
            with self.subTest(table=table):
                self.assertEqual(len(values), len(set(values)))
                self.assertTrue(all(value >= 900_000_000 for value in values))

    def test_booking_weekly_totals_match_the_scenario(self):
        grouped = defaultdict(lambda: [0, Decimal(0)])
        for row in self.data["reservation.reservation_booking"]:
            if not row["confirmation_number"].startswith("MBM-REV-"):
                continue
            days = (row["booking_date"] - date(2026, 11, 16)).days
            self.assertIn(days, range(14))
            key = (row["property_id"], row["booking_source_id"], days // 7)
            grouped[key][0] += 1
            grouped[key][1] += row["total_room_revenue"]
        # Expectativas independientes de TARGETS en el notebook.
        expected_counts = {
            (11, 5, 0): 40, (11, 5, 1): 50,
            (11, 9, 0): 60, (11, 9, 1): 45,
            (22, 5, 0): 30, (22, 5, 1): 33,
            (22, 9, 0): 40, (22, 9, 1): 40,
            (33, 5, 0): 20, (33, 5, 1): 20,
            (33, 9, 0): 30, (33, 9, 1): 36,
        }
        self.assertEqual(set(grouped), set(expected_counts))
        for key, count in expected_counts.items():
            self.assertEqual(grouped[key], [count, Decimal(count * 600)])
        for week, count, amount in ((0, 220, 132000), (1, 224, 134400)):
            values = [value for key, value in grouped.items() if key[2] == week]
            self.assertEqual(sum(value[0] for value in values), count)
            self.assertEqual(sum(value[1] for value in values), Decimal(amount))

    def test_booking_relationships_and_validity(self):
        policies = {r["cancellation_policy_id"]: r
                    for r in self.data["reservation.cancellation_policy"]}
        plans = {r["reservation_rate_plan_id"]: r
                 for r in self.data["reservation.reservation_rate_plan"]}
        for row in self.data["reservation.reservation_booking"]:
            policy, plan = policies[row["cancellation_policy_id"]], plans[row["reservation_rate_plan_id"]]
            self.assertEqual(row["property_id"], plan["property_id"])
            self.assertEqual(row["property_id"], policy["property_id"])
            self.assertEqual(plan["cancellation_policy_id"], row["cancellation_policy_id"])
            self.assertIn(row["booking_source_id"], self.source_ids)
            self.assertLess(row["booking_date"], row["arrival_date"])
            self.assertEqual(row["departure_date"] - row["arrival_date"], timedelta(days=3))
            self.assertGreaterEqual(row["updated_timestamp"], row["created_timestamp"])
            for reference in (policy, plan):
                self.assertLessEqual(reference["effective_start_date"], row["booking_date"])
                self.assertLessEqual(row["departure_date"], reference["effective_end_date"])

    def test_additional_foreign_keys_are_null(self):
        for table, columns in self.seed["NULL_FKS"].items():
            for row in self.data[table]:
                for column in columns:
                    self.assertIsNone(row[column], f"{table}.{column}")

    def test_guest_service_cases_are_distinct_and_future(self):
        policies = {r["cancellation_policy_id"]: r
                    for r in self.data["reservation.cancellation_policy"]}
        att = [r for r in self.data["reservation.reservation_booking"]
               if r["confirmation_number"].startswith("MBM-ATT-")]
        self.assertEqual({r["reservation_booking_id"] for r in att}, {900020001, 900020002})
        by_confirmation = {r["confirmation_number"]: r for r in att}
        flexible = policies[by_confirmation["MBM-ATT-0001"]["cancellation_policy_id"]]
        restrictive = policies[by_confirmation["MBM-ATT-0002"]["cancellation_policy_id"]]
        self.assertIs(flexible["allows_modification"], True)
        self.assertEqual(flexible["modification_fee"], Decimal("0.00"))
        self.assertEqual(flexible["free_cancellation_window_hours"], "48")
        self.assertIs(restrictive["allows_modification"], False)
        self.assertIs(restrictive["is_non_refundable"], True)
        for row in att:
            self.assertGreater(row["arrival_date"], date(2026, 12, 1))

    def test_performance_has_complete_days_and_consistent_metrics(self):
        rows = self.data["revenue.performance_actuals"]
        self.assertEqual(len({(r["property_id"], r["performance_date"]) for r in rows}), 42)
        grouped = defaultdict(lambda: [0, 0, Decimal(0)])
        for row in rows:
            sold, available = int(row["rooms_sold"]), int(row["rooms_available"])
            self.assertTrue(0 <= sold <= available == 100)
            self.assertEqual(row["currency_code"], "EUR")
            self.assertEqual(row["total_room_revenue"], Decimal(sold * 200))
            self.assertEqual(row["adr"], Decimal("200.00"))
            self.assertEqual(row["revpar"], row["total_room_revenue"] / available)
            self.assertEqual(row["occupancy_rate"], Decimal(sold) / available)
            week = (row["performance_date"] - date(2026, 11, 16)).days // 7
            value = grouped[(row["property_id"], week)]
            value[0] += 1
            value[1] += sold
            value[2] += row["total_room_revenue"]
        self.assertEqual(dict(grouped), {
            (11, 0): [7, 560, Decimal(112000)], (11, 1): [7, 490, Decimal(98000)],
            (22, 0): [7, 525, Decimal(105000)], (22, 1): [7, 525, Decimal(105000)],
            (33, 0): [7, 420, Decimal(84000)], (33, 1): [7, 420, Decimal(84000)],
        })

    def test_duplicate_mapping_ids_are_rejected(self):
        with self.assertRaises(AssertionError):
            self.seed["build_demo"]([11, 11, 33], self.source_ids)
        with self.assertRaises(AssertionError):
            self.seed["build_demo"](self.property_ids, [5, 5])


if __name__ == "__main__":
    unittest.main()
