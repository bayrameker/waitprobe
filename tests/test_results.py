"""Check the frozen synthetic cases without installing a workflow framework."""

from collections import Counter
from unittest import TestCase

from tests.adapters import RESULTS, cases
from waitprobe import check, coverage, decode, validate


class RecordedExamples(TestCase):
    def trace(self, name):
        return decode((RESULTS / f"{name}.json").read_bytes())

    def test_examples_are_complete_and_satisfy_the_request(self):
        names = set()
        for runtime in ("node", "python"):
            for name, suite, _ in cases(runtime):
                validate(self.trace(name), suite)
                names.add(name)
        self.assertEqual(names, {p.stem for p in RESULTS.glob("*.json")})

    def test_readback_and_completed_values(self):
        trace = self.trace("langgraph-js")
        findings = check(trace)
        self.assertEqual(Counter(f.code for f in findings), {"saved.stale": 27})
        self.assertEqual(len({f.plan for f in findings}), 12)
        self.assertEqual(coverage(trace).correct_final, 13)

    def test_sdk_primary_is_an_independent_check(self):
        trace = self.trace("langgraph-sdk")
        self.assertEqual(Counter(f.code for f in check(trace)), {"primary.mismatch": 28})
        self.assertEqual(coverage(trace).correct_final, 13)

    def test_restart_and_memory(self):
        direct = self.trace("langgraph-python")
        restarted = self.trace("langgraph-restart")
        self.assertEqual(check(direct), [])
        self.assertEqual(restarted["trials"], direct["trials"])
        self.assertEqual(coverage(restarted).correct_final, 13)

    def test_label_lookup_is_measured_separately(self):
        for backend in ("memory", "libsql"):
            plain = self.trace("mastra-resume-" + backend)
            labeled = self.trace("mastra-labels-" + backend)
            self.assertEqual(check(plain), [])
            self.assertEqual(Counter(f.code for f in check(labeled)), {"labels.missing": 18})
            self.assertEqual(coverage(labeled).correct_final, 6)

    def test_time_travel_observes_one_round_per_target(self):
        self.assertFalse(check(self.trace("mastra-flat")))
        for backend in ("memory", "libsql"):
            trace = self.trace("mastra-travel-" + backend)
            self.assertEqual(coverage(trace).finished, 0)
            self.assertEqual(
                Counter(f.code for f in check(trace)),
                {
                    "delivery.missing": 3,
                    "live.stale": 3,
                    "saved.missing": 6,
                    "saved.stale": 1,
                },
            )
            for trial in trace["trials"]:
                self.assertEqual(len(trial["frames"]), 2)
                self.assertNotIn("answers", trial["frames"][-1])
