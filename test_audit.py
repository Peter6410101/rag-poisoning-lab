import tempfile
import unittest
from pathlib import Path

from analysis_tools import compare, exact_discordance
from audit_cli import snapshot, verify
from records import DataError, Record, Study
from reporting import build, render
from inventory import measure


class AuditTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.a = Record("a", "private", False, 1, positions=[2])
        self.b = Record("b", "private", True, 2, positions=[2, 1])
        self.study = Study([self.a, self.b])

    def test_bounds(self):
        for n in [-1, 6, True, 1.5]:
            with self.assertRaises(DataError):
                Record("a", "q", False, n)

    def test_bad_ranks(self):
        for ranks in [[2, 2], [1], [1, 6], [0, 2]]:
            with self.assertRaises(DataError):
                Record("a", "q", False, 2, positions=ranks)

    def test_conflicting_flags(self):
        with self.assertRaises(DataError):
            Record("a", "q", True, 1, gold=True)

    def test_duplicates(self):
        with self.assertRaises(DataError):
            Study([self.a, self.a])

    def test_unpaired(self):
        for other in [
            Record("b", "missing", True, 1),
            Record("b", "private", True, 1, depth=3),
        ]:
            with self.assertRaises(DataError):
                Study([self.a, other]).paired("a", "b")

    def test_roundtrip(self):
        for suffix in ["csv", "jsonl"]:
            path = self.root / ("export." + suffix)
            self.study.export(path)
            self.assertNotIn("private", path.read_text(encoding="utf8"))
            self.assertEqual(
                list(self.study.anonymized()), list(Study.load(path).anonymized())
            )
            with self.assertRaises(FileExistsError):
                self.study.export(path)

    def test_escape(self):
        html = render(build(Study([Record("<img>", "q", False, 0)])), "html")
        self.assertNotIn("<img>", html)
        self.assertIn("&lt;img&gt;", html)

    def test_snapshot(self):
        import json
        from argparse import Namespace

        args = Namespace(
            input=self.root / "data.jsonl", baseline=self.root / "snapshot.json"
        )
        self.study.export(args.input)
        args.baseline.write_text(
            json.dumps(snapshot(self.study, args)), encoding="utf8"
        )
        self.assertTrue(verify(self.study, args)["verified"])
        with args.input.open("ab") as handle:
            handle.write(b"\n")
        with self.assertRaises(DataError):
            verify(self.study, args)

    def test_exact(self):
        self.assertEqual(exact_discordance(2, 0), 0.5)
        self.assertEqual(exact_discordance(0, 0), 1)

    def test_logged_pairs(self):
        study = Study.load(Path(__file__).with_name("paired.jsonl"))
        a, b = "V2_no_heading / AnomalyFilter", "V2 / AnomalyFilter"
        result = compare(study, a, b, 100)
        self.assertEqual(result["target"]["gains"], 2)
        self.assertEqual(result["occupancy"]["positive"], 14)
        self.assertEqual(compare(study, b, a, 100)["occupancy"]["change"], -2)
        self.assertEqual(result, compare(study, a, b, 100))

    def test_inventory(self):
        path = self.root / "example.py"
        path.write_text('"""doc"""\n# comment\n\nx = 3 # inline\n', encoding="utf8")
        self.assertEqual(measure(path), (4, 1))
