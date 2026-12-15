import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bin"))

from kolin_skills.architecture import architecture_problems


class ArchitectureTests(unittest.TestCase):
    def test_cycles_boundary_and_duplicate_owner_have_actionable_locations(self):
        with tempfile.TemporaryDirectory() as temp:
            root = pathlib.Path(temp)
            code = root / "bin/kolin_skills"
            code.mkdir(parents=True)
            function = "def decide(value):\n    return value.lower()\n"
            (code / "helpers.py").write_text("from . import audit\n" + function)
            (code / "audit.py").write_text("import kolin_skills.helpers as helpers\n" + function)
            report = "\n".join(architecture_problems(root))
            self.assertIn("cycle", report)
            self.assertIn("helpers.py:1", report)
            self.assertIn("audit.py:2", report)
            self.assertIn("decide", report)
            (code / "helpers.py").write_text(function)
            (code / "audit.py").write_text("from kolin_skills.helpers import decide\n")
            self.assertEqual(architecture_problems(root), [])
