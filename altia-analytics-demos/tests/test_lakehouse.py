"""Offline precision and reconciliation checks; no cloud authentication."""
import importlib.util
from pathlib import Path
from decimal import Decimal
import tempfile
import unittest
from unittest.mock import patch

HAS_ARROW = importlib.util.find_spec("pyarrow") is not None
spec = importlib.util.spec_from_file_location("lakehouse", Path(__file__).resolve().parents[1] / "scripts/fabric_lakehouse.py")
lakehouse = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lakehouse)


@unittest.skipUnless(HAS_ARROW, "optional lakehouse dependencies not installed")
class LakehousePrecisionTests(unittest.TestCase):
    def setUp(self):
        import pyarrow as pa
        self.schema = pa.schema([("id", pa.int32()), ("value", pa.decimal128(38, 12))])
        self.expected = pa.Table.from_pylist([
            {"id": 1, "value": Decimal("1234567890123456789012345.123456789012")},
            {"id": 2, "value": Decimal("0.000000000001")},
        ], schema=self.schema)

    def check(self, observed):
        import pyarrow.parquet as pq
        class Reader:
            def read_delta(self, lake, table):
                return observed
        with tempfile.TemporaryDirectory() as directory:
            pq.write_table(self.expected, Path(directory) / "example.parquet")
            with patch.object(lakehouse, "OUT", Path(directory)):
                return lakehouse.check_table(Reader(), "test", {"table": "example", "key": "id"})

    def test_exact_decimals_survive_and_order_does_not_matter(self):
        self.assertTrue(self.check(self.expected.take([1, 0]))["matches"])

    def test_one_trillionth_difference_is_rejected(self):
        import pyarrow as pa
        rows = self.expected.to_pylist()
        rows[1]["value"] = Decimal("0.000000000002")
        with self.assertRaises(lakehouse.DemoError):
            self.check(pa.Table.from_pylist(rows, schema=self.schema))

    def test_extra_rows_are_not_hidden_by_matching_counts_per_key(self):
        import pyarrow as pa
        with self.assertRaises(lakehouse.DemoError):
            self.check(pa.concat_tables([self.expected, self.expected.slice(0, 1)]))

    def test_unknown_source_type_is_rejected(self):
        with self.assertRaises(lakehouse.DemoError):
            lakehouse.arrow_type({"data_type": "FLOAT"})
