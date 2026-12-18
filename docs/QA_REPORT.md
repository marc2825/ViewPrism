# QA report

What was tested, where, and what was not. Support claims in the README and the extension listing
must not go beyond this page. How the suites are run and judged is in the
[developer guide](DEVELOPMENT.md#tests); which test covers which requirement is in
[TEST_MATRIX.md](TEST_MATRIX.md).

## 0.3.2 (2026-12-16)

Local runs on Windows 11 with an RTX 3060 Ti (NVIDIA 610.88). The package test used a fresh user
directory and a locally built ZIP for each version.

| Blender | Backend | Pure | Independent harness | GUI suite | Build and package |
|---|---|---|---|---|---|
| [4.5.17 LTS](evidence/2026-12-16-v0.3.2-45/SUMMARY.md) | OpenGL | 113 passed, 4 skipped | passed | 28/28 | passed |
| [5.3.1](evidence/2026-12-16-v0.3.2-53/SUMMARY.md) | Vulkan, OpenGL | 113 passed, 4 skipped | passed on each | 28/28 each | passed |

- **Platform skips.** Three symlink cases need the right to create symbolic links, and a fourth
  needs a temporary path longer than `MAX_PATH`. Ubuntu 24.04 under WSL (Python 3.12.3, NumPy 1.26.4)
  ran all 117 pure tests.
- **CI.** All 13 jobs passed on [PR #24](https://github.com/marc2825/ViewPrism/actions/runs/49608879806)
  and [`main`](https://github.com/marc2825/ViewPrism/actions/runs/49609409003). Linux ran 117 pure
  tests, the harness, 28 GUI cases and the package test on Blender 4.5.17, 5.0.1, 5.1.2, 5.2.5 and
  5.3.0 with Mesa software OpenGL. Windows ran the background checks on 4.5.17 and 5.3.0, with one
  platform skip in the pure tests.
- **GPU.** Front, back and disabled face culling, and a forced target allocation failure: the four
  tiles matched an independent pixel-centre calculation across the seams. Moving the projection
  matrix into a uniform buffer removed the push-constant warning of 5.3.1.
- **Recovery.** Injected failures in registration, unregistration, texture upload and drawing are
  cleaned up, and the next attempt works. Both 5.3.1 backends exported 8K with tiles and sequential
  encoding, then recovered from a simulated GPU failure ([measurements](PERFORMANCE.md)).
- **Files.** Reservations under competing writers, Export As after setting changes, malformed PNG
  and EXR input, saved workspace paths in the sample, and a failed build that keeps the previous ZIP.
- **Sample scene.** The installed extension opened [the sample](../tests/viewprism.blend) without
  scripts. The camera frame, seven foreground IDs, five generated instances and four aligned
  640 × 360 passes were checked from the files on disk.
- **Release.** The [release workflow](https://github.com/marc2825/ViewPrism/actions/runs/49609961959)
  published [v0.3.2](https://github.com/marc2825/ViewPrism/releases/tag/v0.3.2). The downloaded ZIP
  matched its checksum, and its 20 entries matched the Git tag byte for byte. Blender 5.3.1 validated
  it, and installing, exporting the sample, re-enabling and removing it passed with Vulkan and OpenGL.

## Not tested

| Configuration | Closest coverage |
|---|---|
| macOS / Metal | The manual `macos-probe.yml` workflow: background checks only |
| AMD and Intel GPUs | None |
| Linux with hardware GPU drivers | CI uses Mesa llvmpipe, a software rasteriser |
| Blender before 4.5 | Not supported (`blender_version_min = "4.5.0"`) |

Anyone with this hardware can help in [#9](https://github.com/marc2825/ViewPrism/issues/9): run
`tools/run_all_checks.py` and `tools/stress.py` and attach the sanitised `SUMMARY.md` or `stress.json`.

**Minimum version.** 4.5.17 LTS passes the GUI and GPU tests on Windows with NVIDIA and on Linux with
Mesa. Its own code paths (flat readback buffers, no framebuffer reuse across window contexts) run in
the Linux CI job for 4.5. Nothing older is tested, and Blender Extensions requires 4.2 or later anyway.

## Manual QA

Nobody has done the hands-on pass yet ([#9](https://github.com/marc2825/ViewPrism/issues/9)). The
owner's steps are in [the submission guide](EXTENSION_SUBMISSION.ja.md) §2. The table maps the manual
list of the specification (`viewpass-dev/docs/MANUAL_QA.md`) to the automated tests that drive the
same operators in a real Blender window. They do not replace looking at the result.

| ID | Check | Automated | Still needs a person |
|---|---|---|---|
| U01 | No camera; perspective and orthographic | `t_viewport_matrices`, `snapshot()` | — |
| U02 | Two 3D views at different angles | `t_multi_area`, `t_multi_window` | — |
| U03 | File browser, then save or cancel | `t_view_lost` (view frozen before the browser) | Save and cancel in the real browser |
| U04 | Local view, hidden objects, excluded collections | `t_local_view`, `t_visibility` | — |
| U05 | Modifiers, instances, non-uniform scale | `t_modifier_and_scale`, `t_instances`, harness | — |
| U06 | Reversed and fixed depth range, empty scene | `test_encode`, `t_empty_scene` | Preview and file side by side |
| U07 | 1080p, tall, square, extreme sizes | `t_sizes` | — |
| U08 | Same name, read-only folder, Unicode | `test_export`, `t_operator_export` | — |
| U09 | Preview while closing a view, loading a file, disabling | `t_preview_lifecycle`, `t_reregister_clean`, `t_preview_debounce` | Auto Refresh in a heavy real scene |
| U10 | Repeated captures, fault injection and retry | `t_repeat_and_leak`, `t_fault_injection`, `t_resource_guard`, `tools/stress.py` | — |
| U11 | Reading the files back | `t_operator_export` (Blender's loader and own decoders agree) | GIMP, Krita, Nuke, ComfyUI |
| U12 | Extension ZIP in a clean configuration | `tests/blender/package_suite.py` | — |
| U13 | Scene unchanged (camera, materials, nodes, selection, frame) | `snapshot()` in the camera, fault, operator and preview tests | — |
| U14 | Edit Mode, camera view, several windows | `t_edit_mode`, `t_camera_view`, `t_multi_window` | — |

The panel itself (every state drawn, the file list, the thumbnails) is covered by `t_panel_states`,
`t_planned_files`, `t_preview_thumbnails` and `t_preview_stays_current`. Whether it is easy to
understand still needs people; ideas go to [#17](https://github.com/marc2825/ViewPrism/issues/17).

## Known limitations

- `collect` costs about 5 µs per instance in Python: 40,000 instances take 0.2 s, 200,000 about a
  second per capture. Auto Refresh waits accordingly and turns itself off above 3 seconds.
- During continuous depsgraph updates, such as animation playback, Auto Refresh waits until they
  stop, so it never blocks the interface.
- Selecting objects marks the preview outdated: Blender reports it like a visibility change.
- Blender's Python API cannot query free GPU memory. Tiling recovers from allocation errors that reach
  Python; the mesh buffers and the final arrays still have to fit, and driver crashes remain possible.
- A crash during an export can leave a hidden `.viewprism-tmp` file, which can be deleted. Its
  `.viewprism-lock` is reused after 15 minutes.

## Reviews

**Before 0.2.0** (2026-11-27), of `git diff v0.1.0..main -- viewprism/`. No crash or data-loss bug;
fuzzing showed the chunked encoders bit-identical to 0.1.0. Fixed with tests: a published file
reported as failed when Windows could not remove the temporary name, exports failing on drives
without hard links, an over-conservative memory estimate, the order of the size and memory checks, a
duplicated low-memory warning, too-long base names and late validation of the privacy option.

**Before 0.3.0** (2026-11-27), of the redesigned UI. Nothing critical. Fixed with tests: the file
list cache on slow drives, the prediction for unsaved files, English capture messages in the Japanese
UI, display settings ignored while the shading or ID mode differed, the preview resolution not
triggering Auto Refresh, an invisible preview that kept capturing, thumbnail aspect and sidebar
overlap, redundant re-encoding, case handling in the clash check, and object-type visibility not
marking the preview outdated. [#15](https://github.com/marc2825/ViewPrism/issues/15) (six boundary
cases from an external review) was fixed in the same release.

**Before the submission, 0.3.1** (2026-12-16), against Blender's add-on and moderation guidelines;
the official review tool was not run. Fixed with tests: saved defaults ignored until the panel was
drawn and lost after File › New, the camera frame one pixel off at uneven percentages, paths with
spaces only partly redacted ([#20](https://github.com/marc2825/ViewPrism/issues/20)), an endless loop
of the EXR verification decoder on a negative attribute size (#20), and an unregister that stopped
at the first failing part ([#21](https://github.com/marc2825/ViewPrism/issues/21)). Items of #20 and
#21 that stay, with the reason:

- **Thread pool for encoding.** The operator waits for it, and the workers never use `bpy`. It halves
  the export time: 2.6 s instead of 5.1 s for all passes at 4K.
- **`ctypes` for the free memory on Windows.** Python has no function for it; all other native calls
  were removed.
- **Three `bpy.ops` calls**, explained in the [listing's review answers](EXTENSION_LISTING.md#suggested-answers-for-the-review).
- **No-replace rename.** On macOS and Linux drives without hard links, only the verified placeholder
  is used. Another program could replace a file only by swapping the empty placeholder for its own
  in the instant between the check and the rename.

Face culling, left at `NONE` by 0.3.1, is preserved since 0.3.2.

## Earlier releases

| Release | Where | Pure | GUI suite | Evidence |
|---|---|---|---|---|
| 0.3.1 | Windows 11, RTX 3060 Ti, 5.3.1, Vulkan and OpenGL | 106 | 27/27 each | [run](evidence/2026-12-16-v0.3.1/SUMMARY.md), [stress](evidence/2026-12-16-stress/) |
| 0.3.0 | Windows 11, RTX 3060 Ti, 5.3.0, Vulkan and OpenGL | 100 | 26/26 each | [run](evidence/2026-11-27-v0.3.0/SUMMARY.md) |
| 0.2.0 | Windows 11, RTX 3060 Ti, 5.3.0, Vulkan and OpenGL | 85 | 22/22 each | [run](evidence/2026-11-27/SUMMARY.md), [stress](evidence/2026-11-26-stress/) |
| PR #10, before 0.2.0 | CI: Linux 4.5.17, 5.0.1, 5.1.2, 5.2.5, 5.3.0; Windows 4.5.17, 5.3.0 (background) | all passed | Linux only | [jobs](evidence/ci-2026-11-26/) |
| 0.1.0 | Windows 11, RTX 3060 Ti, 5.3.0, Vulkan and OpenGL, with the benchmark | 82 | 22/22 each | [run](evidence/2026-11-26/SUMMARY.md) |

Every CI run also keeps its evidence as an artifact for 30 days.
