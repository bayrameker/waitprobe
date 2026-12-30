import json
import os
import sys
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest import TestCase

from waitprobe import check, parse_plan, request, schedules, validate
from waitprobe.cli import main
from waitprobe.demo import demo
from waitprobe.plans import DEFAULT_KEYS
from waitprobe.report import render
from waitprobe.runner import command, shrink

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "inbox.py"
INBOX = [sys.executable, str(EXAMPLE)]


class ReductionTests(TestCase):
    def setUp(self):
        self.trace = demo(request(DEFAULT_KEYS, schedules(DEFAULT_KEYS)))

    def test_isolate_then_remove_one_key(self):
        case, attempts = shrink(self.trace, demo, "saved.stale")
        self.assertEqual(case["keys"], ["paper", "ink"])
        self.assertEqual(len(case["trials"]), 1)
        self.assertEqual(attempts, 3)
        self.assertEqual(check(case)[0].signature, check(self.trace)[0].signature)
        self.assertTrue(case["trials"][0]["frames"][-1]["done"])

    def test_minimum_can_already_be_present(self):
        trace = demo(request(("a", "b"), [parse_plan("b,a")]))
        self.assertEqual(shrink(trace, demo)[0], trace)

    def test_cannot_reduce_unobserved_or_absent_failure(self):
        with self.assertRaisesRegex(ValueError, "no matching"):
            shrink(self.trace, demo, "answers.wrong")
        with self.assertRaisesRegex(ValueError, "no matching"):
            shrink(demo(request(("a",), [parse_plan("a")])), demo)

    def test_single_trial_must_reproduce_same_step(self):
        def moved(suite):
            trace = demo(suite)
            frames = trace["trials"][0]["frames"]
            frames[1]["saved"].remove("paper")
            frames[2]["saved"].append("paper")
            return trace

        with self.assertRaisesRegex(ValueError, "in isolation"):
            shrink(self.trace, moved)

    def test_no_substitution_or_silent_loss_of_observation_fields(self):
        for key in ("version", "adapter"):

            def replay(suite, field=key):
                return {**demo(suite), field: "different"}

            with self.assertRaisesRegex(ValueError, "version"):
                shrink(self.trace, replay)

        def extra(suite):
            trace = demo(suite)
            for f in trace["trials"][0]["frames"]:
                f["entered"] = []
            return trace

        with self.assertRaisesRegex(ValueError, "observation"):
            shrink(self.trace, extra)

    def test_large_reduction_is_bounded(self):
        trace = demo(request(tuple("abcdefghi"), [parse_plan("a")]))
        with self.assertRaisesRegex(ValueError, "8 keys"):
            shrink(trace, demo)


class CommandTests(TestCase):
    def setUp(self):
        self.suite = request(DEFAULT_KEYS, [parse_plan("ink,paper+font")])

    def test_adapter_noise_and_bad_exit(self):
        for script, error in [
            ('print("log")', "Expecting"),
            ("raise SystemExit(4)", "status 4"),
        ]:
            with self.assertRaisesRegex(ValueError, error):
                command([sys.executable, "-c", script], 10)(self.suite)

    def test_timeout(self):
        with self.assertRaisesRegex(ValueError, "exceeded"):
            command([sys.executable, "-c", "import time; time.sleep(3)"], 0.05)(self.suite)

    def test_empty_command_and_invalid_timeouts(self):
        with self.assertRaises(ValueError):
            command([], 5)
        for value in (0, -1, 86401, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                command(INBOX, value)

    def test_no_shell_interpretation(self):
        argument = "word with spaces ; $HOME"
        script = 'import sys; assert sys.argv[1]=="word with spaces ; $HOME"; print("{}")'
        with self.assertRaisesRegex(ValueError, "trace missing"):
            command([sys.executable, "-c", script, argument], 10)(self.suite)

    def test_partial_run_omitted_from_adapter_output(self):
        data = json.dumps(demo(request(DEFAULT_KEYS, [parse_plan("ink")])))
        with self.assertRaisesRegex(ValueError, "changed"):
            command([sys.executable, "-c", f"print({data!r})"], 10)(self.suite)


class CliTests(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.html = self.root / "report.html"
        self.data = self.root / "trace.json"

    def cli(self, expected, *args):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(list(map(str, args)))
        self.assertEqual(code, expected, err.getvalue() + out.getvalue()[:300])
        if code == 2:
            self.assertTrue(err.getvalue())
        else:
            self.assertFalse(err.getvalue())
        return out.getvalue()

    def test_plan_and_custom_prefixes(self):
        raw = self.cli(0, "plan", "--only", "font", "--only", "paper+ink,font")
        self.assertEqual(
            json.loads(raw)["schedules"], [[["font"]], [["paper", "ink"], ["font"]]]
        )
        self.cli(2, "plan", "--only", "font", "--batches")
        self.cli(2, "plan", "--depth", "-1")

    def test_full_trace_can_be_checked_again(self):
        out = self.cli(1, "demo", "--batches", "--json", "--save", self.data)
        self.assertEqual(json.loads(out)["affected"], 12)
        self.assertEqual(json.loads(out)["coverage"]["correct_final"], 13)
        self.assertEqual(self.cli(1, "check", self.data, "--json", "--html", self.html), out)
        self.assertIn("saved.stale", self.html.read_text(encoding="utf-8"))

    def test_comparison_uses_exit_status_for_new_findings_only(self):
        good = self.root / "clean.json"
        self.cli(0, "demo", "--clean", "--save", good)
        self.cli(1, "demo", "--save", self.data)
        self.assertIn("0 new", self.cli(0, "compare", self.data, self.data))
        improved = json.loads(self.cli(0, "compare", self.data, good, "--json"))
        self.assertFalse(improved["new"])
        self.assertTrue(improved["absent"])
        self.assertIn("12 new", self.cli(1, "compare", good, self.data))

    def test_coverage_gate(self):
        out = self.cli(1, "demo", "--clean", "--depth", "1", "--json", "--require", "orders")
        self.assertEqual(json.loads(out)["missing_coverage"], "orders")
        self.assertIn("no final answers", self.cli(0, "demo", "--clean", "--depth", "1"))
        self.assertIn("Incomplete", self.cli(1, "demo", "--clean", "--require", "batches"))
        self.cli(0, "demo", "--batches", "--clean", "--require", "batches")

    def test_command_round_trip_and_shrink(self):
        self.cli(0, "run", "--batches", "--", *INBOX)
        failed = [*INBOX, "--fault", "stale"]
        self.cli(1, "run", "--save", self.data, "--", *failed)
        small = self.root / "small.json"
        text = self.cli(
            1, "shrink", self.data, "--match", "saved.stale", "--save", small, "--", *failed
        )
        self.assertIn("Retained paper, ink", text)
        self.assertEqual(json.loads(small.read_bytes())["keys"], ["paper", "ink"])
        self.cli(2, "shrink", self.data, "--", *INBOX)

    def test_missing_receipt_and_no_final(self):
        out = self.cli(
            1, "run", "--only", "paper,ink,font", "--json", "--", *INBOX, "--fault", "drop"
        )
        findings = json.loads(out)["findings"]
        self.assertIn("delivery.missing", {f["code"] for f in findings})
        self.assertIn("run.unfinished", {f["code"] for f in findings})

    def test_io_errors_and_no_adapter(self):
        self.cli(2, "check", self.data)
        self.cli(2, "run")
        self.cli(2, "run", "--timeout", "inf", "--", *INBOX)
        self.cli(2, "demo", "--save", self.data, "--html", self.data)

    def test_source_file_cannot_be_an_output(self):
        self.cli(0, "demo", "--clean", "--save", self.data)
        content = self.data.read_bytes()
        self.cli(2, "check", self.data, "--html", self.data)
        os.link(self.data, self.html)
        self.cli(2, "check", self.data, "--html", self.html)
        self.assertEqual(content, self.data.read_bytes())

    def test_html_report_contains_portable_observations(self):
        suite = request(DEFAULT_KEYS, [parse_plan("paper")])
        trace = demo(suite)
        page = render(trace)
        raw = page.split('id="data" type="application/json">')[1].split("</script>")[0]
        self.assertNotIn("__WAITPROBE_DATA__", page)
        self.assertNotIn("https://", page)
        self.assertIn("default-src 'none'", page)
        self.assertNotIn(".innerHTML", page)
        validate(json.loads(raw)["trace"], suite)
        self.assertEqual(json.loads(raw)["trace"], trace)
