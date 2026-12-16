import datetime
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from cu_ni_validation_claim_audit.audit import audit, claims, evidence, prose


class AuditTests(unittest.TestCase):
    def test_claims(self):
        self.assertEqual(claims("We validate the Cuban NI."), (True, False))
        self.assertEqual(
            claims("Cuban identity number validation is supported."),
            (True, False))
        self.assertEqual(
            claims("We check the numero de identidad."), (True, False))
        self.assertEqual(
            claims("It does not validate Cuban NI numbers."), (False, True))
        self.assertEqual(
            claims("No carnet de identidad checking is performed."),
            (False, True))
        self.assertEqual(
            claims("Does not validate Cuban NI; verify Cuban NI number."),
            (True, True))
        self.assertEqual(
            claims(prose("```\nvalidate Cuban NI\n```")), (False, False))
        self.assertEqual(claims("Unrelated prose."), (False, False))

    def test_evidence(self):
        for source in (
            "import stdnum.cu.ni\nstdnum.cu.ni.validate(x)",
            "from stdnum.cu import ni as card\ncard.is_valid(x)",
            "from stdnum.cu.ni import validate as check\ncheck(x)",
            "from custom import is_valid_cu_ni\nis_valid_cu_ni(x)",
            "obj.check_cuban_identity_number(x)",
        ):
            self.assertTrue(evidence(source), source)
        for source in (
            "from stdnum.cu.ni import validate\nvalidate = other\nvalidate(x)",
            "from stdnum.cu import ni\nni = other\nni.validate(x)",
            "def validate(x): pass\nvalidate(x)",
            "broken !",
        ):
            self.assertFalse(evidence(source), source)

    def test_findings_and_cli(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "README.md").write_text("We validate Cuban NI numbers.\n")
            (root / "tests").mkdir()
            (root / "tests/test_sample.py").write_text(
                "from stdnum.cu.ni import validate\nvalidate(x)\n")
            self.assertEqual(audit(root)["findings"][0]["severity"], "MEDIUM")
            cmd = [sys.executable, "-m", "cu_ni_validation_claim_audit",
                   "audit", temp]
            env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))

            def run(*args):
                return subprocess.run(cmd + list(args), env=env, text=True,
                                      capture_output=True)

            finding = "documented-cu-ni-validation-claim-false"
            self.assertEqual(run().returncode, 2)
            self.assertEqual(run("--fail-on", finding).returncode, 1)
            self.assertEqual(run("--ignore", finding).returncode, 0)
            self.assertEqual(
                json.loads(run("--json", "--verbose").stdout)["findings"][0]["id"],
                finding)
            (root / "app.py").write_text(
                "from stdnum.cu.ni import is_valid\nis_valid(x)\n")
            (root / "README.md").write_text("It does not validate Cuban NI.\n")
            self.assertEqual(audit(root)["findings"][0]["id"],
                             "documented-no-cu-ni-validation-claim-false")
            self.assertEqual(run().returncode, 2)
            self.assertEqual(run("--bad").returncode, 1)
            self.assertEqual(run(str(root / "missing")).returncode, 1)

    def test_self_audit(self):
        self.assertFalse(audit(ROOT)["findings"])
        self.assertEqual(
            claims(prose((ROOT / "README.md").read_text())), (False, False))

    def test_version(self):
        env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
        result = subprocess.run(
            [sys.executable, "-m", "cu_ni_validation_claim_audit", "--version"],
            env=env, text=True, capture_output=True)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, "0.1.0"))


@unittest.skipUnless(importlib.util.find_spec("stdnum"),
                     "python-stdnum not installed")
class LiveFacts(unittest.TestCase):
    def test_ni(self):
        from stdnum.cu import ni
        from stdnum.exceptions import (
            InvalidComponent, InvalidFormat, InvalidLength)
        for name in ("validate", "is_valid", "compact", "get_birth_date",
                     "get_gender"):
            self.assertTrue(callable(getattr(ni, name)), name)
        for name in ("format", "calc_check_digit", "split", "mask", "info",
                     "checksum"):
            self.assertFalse(hasattr(ni, name), name)
        self.assertEqual(ni.validate("91021027775"), "91021027775")
        self.assertEqual(ni.validate("910210 27775"), "91021027775")
        self.assertEqual(ni.validate(" 91021027775 "), "91021027775")
        self.assertEqual(ni.compact("910210 27775"), "91021027775")
        self.assertEqual(ni.get_birth_date("91021027775"),
                         datetime.date(1991, 2, 10))
        self.assertEqual(ni.get_gender("91021027775"), "F")
        self.assertEqual(ni.get_birth_date("72062506561"),
                         datetime.date(1972, 6, 25))
        self.assertEqual(ni.get_gender("72062506561"), "M")
        self.assertEqual(ni.get_birth_date("85020291531"),
                         datetime.date(1885, 2, 2))
        self.assertEqual(ni.get_birth_date("02021561531"),
                         datetime.date(2002, 2, 15))
        self.assertTrue(ni.is_valid("91021027775"))
        cases = (
            (InvalidLength, ("", "9102102777", "910210277750",
                             "910210-27775")),
            (InvalidFormat, ("9102102777A",)),
            (InvalidComponent, ("91023027775",)),
        )
        for exception, values in cases:
            for value in values:
                with self.subTest(value=value), self.assertRaises(exception):
                    ni.validate(value)
                self.assertFalse(ni.is_valid(value))


if __name__ == "__main__":
    unittest.main()
