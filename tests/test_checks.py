from copy import deepcopy
from unittest import TestCase

from waitprobe import check, compare, coverage, parse_plan, request, schedules
from waitprobe.demo import demo
from waitprobe.plans import DEFAULT_KEYS


def fixture(*plans):
    return demo(request(DEFAULT_KEYS, map(parse_plan, plans)), clean=True)


class EvidenceTests(TestCase):
    def setUp(self):
        self.trace = fixture("paper,ink,font")
        self.frames = self.trace["trials"][0]["frames"]
        self.first = self.frames[1]

    def codes(self):
        return [f.code for f in check(self.trace)]

    def test_correct_finals_do_not_erase_a_stale_question(self):
        self.first["saved"].append("paper")
        self.assertEqual(self.codes(), ["saved.stale"])
        (f,) = check(self.trace)
        self.assertEqual((f.key, f.step), ("paper", 1))
        self.assertEqual(coverage(self.trace).correct_final, 1)

    def test_live_and_saved_can_agree_and_both_be_wrong(self):
        for field in ("live", "saved"):
            self.first[field] = ["font", "font", "other", "paper"]
        self.assertCountEqual(
            self.codes(),
            [
                f"{field}.{code}"
                for field in ("live", "saved")
                for code in ("duplicate", "missing", "unknown", "stale")
            ],
        )

    def test_primary_follows_visible_order_only_when_observed(self):
        for frame in self.frames:
            frame["primary"] = frame["live"][:1]
        self.assertEqual(self.codes(), [])
        self.first["primary"] = ["font"]
        self.assertEqual(self.codes(), ["primary.mismatch"])
        self.frames[-1]["primary"] = ["font"]
        self.assertEqual(self.codes().count("primary.mismatch"), 2)

    def test_missing_receipt_is_distinct_from_entry_and_completion(self):
        for frame in self.frames:
            frame["entered"] = ["paper", "ink", "font"]
        self.first["received"] = []
        self.assertEqual(self.codes(), ["delivery.missing"])
        self.assertEqual(coverage(self.trace).correct_final, 1)

    def test_labels_are_a_separate_optional_observation(self):
        for frame in self.frames:
            frame["labels"] = {k: k for k in frame["saved"]}
        self.first["labels"] = {"ink": "paper", "paper": "paper"}
        self.assertCountEqual(self.codes(), ["labels.missing", "labels.wrong", "labels.stale"])

    def test_duplicate_and_late_delivery(self):
        self.first["received"].append(["paper", "reply-paper"])
        self.frames[2]["received"].append(["paper", "reply-paper"])
        self.assertEqual(self.codes(), ["delivery.duplicate", "delivery.repeated"])

    def test_wrong_recipient_is_visible_without_an_answer_check(self):
        self.first["received"] = [["font", "reply-paper"]]
        self.assertEqual(
            self.codes(), ["delivery.missing", "delivery.unexpected", "delivery.wrong"]
        )

    def test_delivery_on_initial_frame_is_unexpected(self):
        self.frames[0]["received"] = [["ink", "reply-ink"]]
        self.assertEqual(self.codes(), ["delivery.unexpected"])

    def test_answer_map_validated_independently(self):
        self.frames[-1]["answers"] = {"ink": "reply-font", "font": "reply-font", "extra": "a"}
        self.assertCountEqual(
            self.codes(), ["answers.unknown", "answers.missing", "answers.wrong"]
        )
        self.assertEqual(coverage(self.trace).correct_final, 0)

    def test_missing_completion_after_all_replies(self):
        self.frames[-1]["done"] = False
        del self.frames[-1]["answers"]
        self.assertEqual(self.codes(), ["run.unfinished"])
        self.assertTrue(coverage(self.trace).orders == 1)

    def test_intentional_prefix_is_not_a_lost_reply(self):
        trace = fixture("paper")
        self.assertEqual(check(trace), [])
        stats = coverage(trace)
        self.assertEqual(
            (stats.finished, stats.blocked, stats.orders, stats.transitions), (0, 0, 0, 1)
        )
        self.assertFalse(stats.meets("transitions"))

    def test_blocked_is_not_counted_as_delivery_or_attempt(self):
        t = self.trace["trials"][0]
        t["blocked"] = "missing-handle"
        t["frames"] = self.frames[:2]
        self.assertEqual(self.codes(), ["run.blocked"])
        self.assertEqual(check(self.trace)[0].step, 2)
        stats = coverage(self.trace)
        self.assertEqual((stats.blocked, stats.orders, stats.transitions), (1, 0, 1))


class HistoryTests(TestCase):
    def test_all_orders_and_batches(self):
        suite = request(DEFAULT_KEYS, schedules(DEFAULT_KEYS, batches=True))
        good = demo(suite, clean=True)
        stats = coverage(good)
        self.assertEqual((stats.frames, stats.schedules, stats.prefixes), (44, 13, 26))
        self.assertEqual((stats.submitted_sets, stats.comparable_sets), (8, 4))
        self.assertEqual(stats.contrasts, ())
        for requirement in ("batches", "orders", "transitions"):
            self.assertTrue(stats.meets(requirement))
        stale = demo(suite)
        self.assertEqual(len(check(stale)), 21)
        stats = coverage(stale)
        self.assertEqual(len(stats.contrasts), 3)
        for example in stats.contrasts:
            self.assertEqual(example.fields, ("saved",))
            self.assertEqual(example.kind, "paths")
            self.assertEqual((example.left.step, example.right.step), (1, 2))
            for point in (example.left, example.right):
                path = stale["trials"][point.trial - 1]["schedule"][: point.step]
                self.assertCountEqual(example.submitted, [k for batch in path for k in batch])

    def test_deliveries_are_cumulative_and_order_independent(self):
        trace = fixture("paper+ink", "ink,paper")
        frame = trace["trials"][0]["frames"][-1]
        frame["received"].reverse()
        self.assertFalse(coverage(trace).contrasts)
        frame["received"].append(["paper", "reply-paper"])
        self.assertEqual(coverage(trace).contrasts[0].fields, ("received",))

    def test_list_order_is_not_a_cross_path_difference(self):
        trace = fixture("paper", "paper,ink")
        a = trace["trials"][0]["frames"][-1]
        a["live"].reverse()
        a["saved"].reverse()
        self.assertFalse(coverage(trace).contrasts)
        a["saved"] = []
        (contrast,) = coverage(trace).contrasts
        self.assertEqual((contrast.kind, contrast.submitted), ("repeat", ("paper",)))
        self.assertEqual(contrast.fields, ("saved",))

    def test_correct_snapshots_do_not_hide_different_finals(self):
        trace = fixture("paper+ink+font", "font,ink,paper")
        trace["trials"][1]["frames"][-1]["answers"]["paper"] = "reply-font"
        self.assertEqual(coverage(trace).contrasts[0].fields, ("answers",))

    def test_compare_ignores_trial_order_and_order_within_one_batch(self):
        left = fixture("paper,ink+font", "ink+paper")
        left["trials"][1]["frames"][-1]["live"].append("ink")
        right = deepcopy(left)
        right["trials"].reverse()
        right["trials"][0]["schedule"][0].reverse()
        right["version"] = "next"
        self.assertEqual(compare(left, right), ([], []))

    def test_compare_detects_moved_and_repeated_findings(self):
        trace = fixture("paper,ink")
        trace["trials"][0]["frames"][1]["saved"].append("paper")
        other = fixture("paper,ink")
        other["trials"][0]["frames"][2]["saved"].append("paper")
        new, gone = compare(trace, other)
        self.assertEqual((new[0].step, gone[0].step), (2, 1))
        other["trials"][0]["frames"][2]["received"] = [["ink", "wrong"]] * 2
        new, _ = compare(trace, other)
        self.assertEqual([x.code for x in new].count("delivery.wrong"), 2)

    def test_compare_rejects_smaller_or_different_observation_scope(self):
        trace = fixture("paper,ink,font")
        other = deepcopy(trace)
        for frame in other["trials"][0]["frames"]:
            frame["entered"] = []
        for candidate in (
            other,
            fixture("paper"),
            {**trace, "adapter": "another"},
            {**trace, "keys": list(reversed(DEFAULT_KEYS))},
        ):
            with self.assertRaises(ValueError):
                compare(trace, candidate)
