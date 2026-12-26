import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
import tempfile
import unittest

from frametoll import compare, read_trace, summarize
from frametoll.__main__ import main
from frametoll.reader import parse
from frametoll.scan import scan

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples/traverse.npa"
BASE = ROOT / "examples/baseline.npa"
GOOD = EXAMPLE.read_text(encoding="utf8")


class ReaderTests(unittest.TestCase):
    def test_synthetic(self):
        trace = read_trace(EXAMPLE)
        summary = summarize(trace)
        self.assertTrue(trace["synthetic"])
        self.assertEqual(summary["total"]["frames"], 360)
        self.assertEqual(summary["total"]["bytes"],
                         {"import":655360, "upload":16384, "return":131072, "indices":32768})
        phase = summary["phases"]["Traverse"]
        self.assertEqual((phase["paths"][0]["calls"], phase["paths"][0]["bytes"]), (7, 458752))
        self.assertEqual(summary["total"]["edram"], 7)
        self.assertEqual(summary["total"]["pm4"], 36)
        self.assertEqual(summary["max_pso_us"], 14200)
        self.assertEqual(summary["total"]["max_wait_us"], 1900)

    def test_wrapped_host_records(self):
        wrapped = GOOD.replace("NPA1 check 0 524288 32768 32768",
            "mirror traffic over 120 frames: 0 bytes uploaded, 524288 to arena, 32768 from arena (32768 index)")
        trace = parse(["[gpu] "+s for s in wrapped.splitlines()] +
                      ["native records PM4, per frame: packets parsed 5.1"])
        self.assertEqual(trace["host_pm4_peak_per_frame"], 5.1)
        self.assertEqual(trace["windows"][1]["bytes"]["indices"], 32768)

    def test_unknown_pm4_is_not_zero(self):
        s = summarize(parse([s for s in GOOD.splitlines() if "NPA1 pm4" not in s]))
        self.assertIsNone(s["total"]["pm4"])
        with self.assertRaises(ValueError):
            compare(s, summarize(read_trace(BASE)))

    def test_explicit_zero_and_host_idle(self):
        s = GOOD.replace("NPA1 check 0 0 0 0", "native compact memory: 0.0 mirror read preparations skipped per frame, 0 KiB mapped")
        self.assertTrue(parse(s.splitlines())["windows"][0]["implicit_zero"])
        with self.assertRaises(ValueError):
            parse(GOOD.replace("NPA1 check 0 0 0 0","").splitlines())

    def test_corrupt(self):
        for a,b in (("7 458752","0 458752"), ("524288","524287"), ("32768 32768","32768 1"),
                    ("window 240","window 120"), ("phase Idle","phase space here"),
                    ("wait 1 0 0 0 0","wait 0 0 0 0 0"), ("wait 1 1 1900","wait 1 0 1900"),
                    ("NPA1 pm4 0","NPA1 mystery 0"), ("FillRegion","<script>"),
                    ("surfaces 120","surfaces 112"), ("window 240 120 3","window 240 120 4"),
                    ("NPA1 pso 14200","NPA1 pso -1"), ("NPA1 check","NPA1 check 0 0 0 0\nNPA1 check")):
            with self.subTest(a=a), self.assertRaises(ValueError):
                parse(GOOD.replace(a,b).splitlines())

    def test_no_empty_or_partial(self):
        for lines in [[], ["unrelated log"], GOOD.splitlines()[:-1], ["NPA1 wait 1 0 0 0 0"]]:
            with self.assertRaises(ValueError):
                parse(lines)

    def test_address_and_preamble_not_exported(self):
        trace = parse(["PRIVATE prefix " + s.replace("65536 0", "65536 ABCD99F1") for s in GOOD.splitlines()])
        self.assertNotIn("ABCD99F1", json.dumps(trace))
        self.assertNotIn("PRIVATE", json.dumps(trace))

    def test_duplicate_group(self):
        row = next(s for s in GOOD.splitlines() if s.startswith("NPA1 copy"))
        with self.assertRaisesRegex(ValueError, "duplicate transfer"):
            parse(GOOD.replace(row,row+"\n"+row).splitlines())


class ComparisonTests(unittest.TestCase):
    def test_strict_increase(self):
        a, b = (summarize(read_trace(f)) for f in (BASE, EXAMPLE))
        self.assertEqual(len(compare(a,b)),1)
        self.assertEqual(compare(a,b,100),[])
        self.assertEqual(compare(b,b),[])
        b["route"].reverse()
        with self.assertRaises(ValueError):
            compare(a,b)

    def test_new_path(self):
        first = summarize(read_trace(EXAMPLE))
        second = summarize(parse(GOOD.replace("FillRegion","OtherPath").splitlines()))
        self.assertIn("OtherPath",compare(first,second)[0])

    def test_stock_scanner(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"draw.cpp"
            path.write_text('// IssueDraw();\n/* ExecutePacket(); */\nq.CopyBufferRegion(x);\n"RequestRange(";')
            self.assertEqual(list(scan(tmp)),[dict(file="draw.cpp",line=3,group="buffer copy",symbol="CopyBufferRegion")])


class CliTests(unittest.TestCase):
    def cli(self,*args):
        with redirect_stdout(io.StringIO()),redirect_stderr(io.StringIO()):
            return main([str(x) for x in args])

    def test_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            html, data = Path(tmp)/"result.html",Path(tmp)/"result.json"
            self.assertEqual(self.cli("audit",EXAMPLE,"--baseline",BASE,"--strict","--html",html,"--json",data),2)
            self.assertEqual(len(json.loads(data.read_text())["findings"]),1)
            result = html.read_text(encoding="utf8")
            self.assertIn("Draw → PrepareVertices → FillRegion", result)
            self.assertNotIn("<script", result)
            self.assertEqual(result, (ROOT / "docs/example-report.html").read_text(encoding="utf8"))
            self.assertEqual(self.cli("audit",BASE,"--json",html),1)
            self.assertEqual(html.read_text(encoding="utf8"),result)

    def test_exit_codes(self):
        self.assertEqual(self.cli("audit",EXAMPLE),0)
        self.assertEqual(self.cli("audit",EXAMPLE,"--baseline",BASE),0)
        self.assertEqual(self.cli("audit",EXAMPLE,"--threshold","nan"),1)
        self.assertEqual(self.cli("audit",ROOT/"missing.npa"),1)
        self.assertEqual(self.cli("scan",ROOT/"include"),0)

    def test_failed_pipeline(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"bad.npa"
            path.write_text(GOOD.replace("00CD 0","00CD 1"))
            self.assertEqual(self.cli("audit",path),1)


if __name__ == "__main__":
    unittest.main()
