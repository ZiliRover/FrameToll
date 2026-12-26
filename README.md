<h1 align="center"><img src="docs/assets/cover.png" width="100%" alt="FrameToll — Xbox 360 port diagnostics"></h1>

<p align="center"><strong>Find the call path that moved the bytes in your Xbox 360 → PC renderer.</strong></p>

<p align="center">
  <a href="https://github.com/ZiliRover/FrameToll/actions/workflows/verify.yml"><img src="https://github.com/ZiliRover/FrameToll/actions/workflows/verify.yml/badge.svg" alt="Build and test status"></a>
  <a href="https://github.com/ZiliRover/FrameToll/releases/latest"><img src="https://img.shields.io/github/v/release/ZiliRover/FrameToll?color=c5fc50&amp;labelColor=142523" alt="Latest release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-c5fc50?labelColor=142523" alt="MIT license"></a>
  <a href="README.ru.md"><img src="https://img.shields.io/badge/README-Русский-8cd9cf?labelColor=142523" alt="Читать по-русски"></a>
</p>

<p align="center"><a href="#try-it">Quick start</a> · <a href="docs/integration.md">Connect a renderer</a> · <a href="docs/format.md">NPA1 format</a> · <a href="https://github.com/ZiliRover/FrameToll/releases/latest/download/example-report.html">Download sample report</a></p>

Your port draws from native GPU buffers. Why is it still copying whole regions of guest memory every time the camera moves?

FrameToll groups transfers by **caller, reason and phase**, then checks the sum against independent counters from your backend. The offline reader runs on Python 3.10+ with zero runtime dependencies. A single [C++17 header](include/frametoll.hpp) records the path inside a renderer you can rebuild.

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/assets/traffic.png">
  <img src="docs/assets/traffic.gif" width="100%" alt="Synthetic traversal. Seven 64 KiB vertex copies and one 64 KiB index copy move 512 KiB from the mirror.">
</picture>

## Try it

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

FrameToll is an independent tool for developers working on Xbox 360 ports. It reads instrumented logs. It cannot attach to a retail game, convert an executable or infer GPU execution time from CPU timings. All published example numbers are synthetic.

No game data, proprietary SDK, firmware or console keys are included. This project is unaffiliated with Microsoft or Xbox. [MIT license](LICENSE) · [Release notes](CHANGELOG.md).
