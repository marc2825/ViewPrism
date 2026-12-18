# Performance and accuracy

All measurements ran on Windows 11 Pro with an Intel i7-12700F, 16 GB RAM and an NVIDIA GeForce
RTX 3060 Ti (8 GB, driver 610.88), each in a fresh `--factory-startup` GUI process. Scenes are
procedural, with no third-party assets. How to run the tools is in the
[developer guide](DEVELOPMENT.md#stress-test-and-benchmark). Times are wall clock; the GPU part ends
with the synchronous readback, so drawing and readback cannot be separated.

## Capture time

Blender 5.3.0, Vulkan, 1920 × 1080 camera frame, 5 processes per scene (2026-11-26). "Cold" is the
first capture of a process (shader compilation, target allocation), "warm" the 7 captures after it
(35 samples, so p95 is only indicative). Raw data:
[`benchmark__summary.json`](evidence/2026-11-26/benchmark__summary.json).

- **simple**: ground plane and 12 cubes (146 triangles, 13 objects)
- **complex**: ground, 30 smooth UV spheres and 2,500 scattered icospheres from Geometry Nodes
  (1,103,042 triangles, 2,632 draw items, 33 unique meshes)

| Scene | Cold, median / p95 | Warm, median / p95 | Encode and write 6 files, median |
|---|---|---|---|
| simple | 58 / 86 ms | 45 / 58 ms | 138 ms |
| complex | 204 / 338 ms | 182 / 321 ms | 257 ms |

| Warm median | collect | upload | GPU draw and readback | arrays |
|---|---|---|---|---|
| simple | 0.9 ms | 0.1 ms | 14.5 ms | 26.8 ms |
| complex | 81.2 ms | 5.1 ms | 65.4 ms | 30.6 ms |

The six files are depth PNG 8 and EXR, normal PNG 8, ID PNG 16, mask PNG 8 and the metadata, encoded
in four threads. In `t_repeat_and_leak` (640 × 480, 40 captures with redraws) a capture takes
8–11 ms and memory stays flat on both backends.

**0.3.2 against 0.3.1** (Blender 5.3.1, Vulkan, the complex scene; four processes in the order
0.3.1, 0.3.2, 0.3.2, 0.3.1, each with a cold capture and nine warm ones, without encoding):

| Version | Warm median per process | Pooled warm median (18 captures) |
|---|---|---|
| 0.3.1 | 264.4 and 270.4 ms | 264.9 ms |
| 0.3.2 | 219.1 and 225.9 ms | 222.7 ms |

The median fell by about 16 %: shared smooth vertices, direct reads of the evaluated mesh and fewer
copies. Submitting both face windings costs index memory and GPU time, so scenes limited by triangle
throughput can behave differently. The depth EXR, depth PNG, ID PNG and mask PNG were identical
across the four runs; one normal PNG of 0.3.1 differed by one 8-bit level at one pixel.

## Compared with Blender's render passes

The same scenes and camera at 1080p, rendered with the view-layer Depth and Normal passes (and Object
Index for Cycles) to a multilayer EXR. Cycles ran on the CPU with 1 sample, no denoising, 0 bounces
and a 0.01 px box filter. Times include writing the EXR.

| Scene | EEVEE, 1 sample | Cycles CPU, 1 sample |
|---|---|---|
| simple | 0.28 s, 0.19 s | 0.30 s, 0.27 s |
| complex | 0.35 s, 0.30 s | 0.41 s, 0.41 s |

A ViewPrism export (capture and files) takes about 0.18 s in the simple scene and 0.44 s in the
complex one: in the same range as an EEVEE pass render that is already set up, not faster. Its
advantage is that it needs no camera, passes, compositor or output setup and changes nothing. The
methods also differ (the renderers shade and write Combined), so no speed ratio is claimed. A first
EEVEE render in a process can take seconds for shader compilation (4.0 s once).

**Accuracy against Cycles.** Interior pixels are foreground in both results, eroded by 2 px to leave
out silhouettes, where the single sample may hit another surface.

| Metric | simple | complex |
|---|---|---|
| Foreground pixels, ViewPrism / Cycles | 1,927,680 / 1,927,680 | 1,927,680 / 1,927,680 |
| Mask disagreement | 0 | 0 |
| Depth error, median / p99 | 3.4e-5 / 1.5e-4 units | 5.7e-6 / 1.5e-4 units |
| Relative depth error, p99 / max | 4.2e-6 / 0.080 | 4.3e-6 / 0.128 |
| Normal angle, median / p99 | 0.017° / 0.027° | 0.015° / 0.027° |
| Object ID agreement, interior | 99.9999 % | 99.998 % |

The maxima are single pixels at depth discontinuities. The p99 values confirm that ViewPrism's depth
is the same planar camera Z as Cycles' Depth pass, and that the camera frame matches the render. The
same comparison for 0.3.2 (complex scene) gave identical masks, p99 relative depth error 4.30e-6,
median normal error 0.015° and 99.9983 % ID agreement.

## Large scenes

Blender 5.3.1, Vulkan, 1574 × 888, all passes, median of 5 captures. "Before" is 0.3.1 without these
changes. Depth, normal, ID and mask, the ID map and the warnings are bit-identical before and after,
also for 42 combinations of ID mode, normal mode and Edit Mode with shared meshes that have their
own modifiers or shape keys, and with meshes made and instanced inside Geometry Nodes.

| Scene | View | Before | After |
|---|---|---|---|
| 3,000 linked duplicates of a 5,120-triangle mesh (15.4 M triangles drawn) | whole scene | 1.77 s | 0.07 s |
| | close up | 1.72 s | 0.06 s |
| 12 separate triangle meshes, 3.9 M triangles | whole scene | 1.58 s | 0.55 s |
| | close up | 1.51 s | 0.24 s |
| 12 separate quad meshes, 3.8 M triangles | whole scene | 1.19 s | 0.78 s |
| | close up | 1.20 s | 0.54 s |
| 4,000 separate small meshes | whole scene | 0.32 s | 0.23 s |
| | close up | 0.31 s | 0.17 s |
| 40,000 instances of one mesh | whole scene | 0.40 s | 0.31 s |
| | close up | 0.36 s | 0.28 s |

- Meshes are recognised by their evaluated data, so objects that share it are read and uploaded
  once. The memory peak of the first scene fell from 2.2 GB to 0.25 GB.
- Corner indices are copied in one block (`.corner_vert` into a C `int` array): 0.1 ms instead of
  50 ms with `loops.vertex_index` for 330,000 triangles.
- Objects whose bounding box lies entirely beyond one side of the view are not uploaded or drawn
  (`projection.outside_view`); they keep their IDs and warnings.
- About 5 µs per instance remain in Python (`collect`): 400,000 instances take about 2 seconds.
  Auto Refresh turns itself off when a preview takes longer than 3 seconds.

## Stress test

Ground plane, 20 UV spheres and 40,000 icosphere instances from Geometry Nodes (3,412,562
triangles), all passes; the export writes depth PNG 16 and EXR, normal PNG 8, ID PNG 16, mask PNG 8
and the metadata. "Process" is the growth of the Blender process's private bytes; GPU memory comes
from `nvidia-smi` for the whole GPU, so it is an upper bound.

Blender 5.3.0, 2026-11-26 ([raw data](evidence/2026-11-26-stress/)):

| Size | Backend | Capture | Export | Process peak, capture | Process peak, with export | Failed files |
|---|---|---|---|---|---|---|
| 1920 × 1080 (2.1 MP) | Vulkan | 0.57 s | 0.23 s | +457 MB | +539 MB | 0 |
| 3840 × 2160 (8.3 MP) | Vulkan | 0.83 s | 0.83 s | +1,229 MB | +1,311 MB | 0 |
| 7680 × 4320 (33.2 MP) | Vulkan | 2.03 s | 3.18 s | +3,706 MB | +3,706 MB | 0 |
| 1920 × 1080 | OpenGL | 0.46 s | 0.23 s | +389 MB | +463 MB | 0 |
| 3840 × 2160 | OpenGL | 0.64 s | 0.81 s | +907 MB | +971 MB | 0 |
| 7680 × 4320 | OpenGL | 1.50 s | 2.92 s | +2,968 MB | +2,968 MB | 0 |

- **GPU memory** over the idle desktop peaked at +1.85 GB (Vulkan) and +1.43 GB (OpenGL). ViewPrism's
  own targets take 36 bytes per pixel, 1.2 GB at 8K.
- **Repeated 4K captures**, eight with and eight without redraws in between, did not grow: at most
  +0.19 GB over the start of the series. Median capture 0.64–0.74 s.
- **An injected GPU allocation failure** at 4K reports "GPU error (…); try a lower resolution", and
  the next capture succeeds.
- **The chunked encoders** (1 megapixel chunks, streamed zlib, per-block EXR interleave) keep the
  export within the capture peak: +3.7 GB at 8K instead of +5.3 GB.
- **Auto Refresh.** A preview at the default 50 % (787 × 444) takes 0.41 s (Vulkan) or 0.37 s
  (OpenGL), mostly `collect`. It waits until the view and the scene have been still for
  max(0.2 s, the last capture time), at most 1 s, and never captures while you navigate
  (`t_preview_debounce`). The thumbnails do not change the capture time (0.416 s off, 0.410 s on)
  and add 4 ms to re-encoding after a display change.

Repeated with 0.3.1 on Blender 5.3.1 ([raw data](evidence/2026-12-16-stress/)): capture at 1080p, 4K
and 8K took 0.47, 0.64 and 1.95 s (Vulkan) and 0.42, 0.58 and 1.35 s (OpenGL); a preview 0.35 s and
0.33 s, with or without thumbnails.

With 0.3.2 on Blender 5.3.1 and 40,401 instances, both backends used tiles and sequential encoding
at 8K. Free memory varied between the runs, so these times do not rank the backends.

| Backend | Free RAM at the 8K check | 7680 × 4320 capture | Encode and write | Process peak through 8K |
|---|---|---|---|---|
| Vulkan | 1.2 GB | 3.00 s | 11.62 s | 3,209 MB |
| OpenGL | 1.9 GB | 1.55 s | 7.40 s | 2,843 MB |

## Memory guard

`viewprism/resources.py` estimates 160 bytes per pixel of process memory for a capture and export:
120 for the capture (112 measured above) and 40 for the export (36 measured). On the GPU it is 36.

- **Refuse**, with "lower the resolution or close other programs", when the estimate exceeds 90 % of
  the memory that can still be committed (free RAM and page file or swap).
- **Warn**, and still export, above 80 % of the free physical memory. A warning selects sequential
  encoding, and above 8,388,608 pixels also tiled drawing. A failed full-frame target allocation
  triggers one tiled retry.
- **Geometry**: reading the scene stops with a message when its meshes would not fit.
- The size limits (16,384 px per side, 33.5 MP) are checked first, so an oversized request gets the
  size message. They are sanity limits, not a memory guarantee: 8K needs about 5.3 GB by the estimate.

## Not measured yet

- AMD and Intel GPUs, Metal, Linux hardware drivers (CI uses Mesa llvmpipe, which shows correctness,
  not speed).
- Scenes larger than the ones above, and real production files.
