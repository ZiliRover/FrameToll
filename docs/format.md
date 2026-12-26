# NPA1 record reference

[Integration](integration.md) · [Sample trace](../examples/traverse.npa) · [Parser](../frametoll/reader.py)

A capture is a UTF-8 text stream from one ordered renderer session. A timestamp or logger prefix may precede `NPA1 `. The reader ignores unrelated lines. Unknown NPA1 event names are errors. Use decimal unsigned integers of at most 20 digits, except for explicitly hexadecimal fields. A label starts with an ASCII letter or underscore and can contain letters, digits, underscores, colons, dots and hyphens. Maximum length is 96 characters.

```text
NPA1 phase Traverse
NPA1 pso 14200 00AB 00CD 0 0002 DXBC
NPA1 window 240 120 1
NPA1 copy in gpu-written FillRegion<Draw 42 7 458752 121 127 65536 0
NPA1 wait 0 0 0 0 0
NPA1 wait 1 1 1900 1900 128
NPA1 check 0 458752 0 0
NPA1 pm4 24
NPA1 surfaces 120 120 118 2 0 0 0 0
```

| Event | Fields in order | Meaning |
| --- | --- | --- |
| `phase` | name | Optional label between windows. The default is `unmarked`. |
| `window` | endFrame frames groupCount | Opens a window. End frames increase and the frame count must be positive. |
| `copy` | direction reason path line calls bytes first last largest address | One aggregate per unique direction, reason, path and source line. Addresses are hexadecimal and discarded. Use 0 to omit. |
| `wait` | channel calls totalUs peakUs peakFrame | Exactly one row each for queue (0) and submission (1). Emit zeros for no observed waits. |
| `check` | upload import return indices | Independent byte totals. The fourth is part of the third. |
| `pm4` | parsedPackets | Optional count for this window. Missing data stays unknown. |
| `surfaces` | frames resolves direct edram fromTexture uncovered needed noOwner | Closes the window. Counters can overlap. The first field must match the window. |
| `pso` | cpuUs vertexId pixelId failed [variant format] | Optional graphics pipeline event. IDs and variant are 1–16 hex digits. Failure is 0 or 1. Format is DXBC or DXIL. Can appear between other records. |

For a copy, `cpu` means host staging to the mirror, `in` means mirror to native buffers, and `out` means native buffers to the mirror. In the path, the operation comes first, followed by its callers separated by `<`. The HTML table reverses the order for reading. Two different calls with identical keys should be aggregated before emitting a record. The line number identifies the site in the instrumented build. A path can appear in many windows.

A host may supply the original `mirror traffic over … frames` line instead of `check`. For a completely idle host window only, a compact-memory marker and zero copy groups allow the reader to infer zero bytes. New integrations should always emit `check`. Host PM4 per-frame summaries are reported separately from exact packet counts.

The parser detects incomplete final windows, mismatched totals, duplicate groups, malformed counters and invalid wait channels. It cannot detect the loss of a whole complete window or prove that two builds instrument the same operations.

## Comparison rules

Adjacent duplicate phase names collapse in the route signature. Both captures must have the same phase sequence. Repeated visits with the same name are pooled by frame count. Use unique labels to compare visits separately.

A warning appears when any byte metric per frame grows by more than 20% by default, a new path is observed, or EDRAM or measured PM4 activity starts from zero. A new path is defined by direction, reason and call chain. Line-number changes do not create a new path. Different PM4 coverage rejects the comparison. PSO failures fail the command even without strict mode.

| Exit | Meaning |
| --- | --- |
| 0 | Valid capture. Review signals are advisory by default. |
| 1 | Invalid input, incompatible routes, pipeline failure or output error. |
| 2 | Strict comparison found a change, or CLI arguments were invalid. |

HTML and JSON outputs require fresh filenames. JSON includes the full set of windows, pipeline events, summary and findings. Byte totals are exact integers. KiB display values use 1,024 bytes per KiB.
