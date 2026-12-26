import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from frametoll.__main__ import main
from frametoll.check import check
from frametoll.overview import overview

FIXTURE = Path(__file__).resolve().parents[1]/"examples"/"traverse.npa"
TRAFFIC = "[gpu] mirror traffic over 30 frames: 1 bytes uploaded, 8192 to arena, 4 from arena (2 index)\n"
HITCH = "hitch: 62 ms guest frame (new pipelines 1, texture loads 2) f39\n"


class CheckTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)/"sample project"
        self.root.mkdir()
        self.log = self.root/"renderer.log"

    def cli(self, *args):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            return main(["check", str(self.root), *map(str, args)])

    def test_stock_log(self):
        self.log.write_text("PRIVATE\n" + TRAFFIC + HITCH +
                            "native records PM4, per frame: packets parsed 0\n"
                            "Translated 42 shaders from the storage in 8.25 milliseconds\n"
                            "Created 5 graphics pipelines (not including reading the descriptions) "
                            "from the storage in 12 milliseconds\n")
        data = check(self.root)
        self.assertEqual(data["mode"], "Renderer log")
        self.assertEqual(data["host"]["traffic"][0]["import"], 8192)
        self.assertEqual(data["host"]["pm4_peak"], 0)
        self.assertEqual(data["host"]["hitches"][0]["frame"], 39)
        self.assertEqual(len(data["host"]["cache"]), 2)
        self.assertNotIn("PRIVATE", json.dumps(data))
        html = overview(data)
        self.assertIn("8 KiB", html)
        self.assertNotIn("verified windows", html)

    def test_auto_npa(self):
        self.log.write_text(FIXTURE.read_text().split("\n", 1)[1])
        (self.root/"another.log").write_text("unrelated")
        data = check(self.root)
        self.assertEqual(data["mode"], "NPA1")
        self.assertEqual(data["summary"]["total"]["windows"], 3)
        self.assertIn("verified windows", overview(data))

    def test_samples_excluded_unless_explicit(self):
        self.log.write_bytes(FIXTURE.read_bytes())
        self.assertEqual(check(self.root)["mode"], "No evidence")
        self.assertTrue(check(self.root, log=self.log)["synthetic"])

    def test_source_only_and_repeated_reports(self):
        (self.root/"A&B.cpp").write_text("vkCmdCopyBuffer(a); IssueDraw();")
        self.assertEqual(self.cli(), 0)
        self.assertEqual(self.cli(), 0)
        reports = list(self.root.glob("out/frametoll/*/index.html"))
        self.assertEqual(len(reports), 2)
        self.assertIn("A&amp;B.cpp", reports[0].read_text(encoding="utf8"))
        data = json.loads(reports[0].with_name("report.json").read_text())
        self.assertEqual(data["mode"], "Source only")
        self.assertEqual(len(data["sites"]), 2)
        self.assertNotIn("host", data)

    def test_no_evidence_and_bad_log(self):
        self.assertEqual(self.cli(), 1)
        self.log.write_text("NPA1 window 2 2 0\n" + HITCH)
        self.assertEqual(self.cli("--log", self.log), 1)
        self.assertEqual(self.cli(), 1)
        self.assertIn("Rejected", check(self.root)["notes"][0])

    def test_pipeline_failure(self):
        self.log.write_text("Failed to create graphics pipeline with VS 0000000000001234\n")
        self.assertEqual(self.cli(), 1)
        self.assertEqual(check(self.root)["host"]["pipeline_errors"], [1])

    def test_run_uses_only_new_stdout(self):
        self.log.write_text(TRAFFIC)
        data = check(self.root, run=[sys.executable, "-c", f"print({HITCH!r})"])
        self.assertEqual(data["log"], "Process output")
        self.assertEqual(data["host"]["traffic"], [])
        self.assertEqual(data["exit_code"], 0)
        self.assertEqual(self.cli("--run", sys.executable, "-c", f"print({HITCH!r}); exit(3)"), 1)

    def test_append_and_rotation(self):
        self.log.write_text(TRAFFIC)
        size = self.log.stat().st_size
        data = check(self.root, run=[sys.executable, "-c",
                     f"with open('renderer.log','a') as f: f.write({HITCH!r})"])
        self.assertEqual(data["offset"], size)
        self.assertEqual(data["host"]["traffic"], [])
        self.assertEqual(data["host"]["hitches"][0]["line"], 1)
        data = check(self.root, run=[sys.executable, "-c",
                     "import os; os.rename('renderer.log','old.log')"])
        self.assertEqual(data["mode"], "No evidence")

    def test_rewritten_log(self):
        self.log.write_text(HITCH)
        data = check(self.root, run=[sys.executable, "-c",
                     f"with open('renderer.log','w') as f: f.write({TRAFFIC!r})"])
        self.assertEqual(data["offset"], 0)
        self.assertEqual(len(data["host"]["traffic"]), 1)

    def test_links_skipped(self):
        outside = self.root.parent/"other.log"
        outside.write_text(TRAFFIC)
        try:
            self.log.symlink_to(outside)
        except OSError:
            self.skipTest("creating a symlink is unavailable")
        self.assertEqual(check(self.root)["mode"], "No evidence")

    def test_no_arg_entry(self):
        old = Path.cwd()
        try:
            os.chdir(self.root)
            self.log.write_text(TRAFFIC)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(main([]), 0)
        finally:
            os.chdir(old)
