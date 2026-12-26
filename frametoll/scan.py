"""Find likely renderer boundaries for manual instrumentation in a local source tree."""
import re
from pathlib import Path

RULES = {
    "mirror": r"RequestRange|RequestRanges|WriteBack|MakeRegionCurrent|UploadRanges",
    "draw fallback": r"IssueDraw|IssueDrawCommands|IssueCopy",
    "PM4": r"ExecutePacket|ExecutePacketType3|ExecuteIndirectBuffer|ExecutePrimaryBuffer",
    "EDRAM": r"EnsureEdramBacking|CopyResolveFromEdram|LoadFromEDRAM|StoreToEDRAM",
    "memexport": r"CopyMemexportNow|FlushMemexportReadbackCopies|RequestMemexportRanges",
    "PSO": r"CreateGraphicsPipelineState|CreateComputePipelineState|CreateD3D12Pipeline",
    "fence": r"SetEventOnCompletion|CheckSubmissionFence|AwaitAllQueueOperationsCompletion",
    "buffer copy": r"CopyBufferRegion|D3DCopyBufferRegion",
}
PATTERNS = {k:re.compile(r"\b("+v+r")\s*\(") for k,v in RULES.items()}


def scan(root):
    root = Path(root)
    if not root.is_dir():
        raise ValueError("scan expects an existing source directory")
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        if any(p in {".git","build","out",".venv","node_modules"} for p in relative.parts):
            continue
        if path.suffix.lower() not in {".h",".hpp",".cc",".cxx",".cpp",".inl"} or not path.is_file():
            continue
        if path.is_symlink() or not path.resolve().is_relative_to(root.resolve()):
            continue
        code = path.read_text(encoding="utf8", errors="replace")
        code = re.sub(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"', lambda m: " "+"\n"*m[0].count("\n"), code, flags=re.S)
        for line, body in enumerate(code.splitlines(),1):
            if "(" in body:
                for group, pattern in PATTERNS.items():
                    for found in pattern.finditer(body):
                        yield dict(file=relative.as_posix(),line=line,group=group,symbol=found[1])
