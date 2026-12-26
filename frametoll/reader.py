"""Read NPA1 events embedded in a single renderer log, without retaining raw log text."""
from __future__ import annotations

import re
from pathlib import Path

TRAFFIC = re.compile(r"mirror traffic over (\d+) frames: (\d+) bytes uploaded, "
                     r"(\d+) to arena, (\d+) from arena \((\d+) index\)")
LABEL = re.compile(r"[A-Za-z_][A-Za-z0-9_.:-]{0,95}")
HEX = re.compile(r"[a-fA-F0-9]{1,16}")
SURFACES = ("resolves", "direct", "edram", "from_texture", "uncovered", "needed", "no_owner")
FIELDS = ("upload", "import", "return", "indices")
DIRECTIONS = {"cpu": "upload", "in": "import", "out": "return"}


def _numbers(fields, count):
    if len(fields) != count or any(not re.fullmatch(r"[0-9]{1,20}", x) for x in fields):
        raise ValueError(f"expected {count} unsigned integers")
    return [int(x) for x in fields]


def _copy(args, w):
    if len(args) != 10 or args[0] not in DIRECTIONS:
        raise ValueError("invalid transfer")
    direction, reason, chain = args[:3]
    if not LABEL.fullmatch(reason) or not all(LABEL.fullmatch(f) for f in chain.split("<")):
        raise ValueError("invalid reason or scope name")
    if not HEX.fullmatch(args[-1]):
        raise ValueError("invalid address")
    source, calls, size, first, last, largest = _numbers(args[3:-1], 6)
    if not calls or not (0 < largest <= size <= largest*calls) or first > last:
        raise ValueError("inconsistent transfer counts")
    key = direction, reason, chain, source
    if key in w["_seen"]:
        raise ValueError("duplicate transfer group")
    w["_seen"].add(key)
    metric = DIRECTIONS[direction]
    w["bytes"][metric] += size
    if metric == "return" and reason in ("index", "index-part"):
        w["bytes"]["indices"] += size
    # Discard guest addresses. Grouping depends on the call path, never the address.
    w["copies"].append(dict(direction=metric, reason=reason, path=chain, line=source,
                            calls=calls, bytes=size, first=first, last=last, largest=largest))


def _finish(w, args):
    frames, *surfaces = _numbers(args, 8)
    if frames != w["frames"] or w["groups"] != len(w["copies"]) or len(w["waits"]) != 2:
        raise ValueError("incomplete window or frame count mismatch")
    # Legacy hosts omit the mirror line only on zero-traffic windows.
    if w["check"] is None and w.pop("_compact") and not w["copies"]:
        w["check"] = [0]*4
        w["implicit_zero"] = True
    if w["check"] != [w["bytes"][key] for key in FIELDS]:
        raise ValueError("missing or inconsistent independent byte totals")
    w["surfaces"] = dict(zip(SURFACES, surfaces))
    for internal in ("_compact", "_seen", "check"):
        w.pop(internal, None)


def _pso(args, line, phase):
    if len(args) not in (4, 6) or args[3] not in ("0", "1"):
        raise ValueError("invalid pipeline event")
    if not all(HEX.fullmatch(x) for x in args[1:3]):
        raise ValueError("invalid pipeline identifier")
    if len(args) == 6 and (not HEX.fullmatch(args[4]) or args[5] not in ("DXIL", "DXBC")):
        raise ValueError("invalid pipeline variant")
    return dict(us=_numbers(args[:1], 1)[0], vs=args[1], ps=args[2], failed=int(args[3]),
                variant=args[4] if len(args)==6 else None, format=args[5] if len(args)==6 else None,
                log_line=line, phase=phase)


def parse(lines):
    windows, pipelines = [], []
    synthetic = False
    current, phase, pm4_peak = None, "unmarked", None
    for number, raw in enumerate(lines, 1):
        try:
            if raw.strip() == "# FrameToll synthetic example":
                synthetic = True
                continue
            if "NPA1 " in raw:
                fields = raw.split("NPA1 ", 1)[1].split()
                if not fields:
                    raise ValueError("empty NPA1 record")
                event, *args = fields
            elif current and "mirror traffic over " in raw:
                match = TRAFFIC.fullmatch(raw[raw.index("mirror traffic over "):].strip())
                if not match or int(match[1]) != current["frames"]:
                    raise ValueError("bad mirror traffic report")
                event, args = "check", match.groups()[1:]
            elif current and "native compact memory:" in raw:
                current["_compact"] = True
                continue
            else:
                m = re.search(r"native records PM4, per frame: packets parsed (\d+(?:\.\d+)?)", raw)
                if m:
                    pm4_peak = max(pm4_peak or 0, float(m[1]))
                continue

            if event == "pso":
                pipelines.append(_pso(args, number, phase))
            elif event == "phase":
                if current or len(args) != 1 or not LABEL.fullmatch(args[0]):
                    raise ValueError("phase must be one label between windows")
                phase = args[0]
            elif event == "window":
                end, frames, groups = _numbers(args, 3)
                if current or not frames or end < frames or (windows and end <= windows[-1]["end"]):
                    raise ValueError("unclosed or unordered window")
                current = dict(phase=phase, end=end, frames=frames, groups=groups, log_line=number,
                               copies=[], waits={}, bytes=dict.fromkeys(FIELDS, 0), check=None,
                               pm4=None, _seen=set(), _compact=False)
            elif current is None:
                raise ValueError(f"{event} outside a window")
            elif event == "copy":
                _copy(args, current)
            elif event == "wait":
                channel, calls, us, peak, frame = _numbers(args, 5)
                if channel not in (0, 1) or not peak <= us <= calls*peak:
                    raise ValueError("invalid fence wait")
                key = ("queue", "submission")[channel]
                if key in current["waits"]:
                    raise ValueError("duplicate fence channel")
                current["waits"][key] = dict(count=calls, us=us, peak_us=peak, frame=frame)
            elif event == "check":
                if current["check"] is not None:
                    raise ValueError("duplicate byte totals")
                current["check"] = _numbers(args, 4)
            elif event == "pm4":
                if current["pm4"] is not None:
                    raise ValueError("duplicate PM4 record")
                current["pm4"] = _numbers(args, 1)[0]
            elif event == "surfaces":
                _finish(current, args)
                windows.append(current)
                current = None
            else:
                raise ValueError(f"unknown event {event}")
        except ValueError as exc:
            raise ValueError(f"line {number}: {exc}") from exc

    if current:
        raise ValueError(f"truncated window starting on line {current['log_line']}")
    if not windows:
        raise ValueError("no NPA1 windows found")
    return dict(windows=windows, pipelines=pipelines, host_pm4_peak_per_frame=pm4_peak,
                synthetic=synthetic)


def read_trace(path):
    """Read one UTF-8 log. No SDK, process access or GPU is required."""
    with Path(path).open(encoding="utf-8-sig", errors="replace") as stream:
        return parse(stream)
