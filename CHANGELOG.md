# Changelog

## 0.3.0

- Add automatic NPA1 instrumentation for the official Windows x64 ReXGlue 0.16.0 D3D12 driver.
- Build and cache a pinned SDK module, stage the runtime separately and validate each closed frame.
- Attribute uploads, scratch index copies and queued readbacks. Reconcile bytes at the deferred command encoder.
- Rank individual frames and report queue waits, PM4, EDRAM and pipeline creation.

## 0.2.0

- Run FrameToll from a project directory to get a local HTML report and JSON without modifying the renderer.
- Discover existing NPA1 captures and selected renderer log counters automatically. Keep source-only results separate.
- Launch a developer-specified build with `check --run` and look for fresh log output or console events.
- Include Vulkan copy, fence and pipeline sites alongside D3D12 and Xbox 360 compatibility paths.

## 0.1.0

First public release for Xbox 360 renderer port developers.

- Record scoped memory transfers and fence waits with a C++17 header.
- Validate NPA1 logs against independent byte counts and inspect EDRAM, PM4 and graphics pipeline events.
- Compare repeated routes in bytes per frame, with an optional strict exit code for CI.
- Find likely C++ instrumentation sites and export offline HTML and JSON reports.
- Reproduce the walkthrough with the included synthetic renderer, baseline and candidate traces.
