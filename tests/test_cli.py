import json
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO

from kite_diff import main, read

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
OLD = EXAMPLES / "weather.yaml"


class TestCLI(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.new = Path(temp.name) / 'candidate.yaml'
        self.doc, _ = read(OLD)
        self.ep = self.doc["endpoints"][0]

    def run_diff(self, code, text, old=OLD, new=None, count=1000):
        if new is None:
            self.new.write_text(json.dumps(self.doc))
            new = self.new
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            actual = main([str(old), str(new), "--calls", str(count)])
        self.assertEqual(actual, code, err.getvalue())
        self.assertNotIn("Traceback", err.getvalue())
        self.assertIn(text, (err if code == 2 else out).getvalue())
        self.assertEqual((out if code == 2 else err).getvalue(), "")
        if "base_url" in text:
            self.assertNotIn("example.org", out.getvalue())

    def test_timestamp_overflow_is_an_input_error(self):
        self.new.write_text(OLD.read_text().replace(
            "forecast_days: 1", "end_date: 9999-12-31T23:59:59.9999999Z"
        ))
        for old, new in ((self.new, OLD), (OLD, self.new)):
            with self.subTest(old=old, new=new):
                self.run_diff(2, f"Invalid input: {self.new}:", old=old, new=new)

    def test_warning(self):
        self.run_diff(0, "draft, zero payout address")

    def test_increase(self):
        self.run_diff(1, "$1 → $3 (+$2)", new=EXAMPLES / "candidate.yaml")

    def test_reduction(self):
        self.ep["price_usd"] = "0.000001"
        self.run_diff(0, "$100000 → $100 (-$99900)", count=100000000)

    def test_large_price(self):
        self.ep["price_usd"] = "123456789012345678901234567890.000001"
        self.run_diff(1, "123456789012345678901234567890.000001", count=1)

    def test_added_removed_order(self):
        self.doc["endpoints"].append(dict(self.ep, path="/v1/new"))
        self.run_diff(0, "Added")
        two = self.new.with_name("two.yaml")
        self.new.rename(two)
        self.run_diff(1, "Removed", old=two, new=OLD)
        self.doc["endpoints"].reverse()
        self.run_diff(0, "No changes", old=two)

    def test_draft_origin_added_and_removed(self):
        self.doc["base_url"] = "https://example.org"
        self.run_diff(1, "base_url added")
        self.run_diff(1, "base_url removed", old=self.new, new=OLD)

    def test_live_origin_only(self):
        self.doc.update(status="live", base_url="https://first.example.org", pay_to="0x" + "1" * 40)
        original = self.new.with_name("live.yaml")
        original.write_text(json.dumps(self.doc))
        self.run_diff(0, "No changes", old=original)
        self.doc["base_url"] = "https://second.example.org"
        self.run_diff(1, "base_url changed", old=original)

    def test_network(self):
        self.doc["network"] = "eip155:2368"
        self.run_diff(1, "network:")

    def test_address(self):
        self.doc["pay_to"] = "0x" + "a" * 40
        self.run_diff(1, "pay_to:")

    def test_duplicate_route(self):
        self.doc["endpoints"].append(deepcopy(self.ep))
        self.run_diff(2, "duplicate endpoint")

    def test_invalid_yaml(self):
        for value in ("bad: [", OLD.read_text() + "\nname: other\n"):
            self.new.write_text(value)
            self.run_diff(2, "Invalid input", new=self.new)

    def test_price_string(self):
        for value in (0.001, "1e3", "0.0000001", "-1"):
            self.ep["price_usd"] = value
            self.run_diff(2, "price_usd")

    def test_name(self):
        self.doc["name"] = "another-service"
        self.run_diff(2, "names differ")

    def test_network_status(self):
        self.doc.update(status="testnet", base_url="https://example.org")
        self.run_diff(2, "2368")

    def test_missing_file(self):
        self.run_diff(2, "Invalid input", new=self.new)

    def test_bad_count(self):
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as err:
            main([str(OLD), str(OLD), "--calls", "0"])
        self.assertEqual(err.exception.code, 2)
