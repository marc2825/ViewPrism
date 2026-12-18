# Changelog

## Unreleased

### Internal
- Reorganized the documentation into a developer guide, one QA report and a roadmap under `docs/`,
  and shortened docstrings and comments. The add-on behaves the same.

## 0.3.2 — 2026-12-16 (pre-release)

- Added [the teaser scene for Blender 4.5 LTS](https://github.com/marc2825/ViewPrism/blob/v0.3.2/tests/viewprism.blend).
  Open it in camera view, select all four passes and use Camera Frame at 100% to reproduce
  the [README images](https://github.com/marc2825/ViewPrism/blob/v0.3.2/README.md).
- Reduced evaluated mesh copies, shared smooth vertices and skipped unneeded readbacks.
  PNG and EXR writing use less scratch memory. Large captures can fall back to tiles at the
  requested resolution and memory-constrained exports can encode one file at a time.
- Moved projection data into a uniform buffer to reduce per-object push constants to 64 bytes.
- Preserved the caller's GPU face culling state and rejected unsupported camera projections
  and singular camera transforms. Cleaned up partial registration and preview upload failures.
- Hardened output numbering, file reservations and Export As when a name, folder or overwrite
  setting changes. Kept the output formats and metadata version unchanged.
- Isolated Blender test profiles, protected existing check directories and kept the previous ZIP
  intact on build failure. Added checks for package contents, malformed test images and personal
  paths in the sample.

## 0.3.1 — 2026-12-16 (pre-release)

Fixes and cleanup before the submission to extensions.blender.org. Files and metadata keep the same
format (`format_version` 1).

### Fixed
- **Saved defaults** are used from the start. Before, they were ignored until the panel had been drawn
  once (an export from a shortcut or script used the factory settings), and they were lost after
  opening a file with its UI or File › New.
- **Camera frame size** matches Blender's render when the percentage scale does not divide evenly: 1920 × 1080
  at 33 % is 633 × 356, not 634 × 356.
- The time in the result message covers the whole export, not only the capture.
- Paths in metadata text are also redacted when they contain spaces or are quoted; before, the part
  after the first space stayed readable (#20).
- *Export As* keeps a name such as `wall_normal` as typed. A pass suffix is removed only when you pick
  an existing file (`wall_normal.png`).
- Disabling the add-on cleans up everything even if one part fails (#21).

### Faster in large scenes
The images are bit-identical to before. Times are for one 1574 × 888 capture (Windows, RTX 3060 Ti).
- Linked duplicates (Alt+D) share one copy of their mesh: 3000 objects with 5120 triangles each take
  0.07 s instead of 1.8 s, and about 0.25 GB of memory instead of 2.2 GB.
- High-poly meshes are read faster: 3.9 million triangles take 0.55 s instead of 1.6 s, the same amount
  made of quads 0.78 s instead of 1.2 s.
- Objects outside the image are not uploaded or drawn. Close views of large scenes gain the most.
- A scene whose geometry does not fit into memory is refused with a message.
- Auto Refresh turns itself off, with a message, when one preview takes longer than 3 seconds, because
  Blender cannot be used during that time. Refresh still works.

### Changed
- The preview's draw and scene-update handlers exist only while a preview is shown (#21).
- No native calls for file writing any more (#21). Drives without hard links on macOS and Linux
  (FAT/exFAT, some shares) use the verified exclusive placeholder directly instead of the system's
  no-replace rename that 0.3.0 tried first. The only native call left asks Windows for the available memory.
- American spelling in the interface ("Color", "Gray"), as Blender uses it.

### Internal
- The PNG/EXR decoders used for verification moved out of the add-on to `tools/image_decoders.py`. They
  report every malformed file as an error; a damaged EXR header could make them loop forever (#20).
- Unused functions, the class registration at import time and duplicated setting/size logic are gone.

## 0.3.0 — 2026-11-27 (pre-release)

A redesigned, easier panel with thumbnails of all four passes and a Japanese interface. Capture and
file output are unchanged (same files and metadata `format_version` 1 as 0.2.0).

### Redesigned panel
- **One row per pass.** Export checkbox, the files it writes (e.g. `PNG 8 + EXR`), an eye button that
  shows the pass over the viewport, and a gear button with every setting of that pass. The *Formats*
  and *Advanced* sub-panels are gone; each setting now has one place.
- **Files to write.** The Output section lists exactly the files Export will write: names with the
  next free number, folder, file type. Names that already exist are marked, and Export stays disabled
  (with the reason) until you choose *Add Number*, *Overwrite* or another name.
- **Clearer actions and messages.**
  - Export says what it does ("Export 2 Passes") and is disabled, with a reason, when no pass or no
    file type is selected.
  - Errors say how to fix them.
  - Warnings and errors use different icons.
  - The result of an export is dimmed (and an error hidden) once the settings change.
  - A wait cursor shows during exports.
- **Simpler wording.** "Add Number" / "Name Only" instead of "Auto Number" / "Exact Name", no
  truncated or duplicated labels, the folder shown by name, and descriptions for the PNG bit depths.
  The panel menu holds the documentation link and the defaults; the preferences now say that defaults
  cover every setting.
- **Japanese.** The panel, tooltips, messages and the preview text follow Blender's interface language.
  English stays the default.

### Preview
- **Thumbnails of all four passes** in the lower left corner of the viewport, from the same capture.
  The preview capture takes the same time; re-encoding after a display change takes about 4 ms more.
- The eye button of a pass shows it large; the same button hides it again.
- An outdated preview is drawn darker, with its status at the top of the viewport (no longer under the
  header or in a corner).
- Fixed: changing an add-on setting marked a fresh preview as outdated.
- Fixed before the release (independent review):
  - A different normal shading or ID mode marks the preview outdated only while it differs; display
    settings still apply meanwhile.
  - A new preview resolution is picked up by Auto Refresh.
  - A preview that shows nothing (no overlay, no thumbnails) stops instead of capturing in vain.
  - Thumbnails keep their aspect in very wide views, do not vanish in tall ones, and leave room for the
    sidebar.
  - Opacity and pass toggles no longer re-encode the preview.
  - Hiding object types in the viewport marks the preview outdated.
- The file list:
  - is cached longer when the folder is slow to list (network drives);
  - lets the drive decide names that differ only in case;
  - predicts Export As names for an unsaved .blend.
- Messages from capture and file writing (view, size, memory, GPU, name and depth-range errors,
  capture warnings) are shown in Japanese too; the metadata keeps English.

### Fixed (review findings, #15)
- A lock file left by a crash no longer skips its file number forever. A lock older than 15 minutes
  whose files do not exist is reused.
- Drives without hard links (macOS/Linux FAT/exFAT, some shares): files are now published with the
  system's atomic no-replace rename where available. The exclusive placeholder remains the last resort,
  and it now checks that the placeholder is still its own before swapping it.
- Paths in metadata text: one-segment absolute paths (`/tmpfile`) are redacted too, and URLs are no
  longer mistaken for drive paths.
- The verification decoders (PNG/EXR) refuse oversized images and never inflate more data than the
  image needs.
- Tests: the read-only folder test is skipped, with the reason, when run as root.

## 0.2.0 — 2026-11-27 (pre-release)

Safer exports, privacy options for metadata, memory guards and a smoother auto preview. No new pass
types; files written by 0.1.0 and 0.2.0 have the same format (metadata `format_version` 1).

### Export safety and metadata privacy (#4)
- No-clobber publication: without overwrite, files are published with a rename that never replaces
  (Windows) or a hard link (elsewhere). A file created by another writer in the meantime is never
  replaced. Drives without hard links (FAT/exFAT, some network shares) use an exclusive placeholder.
- Automatic numbering reserves its number with an exclusive lock file (safe across processes).
- Dangling symlinks count as existing files; symlinks pointing outside the folder are refused.
- Failed files are recorded in metadata as stable error codes with fixed messages (no paths). Free
  text in metadata is path-redacted. Detailed errors stay in the local report.
- New *Metadata Names: Anonymized* option (neutral labels instead of object/camera names).

### Resource limits and responsiveness (#5)
- Memory guard: a capture or export that cannot fit into the memory that can still be allocated is
  refused with a clear message (lower the resolution or close other programs); one that would make the
  system page shows a warning. GPU allocation failures are reported as a GPU error and the next capture
  works again.
- Lower peak memory while exporting (chunked encoders, streamed PNG compression): an 8K export of all
  passes now needs no memory beyond the capture itself (+3.7 GB instead of +5.3 GB in the stress scene).
  Output files are bit-identical.
- Auto preview refreshes only once the view and the scene have been still, so orbiting or dragging in
  heavy scenes no longer stutters.

### QA and CI (#5)
- Stress test tool (`tools/stress.py`) and `docs/QA_REPORT.md` with every verified and untested
  configuration.
- CI: Blender 4.5, 5.0, 5.1, 5.2 and 5.3 on Linux; 4.5 and 5.3 on Windows (background); manual macOS
  probe. Actions pinned to commit SHAs, hashed Python requirements, no persisted checkout credentials,
  Blender archives re-verified every run, release publishing isolated from the build job.
- Secret scanning in CI: gitleaks over the whole history with a canary that must be detected, and the
  repository privacy scan (e-mails, user paths, credential formats, PNG metadata) over tree and history.
- Fixed: dangling-symlink collisions on Windows were reported as "outside the folder" (still refused).
- CI Python dependencies are kept per Python version (NumPy 2.5 dropped Python 3.11), so dependency
  updates cannot break the Python 3.11 tests again.

### Fixed after the pre-release code review
- A file that was written could be reported as failed on Windows when a scanner or sync client held
  the temporary name (publication is now a single no-replace rename there).
- Exports without overwrite no longer fail on macOS/Linux drives without hard links.
- The memory estimate matches the measurements (160 instead of 220 bytes per pixel), so exports that
  fit are no longer refused; size limits are checked before memory; the low-memory warning appears once.
- Very long base names are rejected up front instead of failing every file (temporary-name length).
- An unknown metadata privacy mode is rejected before anything is written (API use only).

### License and rights (#6)
- License confirmed as GPL-3.0-or-later. `LICENSE` is now included in the extension ZIP; SPDX headers
  in all source files; rights, naming and listing documentation (`docs/SECURITY_AND_RIGHTS.md`,
  `docs/NAMING.md`, `docs/EXTENSION_LISTING.md`).

## 0.1.0 — 2026-11-26 (pre-release)

Complete rewrite of the former "Depth Renderer" add-on as **ViewPrism — Viewport Pass Exporter**
(developed under the working name "ViewPass"; renamed on 2026-11-26).

### Added
- One-pass GPU capture (GPU module only) of depth, camera-space normal, object ID and mask from the
  current 3D viewport, pixel-aligned by construction.
- Camera-frame export in camera view; centred crop for custom aspect ratios; positive depths in free
  orthographic views (origin on the near plane, recorded in metadata).
- Logarithmic/linear remapped visibility depth: no z-fighting between surfaces millimetres apart at the
  default clip range.
- Evaluated geometry: modifiers, geometry nodes, collection and geometry-node instances, edit-mode edits;
  viewport visibility rules (hide, collection exclude/hide, local view, local collections, type filters).
- ID modes: per source object, per instancer, per instance.
- Export: PNG 8/16-bit and OpenEXR (float32/uint32, ZIP) written directly (no colour management, no
  image datablocks); metadata JSON; collision pre-check, auto numbering, atomic writes, per-file error
  reports; parallel encoding.
- Display-only preview overlay with manual or debounced auto refresh.
- Warnings for viewport/render modifier differences, shader displacement, transparency, unsupported
  object types, Wire/Bounds display, viewport clipping region.
- Settings kept out of .blend files; persistent defaults in preferences.
- Blender Extension manifest (Blender 4.5+) and build/validate tooling; test suites (pure, GUI/GPU, package
  lifecycle), benchmark with Cycles/EEVEE comparison, evidence collection.

### Fixed during verification
- Blender 4.5: GPU readback into flat buffers (4.5's default Buffer is not NumPy-viewable).
- OpenGL framebuffers are no longer cached across captures (they belong to one window's context;
  reusing one after its window closed crashed Blender 4.5).
- Redraw before capturing after windows were opened/closed (no current GPU context otherwise).
- `GPUTexture.filter_mode` is 5.x only (feature-guarded); `PATH_SUPPORTS_BLEND_RELATIVE` feature-probed.

### CI/CD
- GitHub Actions: lint, pure tests (Windows/Linux), Blender 4.5 LTS + 5.3 full checks on Linux,
  tag-triggered draft release with the validated ZIP; Dependabot for Actions.

### Name, logo and roadmap
- Renamed to ViewPrism: package `viewprism`, extension id `viewprism`, operators `viewprism.*`, sidebar
  tab "ViewPrism", default folder `//viewprism/`, metadata format `viewprism-meta`. A small `viewpass`
  alias remains at the repository root only for the unchanged independent harness (not packaged).
- Logo set in `branding/` (SVG source + rendered PNGs, `tools/make_logo.py`).
- `ROADMAP.md` for planned features (clipboard, ControlNet presets, Line Art/AO, sequences, ...).

### License
- The manifest declares GPL-3.0-or-later. The 0.1.0 ZIP has no `LICENSE` file (it was added after this
  release, see 0.2.0); the license text is attached to the 0.1.0 release page.

### Removed
- Legacy `bgl`-based implementation (non-functional) and `memo.txt`.
