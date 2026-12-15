# QA report — 2026-12-16 (issues #5, #9, #20 and #21)

What was verified, where, with which evidence, and what is **not** verified. Support claims in the
README and the extension listing must not go beyond this page.

Automated gates count only real results: exit code 0 **and** a result JSON with `status == "pass"`.
Blender suites fail on timeouts, missing results and skipped cases. The pure suite reports
platform-specific skips separately.

## 0.3.2

ViewPrism 0.3.2 was tested locally on Windows 11 with an RTX 3060 Ti, NVIDIA 610.88. Each row
links to the output of `tools/run_all_checks.py`. The Blender package checks use a fresh user
directory and a locally built ZIP for each version.

| Blender | Backend | Pure | Independent harness | GUI | Build and package |
|---|---|---|---|---|---|
| [4.5.17 LTS](evidence/2026-12-16-v0.3.2-45/SUMMARY.md) | OpenGL | 113 passed, 4 skipped | passed | 28/28 | passed |
| [5.3.1](evidence/2026-12-16-v0.3.2-53/SUMMARY.md) | Vulkan, OpenGL | 113 passed, 4 skipped | passed on each | 28/28 each | passed |

- **Platform coverage.** Three symlink cases require symlink creation privileges on this Windows
  host. A fourth uses a temporary path longer than MAX_PATH. Ubuntu 24.04 under WSL ran all 117 pure
  tests with Python 3.12.3 and NumPy 1.26.4. This adds Linux filesystem coverage.
  The hands-on checks remain open in [issue #9](https://github.com/marc2825/ViewPrism/issues/9).
- **GPU correctness.** Front, back and disabled face culling were exercised with an injected target
  allocation error. The four tiles matched an independent pixel-centre calculation across seams.
  Moving the projection matrix to a uniform buffer cleared the push-constant warning. See the
  [renderer decision](decisions/0001-renderer.md) for the memory and index-count trade-offs.
- **Recovery.** Tests inject failed registration, unregistration, texture upload and GPU draw errors.
  They check cleanup and re-entry. Both 5.3.1 backends completed 8K exports with tiling and sequential
  encoding, then recovered from the simulated GPU failure. [Measurements](PERFORMANCE.md) include
  timings and an independent Cycles pass comparison.
- **Files.** Additional tests exercise file reservations, competing writers, Export As settings,
  malformed PNG/EXR input, privacy scanning of saved workspace paths and preserving a previous ZIP
  on a failed build. The ZIP audit checks the exact source bytes and license.
- **Teaser.** The installed extension opened [the sample](../tests/viewprism.blend) without scripts or
  external dependencies. The camera frame, seven foreground IDs, five generated instances and four
  aligned 640 × 360 passes were verified from disk. The sample stays outside the extension ZIP.

### Release verification

All 13 jobs passed on [PR #24](https://github.com/marc2825/ViewPrism/actions/runs/49608879806) and [main](https://github.com/marc2825/ViewPrism/actions/runs/49609409003).
Linux CI ran 117 pure tests, the independent harness, 28 GUI cases and the installed ZIP lifecycle
on each of Blender 4.5.17, 5.0.1, 5.1.2, 5.2.5 and 5.3.0 using Mesa software OpenGL. The Windows
Blender jobs ran background checks on 4.5.17 and 5.3.0 with one platform skip per pure suite.

The [release workflow](https://github.com/marc2825/ViewPrism/actions/runs/49609961959) published [v0.3.2](https://github.com/marc2825/ViewPrism/releases/tag/v0.3.2).
The downloaded ZIP matched the published checksum and all 20 entries matched the Git tag byte for byte.
Blender 5.3.1 validated the downloaded ZIP. The installation, sample export, re-enable and removal
checks passed with both Vulkan and OpenGL.
The downloaded sample also matched the tagged scene.

The earlier CI and local results below describe previous releases.

## 1. Environments

| # | Blender | OS | GPU / backend | Where | Pure | Harness | GUI suite | Build | Package | Stress |
|---|---|---|---|---|---|---|---|---|---|---|
| L1 | 5.3.0 | Windows 11 Pro 26200 | RTX 3060 Ti (driver 610.88), **Vulkan** | local | 85 PASS | bg + GPU PASS | 22/22 PASS | PASS | PASS | PASS |
| L2 | 5.3.0 | Windows 11 Pro 26200 | RTX 3060 Ti, **OpenGL 4.6** | local | (same) | bg + GPU PASS | 22/22 PASS | — | — | PASS |
| C1 | **4.5.17 LTS** | Ubuntu (GitHub runner) | Mesa llvmpipe OpenGL 4.5 (software) | CI | PASS | bg + GPU PASS | PASS | PASS | PASS | — |
| C2 | 5.0.1 | Ubuntu | Mesa llvmpipe | CI | PASS | bg + GPU PASS | PASS | PASS | PASS | — |
| C3 | 5.1.2 | Ubuntu | Mesa llvmpipe | CI | PASS | bg + GPU PASS | PASS | PASS | PASS | — |
| C4 | 5.2.5 | Ubuntu | Mesa llvmpipe | CI | PASS | bg + GPU PASS | PASS | PASS | PASS | — |
| C5 | 5.3.0 | Ubuntu | Mesa llvmpipe | CI | PASS | bg + GPU PASS | PASS | PASS | PASS | — |
| C6 | **4.5.17 LTS** | Windows Server (GitHub runner) | none (background mode) | CI | PASS | **bg only** | NOT RUN (no GPU) | PASS | — | — |
| C7 | 5.3.0 | Windows Server (GitHub runner) | none (background mode) | CI | PASS | **bg only** | NOT RUN (no GPU) | PASS | — | — |
| — | Python 3.11 / 3.13 (NumPy from PyPI) | Windows + Ubuntu | — | CI | PASS | self-test PASS | — | — | — | — |

The CI rows are re-run on every pull request and on `main`; the exact counts of each run are in its
job summary and evidence artifact (section 6).

### Not tested (no hardware / no runner available)

| Configuration | Status | Closest coverage |
|---|---|---|
| macOS / **Metal** (Apple Silicon or Intel) | **NOT TESTED** | manual `macOS probe` workflow: background checks only, informational |
| **AMD** GPUs (any OS) | **NOT TESTED** | — |
| **Intel** GPUs (any OS) | **NOT TESTED** | — |
| Linux with hardware drivers (NVIDIA/AMD/Intel) | **NOT TESTED** | C1–C5 use Mesa llvmpipe (software rasteriser) |
| Blender < 4.5 | not supported | `blender_version_min = "4.5.0"` |

Tracking: issue #9 (anyone with that hardware can run `tools/run_all_checks.py` and `tools/stress.py`
and attach the sanitised `SUMMARY.md` / `stress.json`).

### Minimum version (reassessed)

`blender_version_min` stays **4.5.0**. 4.5.17 LTS passed the GUI and GPU tests on Windows with NVIDIA
and in previous Linux CI runs with Mesa software OpenGL. The 4.5-specific code paths (flat readback buffers, no framebuffer reuse
across window contexts, feature-guarded `filter_mode`) are exercised by C1 and C6. Older versions are
not tested and the extension platform requires 4.2+ anyway; there is no evidence that would justify
lowering the minimum.

## 2. Reproduce

```
# everything that the machine supports (stores sanitised evidence, ends with a privacy scan)
python tools/run_all_checks.py --blender <blender> --backends vulkan,opengl --out <dir>
# no GPU / no display (e.g. Windows CI):
python tools/run_all_checks.py --blender <blender> --backends opengl --harness-mode background \
    --steps pure,selftest,harness,build --out <dir>
# resources: 1080p/4K/8K, repeated 4K, 40 000 instances, preview timing, GPU failure injection
python tools/stress.py --blender <blender> --gpu-backend vulkan --out <dir>
```

## 3. Results by area

### Correctness (unchanged gates, independent harness untouched)

- Independent harness (`viewpass-dev/harness`, not modified): background registration and the GPU
  analytic cases pass in L1, L2, C1–C5; background in C6–C7.
- GUI/GPU suite (22 cases): projection matrices from real viewports, camera view, visibility, instances,
  modifiers, precision, multi-area/multi-window, view lost, operator export with re-reading by Blender,
  preview lifecycle, **preview debounce** (new), **resource guard** (new), fault injection, re-register.
- Package lifecycle: install → enable → export → disable → uninstall in an isolated user directory.

### Resources (details and numbers: `docs/PERFORMANCE.md`)

- 8K (33.2 MP) capture + export of all passes in a 3.4 M-triangle / 40 000-instance scene: Vulkan
  2.0 s + 3.2 s, process peak +3.7 GB; OpenGL 1.5 s + 2.9 s, +3.0 GB. No failed files.
- Repeated 4K captures with and without redraws: no memory growth.
- Injected GPU allocation failure → explicit error ("try a lower resolution"); next capture succeeds.
- Memory guard: refuses above 90 % of committable memory, warns above 80 % of free RAM (pure tests +
  GUI `t_resource_guard`). The 33.5 MP limit alone is not treated as a memory guarantee.
- Auto preview: no capture while the view or scene keeps changing; one refresh after stillness
  (`t_preview_debounce` fails on the previous implementation: 8 captures during 2.5 s of navigation).

### Supply chain and secrets (CI)

| Measure | Where |
|---|---|
| Actions pinned to full commit SHAs (version in a comment), Dependabot for Actions + pip | `.github/workflows/*.yml`, `.github/dependabot.yml` |
| Python tools installed with `--require-hashes`, one directory per tool / Python version (NumPy 2.5 dropped Python 3.11, so 3.11 stays on 2.4.x; Dependabot is told the Python version and ignores NumPy >= 2.5 there) | `ci/lint/`, `ci/pure/` (Python 3.13), `ci/pure-py311/` |
| `persist-credentials: false` on every checkout; default token read-only | all workflows |
| Release: build job read-only; publish job (`contents: write`) runs no repository code and re-verifies the checksums; manual runs are dry runs | `.github/workflows/release.yml` |
| Blender download: versions and archive SHA-256s pinned in `ci/blender.lock` (taken from the official checksum lists), archive cached and verified before every extraction, mismatching cache deleted; a weekly workflow reports newer patch releases | `.github/scripts/fetch_blender.sh`, `tools/update_blender_lock.py`, `.github/workflows/blender-versions.yml` |
| gitleaks 8.30.1 (tarball SHA-256 pinned) over all refs, values redacted | CI job "Secrets and privacy scan" |
| Negative fixture: a random canary committed to a throw-away repository must be reported by gitleaks (custom rule in `.gitleaks.toml`) | same job |
| Repository privacy scan of the tree and of every reachable blob: e-mail addresses (any provider), Windows/macOS/Linux/WSL user paths, GitHub/AWS/Google/Slack tokens, private keys, credential assignments, PNG text/EXIF/time chunks; values masked in output | `tools/privacy_scan.py`, reviewed history findings in `tools/privacy_allowlist.txt` |
| Synthetic negative fixtures for the privacy scan and the evidence sanitiser (assembled at runtime, nothing matchable stored) | `tests/pure/test_privacy_scan.py` |
| Evidence and ZIP: evidence files are sanitised (home directory incl. Windows 8.3 short form, user name) and scanned before a run can pass; the extension ZIP is scanned by `tools/build_extension.py` | `tools/run_all_checks.py`, `tools/build_extension.py` |
| Screenshots: `tools/screenshots.py` strips PNG text/EXIF/time chunks; the scan rejects new ones | `docs/images/`, `branding/` |
| GitHub: secret scanning + push protection enabled; Dependabot security updates enabled | repository settings |

The PR that introduced these checks ran them on itself. On its first run, the evidence scan caught a
real gap: the Windows runner's 8.3 short home path was not being sanitised. That gap is fixed.

Not available: GitHub's *non-provider patterns* and *validity checks* for secret scanning could not
be enabled through the API for this personal repository (they stay disabled). gitleaks and the
repository scan cover generic patterns instead.

### Manual QA

No human has done the hands-on pass yet. `docs/MANUAL_QA_RESULTS.md` separates AUTOMATED evidence
from what a person must still check: the real file browser (save/cancel), the visual preview check,
external readers (GIMP/Krita/Nuke/ComfyUI), and multi-view use in a real project. **Blocker:** issue #9.

## 4. Known limitations found by this QA

- `collect` costs ≈ 5 µs per instance in Python (0.2 s for 40 000 instances); 200 000 instances
  take about a second per capture. Auto preview waits accordingly and turns itself off above 3 seconds.
- During continuous depsgraph updates (for example animation playback) the auto preview does not
  refresh until playback stops. This is by design: it never blocks the UI while things change.
- GPU memory cannot be queried from Blender's Python API; GPU exhaustion is reported as an error, not
  prevented.

### Independent code review before v0.2.0 (2026-11-27)

A separate review of `git diff v0.1.0..main -- viewprism/` found no crash or data-loss bug. Its
equivalence fuzzing showed the chunked encoders to be bit-identical to v0.1.0, and it found no
problem in the preview state machine or the memory figures. Findings fixed before the release (with
tests):

- a published file reported as failed when Windows could not remove the temporary name;
- exports failing on drives without hard links (macOS/Linux FAT/exFAT, some shares);
- an over-conservative memory estimate;
- the order of the size and memory checks;
- a duplicated low-memory warning;
- too-long base names;
- late validation of the privacy option.

### Independent code review before v0.3.0 (2026-11-27)

A second review covered the UI redesign: `git diff v0.2.0..main -- viewprism/`. It found nothing
critical. It confirmed the file-list cache key, the prediction (saved .blend), poll/draw safety,
translation contexts, the drawing math and the texture lifetime. Fixed before the release (with tests):

- the listing cache timestamp (slow drives were listed on every redraw);
- the unsaved-.blend prediction;
- capture/file-layer messages shown in English in the Japanese UI;
- display settings ignored while the shading/ID mode differed;
- the preview resolution not triggering Auto Refresh;
- an invisible preview that kept capturing;
- thumbnail aspect and sidebar overlap;
- redundant re-encoding;
- case handling of the clash check;
- object-type visibility not marking the preview outdated.

Still open (also in #17): selecting objects marks the preview outdated. Blender reports a
selection change like a visibility change, so the two cannot be told apart.

Issue #15 (six boundary cases from an external review) is fixed in 0.3.0:

- one-segment paths are redacted;
- a no-replace rename is used before the placeholder, and the placeholder is checked before the swap;
- the decoders have size limits;
- the read-only-folder test skips as root;
- the CHANGELOG date of 0.2.0 is corrected;
- stale locks are reused.

### Review before the submission to extensions.blender.org, v0.3.1 (2026-12-16)

The code was compared with Blender's add-on guidelines and the moderation guidelines. The official
review tool was not run. Reproduced on v0.3.0 and fixed, with tests:

- saved defaults ignored until the panel was drawn, and lost after File › New or opening a file with
  its UI;
- the camera frame one pixel off from Blender's render at uneven percentages;
- paths with spaces only partly redacted in metadata text (#20);
- an endless loop of the EXR verification decoder on a negative attribute size (#20);
- an unregister that stopped at the first failing part (#21).

Large scenes were made faster without changing a pixel (numbers and method in `PERFORMANCE.md`), a scene
whose geometry does not fit into memory is refused, and Auto Refresh stops in scenes that are too slow
for it (`t_large_scene_savings`, `t_resource_guard`, `t_preview_debounce`).

Items of #20 and #21 that stay, with the reason:

- *Face culling.* The 0.3.1 renderer left this at `NONE`. The 0.3.2 renderer preserves the caller's mode.
- *Thread pool for encoding.* The operator waits for it, and the workers never use `bpy`. With it, a 4K
  export of all passes takes 2.6 s instead of 5.1 s, and a 1080p export with the default settings
  0.24 s instead of 0.52 s.
- *`ctypes` for the free memory on Windows.* Python has no function for it. All other native calls were
  removed.
- *`bpy.ops` calls.* Three; the reasons are in `EXTENSION_LISTING.md`.

One protection of #15 was given up for this: on macOS and Linux drives without hard links, 0.3.0 tried
the system's no-replace rename first. Now only the verified placeholder is used. A file could be
replaced only if another program swaps the empty placeholder for its own file in the instant between
the check and the rename.

Accepted as known, low impact:

- A crash during an export can leave its hidden `.viewprism-tmp` file (harmless; it can be deleted).
  Its `.viewprism-lock` is reused after 15 minutes (since 0.3.0, #15); before, the number was skipped
  forever.
- In 0.3.1 an output folder pointing to a regular file reported each file as `exists`. The 0.3.2
  operator checks the folder before starting the export.

## 5. Decisions left to the owner

- Hands-on QA (issue #9) before a non-pre-release.
- Hardware coverage (issue #9) before claiming macOS/AMD/Intel support.

## 6. Evidence index

| Evidence | Content |
|---|---|
| [`evidence/2026-12-16-v0.3.1/`](evidence/2026-12-16-v0.3.1/SUMMARY.md) | full local run of v0.3.1: Windows 11, RTX 3060 Ti, Blender 5.3.1, Vulkan + OpenGL |
| [`evidence/2026-12-16-stress/`](evidence/2026-12-16-stress/) | stress results of v0.3.1, Vulkan + OpenGL |
| [`evidence/2026-11-27-v0.3.0/`](evidence/2026-11-27-v0.3.0/SUMMARY.md) | the same for v0.3.0 on Blender 5.3.0 |
| [`evidence/2026-11-27/`](evidence/2026-11-27/SUMMARY.md) | L1 + L2 full run of the v0.2.0 release branch (sanitised logs/JSON) |
| [`evidence/2026-11-26/`](evidence/2026-11-26/SUMMARY.md) | earlier L1 + L2 run and the benchmark |
| [`evidence/2026-11-26-stress/`](evidence/2026-11-26-stress/) | L1 + L2 stress results |
| [`evidence/ci-2026-11-26/`](evidence/ci-2026-11-26/) | C1–C7 job evidence of the PR that closed issue #5 |
| CI artifacts `evidence-*` (30 days) | every later CI run |
