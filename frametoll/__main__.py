"""FrameToll command-line interface."""
import argparse
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

from . import rex_run
from .check import check
from .overview import overview
from .reader import read_trace
from .report import render
from .scan import scan
from .summary import compare, summarize


def main(argv=None):
    parser = argparse.ArgumentParser(description="Inspect Xbox 360 renderer port captures offline.")
    commands = parser.add_subparsers(dest="command", required=True)
    audit = commands.add_parser("audit", help="validate NPA1 and rank transfer paths")
    audit.add_argument("capture", type=Path)
    audit.add_argument("--baseline", type=Path, help="earlier NPA1 log of the same route")
    audit.add_argument("--threshold", type=float, default=20, help="allowed increase in B/frame, percent")
    audit.add_argument("--strict", action="store_true", help="exit 2 on comparison signals")
    audit.add_argument("--html", type=Path, help="new offline report file")
    audit.add_argument("--json", type=Path, help="new machine-readable report file")
    finder = commands.add_parser("scan", help="list possible C++ instrumentation sites")
    finder.add_argument("source", type=Path)
    finder.add_argument("--json", type=Path, help="new list of relative source locations")
    quick = commands.add_parser("check", help="discover renderer logs and source sites automatically")
    quick.add_argument("root", nargs="?", type=Path, default=Path("."))
    quick.add_argument("--out", type=Path, help="parent directory for a fresh report folder")
    source = quick.add_mutually_exclusive_group()
    source.add_argument("--log", type=Path, help="inspect one explicit capture instead of auto-discovery")
    source.add_argument("--run", nargs=argparse.REMAINDER, help="launch your build and inspect fresh output")
    rex_run.configure(commands.add_parser("rexglue", help="build and run a ReXGlue 0.16 D3D12 probe"))
    argv = sys.argv[1:] if argv is None else argv
    child = []
    if argv and argv[0] == "rexglue" and "--" in argv:
        split = argv.index("--")
        argv, child = argv[:split], argv[split+1:]
    args = parser.parse_args(argv or ["check"])
    try:
        if args.command == "rexglue":
            return rex_run.run(args, child)
        if args.command == "check":
            print("Checking", args.root.resolve(), flush=True)
            data = check(args.root, args.log, args.run)
            target = args.out or args.root / "out" / "frametoll"
            target.mkdir(parents=True, exist_ok=True)
            folder = Path(tempfile.mkdtemp(prefix="check-", dir=target)).resolve()
            outputs = [(folder/"index.html", overview(data)),
                       (folder/"report.json", json.dumps(data, indent=2))]
            print(data["mode"], data.get("log", ""), "/", len(data["sites"]), "source candidates")
            for note in data["notes"][:5]:
                print("Note:", note)
            status = int(bool(data["exit_code"] or data.get("summary", {}).get("failed_pipelines")
                              or data.get("host", {}).get("pipeline_errors") or data["mode"] == "No evidence"
                              or any(n.startswith("Rejected ") for n in data["notes"])))
        elif args.command == "scan":
            items = list(scan(args.source))
            for item in items:
                print("{file}:{line}  {group}  {symbol}".format(**item))
            print(f"{len(items)} candidate sites. Verify execution with a capture.")
            outputs = [(args.json, json.dumps(items, indent=2))]
            status = 0
        else:
            if not math.isfinite(args.threshold) or args.threshold < 0:
                raise ValueError("threshold must be finite and non-negative")
            trace = read_trace(args.capture)
            summary = summarize(trace)
            signals = compare(summarize(read_trace(args.baseline)), summary, args.threshold) if args.baseline else []
            if summary["failed_pipelines"]:
                signals.append("Graphics pipeline creation failed")
            total = summary["total"]
            print(f'{total["windows"]} windows / {total["frames"]} frames / byte totals verified')
            for phase, p in summary["phases"].items():
                print(f'{phase:16} {p["bytes"]["import"]:>10,} B in  {p["bytes"]["return"]:>10,} B out')
                for row in p["paths"][:3]:
                    print(f'  {row["direction"]:7} {row["bytes"]:>10,} B  {row["calls"]}x  '
                          + " -> ".join(reversed(row["path"].split("<"))))
            for text in signals:
                print("Review:",text)
            outputs = []
            if args.html:
                outputs.append((args.html, render(summary, trace, signals, trace["synthetic"])))
            if args.json:
                outputs.append((args.json, json.dumps(dict(summary=summary, findings=signals, **trace), indent=2)))
            status = 1 if summary["failed_pipelines"] else 2 if args.strict and signals else 0
        paths = [p.resolve() for p,_ in outputs if p]
        if len(set(paths)) != len(paths) or any(p.exists() for p in paths):
            raise ValueError("choose distinct new output files; existing files are preserved")
        for path, contents in outputs:
            if path:
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("x", encoding="utf8", newline="\n") as stream:
                    stream.write(contents+"\n")
                print("Saved", path.resolve().as_uri() if path.suffix == ".html" else path)
        return status
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print("FrameToll:",exc,file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
