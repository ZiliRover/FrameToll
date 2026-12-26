# Check an Xbox 360 port without rebuilding

For automatic instrumentation on Windows, see [ReXGlue D3D12 capture](rexglue.md). For a read-only check, open a terminal in the port checkout. If [uv](https://docs.astral.sh/uv/) is available, this downloads a pinned release and runs it in an isolated environment.

```sh
uvx https://github.com/ZiliRover/FrameToll/releases/download/v0.3.0/frametoll-0.3.0-py3-none-any.whl
```

With the wheel installed, the equivalent command is `frametoll`. From the FrameToll source checkout use `python -m frametoll check path/to/port`. The interpreter must be Python 3.10 or newer. The analyzer works offline once available.

Open the printed file link. Every run creates a fresh `out/frametoll/check-*/index.html` and `report.json` under the project. Pass `check --out path/to/reports` to place them elsewhere. Review filenames, scope labels, line numbers and shader IDs before sharing reports. FrameToll sends no telemetry and makes no source or configuration edits.

## Choose the input

| What you have | Command after installation | What happens |
| --- | --- | --- |
| Checkout with existing logs | `frametoll` | Search for a recent recognized log and scan C++ sources. |
| A specific log, including a demo | `frametoll check --log logs/test.log` | Read exactly this file, with no automatic fallback. |
| A runnable development build | `frametoll check --run ./build/port --windowed` | Run the given command in the project directory. Examine changed files after it exits, then use console output if no recognized file was found. |
| A separate SDK tree | `frametoll check path/to/sdk --log logs/test.log` | Combine that source tree with the specified log. Relative log and output paths use the terminal's working directory. |

Put `--run` last. Replace the example executable and arguments with your own. Only use it with a trusted build. The program can write its usual saves and logs. FrameToll waits for the supplied process, so use the actual executable if a launcher exits immediately. Console output is redirected to a temporary file. No executable is selected automatically.

## What the report proves

- **NPA1** uses the same validation as `audit`. Host totals that verify transfer events are never added again. A malformed capture is rejected, even if it contains usable host lines.
- **Renderer log** recognizes RexGlue-style shader translation and graphics pipeline creation from storage, graphics pipeline failure messages, and optional host counters for mirror traffic, PM4 packet rates and guest-frame hitches. These messages vary by fork and logging level. Only printed windows count. A hitch row alone cannot identify its cause.
- **Source only** lists candidate files, lines and symbols with suggested checks. D3D12, Vulkan, PM4, EDRAM and guest-memory names may match declarations or inactive code. No measurements are inferred from source text.
- **No evidence** means the search found neither recognized events nor matching source sites. Check the SDK checkout and log location. For exact caller chains on a build that never logs them, see [instrumentation](integration.md).

## Selection and limits

Automatic mode picks one recognized `.log` or `.npa` by newest modification time. It checks up to 48 readable candidates, 128 MiB per file and 256 MiB total. It skips sample markers, test and example folders, generated sources and common tool directories. Use `--log` to bypass discovery limits. Logs are UTF-8. The scanner skips links, common build and generated source folders, nested third-party dependencies of recognized SDKs and C++ files larger than 4 MiB. Run `frametoll scan path/to/source` for a broader source pass.

For `--run`, a snapshot tracks file identity, size, modification time and up to 128 trailing bytes. If the previous tail still matches, only appended data is parsed. The JSON offset is in bytes and line numbers are relative to that suffix. This heuristic cannot distinguish every overwrite or isolate simultaneous writers. Run one build at a time and use a fresh log per session where possible. Logs and console streams are never merged.

Exit code 0 means the check found usable evidence, including source candidates alone. Exit code 1 indicates no evidence, rejected input, a reported graphics pipeline failure, an unsuccessful child process or an I/O error. Check the mode before using results as a runtime gate. Use [audit](../README.md#catch-a-regression) for strict comparisons.
