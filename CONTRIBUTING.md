# Contributing

A useful change starts with a small, reproducible trace. Use invented labels and identifiers. Please keep private builds, SDK headers, game code, screenshots, saves, addresses and raw logs out of issues and pull requests.

## Run the checks

```sh
python -m unittest discover -s tests -v
cmake -S examples -B out/build
cmake --build out/build --config Release
ctest --test-dir out/build -C Release --output-on-failure
```

The reader and tests use only the Python standard library. The example needs a C++17 compiler and CMake 3.16+. CTest checks that the C++ producer still matches the public trace. If the protocol changes, update the producer, parser, example, tests and [format notes](docs/format.md) together.

Regenerate the sample report to a fresh filename with `python -m frametoll audit examples/traverse.npa --baseline examples/baseline.npa --html out/new.html`. Review the diff before replacing `docs/example-report.html`.

## Visual assets

Run `python -m pip install Pillow` in a separate environment and execute `python tools/artwork.py` to regenerate the two GIFs, still alternatives and SVG chart. Pillow is optional and never imported by the CLI. The artwork script uses installed Segoe UI and Consolas or DejaVu fonts. Set `FRAMETOLL_FONTS` to their directory if needed. Fonts are not distributed. The illustrated cover is a separate AI-generated asset.

## Review criteria

- Keep observations distinct from inferred causes. A new copy site warrants investigation even when total traffic falls.
- Add a negative test for each validation rule. Preserve the difference between a missing measurement and a measured zero.
- Document any hot-path overhead. Never require a commercial game or a proprietary SDK to reproduce a test.
- For a scanner change, include one match and one plausible false positive.
- Contributions are accepted under the [MIT license](LICENSE).
