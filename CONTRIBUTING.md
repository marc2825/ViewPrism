# Contributing

Thanks for helping! The project values correct output over features. How to run the tests, build
and release is in the [developer guide](docs/DEVELOPMENT.md).

## License of contributions

ViewPrism is licensed under GPL-3.0-or-later, and contributions are accepted under the same terms.
New source files start with:

```
# SPDX-FileCopyrightText: <year> <name>
# SPDX-License-Identifier: GPL-3.0-or-later
```

## Rules

- **Draw only with Blender's `gpu` module**: no `bgl`, raw OpenGL or private APIs.
- **Never change the user's scene**: no new datablocks, no setting changes, no undo steps. The GUI
  suite compares a `snapshot()` before and after; extend it when you touch new state.
- **No network access, no pip or wheels, no writing into the add-on directory.**
- The pure modules (`projection`, `encode`, `png`, `exr`, `export`, `writer`, `resources`,
  `i18n_data`) must not import `bpy`.
- The UI and the tests go through the same entry point, `viewprism.capture.capture(context, request)`.
- Expected values come from analytic geometry or Blender's own functions, never from ViewPrism
  output. Do not weaken a threshold or turn a failure into a skip. If behaviour changes on purpose,
  say why in the CHANGELOG (and the ADR if the design changes) and give the test a new independent
  expectation.
- `viewpass-dev/harness` is the independent harness of the specification: never edit it to make the
  add-on pass.

Report the Blender version, OS, GPU and backend (`gpu.platform`) with any test result. Every CI job
must pass before a pull request is merged into `main`.

## Workflows and secrets

- Pin every action to a full commit SHA, with the version in a comment.
- Install Python tools only from the hashed files in `ci/<tool or Python version>/requirements.txt`
  (`pip install --require-hashes -r …`).
- Keep `persist-credentials: false`, and never give `contents: write` to a job that runs repository
  code.
- Never commit credentials, personal paths or e-mail addresses, not even in tests: build test values
  at run time (see `tests/pure/test_privacy_scan.py`) and run `python tools/privacy_scan.py` before
  pushing. Evidence folders come from `tools/run_all_checks.py`, which removes local paths.

Report security problems privately, as [SECURITY.md](SECURITY.md) describes.

## Style

- Code, UI text and commit messages in English; the Japanese UI text lives in `viewprism/i18n_data.py`.
- Lines up to about 110 characters; `ruff check .` must pass (config in `ruff.toml`).
- Prefer NumPy over Python loops for per-pixel work, and small functions without side effects.
- Keep comments and docstrings short: say what is not obvious from the code, in a line or two.
- Do not commit generated files (`dist/`, `__pycache__`).
