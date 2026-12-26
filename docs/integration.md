# Instrument an Xbox 360 renderer port

[Quick start](../README.md) · [Capture format](format.md) · [Example producer](../examples/renderer.cpp)

For stock ReXGlue 0.16.0 D3D12, try the [one-command NPA1 adapter](rexglue.md). For a first report without a rebuild, start with [project check](check.md). The steps below add per-caller transfer accounting to a renderer you can rebuild. The public adapter uses only C++17. The log reader needs no emulator, console SDK or game data. It cannot recover unrecorded copies from an arbitrary debug log.

## 1. Locate the boundary

Run `python -m frametoll scan path/to/renderer --json out/sites.json`. Look first at the commands that actually submit copies. Search results can include declarations, reference renderers and inactive fallbacks. The scanner looks for familiar C++ names in common source extensions and skips common build directories. Aliases, macros and multi-line calls can escape it. Adjust [the patterns](../frametoll/scan.py) to your codebase.

For this tool a *mirror* is the host-side representation of guest memory used by your compatibility path. A native vertex or index buffer is a different resource. Write down which resource is authoritative before and after the copy.

| Place to inspect | Count here | Common mistake |
| --- | --- | --- |
| CPU upload | Actual bytes staged into the mirror | Charging the capacity of a reserved buffer |
| Vertex or index import | Bytes copied from the mirror into a native buffer | Charging a prefix the renderer reused |
| Memexport and writeback | Dirty ranges copied back for a reader | Counting an export as a copy when no copy occurred |
| EDRAM resolves | Operations performed through the fallback | Treating a reservation as a resolve |
| PM4 | Packets actually parsed by the compatibility path | Counting the same packet again during replay |
| Graphics PSO creation | CPU duration of the creation call | Treating background compilation time as a frame stall |
| Fence | Wall time blocked at an actual CPU wait | Timing an entire submission and calling it a GPU wait |

## 2. Record work where it happens

Copy [frametoll.hpp](../include/frametoll.hpp) into your include path. Keep one window on the render thread. Use stable labels that outlive their scopes. Call `copy` only after the backend has accepted a transfer. The sample below illustrates a region filled because another GPU operation wrote it.

```cpp
#include "frametoll.hpp"

void on_fill(frametoll::Window& window, unsigned frame, unsigned submitted_bytes) {
    frametoll::Scope owner(window, "PrepareVertices");
    frametoll::Scope sink(window, "FillRegion");
    window.copy(frametoll::Direction::import_gpu, "gpu-written",
                __LINE__, frame, submitted_bytes);
}
```

In a real port, put the outer scope in the caller and the inner scope beside the transfer. Reserve the reasons `index` and `index-part` for full and partial index returns when direction is `writeback`. The reader counts these as a subset of return bytes.

## 3. Close a window

At a render-thread boundary, read existing backend counters for exactly the same interval. The four totals are upload, import, return and the index portion of return. Collect these independently from the scope hooks. A missing hook should fail reconciliation.

```cpp
#include <iostream>
#include "frametoll.hpp"

void end_traversal(frametoll::Window& w, frametoll::Totals measured,
                   frametoll::Surfaces surfaces, std::uint64_t packets) {
    w.flush(std::cout, "Traverse", 240, 120, measured, surfaces, packets);
}
```

The example covers frames 121 through 240. Close the old window before changing phase. A phase can span several windows. For a new scene, use a distinct marker such as `LoadMarket`, then `MarketIdle`, then `MarketWalk`. Record gaps explicitly when needed. If PM4 counts are unavailable omit the last argument. If you cannot observe surfaces or waits, document that limitation alongside the capture. Their zero values alone cannot prove those paths were inactive.

Use one ordered writer per capture. The sample header aggregates groups in a map and allocates strings. It is intended for diagnostic builds. Keep the same save, camera, scene workload, renderer settings and shader cache policy for A/B runs. Keep a stock build for performance claims.

## 4. Add timing context

Use `window.wait(frametoll::Fence::submission, frame, elapsed_us)` after an actual wait. For a graphics PSO, time just the creation call and write a [PSO record](format.md) to the same ordered stream. Phase labels apply from the point they are emitted. If a PSO arrives before the first flush, emit the phase marker explicitly first. A slow worker may overlap rendering. Check submission dependencies before attributing a hitch to compilation.

## 5. Validate the fix

1. Read the path table and identify the most expensive direction by volume.
2. Check whether a subsequent reader actually needs those bytes. Preserve ownership, dirty ranges and synchronization.
3. Repeat the same route and compare normalized traffic. A new path is worth reviewing even when the total fell.
4. On your own hardware, replay or compare the same frames, including scene changes. Inspect geometry, texture updates and particle effects for stale data.
5. Confirm frame pacing on the stock build. Lower bandwidth alone does not establish faster rendering.

## Build the included producer

```sh
cmake -S examples -B out/build
cmake --build out/build --config Release
ctest --test-dir out/build -C Release --output-on-failure
```

CTest checks the complete output against the checked-in capture. With a single-configuration generator, run `out/build/renderer` to print it. Visual Studio normally puts the executable in `out/build/Release`.

## What can be shared

The analyzer works locally. JSON contains scope names, source line numbers, shader identifiers and phase names. The source scanner emits relative file paths. Review results before sharing. Prefer a short synthetic reproduction with made-up identifiers. Do not attach a commercial game, console SDK, proprietary SDK patch, save or raw crash dump.
