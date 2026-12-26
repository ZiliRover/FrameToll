<h1 align="center"><img src="docs/assets/cover.png" width="100%" alt="FrameToll — Xbox 360 port diagnostics"></h1>

<p align="center"><strong>Find the call path that moved the bytes in your Xbox 360 → PC renderer.</strong></p>

<p align="center">
  <a href="https://github.com/ZiliRover/FrameToll/actions/workflows/verify.yml"><img src="https://github.com/ZiliRover/FrameToll/actions/workflows/verify.yml/badge.svg" alt="Build and test status"></a>
  <a href="https://github.com/ZiliRover/FrameToll/releases/latest"><img src="https://img.shields.io/github/v/release/ZiliRover/FrameToll?color=c5fc50&amp;labelColor=142523" alt="Latest release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-c5fc50?labelColor=142523" alt="MIT license"></a>
  <a href="README.ru.md"><img src="https://img.shields.io/badge/README-Русский-8cd9cf?labelColor=142523" alt="Читать по-русски"></a>
</p>

<p align="center"><a href="#record-npa1-automatically-with-rexglue">ReXGlue</a> · <a href="#check-your-port-in-one-command">Quick start</a> · <a href="docs/integration.md">Connect a renderer</a> · <a href="docs/format.md">NPA1 format</a> · <a href="https://github.com/ZiliRover/FrameToll/releases/latest/download/example-report.html">Download sample report</a></p>

## Record NPA1 automatically with ReXGlue

For **official ReXGlue 0.16.0 on Windows x64 with D3D12**, open a Visual Studio developer terminal and supply your port's executable.

```powershell
uvx https://github.com/ZiliRover/FrameToll/releases/download/v0.3.0/frametoll-0.3.0-py3-none-any.whl rexglue .\build\Port.exe
```

FrameToll fetches the pinned SDK, instruments a private copy and builds a cached D3D12 module. It launches a temporary copy of the runtime. Exit the port normally and open **index.html** for caller paths, the busiest frames, CPU waits, PM4 packets, EDRAM resolves and PSO creation. The same folder contains **capture.npa** and **report.json**.

- First build requires uv, Git, CMake 3.25+, Ninja, Clang 22+, Windows SDK with fxc and Visual Studio C++ tools. Keep `rexgpu-xenos-d3d12.dll` beside the executable.
- The temporary copy is limited to 4 GiB by default and discarded on exit. Use a test profile. External saves and cloud sync remain accessible to the game.

[Setup, counters and supported builds →](docs/rexglue.md) · [Generic adapter →](docs/integration.md)

## Check your port in one command

Open a terminal in your Xbox 360 port checkout. With [uv](https://docs.astral.sh/uv/) available, run

```sh
uvx https://github.com/ZiliRover/FrameToll/releases/download/v0.3.0/frametoll-0.3.0-py3-none-any.whl
```

Open the **index.html** link printed in the terminal. FrameToll searches for a recent compatible log and scans C++ sources without editing or rebuilding your renderer. Each run saves a fresh HTML report and **report.json** under `out/frametoll/`.

| Evidence found | What you get |
| :--- | :--- |
| NPA1 events | Transfers by caller, independent byte checks and CPU waits |
| Supported renderer messages | Available mirror counters, guest-frame hitches, PM4 rates or shader cache timings |
| Source only | Candidate files, lines and symbols to investigate. Execution remains unknown. |

To launch your own build and inspect fresh output after it exits, append `check --run ./build/port.exe` with the correct executable path. To pick a specific log, append `check --log logs/test.log`. [Input selection and limits →](docs/check.md)

For per-caller attribution, use an existing NPA1 log or add the [C++17 header](include/frametoll.hpp) to a build you control. The analyzer runs offline on Python 3.10+ with zero runtime dependencies.

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/assets/traffic.png">
  <img src="docs/assets/traffic.gif" width="100%" alt="Synthetic traversal. Seven 64 KiB vertex copies and one 64 KiB index copy move 512 KiB from the mirror.">
</picture>

## Try the synthetic demo

The synthetic workload runs without a game, console SDK or GPU. Clone the repository and run the analyzer from its root.

```sh
git clone https://github.com/ZiliRover/FrameToll.git
cd FrameToll
python -m frametoll audit examples/traverse.npa --html out/report.html --json out/report.json
```

Open `out/report.html` locally. The JSON contains individual windows and source lines. Choose new output names on the next run to preserve earlier captures.

### Reading the first result

In the **Traverse** phase, seven calls to `FillRegion` account for **448 KiB of 512 KiB** imported from the guest memory mirror. That gives you a specific place to check for stale ranges and redundant fills.

| Call path | Reason | Calls | Imported | Returned |
| :--- | :--- | ---: | ---: | ---: |
| Draw → PrepareVertices → FillRegion | GPU-written data | 7 | **448 KiB** | — |
| Draw → PrepareIndices | Index import | 1 | 64 KiB | — |
| Draw → PrepareIndices | Partial index writeback | 1 | — | 32 KiB |

The 32 KiB of index data already counts toward returns. Adding it again would double-count the transfer. See the [exact events](examples/traverse.npa) and the [producer that emitted them](examples/renderer.cpp).

## Catch a regression

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/assets/comparison.png">
  <img src="docs/assets/comparison.gif" width="100%" alt="Synthetic comparison. At 120 frames per run, four extra 64 KiB fills raise import traffic from 256 KiB to 512 KiB.">
</picture>

```sh
python -m frametoll audit examples/traverse.npa --baseline examples/baseline.npa --strict
```

This example intentionally exits **2**. Four additional vertex fills doubled imports per frame. Use `--threshold 10` to flag increases above 10% instead of the default 20%. New transfer paths also trigger review. Run without `--strict` to keep the results advisory.

## Where to put the probe

Start at the point where a compatibility path actually moves bytes. In this project, *mirror* means the host resource that represents guest memory. A port may keep that resource alongside native vertex, index and texture buffers.

| Xbox 360 port question | Evidence to collect |
| :--- | :--- |
| Why does moving the camera refill vertex buffers? | Import bytes, copy size and caller chain |
| Does a small index edit write back a whole page? | Index returns and largest copy per group |
| Which scenes still need the compatibility renderer? | EDRAM resolve counts and parsed PM4 packets |
| Did a graphics pipeline appear during gameplay? | PSO creation time, vertex and pixel IDs, variant and DXBC or DXIL |
| Did the CPU block on the GPU? | Queue and submission fence waits, including peak frame |

Run `python -m frametoll scan path/to/renderer` to find candidate C++ sites. The scanner uses names, so a match alone cannot establish that a fallback ran. For runtime attribution, instrument your own build or provide an existing NPA1 capture.

<img src="docs/assets/imports.svg" width="100%" alt="Synthetic imports in three 120-frame windows. Idle 0 KiB, Traverse 512 KiB and Effects 128 KiB.">

### Connect your backend

1. Copy [frametoll.hpp](include/frametoll.hpp) into your diagnostic build.
2. Place scopes at callers and record successful transfers at the copy sites.
3. Flush once per measurement window alongside independent byte totals.
4. Compare the same route under the same conditions. Check visual correctness and frame pacing separately.

**[Integration walkthrough →](docs/integration.md)** &nbsp; **[Event format →](docs/format.md)** &nbsp; **[Contributing →](CONTRIBUTING.md)**

## Scope and license

FrameToll is an independent tool for developers working on Xbox 360 ports. It reads local logs and C++ sources. It cannot attach to a retail game, convert an executable or infer GPU execution time from CPU timings. All published example numbers are synthetic.

No game data, proprietary SDK, firmware or console keys are included. This project is unaffiliated with Microsoft or Xbox. [MIT license](LICENSE) · [Release notes](CHANGELOG.md).
