<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="branding/viewprism-wordmark-dark.png">
    <img alt="ViewPrism - Viewport Pass Exporter" src="branding/viewprism-wordmark-light.png" width="560">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/marc2825/ViewPrism/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/marc2825/ViewPrism/actions/workflows/ci.yml/badge.svg?branch=main"></a>
  <a href="https://github.com/marc2825/ViewPrism/releases"><img alt="Release" src="https://img.shields.io/github/v/release/marc2825/ViewPrism?include_prereleases&amp;sort=semver&amp;label=release"></a>
  <img alt="Blender 4.5 LTS – 5.3" src="https://img.shields.io/badge/Blender-4.5%20LTS%20%E2%80%93%205.3-e87d0d">
  <a href="LICENSE"><img alt="License: GPL-3.0-or-later" src="https://img.shields.io/badge/license-GPL--3.0--or--later-blue"></a>
  <img alt="Platforms tested" src="https://img.shields.io/badge/tested-Windows%20%7C%20Linux-4c78dd">
</p>

# ViewPrism — Viewport Pass Exporter

[日本語](README.ja.md)

Export pixel-aligned **Depth**, **Normal**, **Object ID** and **Mask** images from the 3D viewport you
are looking at, in one click. No camera, no compositor, no render settings, and nothing in your scene
changes.

![Depth, normal, object ID (display colours) and mask exported from one viewport](docs/images/passes_grid.png)

**[Download the teaser scene](tests/viewprism.blend)** · Blender 4.5 LTS · 1.3 MB · On GitHub choose **Download raw file**.

Open the file in camera view (Numpad 0 if needed). In the ViewPrism sidebar, enable all four passes,
keep **Camera Frame** on and set **Size** to **View** at **100%**. Export to get the same 640 × 360
images as above. The top row shows depth (near is white) and camera-space normals.
The bottom row shows object ID and mask. The colours show the IDs in the preview. The file stores integers.
Switch the ID setting from **Object** to **Instance** to give each of the five beads its own ID.

> **Pre-release** · Requires Blender 4.5 or newer. Local checks of ViewPrism 0.3.2 cover
> Windows 11 and NVIDIA with Blender 4.5.17 (OpenGL) and 5.3.1 (Vulkan and OpenGL).
> See the [QA report](docs/QA_REPORT.md) for previous CI runs and
> [#9](https://github.com/marc2825/ViewPrism/issues/9) for outstanding hands-on and hardware checks.

## Why

Blender's own passes are accurate but need a camera, view-layer passes, compositor or output setup and
a render, and they leave those changes in your file. ViewPrism draws the evaluated geometry of the
current view on the GPU and writes the data passes directly.

- **Current view, no camera.** Perspective, orthographic and camera views; when you look through a
  camera, the exact camera frame is exported (same framing as a render).
- **Nothing changes.** No objects, cameras, materials, nodes, passes or render settings are created or
  modified, no undo steps; settings are not saved into your .blend file.
- **Consistent passes.** Depth, normal, ID and mask come from the same fragment, so they
  are aligned by construction (`mask == finite depth == id > 0`).
- **Real data.** Planar depth in scene units as float EXR, signed camera-space normals, integer object IDs with
  any render engine, and a JSON file with matrices and the ID map.

## Install

1. Download `viewprism-<version>.zip` from [Releases](https://github.com/marc2825/ViewPrism/releases)
   (pre-releases are marked as such; a `.sha256` file is attached). Alternatively build it from source:
   `python tools/build_extension.py --blender "<path>/blender.exe"` → `dist/viewprism-<version>.zip`
2. Blender › Edit › Preferences › Get Extensions › ⌄ › **Install from Disk…** › choose the ZIP.
3. 3D Viewport › Sidebar (N) › **ViewPrism** tab.

## Use

![ViewPrism sidebar with the normal preview overlay](docs/images/ui_preview_normal.png)

1. **Passes**: tick what to export: **Depth**, **Normal**, **Object ID**, **Mask**. Each row shows the
   files it writes (e.g. `PNG 8 + EXR`). The **eye** shows that pass over the viewport (display only;
   click it again to hide it). The **gear** opens every setting of that pass: file types and bit depth,
   depth range and colors, normal axes, ID mode.
2. **Size**: **View** (viewport size × scale, or the render size in camera view) or **Custom**
   (width with the view's aspect, or width × height as a centred crop). The camera button chooses
   whether camera view exports the exact camera frame.
3. **Output**: folder (default `//viewprism/` next to the saved .blend), name and numbering. The box
   below lists exactly the files **Export** will write. Names that already exist are marked, and
   Export stays disabled until you choose *Add Number*, *Overwrite* or another name.
4. **Export N Passes** writes them. **Export As...** chooses the folder and name; the view is captured
   when you open the file browser.

The preview also shows small **thumbnails of all four passes** in the lower left corner of the
viewport, from the same capture. When the view or the scene changes, the preview is drawn darker and
says it is outdated. Refresh it, or turn on **Auto Refresh** (*Preview* sub-panel), which re-captures
once the view is still and turns itself off in scenes where one preview takes longer than 3 seconds.
The panel is available in English and Japanese; it follows Blender's interface
language.

## Output

| File | Content | Encoding |
|---|---|---|
| `<name>_depth.exr` | planar depth: distance along the view direction (−Z in view space), scene units | float32 `Z` (NaN = background) + `A` mask |
| `<name>_depth.png` | display depth: linear between near/far (Auto = nearest…farthest visible surface, or Fixed) | 8- or 16-bit gray; near = white by default; background = far colour (configurable) |
| `<name>_normal.png` | camera-space normal: +X right, +Y up, +Z towards the viewer | RGB = n × 0.5 + 0.5, 8/16-bit, optional Flip X/Y; background black or (0.5, 0.5, 1) |
| `<name>_normal.exr` | signed normals | float32 `R G B` + `A` mask |
| `<name>_id.png` | object ID, 0 = background | 16-bit gray, pixel value = ID (max 65 535) |
| `<name>_id.exr` | object ID | 32-bit unsigned integer channel `id` |
| `<name>_mask.png` | foreground mask | 8-bit, 255 = foreground |
| `<name>_meta.json` | view/projection matrices, resolution, frame, depth range and direction, ID → object name map, warnings, timings | JSON (no absolute paths) |

Conventions: pixel rows top to bottom, samples at pixel centres, one sample per pixel (no
anti-aliasing), no colour management. IDs are assigned by sorted object name per capture (per source
object by default; per instancer or per instance optional).

**Metadata and privacy.** By default the JSON contains object names (that is what an ID map is for)
and, in camera view, the camera name. *Output Details → Names: Anonymized* writes neutral labels
(`object_1`, …) instead and drops names from warnings; ids, images and camera matrices are unchanged.
Error entries never contain file system paths. Keep in mind that the images themselves, the file names
you choose and the camera geometry can still reveal what is in your scene.

**Safe writing.** Overwrite is only available with *Name Only*. Automatic numbering reserves
the next free number across Blender processes. On macOS and Linux drives without hard links,
ViewPrism creates and verifies an exclusive empty placeholder before the final rename. Avoid
other programs replacing these placeholders while an export is running.

In a free orthographic viewport the depth origin is moved back to the near clipping plane so all depths
are positive (recorded in the metadata). In camera view the depth is measured from the camera like the
render's Depth pass. Measured against Cycles from the same camera: p99 relative depth error 4e-6,
normals 0.02°.

## Limitations

- Geometry only: shader displacement, bump/normal maps, alpha transparency, volumes, hair/curves, point
  clouds and Grease Pencil are not represented. ViewPrism warns about displacement, transparency and
  objects whose viewport and render modifiers differ, and lists unsupported visible objects.
- Objects displayed as Wire/Bounds are skipped. The viewport clipping region (Alt+B) is not applied.
- Camera Frame supports perspective and orthographic cameras. Panoramic and custom projections are unsupported.
- For large images, ViewPrism can render in tiles when memory is tight or a full GPU target cannot
  be allocated. Resolution stays the same. Tiling takes extra time and still needs RAM for the
  finished passes. The metadata records when it was used.
- Aliased edges (single sample per pixel), like Cycles' data passes.
- No animation/sequence export yet.
- Max. 16 384 px per side and 33.5 MP per image; object ID PNG max 65 535 (use EXR above).
- Speed depends on the scene, driver and available memory. See [measurements and test scenes](docs/PERFORMANCE.md)
  for capture, encoding and writing times.

## Alternatives

If you already have a camera and a compositor setup, Blender's own passes are the reference (and also
cover shading effects). Many AI-oriented add-ons render via the camera and compositor, and some
change or wipe compositor setups. See [docs/COMPETITORS.md](docs/COMPETITORS.md) for a sourced
comparison, including where ViewPrism is *not* better.

## Development

```
# pure tests (no Blender UI; uses Blender's bundled Python with NumPy)
"<blender dir>/5.3/python/bin/python.exe" -m unittest discover -s tests/pure
# everything: independent harness, GUI/GPU suite per backend, build, package lifecycle (+ --bench)
python tools/run_all_checks.py --blender "<path>/blender.exe"
```

CI (GitHub Actions) runs lint, the pure tests on Windows/Linux, secret and privacy scans of the whole
history, the full Blender checks on Linux for Blender 4.5 LTS, 5.0, 5.1, 5.2 and 5.3 (Xvfb + Mesa
software OpenGL), and background checks on Windows for 4.5 LTS and 5.3. A `vX.Y.Z` tag publishes the
validated ZIP and its SHA-256 as a GitHub release (pre-release below 1.0).

- `viewprism/` — the add-on (pure modules `projection`, `encode`, `png`, `exr`, `export`, `writer` do not
  import `bpy`). The UI and the tests use the same entry point: `viewprism.capture.capture(context, request)`.
- `viewpass-dev/` — the independent verification harness and specification (kept unchanged).
- Design: [docs/decisions/0001-renderer.md](docs/decisions/0001-renderer.md) · Status:
  [docs/STATUS.md](docs/STATUS.md) · Tests: [docs/TEST_MATRIX.md](docs/TEST_MATRIX.md) ·
  [CONTRIBUTING.md](CONTRIBUTING.md)

## License

ViewPrism is free software: you can redistribute it and/or modify it under the terms of the **GNU
General Public License, version 3 or (at your option) any later version** (`GPL-3.0-or-later`). See
[LICENSE](LICENSE). Copyright © 2026 marc2825.

The same license covers the sample scene and the media in `branding/` and `docs/images/`.
It does not grant rights to use the ViewPrism name or logo as a trademark for other products.
