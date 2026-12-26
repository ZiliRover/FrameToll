"""Read a checkout, or only fresh output from an explicitly requested run."""
import io
import re
import subprocess
import tempfile
from pathlib import Path

from .reader import FIELDS, TRAFFIC, parse
from .scan import files, plain, scan
from .summary import summarize

HITCH = re.compile(r"hitch: (\d+) ms guest frame \(new pipelines (\d+), texture loads (\d+)\)(?: f(\d+))?")
PM4 = re.compile(r"native records PM4, per frame: packets parsed (\d{1,15}(?:\.\d+)?)")
SHADERS = re.compile(r"Translated (\d+) shaders from the storage in (\d+(?:\.\d+)?) milliseconds")
PIPELINES = re.compile(r"Created (\d+) graphics pipelines \(not including reading the descriptions\) "
                       r"from the storage in (\d+(?:\.\d+)?) milliseconds")
FAILURE = re.compile(r"Failed to create graphics pipeline with VS [0-9A-Fa-f]+")
MAX_LOG = 128 * 1024**2
BUDGET = 256 * 1024**2
LIMIT = 48


def inspect_log(stream):
    """Keep only recognized events. Never sum NPA1 and the host's check lines."""
    host = dict(traffic=[], hitches=[], pm4_peak=None, cache=[], pipeline_errors=[])
    synthetic = instrumented = False
    for number, line in enumerate(stream, 1):
        if line.strip() == "# FrameToll synthetic example":
            synthetic = True
        if "NPA1 " in line:
            instrumented = True
        if m := TRAFFIC.search(line):
            frames, *values = map(int, m.groups())
            if not frames or values[3] > values[2]:
                raise ValueError(f"invalid mirror counters at line {number}")
            host["traffic"].append(dict(line=number, frames=frames, **dict(zip(FIELDS, values))))
        if m := PM4.search(line):
            host["pm4_peak"] = max(host["pm4_peak"] or 0, float(m[1]))
        if m := HITCH.search(line):
            host["hitches"].append(dict(line=number, ms=int(m[1]), pipelines=int(m[2]),
                                        textures=int(m[3]), frame=int(m[4]) if m[4] else None))
        for kind, pattern in (("Shaders translated", SHADERS), ("Graphics pipelines created", PIPELINES)):
            if m := pattern.search(line):
                host["cache"].append(dict(line=number, event=kind, count=int(m[1]), ms=float(m[2])))
        if FAILURE.search(line):
            host["pipeline_errors"].append(number)
    if instrumented:
        stream.seek(0)
        trace = parse(stream)
        return dict(mode="NPA1", trace=trace, summary=summarize(trace), host=host, synthetic=synthetic)
    if host["pm4_peak"] is not None or any(host.values()):
        return dict(mode="Renderer log", host=host, synthetic=synthetic)
    return None


def inventory(root, snapshot=False):
    result = {}
    for path in files(root, {".log", ".npa"}, {"frametoll", "examples", "tests", "generated"}):
        try:
            st = path.stat()
            tail = b""
            if snapshot and st.st_size:
                try:
                    with path.open("rb") as stream:
                        stream.seek(max(0, st.st_size - 128))
                        tail = stream.read(128)
                except OSError:
                    tail = None
            result[path] = (st.st_mtime_ns, st.st_size, (st.st_dev, st.st_ino), tail)
        except OSError:
            continue
    return result


def discover(root, previous, notes):
    candidates = sorted(inventory(root).items(), key=lambda pair: pair[1], reverse=True)
    remaining, checked = BUDGET, 0
    for path, stamp in candidates:
        before = previous.get(stamp[2])
        if (before and before[:2] == stamp[:2]) or not stamp[1]:
            continue
        if checked >= LIMIT or remaining <= 0:
            notes.append("Log search limit reached. Select a file with --log.")
            break
        name = path.relative_to(root).as_posix()
        if before and before[3] is None:
            notes.append(f"Skipped {name} because it was unreadable before launch.")
            continue
        try:
            with path.open("rb") as stream:
                offset = 0
                if before and before[1] <= stamp[1] and before[3]:
                    stream.seek(before[1] - len(before[3]))
                    if stream.read(len(before[3])) == before[3]:
                        offset = before[1]
                size = stamp[1] - offset
                if not size:
                    continue
                if size > min(MAX_LOG, remaining):
                    notes.append(f"{name} exceeds the automatic scan budget.")
                    continue
                remaining -= size
                checked += 1
                stream.seek(offset)
                data = stream.read(size)
            if b"# FrameToll synthetic example" in data:
                continue
            with io.TextIOWrapper(io.BytesIO(data), encoding="utf-8-sig", errors="replace") as text:
                event = inspect_log(text)
            if event:
                if offset:
                    notes.append("Only the appended suffix was inspected. Line numbers start at that offset.")
                return dict(event, log=name, offset=offset)
        except OSError:
            notes.append(f"Could not read {name}.")
        except ValueError as exc:
            notes.append(f"Rejected {name} ({exc}).")
    return None


def check(root, log=None, run=None):
    root = Path(root).resolve()
    if not root.is_dir():
        raise ValueError("check expects a project directory")
    notes, result, status = [], None, None
    if log is not None:
        if not plain(log):
            raise ValueError("--log expects a regular file")
        with log.open(encoding="utf-8-sig", errors="replace") as stream:
            result = inspect_log(stream)
        if not result:
            raise ValueError("no supported renderer events in --log")
        result["log"] = log.name
    elif run is not None:
        if not run:
            raise ValueError("--run needs an executable and must come last")
        before = {v[2]: v for v in inventory(root, snapshot=True).values()}
        program = Path(run[0])
        if not program.is_absolute() and (program.parent != Path(".") or run[0].startswith(".")):
            run = [str(root/program), *run[1:]]
        with tempfile.TemporaryFile() as output:
            status = subprocess.run(run, cwd=root, stdout=output, stderr=subprocess.STDOUT).returncode
            result = discover(root, before, notes)
            if result is None:
                output.seek(0)
                try:
                    with io.TextIOWrapper(output, encoding="utf-8-sig", errors="replace") as text:
                        result = inspect_log(text)
                    if result:
                        result["log"] = "Process output"
                except ValueError as exc:
                    notes.append(f"Rejected process output ({exc}).")
    else:
        result = discover(root, {}, notes)
    stats = dict(read=0, skipped=0)
    sites = list(scan(root, quick=True, stats=stats))
    if not result:
        result = dict(mode="Source only" if sites else "No evidence", synthetic=False)
        notes.append("No supported runtime events found. Traffic, waits and execution counts are unknown.")
    return dict(result, sites=sites, sources=stats, notes=notes, exit_code=status)
