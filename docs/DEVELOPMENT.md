# Development

This guide is for working on the add-on itself. For installing and using it, see the
[README](../README.md). The rules for changes are in [CONTRIBUTING.md](../CONTRIBUTING.md).

## Layout

| Path | Contents |
|---|---|
| `viewprism/capture.py` | `capture(context, request)`, the one entry point for the UI and the tests: request checks, view culling, the tiled fallback |
| `viewprism/scene_geometry.py` | Read-only collection of the visible evaluated geometry, object IDs and the deviation warnings |
| `viewprism/gpu_draw.py` | The geometry pass: shader, render targets, drawing, readback and GPU state |
| `viewprism/projection.py` | Projection math: clip ranges, the visibility depth mapping, view culling, crops and tiles |
| `viewprism/viewport.py` | The capture request for the operating 3D viewport or camera frame |
| `viewprism/encode.py`, `png.py`, `exr.py` | Display encodings and the PNG and OpenEXR encoders |
| `viewprism/export.py`, `writer.py` | File names, collision checks, numbering, no-clobber writing and the metadata |
| `viewprism/resources.py` | Memory estimates and guards |
| `viewprism/operators.py`, `ui.py`, `props.py`, `preview.py` | Operators, the sidebar, settings and defaults, the preview overlay |
| `viewprism/i18n.py`, `i18n_data.py` | Japanese translation |
| `viewprism/blender_manifest.toml` | The extension manifest |
| `viewpass-dev/`, `viewpass/` | The specification, the independent harness and the alias it imports. Not in the ZIP |
| `tests/pure/`, `tests/blender/` | Tests without Blender; the GUI/GPU suite and the package test |
| `tests/viewprism.blend` | The sample scene of the README and the listing |
| `tools/` | Check runner, build, benchmark, stress test, privacy scan, image generators |
| `ci/` | Pinned Blender builds and hashed Python requirements for CI |

`projection`, `encode`, `png`, `exr`, `export`, `writer`, `resources` and `i18n_data` do not import
`bpy`, so the pure tests run them without Blender. The renderer design is in
[ADR 0001](decisions/0001-renderer.md).

## Tests

A suite passes only with exit code 0 **and** a result JSON with `status == "pass"`. Timeouts,
missing results and skipped Blender cases fail. The pure suite reports platform skips separately.
[TEST_MATRIX.md](TEST_MATRIX.md) maps each requirement to its tests, and the
[QA report](QA_REPORT.md) records the results.

### Pure tests

Projection math, encoders and decoders, export planning and safe writing, memory guards,
translations and the privacy scanner. Any Python with NumPy works, including Blender's own.

```sh
python -m unittest discover -s tests/pure
```

On Windows without the right to create symbolic links, three symlink cases skip, and one more
skips when the temporary path exceeds `MAX_PATH`.

### GUI/GPU suite and package test

`tests/run_blender_tests.py` runs each suite in a fresh Blender process. The GUI suite opens Blender
windows, so it needs a desktop session. `--only` picks cases by name (the `t_*` functions in
`tests/blender/gui_suite.py`).

```sh
python tests/run_blender_tests.py --blender "<blender>" --suite gui --gpu-backend vulkan
python tests/run_blender_tests.py --blender "<blender>" --suite package --zip dist/viewprism-X.Y.Z.zip
```

The package test installs the ZIP into an isolated user directory, enables it, exports the sample
scene, checks the saved defaults, disables, re-enables and uninstalls it.

### Independent harness

`viewpass-dev/harness` checks `capture()` against analytic expectations of its own. It was written
against the working name ViewPass, so it imports the `viewpass` alias. Never change it to make the
add-on pass.

```sh
python viewpass-dev/harness/run.py --blender "<blender>" --mode all
python -m unittest discover -s viewpass-dev/harness -p "test_*.py"
```

### All checks

`tools/run_all_checks.py` runs the pure tests, the harness self-test, the harness, the GUI suite per
backend, the build and the package test. It replaces local user paths in the logs and scans them
before a run can pass. Without `--out` the evidence goes to a new folder under `docs/evidence/`; with
`--out`, use a new or empty folder.

```sh
python tools/run_all_checks.py --blender "<blender>" --backends vulkan,opengl [--bench]
# no GPU or display:
python tools/run_all_checks.py --blender "<blender>" --backends opengl --harness-mode background \
    --steps pure,selftest,harness,build
```

### Stress test and benchmark

Both start fresh `--factory-startup` Blender processes and change nothing outside them. Results and
the scenes used are in [PERFORMANCE.md](PERFORMANCE.md).

```sh
python tools/stress.py --blender "<blender>" --gpu-backend vulkan --out <dir>   # 1080p to 8K, 40,000 instances
python tools/benchmark.py --blender "<blender>" --runs 5                        # capture times, Cycles comparison
```

## Sample scene and images

The package test opens [the sample scene](../tests/viewprism.blend). The scene and the images stay
outside the extension ZIP. Build the scene with Blender 4.5 LTS so that it opens in the oldest
supported version. The first command replaces the tracked scene; the next two regenerate the README
and listing images from its camera with Blender 5.3 and an empty, isolated user profile.

```sh
"<blender-4.5>" --background --factory-startup --disable-autoexec --python-exit-code 1 --python tools/make_sample.py
python tools/screenshots.py --blender "<blender-5.3>"
python tools/make_logo.py --card-only
python tools/privacy_scan.py tests/viewprism.blend docs/images branding
```

`python tools/make_logo.py` regenerates the whole logo set in `branding/` (see its
[README](../branding/README.md)).

## Building

```sh
python tools/build_extension.py --blender "<blender>"
```

The build validates the manifest with `blender --command extension validate`, builds
`dist/viewprism-X.Y.Z.zip` with Blender's own tooling and audits it: only the add-on sources and
`LICENSE`, the same bytes as the repository, the manifest version equal to `operators.VERSION`, and
no private data. A failed build keeps the previous ZIP.

## CI

| Workflow | Runs on | What it does |
|---|---|---|
| `ci.yml` | Pushes to `main`, pull requests | Lint (ruff); pure tests on Windows and Ubuntu with Python 3.11 and 3.13; gitleaks and the privacy scan over the tree and the whole history; every check on Linux with Blender 4.5, 5.0, 5.1, 5.2 and 5.3 (Xvfb, Mesa llvmpipe OpenGL); background checks on Windows with 4.5 and 5.3 |
| `release.yml` | `v*` tags; manual runs as a dry run | Builds and audits the ZIP with Blender 5.3, checks that the tag matches the manifest, takes the release notes from `CHANGELOG.md` and publishes a GitHub release with the ZIP and its SHA-256 |
| `blender-versions.yml` | Weekly, manual | Reports newer patch releases than the ones pinned in `ci/blender.lock` |
| `macos-probe.yml` | Manual | Background checks on macOS; informational only |

Each Blender job uploads its sanitised evidence as an artifact and writes its summary to the run
page. CodeQL runs through GitHub's default setup. Dependabot proposes Actions and pip updates weekly.
How CI gets its tools, and the repository settings that protect `main`, are described in
[SECURITY_AND_RIGHTS.md](SECURITY_AND_RIGHTS.md#repository-and-ci).

## Versions and releasing

The version appears in `viewprism/blender_manifest.toml` (`version`) and `viewprism/operators.py`
(`VERSION`); the build fails if they differ. Versions below 1.0.0 are published as pre-releases.

1. Update both, and add a `## X.Y.Z — YYYY-MM-DD (pre-release)` section to `CHANGELOG.md`. The release
   workflow copies that section into the release notes, so write it for users.
2. Merge to `main` through a pull request with every check green.
3. Tag and push: `git tag vX.Y.Z && git push origin vX.Y.Z`.
4. Download the published ZIP, compare it with its `.sha256`, and install it once in Blender.
5. Record the results in the [QA report](QA_REPORT.md) and update the
   [listing](EXTENSION_LISTING.md) and the [submission guide](EXTENSION_SUBMISSION.ja.md).
