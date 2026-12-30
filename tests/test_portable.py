import json
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import TestCase
from zipfile import ZipFile

from ci.portable import build
from waitprobe import __version__


class PortableTests(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.app = self.directory / "waitprobe.pyz"
        build(self.app)

    def invoke(self, *args):
        return subprocess.run(
            [sys.executable, "-I", "-S", str(self.app), *args],
            cwd=self.directory,
            text=True,
            capture_output=True,
            timeout=15,
            check=False,
        )

    def test_isolated_archive_reports_version_and_renders_html(self):
        version = self.invoke("--version")
        self.assertEqual(version.returncode, 0, version.stderr)
        self.assertEqual(version.stdout.strip(), "waitprobe " + __version__)
        passed = self.invoke("demo", "--batches", "--clean", "--html", "report.html")
        self.assertEqual(passed.returncode, 0, passed.stderr)
        self.assertIn("WaitProbe", (self.directory / "report.html").read_text(encoding="utf-8"))

    def test_exit_codes_are_preserved(self):
        failed = self.invoke("demo", "--json")
        self.assertEqual(failed.returncode, 1, failed.stderr)
        self.assertEqual(json.loads(failed.stdout)["affected"], 6)
        self.assertEqual(self.invoke("check", "missing.json").returncode, 2)

    def test_stable_contents_and_no_private_inputs(self):
        data = self.app.read_bytes()
        build(self.app)
        self.assertEqual(data, self.app.read_bytes())
        with ZipFile(self.app) as archive:
            self.assertIn("LICENSE", archive.namelist())
            self.assertIn("waitprobe/report.html", archive.namelist())
            for name in archive.namelist():
                self.assertTrue(
                    name in ("LICENSE", "__main__.py") or name.startswith("waitprobe/")
                )
