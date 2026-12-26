"""Find likely renderer boundaries in a local source tree."""
import os
import re
import stat
from pathlib import Path

RULES = {
    "mirror": r"RequestRange|RequestRanges|WriteBack|MakeRegionCurrent|UploadRanges",
    "draw fallback": r"IssueDraw|IssueDrawCommands|IssueCopy",
    "PM4": r"ExecutePacket|ExecutePacketType3|ExecuteIndirectBuffer|ExecutePrimaryBuffer",
    "EDRAM": r"EnsureEdramBacking|CopyResolveFromEdram|LoadFromEDRAM|StoreToEDRAM",
    "memexport": r"CopyMemexportNow|FlushMemexportReadbackCopies|RequestMemexportRanges",
    "PSO": r"CreateGraphicsPipelineState|CreateComputePipelineState|CreateD3D12Pipeline|vkCreateGraphicsPipelines|vkCreateComputePipelines",
    "fence": r"SetEventOnCompletion|CheckSubmissionFence|AwaitAllQueueOperationsCompletion|vkWaitForFences",
    "buffer copy": r"CopyBufferRegion|D3DCopyBufferRegion|vkCmdCopyBuffer|vkCmdCopyBuffer2",
}
PATTERNS = {k: re.compile(r"\b("+v+r")\s*\(") for k, v in RULES.items()}
SOURCE = {".h", ".hpp", ".cc", ".cxx", ".cpp", ".inl"}
SKIP = {".git", ".venv", "node_modules", ".cache", "__pycache__", ".vs", "cmakefiles"}


def plain(path, directory=False):
    """Skip links, Windows junctions and special files such as named pipes."""
    try:
        info = path.lstat()
    except OSError:
        return False
    if getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        return False
    return (stat.S_ISDIR if directory else stat.S_ISREG)(info.st_mode)


def files(root, suffixes, exclude=()):
    for parent, dirs, names in os.walk(root):
        base = Path(parent)
        # Ports often keep renderer SDKs under thirdparty. Keep those roots,
        # but prune unrelated vendored dependencies inside a known SDK.
        if "generated" in exclude and base.name.lower() in {"rexglue-sdk", "xenia", "xenia-canary"}:
            dirs[:] = [d for d in dirs if d.lower() not in {"thirdparty", "third_party"}]
        dirs[:] = sorted(d for d in dirs if d.lower() not in SKIP and
                         d.lower() not in exclude and plain(base/d, directory=True))
        for name in sorted(names):
            path = base/name
            if path.suffix.lower() in suffixes and plain(path):
                yield path


def scan(root, *, quick=False, stats=None):
    root = Path(root)
    if not root.is_dir():
        raise ValueError("scan expects an existing source directory")
    if stats is None:
        stats = {"read": 0, "skipped": 0}
    skip = {"build", "out"}
    if quick:
        skip.update({"generated", "dist", "assets", "shaders", "tests", "examples"})
    for path in files(root, SOURCE, skip):
        try:
            if quick and path.stat().st_size > 4 * 1024**2:
                stats["skipped"] += 1
                continue
            code = path.read_text(encoding="utf8", errors="replace")
        except OSError:
            if not quick:
                raise
            stats["skipped"] += 1
            continue
        if quick:
            stats["read"] += 1
        if not any(token in code for rule in RULES.values() for token in rule.split("|")):
            continue
        code = re.sub(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"', lambda m: " "+"\n"*m[0].count("\n"), code, flags=re.S)
        for line, body in enumerate(code.splitlines(), 1):
            if "(" in body:
                for group, pattern in PATTERNS.items():
                    for found in pattern.finditer(body):
                        yield dict(file=path.relative_to(root).as_posix(), line=line,
                                   group=group, symbol=found[1])
