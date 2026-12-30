from itertools import combinations, permutations, repeat
from math import comb
from unittest import TestCase

from waitprobe import coverage, format_plan, parse_plan, request, schedules
from waitprobe.demo import demo
from waitprobe.plans import DEFAULT_KEYS, project


class PlanTests(TestCase):
    def test_format_round_trip(self):
        for plan in schedules(DEFAULT_KEYS, batches=True):
            self.assertEqual(parse_plan(format_plan(plan)), plan)

    def test_single_replies_are_all_permutations(self):
        plans = schedules(DEFAULT_KEYS)
        self.assertEqual(
            [tuple(b[0] for b in p) for p in plans], list(permutations(DEFAULT_KEYS))
        )

    def test_complete_ordered_partitions(self):
        for n, count in enumerate([1, 3, 13, 75, 541], 1):
            keys = tuple("abcde"[:n])
            plans = list(schedules(keys, batches=True))
            self.assertEqual(len(plans), count)
            self.assertEqual(len(set(plans)), count)
            self.assertEqual(request(keys, plans)["schedules"][-1], [list(keys)])
            for plan in plans:
                self.assertCountEqual([key for batch in plan for key in batch], keys)
                self.assertTrue(all(tuple(sorted(batch)) == batch for batch in plan))

    def test_depth_caps_submissions_including_early_completion(self):
        self.assertEqual(len(list(schedules(DEFAULT_KEYS, depth=2))), 6)
        for depth in (1, 2, 3):
            limited = set(schedules(DEFAULT_KEYS, batches=True, depth=depth))
            self.assertEqual(
                limited, {p[:depth] for p in schedules(DEFAULT_KEYS, batches=True)}
            )
            self.assertIn((DEFAULT_KEYS,), limited)

    def test_minimum_orders_cover_every_edge(self):
        for n in range(1, 10):
            keys = tuple("qwertyuio"[:n])
            plans = list(schedules(keys, transitions=True))
            self.assertEqual(plans, list(schedules(keys, transitions=True)))
            self.assertEqual(len(set(plans)), n * comb(n - 1, (n - 1) // 2))
            self.assertEqual(len(set(plans)), len(plans))
            actual = set()
            for plan in plans:
                answered = set()
                for (key,) in plan:
                    self.assertNotIn(key, answered)
                    actual.add((frozenset(answered), key))
                    answered.add(key)
                self.assertEqual(answered, set(keys))
            expected = {
                (frozenset(sent), key)
                for size in range(n)
                for sent in combinations(keys, size)
                for key in keys
                if key not in sent
            }
            self.assertEqual(actual, expected)

    def test_edge_cover_does_not_claim_order_coverage(self):
        keys = tuple("abcdef")
        stats = coverage(demo(request(keys, schedules(keys, transitions=True)), clean=True))
        self.assertTrue(stats.meets("transitions"))
        self.assertFalse(stats.meets("orders"))
        self.assertFalse(stats.meets("batches"))
        self.assertEqual((stats.orders, stats.possible_orders), (60, 720))
        self.assertEqual((stats.transitions, stats.possible_transitions), (192, 192))
        with self.assertRaises(ValueError):
            stats.meets("complete")

    def test_projection_preserves_batch_boundaries(self):
        self.assertEqual(project(parse_plan("a+b,c,d+e"), ("a", "d", "e")), parse_plan("a,d+e"))

    def test_exhaustive_limits(self):
        for keys, options in [
            ("", {}),
            ("aa", {}),
            ("abc", {"depth": 0}),
            ("abc", {"depth": 4}),
            ("abcdef", {"batches": True}),
            ("abcdefg", {}),
            ("abcdefghij", {"transitions": True}),
            ("ab", {"transitions": True, "batches": True}),
            ("ab", {"transitions": True, "depth": 1}),
        ]:
            with self.subTest(keys=keys, options=options), self.assertRaises(ValueError):
                list(schedules(tuple(keys), **options))

    def test_invalid_or_duplicate_plans(self):
        for items in (
            [],
            ["a,a"],
            ["a,b+a"],
            ["a,"],
            [""],
            ["a+b", "b+a"],
            ["1"],
            ["c"],
            ["a+ b"],
        ):
            with self.subTest(items=items), self.assertRaises(ValueError):
                request(("a", "b"), map(parse_plan, items))
        with self.assertRaisesRegex(ValueError, "1000"):
            request(("a",), repeat(parse_plan("a")))
