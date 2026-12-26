"""ReXGlue controller tests use a fake runtime in a temporary folder."""
import contextlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from frametoll.__main__ import main
from frametoll.rex_hooks import DIGESTS, headers, instrument
from frametoll.rex_run import DLL, capture, stage

FRAME = """NPA1 phase D3D12
NPA1 window 1 1 1
NPA1 copy cpu upload UploadRanges<IssueDraw 328 1 4096 1 1 4096 0
NPA1 wait 0 0 0 0 0
NPA1 wait 1 1 70 70 1
NPA1 check 4096 0 0 0
NPA1 pm4 5
NPA1 surfaces 1 1 0 1 0 0 0 0
"""


class ReXGlueTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.port = self.root/"test port"
        self.port.mkdir()
        self.exe = self.port/"game.exe"
        self.exe.write_bytes(b"example")
        (self.port/DLL).write_bytes(b"normal")
        self.module = self.root/DLL
        self.module.write_bytes(b"diagnostic")
        self.out = self.root/"report"
        self.out.mkdir()
        self.args = ["--config", "path with spaces"]
        self.output = FRAME
        self.status = 0

    def fake_program(self, cmd, cwd, env):
        self.assertNotEqual(cwd, self.port)
        self.assertEqual(cmd, [str(cwd/self.exe.name), *self.args])
        self.assertEqual((cwd/DLL).read_bytes(), b"diagnostic")
        self.assertEqual((self.port/DLL).read_bytes(), b"normal")
        self.assertFalse((cwd/"logs").exists())
        (cwd/"save.dat").write_bytes(b"temporary")
        if self.output:
            Path(env["FRAMETOLL_NPA1"]).write_text(self.output, encoding="utf8")
        return subprocess.CompletedProcess(cmd, self.status)

    def run_capture(self):
        with patch("frametoll.rex_run.subprocess.run", side_effect=self.fake_program):
            with contextlib.redirect_stdout(io.StringIO()):
                return capture(self.exe, self.module, self.args, self.out, 2048)

    def test_isolated_and_verified(self):
        (self.port/"logs").mkdir()
        (self.port/"save.dat").write_bytes(b"initial")
        self.assertEqual(self.run_capture(), 0)
        self.assertEqual((self.port/"save.dat").read_bytes(), b"initial")
        self.assertEqual((self.port/DLL).read_bytes(), b"normal")
        data = json.loads((self.out/"report.json").read_text())
        self.assertEqual(data["summary"]["total"]["bytes"]["upload"], 4096)
        self.assertEqual(data["summary"]["total"]["pm4"], 5)
        self.assertIn("Frames to inspect", (self.out/"index.html").read_text(encoding="utf8"))

    def test_child_failure_retains_diagnostics(self):
        self.status = 7
        self.assertEqual(self.run_capture(), 1)
        self.assertIn("code 7", (self.out/"index.html").read_text(encoding="utf8"))

    def test_no_substitution_when_missing(self):
        (self.port/"old.npa").write_text(FRAME)
        self.output = ""
        with self.assertRaisesRegex(ValueError, "No NPA1 data"):
            self.run_capture()

    def test_mismatch_never_generates_report(self):
        self.output = FRAME.replace("check 4096", "check 4097")
        with self.assertRaisesRegex(ValueError, "independent byte totals"):
            self.run_capture()
        self.assertFalse((self.out/"index.html").exists())

    def test_reject_missing_frames(self):
        self.output = FRAME.replace("window 1", "window 2")
        with self.assertRaisesRegex(ValueError, "sequence"):
            self.run_capture()

    def test_staging_refuses_recursion_and_oversize(self):
        with self.assertRaisesRegex(ValueError, "outside"):
            stage(self.exe, self.module, self.port/"stage", 1024)
        with self.assertRaisesRegex(ValueError, "budget"):
            stage(self.exe, self.module, self.out, 1)

    def test_parser_keeps_program_arguments(self):
        with patch("frametoll.rex_run.run", return_value=0) as run:
            self.assertEqual(main(["rexglue", str(self.exe), "--jobs", "3", "--", *self.args]), 0)
            options, argv = run.call_args.args
            self.assertEqual(options.jobs, 3)
            self.assertEqual(options.exe, self.exe)
            self.assertEqual(argv, self.args)

    def test_fail_closed_before_patching(self):
        for name in DIGESTS:
            with self.assertRaisesRegex(ValueError, "Unsupported ReXGlue"):
                instrument(name, "different revision")
        self.assertTrue(all(p.is_file() for p in headers()))
