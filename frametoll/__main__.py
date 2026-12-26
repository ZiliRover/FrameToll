"""FrameToll command-line interface."""
import argparse
import json
import math
import sys
from pathlib import Path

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
    args = parser.parse_args(argv)
    try:
        if args.command == "scan":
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
                print("Saved",path)
        return status
    except (OSError, ValueError) as exc:
        print("FrameToll:",exc,file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
