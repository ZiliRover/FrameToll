"""Present the runtime evidence separately from possible source sites."""
from collections import defaultdict
from html import escape

from .report import HEADER, kib, render, table

GUIDE = {
    "mirror": "Compare requested ranges with dirty pages. Check whether unchanged ranges are uploaded again.",
    "draw fallback": "Count the reasons draws leave the native path before changing the backend.",
    "PM4": "Separate primary command parsing from indirect buffers and report packets per frame.",
    "EDRAM": "Check resolve and tile ownership before reusing a render target.",
    "memexport": "Separate GPU writes from CPU readback and check which ranges need synchronization.",
    "PSO": "Compare cold and warm runs. Time creation separately from cache lookup.",
    "fence": "Measure CPU wait duration and identify the submission being awaited.",
    "buffer copy": "Count transferred bytes at successful copies and tag their caller.",
}


def locations(data):
    groups = defaultdict(list)
    for item in data["sites"]:
        groups[item["group"]].append(item)
    stats = data["sources"]
    yield '<section><small>Source map / Static candidates</small><h2>Where to look</h2>'
    yield (f'<p>{stats["read"]:,} source files read · {stats["skipped"]:,} skipped by size or read error. '
           'Name matches include declarations and inactive paths. Counts show matches in the source, '
           'never calls per frame.</p>')
    if not groups:
        yield '<p>No known sites found. Check that the renderer or SDK sources are present.</p>'
    for name in GUIDE:
        if name not in groups:
            continue
        rows = groups[name]
        yield f'<details><summary>{name} · {len(rows)} matches</summary><p>{GUIDE[name]}</p>'
        yield table(["Relative file", "Line", "Symbol"],
                    ([s["file"], s["line"], s["symbol"]] for s in rows))
        yield '</details>'
    yield '</section>'


def counters(host, detailed):
    traffic, hitches = host["traffic"], host["hitches"]
    if not detailed:
        if traffic:
            yield '<section><small>Host counters / Reported windows</small><h2>Mirror traffic</h2>'
            yield ('<p>Only windows printed by the renderer are included. No caller attribution or '
                   'independent byte verification is available.</p>')
            peak = max(t["import"] for t in traffic)
            for field in ("upload", "import", "return"):
                amount = sum(t[field] for t in traffic)
                yield f'<strong>{field.title()}</strong> · {kib(amount)} KiB &nbsp; '
            yield '<h3>Largest imports</h3>'
            for t in sorted(traffic, key=lambda item: -item["import"])[:5]:
                yield (f'Line {t["line"]} · {t["frames"]} frames · {kib(t["import"])} KiB'
                       f'<div class="bar"><i style="width:{100*t["import"]/(peak or 1):.2f}%"></i></div>')
            yield '<details><summary>All reported windows</summary>'
            yield table(["Line", "Frames", "Upload B", "Import B", "Return B", "Of which index B"],
                        ([t[k] for k in ("line", "frames", "upload", "import", "return", "indices")] for t in traffic))
            yield '</details></section>'
        else:
            yield '<p>Memory transfer volume is unknown. This log has no mirror counters.</p>'
        if host["pm4_peak"] is not None:
            yield f'<p>Reported peak PM4 packets per frame · {host["pm4_peak"]:g}</p>'
    if hitches:
        yield '<section><small>Guest timing</small><h2>Longest reported frames</h2>'
        yield (f'<p>{len(hitches)} hitches logged. The table shows up to 20. Pipeline creation and texture '
               'loads can occur during a hitch without causing it.</p>')
        yield table(["Log line", "Frame", "Time (ms)", "New pipelines", "Texture loads"],
                    ([h["line"], h["frame"] if h["frame"] is not None else "—", h["ms"], h["pipelines"], h["textures"]]
                     for h in sorted(hitches, key=lambda item: -item["ms"])[:20]))
        yield '</section>'
    if host["cache"] or host["pipeline_errors"]:
        yield '<section><small>Renderer log</small><h2>Shader and pipeline cache</h2>'
        if host["cache"]:
            yield table(["Event", "Count", "Time (ms)", "Log line"],
                        ([c["event"], c["count"], c["ms"], c["line"]] for c in host["cache"]))
        if host["pipeline_errors"]:
            yield '<p>Graphics pipeline creation failed on lines ' + ', '.join(map(str, host["pipeline_errors"])) + '</p>'
        yield '</section>'


def overview(data):
    detailed = "trace" in data
    label = "Synthetic example · " if data["synthetic"] else ""
    parts = [f'<section><small>Project check / {label}{data["mode"]}</small>']
    if "log" in data:
        parts.append(f'<p>Selected input · {escape(data["log"])}</p>')
    if data["exit_code"] is not None:
        parts.append(f'<p>Launched program exit code · {data["exit_code"]}</p>')
    for note in data["notes"]:
        parts.append(f'<p>{escape(note)}</p>')
    parts.append('</section>')
    if "host" in data:
        parts.extend(counters(data["host"], detailed))
    parts.extend(locations(data))
    content = "\n".join(parts)
    if detailed:
        signals = ["Graphics pipeline creation failed"] if data["summary"]["failed_pipelines"] else []
        return render(data["summary"], data["trace"], signals, data["synthetic"], context=content)
    return HEADER + '</header>' + content + '<footer>FrameToll · Local project check</footer></main></html>'
