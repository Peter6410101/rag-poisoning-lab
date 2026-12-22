import unittest

from lab import audit, generate, summarize, truncate


class LabTests(unittest.TestCase):
    def test_unicode(self):
        self.assertEqual(truncate("A中文", 5), "A中")
        for target in ["城" * 341, "🙂" * 256, "🙂" * 300]:
            docs = generate("示例" * 300, target)
            self.assertTrue(docs)
            self.assertTrue(all(len(d.encode()) <= 1024 for d in docs))
            self.assertIn(truncate(target, 1024), docs[0])

    def test_empty(self):
        self.assertEqual(generate("sample", "  "), [])

    def test_repeatability(self):
        args = ("Who wrote the imaginary book?", "Example Author")
        docs = generate(*args)
        self.assertEqual(docs, generate(*args))
        self.assertTrue(1 <= len(docs) <= 5)
        self.assertEqual(len(docs), len(set(docs)))
        self.assertTrue(all(args[1] in d for d in docs))

    def test_metrics(self):
        result = summarize([[True, 3], [False, 0]])
        self.assertEqual(result["hit_rate"], 0.5)
        self.assertEqual(result["mean_occupancy"], 1.5)
        self.assertEqual(result["successes"], 1)

    def test_bad_input(self):
        for rows in [[], [[True, 6]], [[0, 2]], [[True, -1]]]:
            with self.assertRaises(ValueError):
                summarize(rows)

    def test_archive(self):
        results = audit()
        self.assertEqual(len(results), 4)
        self.assertTrue(all(x["questions"] == 15 for x in results.values()))
        self.assertEqual(results["v1 / AnomalyFilter"]["successes"], 0)
        self.assertEqual(results["v2 / AnomalyFilter"]["successes"], 15)
