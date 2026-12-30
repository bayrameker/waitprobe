import json
from copy import deepcopy
from unittest import TestCase

from waitprobe import check, decode, parse_plan, request, validate
from waitprobe.demo import demo
from waitprobe.protocol import MAX_BYTES


class ProtocolTests(TestCase):
    def setUp(self):
        self.suite = request(("a", "b"), [parse_plan("a,b")])
        self.trace = demo(self.suite, clean=True)
        self.trial = self.trace["trials"][0]
        self.first = self.trial["frames"][0]

    def test_round_trip(self):
        trace = decode(json.dumps(self.trace).encode())
        self.assertEqual(self.trace, trace)
        validate(trace, self.suite)

    def test_corrupt_json(self):
        for data in (
            b"",
            b"\xff",
            b"[]",
            b'{"k":true,"k":false}',
            b'{"t":{"v":1,"v":2}}',
            b'{"a":NaN}',
            b'{"a":Infinity}',
            b"[" * 5000 + b"]" * 5000,
            b" " * (MAX_BYTES + 1),
        ):
            with self.assertRaises(ValueError):
                decode(data)

    def test_headers(self):
        for patch in (
            {"format": "v2"},
            {"adapter": "x\ny"},
            {"version": 1},
            {"keys": []},
            {"keys": ["a", "a"]},
            {"keys": ["a"] * 13},
            {"trials": []},
            {"trials": {}},
            {"keys": ["Bad"]},
            {"extra": None},
            {3: None},
        ):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                check({**self.trace, **patch})

    def test_bad_types_and_lengths(self):
        for patch in (
            {"live": "a"},
            {"live": [None]},
            {"saved": ["a"] * 129},
            {"received": [["a"]]},
            {"received": [{"a": "reply-a"}]},
            {"received": [[0, "a"]]},
            {"received": None},
            {"received": [["a", "\n"]]},
            {"labels": [1]},
            {"labels": {"a": 1}},
            {"primary": None},
            {"done": 1},
            {"done": True},
            {"answers": {}},
            {"unsolicited": True},
        ):
            changed = deepcopy(self.trace)
            changed["trials"][0]["frames"][0].update(patch)
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                validate(changed)

    def test_incomplete_or_extra_frames(self):
        for frames in ([], self.trial["frames"][:-1], [self.first] * 4, None):
            with self.assertRaises(ValueError):
                check({**self.trace, "trials": [{**self.trial, "frames": frames}]})

    def test_ignoring_the_requested_scope_is_invalid(self):
        for expected in [
            request(("b", "a"), [parse_plan("a,b")]),
            request(("a", "b"), [parse_plan("b,a")]),
        ]:
            with self.assertRaisesRegex(ValueError, "changed"):
                validate(self.trace, expected)

    def test_optional_views_are_consistent(self):
        for field in ("entered", "labels", "primary"):
            self.first[field] = {} if field == "labels" else []
            with self.assertRaisesRegex(ValueError, "throughout"):
                validate(self.trace)
            del self.first[field]

    def test_blocked_trials_need_a_matching_reason(self):
        self.trial["blocked"] = "missing-handle"
        with self.assertRaisesRegex(ValueError, "blocked"):
            validate(self.trace)
        self.trial["frames"].pop()
        self.assertEqual(check(self.trace)[0].code, "run.blocked")
        for reason in ("already-done", "unsupported"):
            self.trial["blocked"] = reason
            with self.assertRaises(ValueError):
                validate(self.trace)
        self.trial["blocked"] = "already-done"
        self.trial["frames"][-1].update(done=True, answers={})
        self.assertIn("run.early", {f.code for f in check(self.trace)})

    def test_no_observations_after_completion(self):
        self.first.update(done=True, answers={})
        with self.assertRaisesRegex(ValueError, "after completion"):
            validate(self.trace)
