"""Roll up transfer paths, then compare like-labelled phases in bytes per frame."""
from collections import defaultdict
from itertools import groupby

from .reader import FIELDS


def _phase(windows):
    frames = sum(w["frames"] for w in windows)
    totals = {k: sum(w["bytes"][k] for w in windows) for k in FIELDS}
    paths = defaultdict(lambda: dict(calls=0, bytes=0, largest=0))
    for w in windows:
        for row in w["copies"]:
            key = row["direction"], row["reason"], row["path"], row["line"]
            item = paths[key]
            item["calls"] += row["calls"]
            item["bytes"] += row["bytes"]
            item["largest"] = max(item["largest"], row["largest"])
    ordered = [dict(direction=d, reason=r, path=p, line=n, **v)
               for (d,r,p,n), v in paths.items()]
    ordered.sort(key=lambda r: -r["bytes"])
    waits = [value for w in windows for value in w["waits"].values()]
    pm4 = sum(w["pm4"] for w in windows) if all(w["pm4"] is not None for w in windows) else None
    return dict(frames=frames, windows=len(windows), bytes=totals, paths=ordered,
                per_frame={k:v/frames for k,v in totals.items()}, pm4=pm4,
                edram=sum(w["surfaces"]["edram"] for w in windows),
                wait_us=sum(x["us"] for x in waits), max_wait_us=max(x["peak_us"] for x in waits))


def summarize(trace):
    windows = trace["windows"]
    grouped = defaultdict(list)
    for w in windows:
        grouped[w["phase"]].append(w)
    return dict(total=_phase(windows), phases={k:_phase(v) for k,v in grouped.items()},
                route=[k for k,_ in groupby(w["phase"] for w in windows)],
                pipelines=len(trace["pipelines"]),
                failed_pipelines=sum(p["failed"] for p in trace["pipelines"]),
                max_pso_us=max((p["us"] for p in trace["pipelines"]), default=None),
                host_pm4_peak_per_frame=trace["host_pm4_peak_per_frame"])


def compare(before, after, threshold=20.0):
    """Return review signals. Compare ratios before rounding for display."""
    if before["route"] != after["route"]:
        raise ValueError("phase sequences differ; compare the same route")
    findings = []
    for name, new in after["phases"].items():
        old = before["phases"][name]
        for k in FIELDS:
            a, b = old["per_frame"][k], new["per_frame"][k]
            if b > a*(1+threshold/100):
                findings.append(f"{name} / {k} rose from {a:.2f} to {b:.2f} B/frame")
        for k in ("pm4", "edram"):
            if k == "pm4" and (new[k] is None) != (old[k] is None):
                raise ValueError("PM4 coverage differs between captures")
            if old[k] == 0 and new[k]:
                findings.append(f"{name} / {k} became active")
        def signatures(phase):
            return {(r["direction"],r["reason"],r["path"]) for r in phase["paths"]}
        for direction, reason, path in sorted(signatures(new)-signatures(old)):
            findings.append(f"{name} / new {direction} path {path} ({reason})")
    return findings
