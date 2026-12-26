"""Generate a single offline HTML file. No scripts or CDNs."""
from html import escape


def table(titles, rows):
    def row(tag, cells):
        return "<tr>"+"".join(f"<{tag}>{escape(str(c))}</{tag}>" for c in cells)+"</tr>"
    return ('<div class="scroll"><table><thead>'+row("th", titles)+"</thead><tbody>"+
            "".join(row("td", cells) for cells in rows)+"</tbody></table></div>")


def kib(value):
    return f"{value / 1024:,.3f}".rstrip("0").rstrip(".")


HEADER = '''<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>FrameToll / Xbox 360 renderer report</title>
<style>
:root{color-scheme:dark;--green:#c1fc5c;--rule:#344843;--sub:#b0c2b7}
*{box-sizing:border-box}body{background:#0a1616;color:#f5f5e9;margin:0;
font:16px/1.55 system-ui,sans-serif;font-variant-numeric:tabular-nums}
main{width:min(1140px,91%);margin:4rem auto}header,section{border-top:1px solid var(--rule);padding:1.5rem 0}
header{border-top:4px solid var(--green)}
h1{font-size:clamp(3rem,8vw,6rem);line-height:1;margin:.6rem 0;letter-spacing:-.07em}
h2{font-size:1.65rem;margin:.35rem 0 1rem;letter-spacing:-.04em}
small,th{font:600 12px ui-monospace,monospace;letter-spacing:.08em;text-transform:uppercase}
small,strong,summary{color:var(--green)}p{color:var(--sub);max-width:76ch}
.scroll{overflow:auto}table{border-collapse:collapse;width:100%;white-space:nowrap}
th,td{padding:.7rem .6rem;text-align:right;border-bottom:1px solid var(--rule)}
th{color:var(--sub)}td:first-child,th:first-child{text-align:left;padding-left:0}
tbody tr:hover{background:#172e28}summary{cursor:pointer;padding:1rem 0}
.strip{display:flex;gap:1rem;flex-wrap:wrap;padding:1rem 0}.strip div{flex:1;min-width:135px}
b{display:block;font-size:clamp(1.4rem,3vw,2.1rem);letter-spacing:-.045em}
.bar{width:100%;height:13px;background:#1c322f;margin:.3rem 0 .95rem}
.bar i{display:block;height:100%;background:var(--green)}
li{padding:.3rem;overflow-wrap:anywhere}a{color:inherit}h3{overflow-wrap:anywhere}
</style><main><header><small>Xbox 360 → PC &nbsp; / &nbsp; Render diagnostics</small><h1>FrameToll</h1>'''


def render(summary, trace, findings, demo=False, *, context=""):
    total = summary["total"]
    phases = summary["phases"]
    page = [HEADER]
    label = "Synthetic example" if demo else "Local capture"
    page.append(f'<p>{label} · {total["frames"]:,} frames · {total["windows"]:,} verified windows</p>')
    page.append('<div class="strip">')
    for title, value in (("Upload",kib(total["bytes"]["upload"])+" KiB"),
                         ("Import",kib(total["bytes"]["import"])+" KiB"),
                         ("Return",kib(total["bytes"]["return"])+" KiB"),
                         ("Peak CPU wait",f'{total["max_wait_us"]/1000:g} ms')):
        page.append(f"<div><small>{title}</small><b>{value}</b></div>")
    page.append("</div></header>")
    if context:
        page.append(context)
    if findings:
        page.append("<section><h2>Review signals</h2><ul>"+ "".join(
            f"<li>{escape(x)}</li>" for x in findings)+"</ul></section>")
    page.append('<section><small>01 / Memory mirror</small><h2>Imports by phase</h2>')
    peak = max(p["bytes"]["import"] for p in phases.values())
    for name,p in phases.items():
        size = p["bytes"]["import"]
        page.append(f'{escape(name)} &nbsp; <strong>{kib(size)} KiB</strong>'
                    f'<div class="bar" aria-hidden="true"><i style="width:{100*size/(peak or 1):.4f}%"></i></div>')
    page.append(table(["Phase","Frames","Upload KiB","Import KiB","Import B/frame","Return KiB","Index KiB"],
        ([k,p["frames"],kib(p["bytes"]["upload"]),kib(p["bytes"]["import"]),f'{p["per_frame"]["import"]:,.2f}',
          kib(p["bytes"]["return"]),kib(p["bytes"]["indices"])] for k,p in phases.items())))
    page.append("<p>Index writebacks are included in returns. An unmarked window has no explicit phase.</p></section>")
    page.append('<section><small>02 / Attribution</small><h2>Where the bytes moved</h2>')
    for name,p in sorted(phases.items(),key=lambda item: -item[1]["bytes"]["import"]):
        if not p["paths"]:
            continue
        page.append(f'<h3>{escape(name)}</h3>')
        page.append(table(["Caller → copy site","Direction","Reason","Line","Calls","Total KiB","Largest KiB"],
            ([" → ".join(reversed(r["path"].split("<"))),r["direction"],r["reason"],r["line"] or "—",
              r["calls"],kib(r["bytes"]),kib(r["largest"])] for r in p["paths"])))
    page.append('</section><section><small>03 / Compatibility</small><h2>EDRAM, PM4 and CPU waits</h2>')
    page.append(table(["Phase","EDRAM resolves","PM4 packets","Wait sum, ms","Peak wait, ms"],
        ([k,p["edram"],p["pm4"] if p["pm4"] is not None else "unreported",
          p["wait_us"]/1000,p["max_wait_us"]/1000] for k,p in phases.items())))
    if summary["host_pm4_peak_per_frame"] is not None:
        page.append(f'<p>Host-reported peak PM4 packets per frame · {summary["host_pm4_peak_per_frame"]:g}</p>')
    page.append('</section><section><small>04 / Graphics pipeline</small><h2>PSO creation</h2>')
    if trace["pipelines"]:
        page.append(f'<p>{summary["pipelines"]:,} reported calls · {summary["failed_pipelines"]} failed. '
                    'The longest 20 CPU calls appear below. Worker time can overlap rendering.</p>')
        page.append(table(["Phase","CPU ms","Vertex ID","Pixel ID","Variant","Format","Failed","Log line"],
            ([p["phase"],p["us"]/1000,p["vs"],p["ps"],p["variant"] or "—",p["format"] or "—",
              p["failed"],p["log_line"]] for p in sorted(trace["pipelines"],key=lambda p:-p["us"])[:20])))
    else:
        page.append("<p>No PSO records in this capture.</p>")
    page.append("</section><footer>FrameToll · Local report · Values describe instrumented events only</footer></main></html>")
    return "\n".join(page)
