import json
import subprocess
import sys
import unittest
from pathlib import Path

from review import FIELDS, extract, validate

ROOT = Path(__file__).resolve().parent
BASE = extract((ROOT / "examples/healthy.json").read_text())


class ReviewTests(unittest.TestCase):
    def cli(self, name):
        return subprocess.run(
            [sys.executable, "review.py", f"examples/{name}.json"],
            cwd=ROOT, capture_output=True, text=True, timeout=5)

    def test_examples(self):
        cases = [
            ("healthy", "PASS", [], []),
            ("missing", "UNKNOWN", ["output_rows"], []),
            ("conflict", "FAILED", [], ["validation_failed", "success_conflict"]),
            ("mismatch", "FAILED", [], ["row_mismatch", "success_conflict"]),
        ]
        for name, outcome, missing, findings in cases:
            with self.subTest(name=name):
                result = self.cli(name)
                self.assertEqual(result.returncode, 0, result.stderr)
                data = json.loads(result.stdout)
                self.assertEqual(data["schema"], "review/v1")
                self.assertEqual(data["outcome"], outcome)
                self.assertEqual(data["missing"], missing)
                self.assertEqual(data["findings"], findings)
                self.assertEqual(bool(data["recommendations"]), outcome != "PASS")
                for key in missing:
                    self.assertIsNone(data["evidence"][key])

    def test_invalid_cli(self):
        result = self.cli("invalid")
        self.assertEqual(result.returncode, 2)
        self.assertFalse(result.stdout)
        self.assertIn("invalid output_rows", result.stderr)

    def test_required_fields(self):
        for key in FIELDS:
            self.assertEqual(validate(BASE | {key: None}), ("UNKNOWN", [key], []))

    def test_zero(self):
        self.assertEqual(validate(dict(BASE, input_rows=0, output_rows=0))[0], "PASS")

    def test_failure_survives_gaps(self):
        self.assertEqual(validate(dict(BASE, validation="FAILED", output_rows=None)),
                         ("FAILED", ["output_rows"], ["validation_failed"]))

    def test_failed_execution_alone_is_inconclusive(self):
        self.assertEqual(validate(dict(BASE, orchestrator="FAILED"))[0], "UNKNOWN")

    def test_strict_contract(self):
        for patch in [dict(input_rows=x) for x in (True, -1, 1.2, "0", 2**63)] + [
            {"schema": "run/v2"}, {"run_id": "bad id"}, {"validation": "OK"},
            {"orchestrator": []}, {"log": "untrusted text"}]:
            with self.assertRaises(ValueError):
                extract(json.dumps({"schema": "run/v1", **BASE, **patch}))
        for raw in ('{', '[]', '{"schema":"run/v1","schema":"run/v1"}'):
            with self.assertRaises(ValueError):
                extract(raw)
