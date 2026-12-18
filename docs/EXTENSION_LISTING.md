# Blender Extensions listing — ViewPrism 0.3.2

What goes into the extensions.blender.org form, and answers for the review. The submission steps
and the owner's checks are in [EXTENSION_SUBMISSION.ja.md](EXTENSION_SUBMISSION.ja.md). Check the
text against the [moderation guidelines](https://developer.blender.org/docs/features/extensions/moderation/guidelines/)
before submitting.

## Package

Use [viewprism-0.3.2.zip](https://github.com/marc2825/ViewPrism/releases/download/v0.3.2/viewprism-0.3.2.zip)
from the [release](https://github.com/marc2825/ViewPrism/releases/tag/v0.3.2) and compare it with its
`.sha256`. `tools/build_extension.py` and the release workflow have checked that it:

- validates with `blender --command extension validate`, and its version matches the tag;
- holds only the add-on sources and `LICENSE` (GPL-3.0-or-later), byte for byte as in the repository,
  with no images, wheels, binaries or private data;
- installs, exports, disables, re-enables and uninstalls in a clean user directory
  ([QA report](QA_REPORT.md)).

## Fields read from the ZIP's manifest

They come from `blender_manifest.toml` and change only with a new upload.

| Field | Value |
|---|---|
| Name | ViewPrism |
| Extension id | `viewprism` |
| Version | 0.3.2 |
| Tagline (one line, no final punctuation) | Viewport Pass Exporter: aligned depth, normal, ID and mask |
| Type | Add-on |
| Tags | 3D View, Render, Import-Export |
| Blender | 4.5.0 or newer (no maximum) |
| Platforms | all (pure Python, no binaries) |
| License | SPDX:GPL-3.0-or-later (`LICENSE` inside the ZIP) |
| Copyright | 2026 marc2825 |
| Maintainer | marc2825 |
| Website | https://github.com/marc2825/ViewPrism |
| Permissions | `files`: "Write exported images and metadata to the chosen folder" |

## Description (Markdown, paste as is)

```markdown
ViewPrism exports pixel-aligned **depth, normal, object ID and mask** images from the 3D Viewport you are looking at. One click: no camera, no compositor, no render settings, and nothing in your scene changes.

### What you get
- **Depth**: planar camera-space distance in scene units as float EXR, plus a normalized 8- or 16-bit PNG (automatic or fixed range, near = white or black).
- **Normal**: camera-space normals as 8/16-bit PNG (optional X/Y flip) or float EXR.
- **Object ID**: integer IDs per object, per instancer or per instance, as 16-bit PNG or 32-bit integer EXR. The same with any render engine.
- **Mask**: foreground / background.
- A **JSON** file with the view and projection matrices, the depth range, the ID map and any warnings. Object names can be anonymized.

### How it works
All passes come from the same visible surface at each pixel, including evaluated modifiers, Geometry Nodes instances and edit-mode changes. Use a perspective or orthographic viewport, or export a perspective or orthographic camera frame. When a large GPU target cannot be allocated, ViewPrism can retry in tiles at the requested resolution.

### The panel
- One row per pass: tick it to export it, see which files it writes, show it over the viewport (eye button) and open all of its settings (gear button).
- Before you export, the panel lists exactly the files that will be written. Names that already exist are marked, and nothing is overwritten unless you choose to.
- Thumbnails of all four passes in the corner of the viewport, from one display-only capture. An outdated preview is drawn darker; Auto Refresh updates it once the view is still.
- English and Japanese, following Blender's interface language.

### Safe by design
- Automatic numbering reserves a free name. With Name Only, you can explicitly enable Overwrite. Each failed file is reported.
- Settings are not saved in your .blend file, and no images or other data are added to it.
- Checks available memory before large exports (up to 33.5 megapixels).
- No telemetry or automatic network connections. Exports go to the folder you choose.

### Limitations
- Geometry only: shader displacement, bump/normal maps, transparency, volumes, hair and Grease Pencil are not represented (warnings cover common cases).
- One sample per pixel (no anti-aliasing). No animation or sequence export yet.

### Tested on
- Windows 11 with an NVIDIA RTX 3060 Ti on Blender 4.5.17 LTS (OpenGL) and 5.3.1 (Vulkan and OpenGL).
- Linux CI with Mesa software OpenGL on Blender 4.5.17 LTS, 5.0.1, 5.1.2, 5.2.5 and 5.3.0.
- Reports are welcome for macOS (Metal), AMD and Intel GPUs, and Linux hardware drivers.

[Download the scene in the screenshots](https://github.com/marc2825/ViewPrism/blob/v0.3.2/tests/viewprism.blend). Open it in camera view, enable all four passes and use View at 100% with Camera Frame enabled.

Source code, documentation and issue tracker: https://github.com/marc2825/ViewPrism
```

## Media

Upload each file once: the platform rejects a file that was already uploaded anywhere on it.

The 0.3.2 screenshots and featured image use the [README scene](../tests/viewprism.blend).
[How to regenerate them](DEVELOPMENT.md#sample-scene-and-images).

| Slot | File | Size | Notes |
|---|---|---|---|
| Icon (required, PNG) | `branding/viewprism-icon-256.png` | 256 × 256 | |
| Featured image (required; shown on cards and the home page) | `branding/viewprism-featured-1920x1080.png` | 1920 × 1080 | logo, three feature lines, the four passes |
| Preview 1 | `docs/images/ui_preview_normal.png` | 1583 × 886 | normal pass over the viewport, the four thumbnails and the panel |
| Preview 2 | `docs/images/ui_panel.png` | 1583 × 886 | panel after an export: per-pass rows, the files the next export writes, thumbnails |
| Preview 3 | `docs/images/passes_grid.png` | 1286 × 726 | the four exported passes |
| Preview 4 | `docs/images/ui_preview_normal_ja.png` | 1583 × 886 | the same in Blender's Japanese interface |
| Preview 5 (optional) | `docs/images/ui_preview_depth.png` | 1583 × 886 | depth pass over the viewport |

Every image is original: generated by `tools/make_logo.py` and `tools/make_screenshots.py` from the
scene built by `tools/make_sample.py`. There is no Blender logo and no third-party asset. The UI
screenshots come from an empty, isolated user profile, so no recent files or paths are visible. PNG
text/EXIF/time chunks are stripped (`tools/privacy_scan.py` checks this in CI). The media are not
inside the ZIP.

## Suggested answers for the review

- **Why `files` permission?** The add-on writes the exported PNG/EXR/JSON files to the folder chosen in
  the panel (default `//viewprism/` next to the saved .blend). It checks directory entries and file
  metadata to avoid collisions. Temporary files and reservations stay in that directory.
- **Network and telemetry** — No automatic connections or telemetry. The Documentation menu item
  asks Blender to open the GitHub README in the browser when clicked.
- **Dependencies** — Blender includes NumPy. There are no wheels.
- **Scene changes** — The add-on leaves the scene and render settings untouched. Session settings
  live on the window manager. Users can explicitly save defaults in add-on preferences.
- **Why `concurrent.futures`?** Compression releases the GIL, so the add-on can encode and write
  files concurrently. Low-memory exports use a single worker. The operator waits for all workers
  to finish before returning. Worker functions receive NumPy arrays and file paths. They never use `bpy`.
- **Why `ctypes`?** The Windows memory check uses `GlobalMemoryStatusEx` from kernel32 to read how much memory is
  free. Linux reads `/proc/meminfo` and macOS uses a soft estimate based on installed RAM.
  The check can warn or decline an export. It cannot predict GPU driver failures.
- **Which operators does the add-on call through `bpy.ops`?** *Export* invokes *Export As* when a
  relative path needs a saved .blend. The folder button uses `wm.path_open`. When the window set
  changes, the add-on uses `wm.redraw_timer` to redraw once before a
  capture. This avoids a Blender 4.5 crash during off-screen drawing.
- **Handlers and timers:** the draw handler, the depsgraph handler and the timer of the preview exist
  only while a preview is shown. The depsgraph handler only marks the preview as outdated. One
  `load_pre` handler closes the preview and a `load_post` handler reapplies defaults. An idle timer
  releases cached GPU textures after 30 seconds. Disabling the add-on removes these callbacks.
