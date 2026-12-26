"""Build a private, version-specific ReXGlue D3D12 module. Never edit a port or SDK."""
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import tempfile

from . import rex_hooks
from .scan import plain

DLL = "rexgpu-xenos-d3d12.dll"
ORIGIN = "https://github.com/rexglue/rexglue-sdk.git"


def digest(path):
    with path.open("rb") as stream:
        h = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024*1024), b""):
            h.update(chunk)
    return h.hexdigest()


def acquire(dest, sdk, jobs):
    if sdk:
        # Local sources are opt-in. Copy submodule metadata files required by
        # ReXGlue's configure checks, but no parent Git repository or outputs.
        if dest.resolve().is_relative_to(sdk):
            raise ValueError("Choose a cache outside the SDK")
        if not (sdk/"src/gpu/xenos/d3d12/command_processor.cpp").is_file():
            raise ValueError("--sdk requires the official ReXGlue v0.16.0 source tree")
        def exclude(directory, entries):
            base = Path(directory)
            skip = {".git", ".vs", "out", "build", ".cache"} if base == sdk else set()
            if (base/".git").is_dir():
                skip.add(".git")
            for name in set(entries) - skip:
                path = base/name
                if not plain(path, directory=path.is_dir()):
                    raise ValueError(f"Only regular SDK files and directories are supported: {path}")
            return skip
        shutil.copytree(sdk, dest, ignore=exclude, symlinks=True)
    else:
        subprocess.run(["git", "clone", "--depth", "1", "--branch", "v0.16.0",
                        ORIGIN, str(dest)], check=True)
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=dest, text=True).strip()
        if head != rex_hooks.REVISION:
            raise ValueError("Unexpected SDK revision before submodule checkout")
        subprocess.run(["git", "submodule", "update", "--init", "--depth", "1",
                        "--jobs", str(jobs)], cwd=dest, check=True)
    rex_hooks.apply_to_copy(dest)


def build(cache, sdk, jobs, rebuild=False):
    if os.name != "nt":
        raise ValueError("The ReXGlue D3D12 builder requires Windows x64")
    if jobs < 1:
        raise ValueError("--jobs must be positive")
    cache.mkdir(parents=True, exist_ok=True)
    stamp = dict(revision=rex_hooks.REVISION, adapter=digest(Path(rex_hooks.__file__)),
                 builder=digest(Path(__file__)), headers=[digest(p) for p in rex_hooks.headers()])
    # An explicitly supplied tree can have different build flags or dependencies.
    # Do not reuse a build for a different tree, even with matching hook locations.
    manifest = cache/"module.json"
    if not sdk and not rebuild and manifest.is_file():
        data = json.loads(manifest.read_text(encoding="utf8"))
        module = (cache/data["module"]).resolve()
        if (data["stamp"] == stamp and module.is_relative_to(cache) and module.is_file()
                and module.name == DLL and digest(module) == data["sha256"]):
            print("Using cached ReXGlue module", module, flush=True)
            return module
    for tool in ("cmake", "ninja", "clang", "clang++") + (() if sdk else ("git",)):
        if not shutil.which(tool):
            raise ValueError(f"{tool} is required on PATH for a first build")
    version = subprocess.check_output(["clang++", "--version"], text=True).splitlines()[0]
    match = re.search(r"clang version (\d+)", version)
    if not match or int(match[1]) < 22:
        raise ValueError(f"ReXGlue 0.16 requires Clang 22+ on Windows. Found {version}")
    directory = Path(tempfile.mkdtemp(prefix="build-", dir=cache))
    source, binary = directory/"sdk", directory/"obj"
    print("Preparing ReXGlue v0.16.0 in", directory, flush=True)
    acquire(source, sdk, jobs)
    subprocess.run(["cmake", "-S", str(source), "-B", str(binary), "-G", "Ninja",
                    "-DCMAKE_BUILD_TYPE=Release", "-DCMAKE_C_COMPILER=clang",
                    "-DCMAKE_CXX_COMPILER=clang++", "-DREXGLUE_BUILD_TESTS=OFF"], check=True)
    subprocess.run(["cmake", "--build", str(binary), "--parallel", str(jobs),
                    "--target", DLL[:-4]], check=True)
    matches = list((source/"out").rglob(DLL))
    if len(matches) != 1:
        raise ValueError(f"Expected a single {DLL} after compilation")
    module = matches[0]
    if not sdk:
        marker = directory/"module.json"
        marker.write_text(json.dumps(dict(stamp=stamp, module=str(module.relative_to(cache)),
                                          sha256=digest(module)), indent=2), encoding="utf8")
        marker.replace(manifest)
    return module
