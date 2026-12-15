# Test matrix

All suites gate on real results: a suite passes only with exit code 0 **and** a result JSON with
`status == "pass"`. Blender suite timeouts, missing results and skipped cases count as failures. Platform skips in the pure suite are reported separately. Expected values come from
analytic geometry or from Blender's own functions, never from ViewPrism output.

Run everything (stores sanitised evidence in `docs/evidence/<date>/`):

```
python tools/run_all_checks.py --blender "<path>/blender.exe" [--backends vulkan,opengl] [--bench]
```

## Environments

Full report with untested configurations and reproduction commands: [`QA_REPORT.md`](QA_REPORT.md).

| Environment | Pure | Harness bg | Harness GPU | GUI suite | Build | Package | Stress / bench |
|---|---|---|---|---|---|---|---|
| 0.3.2, Ubuntu 24.04 under WSL, Python 3.12.3 | 117 PASS | — | — | — | — | — | — |
| 0.3.2, Windows 11, RTX 3060 Ti, **4.5.17 LTS OpenGL** | 113 PASS, 4 skipped | PASS | PASS | 28/28 PASS | PASS | PASS | — |
| 0.3.2, same system, **5.3.1 Vulkan** | 113 PASS, 4 skipped | PASS | PASS | 28/28 PASS | PASS | PASS | [measurements](PERFORMANCE.md) |
| 0.3.2, same system, **5.3.1 OpenGL** | (same) | PASS | PASS | 28/28 PASS | — | — | — |
| v0.3.1: Windows 11, Blender 5.3.1, RTX 3060 Ti, **Vulkan** | 106 PASS | PASS | PASS | 27/27 PASS | PASS | PASS | stress PASS |
| v0.3.1: the same, **OpenGL 4.6** | (same) | PASS | PASS | 27/27 PASS | — | — | stress PASS |
| Windows 11, Blender 5.3.0, RTX 3060 Ti, **Vulkan** | 100 PASS | PASS | PASS | 26/26 PASS | PASS | PASS | done |
| Windows 11, Blender 5.3.0, RTX 3060 Ti, **OpenGL 4.6** | (same) | PASS | PASS | 26/26 PASS | — | — | stress done |
| CI: Ubuntu, Blender **4.5.17 LTS**, 5.0.1, 5.1.2, 5.2.5, 5.3.0; Mesa llvmpipe **OpenGL 4.5** (software) | 117 PASS | PASS | PASS | 28/28 PASS | PASS | PASS | — |
| CI: Windows Server, Blender **4.5.17 LTS** and 5.3.0, no GPU | 116 PASS, 1 skipped | PASS | NOT RUN (no GPU) | NOT RUN (no GPU) | PASS | — | — |
| CI: pure tests on Windows + Ubuntu, Python 3.11 / 3.13 (NumPy from PyPI, hashed) | PASS | | | | | | |
| CI: secrets (gitleaks all refs + canary) and privacy scan (tree + history) | PASS | | | | | | |
| macOS / Metal; AMD / Intel GPUs; Linux hardware drivers | **NOT TESTED** (issue #9) | | | | | | |

The CI rows cover v0.3.2 on [PR #24](https://github.com/marc2825/ViewPrism/actions/runs/49608879806) and [main](https://github.com/marc2825/ViewPrism/actions/runs/49609409003).
The two rows for Blender 5.3.0 on Windows with a GPU are v0.3.0.

Local evidence for 0.3.2 covers [4.5.17](evidence/2026-12-16-v0.3.2-45/SUMMARY.md) and
[5.3.1](evidence/2026-12-16-v0.3.2-53/SUMMARY.md).

Earlier local Windows runs of [v0.3.1](evidence/2026-12-16-v0.3.1/SUMMARY.md), [v0.3.0](evidence/2026-11-27-v0.3.0/SUMMARY.md)
and [v0.2.0](evidence/2026-11-27/SUMMARY.md); CI runs of the
PR that closed issue #5 in [`docs/evidence/ci-2026-11-26/`](evidence/ci-2026-11-26/). Every CI run uploads its
evidence as an artifact (`.github/workflows/ci.yml`).

## Independent harness (`viewpass-dev/harness`, unchanged since import)

| Check | Where |
|---|---|
| register/unregister twice (background) | `blender_check.py` |
| analytic depth/normal/ID at known points; perspective + orthographic; nearest-wins; hidden object; background corner; ID map completeness; alignment depth/mask/ID; non-uniform scale normal; repeat determinism; first result not mutated; scene/datablock state unchanged | `gpu_cases.py` |
| result gate (exit code + JSON status) | `test_runner.py` (self-test PASS) |

## TEST_CONTRACT additional requirements → tests

| Requirement | Test(s) |
|---|---|
| pure: depth normalisation (empty / constant / NaN / range / invert) | `test_encode.DepthNormalize.*` |
| pure: projection | `test_projection.*` (clip ranges, infinite far, generic, log/linear mapping, crop, ortho shift, pixel centres) |
| pure: ID encode/decode | `test_encode.Others.test_id_roundtrip_and_overflow`, `test_export.EndToEnd.*` |
| pure: file names / collisions | `test_export.Names.*`, `Writing.test_atomic_no_overwrite` |
| pure: metadata | `test_export.EndToEnd.test_all_outputs_roundtrip` (content, no absolute paths), `test_id_overflow_fails_only_that_file` |
| CPU reference vs. small analytic cases | `test_codecs` (hand-built PNG with Average/Paeth filters, EXR byte layout, hand-built multi-part EXR) |
| verification decoders on damaged files | `test_codecs.MalformedInput.*` (every truncation and wrong attribute is a `DecodeError`, never a hang) |
| GPU: empty scene | `t_empty_scene` |
| GPU: local view | `t_local_view` |
| GPU: collection exclusion (+ hidden collection, hide, viewport-disabled, wire display) | `t_visibility` |
| GPU: evaluated modifier (position change) | `t_modifier_and_scale` (Array copy at analytic position), `t_edit_mode` |
| GPU: collection / geometry instances | `t_instances` (collection instances + geometry-nodes instances, 3 ID modes) |
| GPU: negative scale | `t_modifier_and_scale` (mirrored closed cube keeps outward normal) |
| GPU: orthographic / perspective from a real viewport | `t_viewport_matrices` (expected pixel from `RegionView3D.perspective_matrix`, depth from `view_matrix`) |
| GPU: camera view | `t_camera_view` (size compared with a real Workbench render at uneven percentages; `world_to_camera_view` + rays from `Camera.view_frame`, lens shift) |
| GPU: repeated capture | `t_repeat_and_leak` (60 captures, determinism, memory trend); `tools/stress.py` (8 × 4K with/without redraws) |
| resources: memory guard | `test_resources.Guard.*` (hard limit on committable memory, soft warning on free RAM, unknown memory), GUI `t_resource_guard` (refusal reaches the operator, nothing written; injected GPU allocation failure → `GPUCaptureError`) |
| resources: scene geometry | `test_resources.Guard.test_geometry_guard`, GUI `t_resource_guard` (a scene that does not fit into memory is refused) |
| large scenes: same image with less work | `t_large_scene_savings` (shared meshes uploaded once, own modifiers respected, objects outside the image not drawn but listed), `test_projection.OutsideView.*` (no box with a visible point is ever dropped) |
| resources: chunked encoders | `test_resources.ChunkedEncoders.*` (bit-identical to the unchunked reference, streamed PNG, odd EXR block heights) |
| resources: 4K / 8K / 40 000 instances / GPU failure recovery | `tools/stress.py` → `docs/evidence/2026-11-26-stress/` |
| preview responsiveness | `t_preview_debounce` (no capture while navigating or editing; one refresh after stillness; Auto Refresh stops when a preview is too slow), `t_preview_stays_current` (add-on setting changes keep the preview current; scene changes mark it outdated) |
| UI: every panel, popover and menu drawn | `t_panel_states` (10 states incl. Japanese, collisions, no pass/no file type, preview outdated; errors in `draw()` fail the test; Export disabled with a reason when it would fail) |
| UI: files listed before exporting | `t_planned_files` (prediction == files written; next number; invalid name; unsaved .blend) |
| UI: four-pass thumbnails and the eye button | `t_preview_thumbnails` (overlay toggle, thumbnails, cost measured), `tools/stress.py` (preview time with/without thumbnails) |
| translations | `test_i18n.*` (every label, tooltip and message has Japanese with the same placeholders; no add-on string in Blender's default context) |
| privacy: scanner + evidence sanitiser | `test_privacy_scan.*` (synthetic e-mails/paths/tokens, masking, PNG metadata strip, 8.3 short home path) |
| export safety: dangling symlinks | `test_export_safety.NoClobber.*` (run on Linux/Windows CI, where symlinks are permitted) |
| GPU culling and tiled retry | `t_culling_and_tiles` (front, back and disabled culling, forced failure, analytic coverage on an odd-sized image) |
| README scene from installed ZIP | `package_suite.check_sample` (camera frame, five instances, four 640 × 360 passes) |
| GPU: retry after GPU failure | `t_fault_injection` (exception after draw; GPU state + scene restored; retry identical) |
| GPU: resolution change / wide / tall | `t_sizes` (1×1, 3×7, 640×160, 160×640, 1080p; oversize + singular rejected) |
| GPU: multi-area | `t_multi_area`, `t_multi_window`, `t_view_lost` |
| UI entry point | `t_operator_export` (operator → files), `t_preview_lifecycle` |
| IO: real 8/16-bit PNG | `test_codecs.Png.test_header_layout_matches_spec`, `t_operator_export` (Blender loads 16-bit PNG as float; values agree to 1/65535) |
| IO: EXR float precision | `test_codecs.Exr.test_roundtrip` (bit-exact incl. NaN/inf), `t_operator_export` (Blender's loader reads the normal EXR identically) |
| IO: ID round trip | `test_export` (PNG16 + EXR UINT), `t_operator_export` |
| IO: colour management | PNG/EXR bytes written directly (no view transform); Blender re-read with `is_data` matches; normal PNG values checked exactly |
| IO: background / orientation | `t_operator_export` (mask re-read by Blender matches capture), harness corner check |
| IO: collisions | `test_export.Names.test_plan_auto_and_none`, `t_operator_export` (exact name refused, file untouched) |
| IO: write permission error | `test_export.Writing.test_unwritable_directory` (real ACL deny via `icacls`), `test_directory_is_a_file` |
| IO: several files failing | same tests (each file reported), `test_batch_partial_failure_reports_each_file` |
| packaging: install / disable / re-enable / uninstall | `tests/blender/package_suite.py` (isolated `BLENDER_USER_RESOURCES`) |
| saved defaults | `package_suite.check_saved_defaults` (used before the panel is drawn, after File › New and after opening a file with its UI) |
| clean unregister | `t_reregister_clean` (no handler, draw callback or timer left, also when one module fails) |
| render comparison (method C) | `tools/benchmark.py` (Cycles depth/normal/ID/mask comparison) |
| precision regression | `t_precision` (5 mm at 100 m, clip 0.01–1000) |
| geometry deviation warnings | `t_deviation_warnings` (no false positive for a default material) |
