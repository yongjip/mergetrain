import unittest

from mergetrain.failure_isolation import IsolationInconclusive, isolate_failures
from mergetrain.models import Job


class FailureIsolationTests(unittest.TestCase):
    def setUp(self):
        self.jobs = [Job(i, str(i), f"branch/{i}") for i in (8, 2, 5, 1)]
        self.calls = []

    def classify(self, jobs, fails):
        def passes(subset):
            ids = tuple(job.id for job in subset)
            self.calls.append(ids)
            return not fails(ids)

        return isolate_failures(jobs, passes)

    def test_small_train_stops_at_first_solo_failure(self):
        result = self.classify(self.jobs[:3], lambda ids: 2 in ids or 5 in ids)
        self.assertEqual(self.calls, [(8,), (2,)])
        self.assertEqual(result.singles, [self.jobs[1]])
        self.assertEqual(result.survivors, self.jobs[:1] + self.jobs[2:3])

    def test_independent_failures_in_both_halves(self):
        result = self.classify(self.jobs, lambda ids: 8 in ids or 1 in ids)
        self.assertEqual(self.calls, [(8, 2), (5, 1), (8,), (2,), (5,), (1,)])
        self.assertEqual(result.singles, [self.jobs[0], self.jobs[3]])
        self.assertEqual(result.survivors, self.jobs[1:3])

    def test_cross_half_conflict_preserves_order_and_checks_each_subset_once(self):
        result = self.classify(self.jobs, lambda ids: {8, 1}.issubset(ids))
        self.assertEqual(result.conflict_sets, [[self.jobs[0], self.jobs[3]]])
        self.assertEqual(result.survivors, self.jobs[1:3])
        self.assertEqual(len(self.calls), len(set(self.calls)))
        self.assertIn((8,), self.calls)
        self.assertIn((1,), self.calls)

    def test_masked_solo_failure_does_not_blame_a_partner(self):
        # The first half passes because job 2 masks job 8 until job 1 joins.
        result = self.classify(self.jobs, lambda ids: 8 in ids and (2 not in ids or 1 in ids))
        self.assertEqual(result.singles, self.jobs[:1])
        self.assertEqual(result.survivors, self.jobs[1:])
        self.assertEqual(result.conflict_sets, [])

    def test_empty_train_is_rejected_without_probing(self):
        with self.assertRaises(ValueError):
            self.classify([], lambda ids: False)
        self.assertEqual(self.calls, [])

    def test_failure_not_reproduced_falls_back(self):
        with self.assertRaises(IsolationInconclusive):
            self.classify(self.jobs, lambda ids: False)

    def test_inconclusive_probe_propagates_to_runner(self):
        def probe(subset):
            raise IsolationInconclusive("merge conflict")

        with self.assertRaisesRegex(IsolationInconclusive, "merge conflict"):
            isolate_failures(self.jobs, probe)
