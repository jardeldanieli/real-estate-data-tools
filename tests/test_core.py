import csv
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from real_estate_data_tools.core import (
    InputError, analyze_csv, export_analysis, identity_part, parse_positive_number,
    summarize,
)
from real_estate_data_tools.__main__ import main

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "examples" / "synthetic_inventory.csv"
HEADER = "city;project;unit;price;area_m2;source\n"


class ParsingTests(unittest.TestCase):
    def test_brazilian_price(self):
        self.assertEqual(parse_positive_number("R$ 1.234.567,89", currency=True),
                         Decimal("1234567.89"))

    def test_brazilian_area(self):
        self.assertEqual(parse_positive_number("117,45"), Decimal("117.45"))

    def test_decimal_format(self):
        self.assertEqual(parse_positive_number("1234.56", number_format="decimal"),
                         Decimal("1234.56"))

    def test_ambiguous_and_invalid_values_rejected(self):
        for value in ("", "0", "-10", "12.34", "1,000.00", "1e3", "NaN", "1 000", "1.00.000"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_positive_number(value)

    def test_key_normalization(self):
        self.assertEqual(identity_part("  SÃO   José "), identity_part("sao jose"))

    def test_no_guessed_unit_equivalence(self):
        self.assertNotEqual(identity_part("0101"), identity_part("101"))


class DatasetTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)

    def write(self, body):
        path = self.path / "inventory.csv"
        path.write_text(HEADER + body, encoding="utf-8")
        return path

    def test_example(self):
        result = analyze_csv(SAMPLE)
        self.assertEqual(result.input_rows, 8)
        self.assertEqual(len(result.clean), 3)
        self.assertEqual([i.code for i in result.issues], [
            "duplicate", "conflicting_identity", "conflicting_identity",
            "invalid_row", "invalid_row"
        ])
        self.assertEqual(result.issues[0].related_rows, (2,))

    def test_conflicting_records_excluded(self):
        path = self.write("City;Building;1;100;10;a\nCity;Building;1;100;11;b\n")
        result = analyze_csv(path)
        self.assertEqual(result.clean, ())
        self.assertEqual([i.code for i in result.issues], ["conflicting_identity"] * 2)

    def test_duplicate_accent_case_and_decimal_scale(self):
        path = self.write("São José;Torre;1;100;10;a\nsao jose; torre ;1;100,00;10,0;b\n")
        result = analyze_csv(path)
        self.assertEqual(len(result.clean), 1)
        self.assertEqual(result.issues[0].code, "duplicate")

    def test_missing_columns(self):
        path = self.path / "bad.csv"
        path.write_text("city;unit\nExample;1\n")
        with self.assertRaises(InputError):
            analyze_csv(path)

    def test_bad_record_length(self):
        result = analyze_csv(self.write("City;Building;1;100\nCity;Building;2;100;10;a;extra\n"))
        self.assertEqual(len(result.issues), 2)
        self.assertFalse(result.clean)

    def test_no_invalid_imputation(self):
        result = analyze_csv(self.write("City;Building;1;;10;a\nCity;Building;2;0;10;a\n"))
        self.assertEqual(len(result.issues), 2)
        self.assertFalse(result.clean)

    def test_summary(self):
        path = self.write("City;A;1;100;10;a\nCity;A;2;300;20;b\nCity;A;2;300;20;c\n")
        summary = summarize(analyze_csv(path).clean)
        self.assertEqual(summary, [{
            "city": "City", "unique_properties": 2, "average_price": "200.00",
            "average_area_m2": "15.00", "median_price_per_m2": "12.50",
            "weighted_price_per_m2": "13.33",
        }])

    def test_formula_precaution(self):
        analysis = analyze_csv(self.write("City;=1+1;@UNIT;100;10; +test\n"))
        out = self.path / "out"
        export_analysis(analysis, out)
        with (out / "clean_inventory.csv").open(encoding="utf-8-sig") as handle:
            row = next(csv.DictReader(handle))
        self.assertEqual(row["project"], "'=1+1")
        self.assertEqual(row["unit"], "'@UNIT")
        self.assertEqual(row["source"], "'+test")

    def test_exports_and_overwrite_protection(self):
        out = self.path / "out"
        result = analyze_csv(SAMPLE)
        export_analysis(result, out)
        self.assertEqual({p.name for p in out.iterdir()},
                         {"clean_inventory.csv", "analysis_issues.csv", "city_summary.csv"})
        with self.assertRaises(InputError):
            export_analysis(result, out)
        export_analysis(result, out, overwrite=True)

    def test_cli_success(self):
        out = self.path / "out"
        self.assertEqual(main([str(SAMPLE), "--out", str(out)]), 0)
        self.assertTrue((out / "city_summary.csv").is_file())

    def test_cli_does_not_overwrite_input(self):
        out = self.path
        path = self.path / "clean_inventory.csv"
        path.write_text(HEADER + "City;A;1;100;10;a\n")
        content = path.read_bytes()
        self.assertEqual(main([str(path), "--out", str(out), "--overwrite"]), 1)
        self.assertEqual(path.read_bytes(), content)


if __name__ == "__main__":
    unittest.main()
