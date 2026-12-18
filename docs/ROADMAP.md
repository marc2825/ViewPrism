# ViewPrism roadmap

Open work and proposals after 0.3.2. No versions or dates are set. The [README](../README.md)
describes what works today.

Priorities: correct output, then an untouched scene, then the UI, then more features. Every feature
ships with tests whose expected values do not come from ViewPrism, and approximations are labelled as
such in the UI, the metadata and the docs.

## Release

- **Blender Extensions.** The owner checks the published ZIP by hand and submits it
  ([steps](EXTENSION_SUBMISSION.ja.md)). Moderator requests become 0.3.x releases.
- **Hands-on QA and hardware** ([#9](https://github.com/marc2825/ViewPrism/issues/9)). Nobody has
  clicked through the [manual checks](QA_REPORT.md#manual-qa) yet. macOS (Metal), AMD and Intel GPUs
  and Linux hardware drivers are untested.
- **Feedback.** Collect feedback from people who use depth, normal or ID images (illustration,
  compositing, AI guides) before adding features. UI ideas are in
  [#17](https://github.com/marc2825/ViewPrism/issues/17).
- **Name.** "ViewPrism" was kept without a formal trademark search ([NAMING.md](NAMING.md)).

## Features

| Feature | Approach | Done when |
|---|---|---|
| **Frame range export** | Scene or custom range, files `<name>_<frame>_<pass>.<ext>`. One depth display range for the whole sequence (fixed, or measured in a first pass). Modal operator with progress and cancel; the frame is restored on success, cancel and error. | Per-frame depth and ID at known pixels in an animated analytic scene; scene unchanged afterwards; a cancelled export leaves a consistent, reported set of files; memory flat over 200 frames |
| **ControlNet / ComfyUI presets** | Presets that set display encodings only: depth polarity and range, normal axes (Flip X/Y exists), background, sizes rounded to multiples of 8 or 64, names. Raw EXR and metadata unchanged. | Each convention verified against a primary source (model card or preprocessor code); golden tests per preset. No preset without a verified convention |
| **Clipboard image** | Copy the previewed pass as an 8-bit image. Windows first (`CF_DIB` and PNG through ctypes); needs the `clipboard` permission. | A real round trip checked through the Win32 API and an independent reader, without overwriting the user's clipboard in automated tests |
| **Line Art (edge approximation)** | Edges from depth discontinuities, normal creases and ID boundaries, labelled as an approximation (not Freestyle or Grease Pencil Line Art). | Silhouettes and creases of analytic scenes within ±1 px, no edges inside flat faces |
| **Screen-space AO** | From depth and normal with a fixed sample pattern, labelled as an approximation. | Deterministic output; difference to Cycles' AO pass reported, not claimed |
| World-space normals, position pass | The same draw with extra outputs; the metadata records the space. | Analytic checks like the camera-space normal tests |
| Selection mask, material IDs | Mask or ID limited to selected objects; material index as ID. | Visibility and selection tests; complete ID map |
| Multilayer EXR | All raw passes in one file. | Round trip with the test decoders and Blender's loader |
| Anti-aliased display passes | Optional supersampled depth, normal and mask PNGs; raw data and IDs stay single-sample. | Documented difference; IDs never blended |
| Clipping region (Alt+B) | Apply the region's clip planes; today ViewPrism only warns. | Analytic clipped scene |
| Viewport colour image | `draw_view3d`, kept apart from the data passes. | Same size and framing as the data passes |

## Performance

- **Mesh cache across captures**, invalidated on depsgraph updates, for a faster Auto Refresh in large
  scenes.
- **Fewer Python calls per instance.** `collect` still costs about 5 µs per instance; batched
  matrices or GPU instancing would help scenes with 100,000 instances and more.
- **Images above 33.5 megapixels.** Tiles exist since 0.3.2 as a memory fallback; the size limit
  itself is unchanged.
