# Automatic NPA1 capture for ReXGlue

FrameToll builds an instrumented copy of the official **ReXGlue v0.16.0 Windows x64 D3D12** driver. It launches your executable from a temporary runtime directory and produces a frame-by-frame report. You do not need to edit C++ files or rebuild your game.

## Launch

Use a trusted development build. Open an x64 Visual Studio developer terminal in your project. Replace the executable path below with your own.

```powershell
uvx https://github.com/ZiliRover/FrameToll/releases/download/v0.3.0/frametoll-0.3.0-py3-none-any.whl rexglue .\build\Port.exe
```

| Before the first run | What to check |
| :--- | :--- |
| Host | Windows x64, Windows SDK with `fxc.exe`, Visual Studio C++ build tools |
| Tools on PATH | [uv](https://docs.astral.sh/uv/), Git, CMake 3.25+, Ninja, Clang and Clang++ 22 or newer |
| Runtime | The actual executable and `rexgpu-xenos-d3d12.dll` version 0.16.0.0 in the same folder, with its normal dependencies |
| Data | Configure this build to use D3D12. Use absolute paths to external data and a disposable save profile. |
| First build | Internet access to GitHub for the package, SDK and submodules, plus disk space for source, build and staging copies |

Let the port render the route of interest. Exit normally and open the printed **index.html** file link. The first run includes a full GPU module build. Later runs verify and reuse the cached module. If FrameToll is already installed, use `frametoll rexglue .\build\Port.exe`.

### Files and isolation

1. Check the original driver's file version. The automatic build fetches [ReXGlue v0.16.0](https://github.com/rexglue/rexglue-sdk/tree/f46d2b821c3339c5c00bf5f486ef08365a8a5042) and its pinned submodules. FrameToll verifies the commit and eight source digests before adding probes. Unsupported source layouts stop the build.
2. Build only the D3D12 module and its dependencies under `%LOCALAPPDATA%\FrameToll\rex016`. Keep the cache outside the executable directory. Rebuild after toolchain changes.
3. Copy the executable folder, excluding `.git`, `.vs`, `logs` and the original driver. Install the diagnostic driver into that temporary copy. The staging limit defaults to 4 GiB. Links and junctions are refused.
4. Launch the staged executable with that folder as its working directory. Only the child receives the new capture path. The temporary runtime is removed after exit. **Saves inside the temporary copy are discarded.** The program still has its ordinary access to saves, configuration, networks and cloud sync outside that copy. A separate process launched by a launcher can outlive the capture.
5. Validate the new trace. Missing events, inconsistent byte totals and gaps between frame numbers are errors. An old log or static scan cannot substitute for a failed live capture.

A new `out/frametoll/rex-*/` folder contains `capture.npa`, `index.html` and `report.json` after a successful run. On failure the raw capture may be incomplete. FrameToll retains it for troubleshooting. The report includes a module SHA-256, exit status and the busiest frames by traffic and individual CPU wait. Review event metadata before sharing.

## What gets counted

| Signal | Measurement |
| :--- | :--- |
| Upload | Bytes copied from guest pages to D3D12 upload storage |
| Import | Shared-memory index bytes copied into a scratch index buffer |
| Return | Queued memexport and resolve readbacks, including scaled resolves |
| Independent check | Bytes recorded separately inside the deferred copy command encoder, split by direction |
| PM4 | Entries into the packet decoder, including nested packets and padding |
| EDRAM | Completed copy paths classified by direct or EDRAM resolve branch |
| Fences | CPU time inside the actual queue and submission waits |
| PSO | CPU creation time, VS/PS identifiers and failure bit, including the separate stencil path |

One window closes per completed SDK frame. Frame numbering starts at one. Caller paths contain instrumented scopes only. Index scratch copies are imports. The stock driver has no separate index writeback lane or native vertex arena. Unused arena and ownership fields are zero placeholders. The counters cover the listed copy sites, not every GPU transfer. They describe encoded work and cannot establish GPU completion, CPU consumption, frame time or a performance gain. Profiling adds overhead. Compare matching builds and routes.

## Options

With the package installed, these examples use the same entry point.

```powershell
frametoll rexglue --build-only
frametoll rexglue .\build\Port.exe --jobs 4 --out D:\captures
frametoll rexglue .\build\Port.exe --stage-gib 12 -- --your-port-option
frametoll rexglue .\build\Port.exe --sdk D:\src\rexglue-sdk
```

- `--` forwards the remaining arguments as individual arguments. Substitute your own program's switches.
- `--build-only` prepares the module without starting a game. `--jobs` defaults to two.
- `--cache` sets a trusted build location. `--rebuild` creates a fresh build there. Old builds are left alone.
- `--sdk` copies a trusted local v0.16.0 tree with initialized submodules instead of fetching. Its build scripts run locally. This path builds afresh and never populates the automatic cache.
- A nonzero child exit or graphics pipeline failure returns 1 even when a valid partial session is available. The full trace must still validate.

For other revisions, Vulkan, custom renderer forks or embedded modules, use [project check](check.md) or [the generic C++ adapter](integration.md). Matching version metadata alone cannot prove ABI compatibility with a modified SDK. This package contains the adapter only. SDK sources and binaries retain their [upstream license](https://github.com/rexglue/rexglue-sdk/blob/f46d2b821c3339c5c00bf5f486ef08365a8a5042/LICENSE).
