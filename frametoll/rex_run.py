"""Stage an opt-in ReXGlue development run away from the production module."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from .reader import read_trace
from .report import render, table, kib
from .rex_build import DLL, build, digest
from .scan import plain
from .summary import summarize


def verify_version(module):
    if not plain(module):
        raise ValueError(f"Expected {DLL} alongside the executable. Select a ReXGlue 0.16.0 D3D12 build.")
    # Pass paths as data, including quotes and other shell metacharacters.
    command = ("$v=[System.Diagnostics.FileVersionInfo]::GetVersionInfo($env:FT_MODULE);"
               "'{0}.{1}.{2}.{3}' -f $v.FileMajorPart,$v.FileMinorPart,$v.FileBuildPart,$v.FilePrivatePart")
    version = subprocess.check_output(["powershell.exe", "-NoProfile", "-NonInteractive",
                                       "-Command", command], text=True,
                                      env=dict(os.environ, FT_MODULE=str(module))).strip()
    if version != "0.16.0.0":
        raise ValueError(f"Unsupported module version {version}. Expected 0.16.0.0.")


def stage(exe, module, directory, limit):
    root = exe.parent
    if directory.is_relative_to(root):
        raise ValueError("The staging directory must be outside the runtime folder")
    size = 0
    for parent, dirs, names in os.walk(root, onerror=raise_io):
        base = Path(parent)
        dirs[:] = [d for d in dirs if d.lower() not in {".git", "logs", ".vs"}]
        dest = directory/base.relative_to(root)
        dest.mkdir(exist_ok=True)
        for name in dirs:
            if not plain(base/name, directory=True):
                raise ValueError(f"Linked runtime directory is unsupported: {base/name}")
        for name in names:
            source = base/name
            if source == root/DLL:
                continue
            if not plain(source):
                raise ValueError(f"Linked or special runtime file is unsupported: {source}")
            size += source.stat().st_size
            if size > limit:
                raise ValueError("Runtime folder exceeds the staging budget. Use --stage-gib for a larger copy.")
            shutil.copy2(source, dest/name)
    shutil.copy2(module, directory/DLL)


def raise_io(error):
    raise error


def capture(exe, module, args, folder, limit):
    trace_file = folder/"capture.npa"
    if trace_file.exists():
        raise ValueError("Capture path must be new")
    with tempfile.TemporaryDirectory(prefix="frametoll-") as tmp:
        directory = Path(tmp).resolve()
        stage(exe, module, directory, limit)
        print("Running staged build. Exit normally to finish the report.", flush=True)
        child = subprocess.run([str(directory/exe.name), *args], cwd=directory,
                               env=dict(os.environ, FRAMETOLL_NPA1=str(trace_file)))
    if not trace_file.is_file():
        raise ValueError(f"No NPA1 data (exit {child.returncode}). Check D3D12 selection, module loading "
                         "and paths to game data. No previous log was substituted.")
    trace = read_trace(trace_file)
    stats = summarize(trace)
    for index, w in enumerate(trace["windows"], 1):
        if w["pm4"] is None or w["frames"] != 1 or w["end"] != index or w["phase"] != "D3D12":
            raise ValueError(f"Unexpected ReXGlue frame sequence or missing PM4 at frame {index}")
    signals = []
    if child.returncode:
        signals.append(f"Program exited with code {child.returncode}")
    if stats["failed_pipelines"]:
        signals.append("Graphics pipeline creation failed")
    context = ('<section><small>ReXGlue 0.16.0 · D3D12</small><h2>Recorded copy commands</h2>'
               '<p>Upload counts guest pages. Import counts scratch index copies. Return counts '
               'queued memexport and resolve readbacks, including scaled ones. The totals are '
               'checked at command encoding. GPU completion and CPU consumption are not measured. '
               'Only closed frames appear. Arena and ownership counters do not apply to this backend.</p></section>')
    windows = trace["windows"]
    def volume(w):
        return sum(w["bytes"][key] for key in ("upload", "import", "return"))
    def peak(w):
        return max(item["peak_us"] for item in w["waits"].values())
    context += '<section><h2>Frames to inspect</h2>'
    for title, key in (("Most data queued", volume), ("Longest individual CPU waits", peak)):
        top = sorted((w for w in windows if key(w)), key=key, reverse=True)[:10]
        if not top:
            continue
        context += f"<h3>{title}</h3>"
        context += table(["Frame", "Upload KiB", "Import KiB", "Return KiB", "Peak wait (ms)",
                          "Direct", "EDRAM", "PM4", "Log line"],
                         ([w["end"], kib(w["bytes"]["upload"]), kib(w["bytes"]["import"]),
                           kib(w["bytes"]["return"]), peak(w)/1000, w["surfaces"]["direct"],
                           w["surfaces"]["edram"], w["pm4"], w["log_line"]] for w in top))
    context += "<p>Frame numbers start at 1 for this capture. Times are CPU observations.</p></section>"
    page = render(stats, trace, signals, trace["synthetic"], context=context)
    data = dict(summary=stats, findings=signals, **trace, backend="rexglue-0.16.0-d3d12",
                module_sha256=digest(module), exit_code=child.returncode)
    (folder/"report.json").write_text(json.dumps(data, indent=2), encoding="utf8")
    (folder/"index.html").write_text(page, encoding="utf8")
    print(stats["total"]["frames"], "verified frames /", stats["pipelines"], "pipeline events")
    print("Saved", (folder/"index.html").as_uri())
    return int(bool(signals))


def configure(parser):
    parser.add_argument("exe", nargs="?", type=Path, help="port executable next to the D3D12 module")
    parser.add_argument("--sdk", type=Path, help="use an initialized official v0.16.0 checkout offline")
    parser.add_argument("--out", type=Path, default=Path("out/frametoll"))
    parser.add_argument("--cache", type=Path, help="private SDK build directory")
    parser.add_argument("--build-only", action="store_true")
    parser.add_argument("--rebuild", action="store_true")
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--stage-gib", type=int, default=4)


def run(options, args):
    if os.name != "nt":
        raise ValueError("ReXGlue automatic capture currently supports Windows x64 and D3D12")
    if options.stage_gib < 1:
        raise ValueError("--stage-gib must be positive")
    if not options.build_only:
        if not options.exe or not plain(options.exe) or options.exe.suffix.lower() != ".exe":
            raise ValueError("Pass a development executable or --build-only")
        exe = options.exe.resolve()
        verify_version(exe.parent/DLL)
    cache = options.cache or Path(os.environ.get("LOCALAPPDATA", Path.home()))/"FrameToll"/"rex016"
    if not options.build_only and cache.resolve().is_relative_to(exe.parent):
        raise ValueError("Choose a build cache outside the runtime folder")
    module = build(cache.resolve(), options.sdk.resolve() if options.sdk else None,
                   options.jobs, options.rebuild)
    verify_version(module)
    if options.build_only:
        print("Built", module)
        return 0
    options.out.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="rex-", dir=options.out)).resolve()
    print("Capture directory", folder, flush=True)
    return capture(exe, module, args, folder, options.stage_gib*1024**3)
