# Manual QA results (MANUAL_QA.md U01–U14)

Environment for automated equivalents: Windows 11, Blender 5.3.0, RTX 3060 Ti, Vulkan and OpenGL; the same
GUI suite also passes in CI on Linux with Blender 4.5.17 LTS, 5.0.1, 5.1.2, 5.2.5 and 5.3.0 (Mesa software
OpenGL). Full environment list: [`QA_REPORT.md`](QA_REPORT.md).

> **Blocker (recorded, not skipped):** the human hands-on pass below has not been done. It is tracked
> in issue #9 together with the hardware that is not available (macOS/Metal, Linux hardware drivers,
> AMD/Intel GPUs). Until then, the "NOT TESTED (manual)" items stay open and no release is marked
> stable.

**Important:** no human clicked through these steps yet. "AUTOMATED" means a GUI test drives the same
operators/functions in a real GUI session with an analytic or Blender-derived expectation. That is
evidence, but it does not replace a hands-on pass (visual check, file browser, external apps). Items a
person must still do are marked **NOT TESTED (manual)**.

| ID | Check | Result | Evidence / what is still missing |
|---|---|---|---|
| U01 | No camera; switch persp/ortho; export | AUTOMATED PASS | `t_viewport_matrices` (both projections, Blender-projected pixel + depth), camera list unchanged (`snapshot`). Manual: NOT TESTED |
| U02 | Two 3D views at different angles | AUTOMATED PASS | `t_multi_area` (matrices from the invoking view; object left vs right), `t_multi_window` |
| U03 | File dialog, then save / cancel | PARTIAL | View frozen before the browser + explicit error when the view is gone (`t_view_lost`, `export_as` without invoke refused). Real browser save/cancel: **NOT TESTED (manual)** |
| U04 | Local view / hidden / collection exclusion | AUTOMATED PASS | `t_local_view`, `t_visibility` |
| U05 | Modifier / instance / non-uniform scale | AUTOMATED PASS | `t_modifier_and_scale`, `t_instances`, harness |
| U06 | Reversed near/far, fixed range, empty scene | AUTOMATED PASS (code) | `test_encode` (reversed, fixed, near==far error), `t_empty_scene`; preview and export use the same `normalize_depth`. Visual comparison preview vs. file: **NOT TESTED (manual)** |
| U07 | 1080p, tall, square, extreme sizes | AUTOMATED PASS | `t_sizes` (incl. rejection of 20000 px side and > 33.5 MP) |
| U08 | Same name, read-only folder, unicode | AUTOMATED PASS | collisions (`test_export`, `t_operator_export`), ACL-denied folder (`icacls`), unicode folder and name |
| U09 | Preview updating while view closed / file loaded / add-on disabled | AUTOMATED PASS | `t_preview_lifecycle` (closed view, `load_pre`), `t_reregister_clean` (disable with auto preview active), `t_preview_debounce` (no capture while navigating/editing). Feel of Auto Refresh in a heavy real scene: **NOT TESTED (manual)** |
| U10 | 20 captures, cancel, fault injection + retry | AUTOMATED PASS | `t_repeat_and_leak` (60), `t_fault_injection`, `t_resource_guard` (memory refusal, GPU allocation failure), `tools/stress.py` (8 × 4K, 8K, recovery). "Cancel": export is synchronous (no cancel step) |
| U11 | Re-read PNG/EXR in Blender and other apps | PARTIAL | Blender loader + own decoders agree (`t_operator_export`). Other apps (GIMP, Krita, Nuke, ComfyUI, PIL): **NOT TESTED (manual)** |
| U12 | Extension ZIP in a clean configuration | AUTOMATED PASS | `package_suite.py` (isolated user directory) |
| U13 | Scene before/after (camera, material, nodes, selection, frame) | AUTOMATED PASS | `snapshot()` compared in camera, fault, operator, preview tests |
| U14 | Edit mode, camera view, multiple windows | AUTOMATED PASS | `t_edit_mode`, `t_camera_view`, `t_multi_window` |

## Hands-on checklist for the owner (≈15 minutes, issue #9)

Detailed steps in Japanese: `docs/EXTENSION_SUBMISSION.ja.md` §2.

1. Install the [v0.3.2 release ZIP](https://github.com/marc2825/ViewPrism/releases/tag/v0.3.2) (Edit › Preferences › Get Extensions ›
   Install from Disk) in Blender 4.5 or 5.3.
2. Check the [README scene](../tests/viewprism.blend) against the teaser, then open a real project and check the pass rows in the ViewPrism sidebar.
   - The checkboxes change the file summary and the Export button text.
   - The **eye** shows a pass large; the same eye hides it again; the four thumbnails stay in the lower
     left corner.
   - The **gear** opens that pass's settings.
3. File list:
   - The files listed under Output are the files Export writes (saved .blend, `//viewprism/`).
   - With *Name Only* and an existing name, Export is disabled and says why.
4. Export As... saves; cancelling writes nothing.
5. Preview:
   - After orbiting, the preview turns darker and says it is outdated.
   - Refresh, or Auto Refresh, updates it without stutter in a heavy scene.
6. Switch Blender to Japanese (Preferences › Interface › Translation):
   - Labels, tooltips and messages are understandable.
   - Nothing is cut off at the default sidebar width.
7. Open the PNG/EXR files in the tools you actually use (e.g. image viewer, Krita/GIMP, Nuke, ComfyUI).
8. Undo history and the scene should be unchanged (Edit › Undo History shows no ViewPrism entries).
9. Save the settings as defaults (panel menu). They are used after restarting Blender, after opening
   another .blend and after File › New.
10. Note anything confusing in the panel; report back (issue #17 collects UI ideas).

Automated equivalents for the panel:

- `t_panel_states` (every panel, popover and menu drawn in 10 states, incl. Japanese)
- `t_planned_files`
- `t_preview_thumbnails`
- `t_preview_stays_current`

Human check: **NOT TESTED (manual)**.
