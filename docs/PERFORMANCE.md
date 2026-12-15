# Performance and accuracy measurements

Raw data: [`docs/evidence/2026-11-26/benchmark__summary.json`](evidence/2026-11-26/benchmark__summary.json)
(+ `benchmark__bench.log`). Reproduce with:

```
python tools/benchmark.py --blender <blender.exe> --runs 5
```

## Setup

- Blender 5.3.0 (Steam build 02f0899d78e3), Windows 11 Pro, Intel i7-12700F, 16 GB RAM,
  NVIDIA GeForce RTX 3060 Ti (driver 610.88), **Vulkan** backend (Blender 5.3 default on this machine).
- Each run is a fresh `--factory-startup` GUI process. Run 0 of each scene also renders the comparison
  passes. 5 runs per scene; "cold" = first capture of a process (shader compile, target allocation),
  "warm" = 7 further captures per process (35 samples). Small sample counts: treat p95 as indicative.
- Resolution 1920 × 1080, camera-frame capture (the same camera is used for the render comparison).
- Scenes are generated procedurally (no third-party assets):
  - **simple**: ground plane + 12 cubes (146 triangles, 13 objects)
  - **complex**: ground, 30 smooth UV spheres (96×48), geometry-nodes scatter of 2 500 icospheres on a grid
    (1 103 042 triangles, 2 632 draw items, 2 601 instances, 33 unique meshes)
- Timing is wall-clock in Python (`time.perf_counter`). The GPU part is measured up to the synchronous
  readback (`read_color` waits for the GPU), so draw and readback cannot be separated.

## Results (2026-11-26)

| Scene | Cold capture median / p95 | Warm capture median / p95 | Encode + write 6 files (median) |
|---|---|---|---|
| simple | 58 ms / 86 ms | 45 ms / 58 ms | 138 ms |
| complex | 204 ms / 338 ms | 182 ms / 321 ms | 257 ms |

Warm stage medians:

| Scene | collect (depsgraph + `to_mesh`) | upload (batches) | GPU draw + readback | post (arrays) |
|---|---|---|---|---|
| simple | 0.9 ms | 0.1 ms | 14.5 ms | 26.8 ms |
| complex | 81.2 ms | 5.1 ms | 65.4 ms | 30.6 ms |

Files written per export (defaults + ID + mask): depth PNG8, depth EXR (Z + A, ZIP), normal PNG8,
ID PNG16, mask PNG8, meta JSON. Encoding runs in 4 threads (pure NumPy/zlib).

Back-to-back stability (GUI suite `t_repeat_and_leak`, 640×480, 6 objects): 40 captures with redraws,
median 8–11 ms; private memory flat in steady state (0 growth steps over the last 20 captures on both
backends).

## Comparison with Blender's render passes (method C, comparison only)

Same scene, same camera, 1080p, rendered in the sandbox process with the view-layer Depth + Normal
(+ Object Index for Cycles) passes, written as a multilayer EXR (ZIP, 32-bit). Times include writing the
EXR. Cycles ran on the **CPU** (factory settings: 1 sample, no denoising, 0 bounces, box filter 0.01 px);
GPU Cycles was not configured (that would change preferences).

| Scene | EEVEE (1 spp) render s | Cycles CPU (1 spp) render s |
|---|---|---|
| simple | 0.28, 0.19 | 0.30, 0.27 |
| complex | 0.35, 0.30 | 0.41, 0.41 |

**Interpretation (critical):** per export, ViewPrism (capture + files ≈ 0.18 s simple / ≈ 0.44 s complex) is
in the same range as an EEVEE pass render with EXR output on this hardware. ViewPrism is not faster than a
pre-configured EEVEE pass render. Its advantage is that it needs no camera, pass, compositor or output
setup and changes nothing in the scene. The methods also differ (EEVEE/Cycles shade the image and write
Combined), so no speed ratio is claimed. A first EEVEE render in a process can take several seconds for
shader compilation (4.0 s observed once); later processes reuse the shader cache.

### Accuracy vs. Cycles (independent renderer, same camera)

Interior = pixels that are foreground in both results, eroded by 2 px (to exclude silhouette pixels where
the single sample may hit different surfaces).

| Metric | simple | complex |
|---|---|---|
| foreground pixels (ours / Cycles) | 1 927 680 / 1 927 680 | 1 927 680 / 1 927 680 |
| mask disagreement (all pixels) | 0.0 | 0.0 |
| depth abs error median / p99 | 3.4e-5 / 1.5e-4 units | 5.7e-6 / 1.5e-4 units |
| depth relative error p99 / max | 4.2e-6 / 0.080 | 4.3e-6 / 0.128 |
| normal angle median / p99 | 0.017° / 0.027° | 0.015° / 0.027° |
| object ID agreement (interior) | 99.9999 % | 99.998 % |

The few large relative errors (max) are at depth discontinuities inside the eroded interior (one pixel
whose sample lands on a different surface). The p99 values confirm that ViewPrism depth is the same
**planar** camera-Z as Cycles' Depth pass, and that the camera-frame projection matches Blender's render
framing.

## Resource stress (issue #5)

Raw data: [`docs/evidence/2026-11-26-stress/`](evidence/2026-11-26-stress/) (`stress-vulkan.json`,
`stress-opengl.json`). Reproduce with:

```
python tools/stress.py --blender <blender.exe> --gpu-backend vulkan|opengl --out <dir>
```

Same machine as above (16 GB RAM, RTX 3060 Ti 8 GB), Blender 5.3.0, fresh `--factory-startup` GUI
process, nothing else running. Scene: ground plane, 20 UV spheres (96×48) and a geometry-nodes scatter of
**40 000** icosphere instances → **3 412 562 triangles**. All passes are captured; the export writes
depth PNG16 + EXR, normal PNG8, ID PNG16, mask PNG8 and metadata.
"Process memory" is Windows *private bytes* of the Blender process over its value before the step;
"GPU memory" is `nvidia-smi` for the whole GPU (includes the desktop and Blender's own viewport), so it
is an upper bound for ViewPrism.

| Size | Backend | Capture | Export (6 files) | Process peak, capture | Process peak, capture + export | Failed files |
|---|---|---|---|---|---|---|
| 1920 × 1080 (2.1 MP) | Vulkan | 0.57 s | 0.23 s | +457 MB | +539 MB | 0 |
| 3840 × 2160 (8.3 MP) | Vulkan | 0.83 s | 0.83 s | +1 229 MB | +1 311 MB | 0 |
| 7680 × 4320 (33.2 MP) | Vulkan | 2.03 s | 3.18 s | +3 706 MB | +3 706 MB | 0 |
| 1920 × 1080 | OpenGL | 0.46 s | 0.23 s | +389 MB | +463 MB | 0 |
| 3840 × 2160 | OpenGL | 0.64 s | 0.81 s | +907 MB | +971 MB | 0 |
| 7680 × 4320 | OpenGL | 1.50 s | 2.92 s | +2 968 MB | +2 968 MB | 0 |

- **GPU memory**, whole run (8K included): peak +1.85 GB (Vulkan) / +1.43 GB (OpenGL) over the idle
  desktop. ViewPrism's own targets are 36 bytes/pixel (1.2 GB at 8K).
- **Repeated 4K captures** (8 in a row, without and with redraws in between): no growth. Private
  bytes relative to before the series never exceed +0.19 GB on either backend and do not trend upwards
  (negative values: memory of the preceding 8K step being released); median capture 0.64–0.74 s.
- **Failure recovery**: an injected GPU allocation failure at 4K is reported as
  `GPU error (…); try a lower resolution`; the next capture succeeds (0.68 s, foreground present).
- **Auto preview**: one preview capture at the default 50 % scale (787 × 444) of this scene takes
  0.41 s (Vulkan) / 0.37 s (OpenGL), dominated by `collect` (≈ 0.25 s for 40 000 instances in Python).
  Before issue #5 the auto refresh fired 0.2 s after the *first* change, so orbiting a heavy scene
  triggered a blocking capture every few tenths of a second (8 captures during 2.5 s of simulated
  navigation). It now waits until the view and the scene have been **still** for
  max(0.2 s, last capture time), capped at 1 s, and never captures while you navigate or drag
  (`t_preview_debounce`).
- **Preview thumbnails** (UI redesign, 2026-11-27, same scene, Vulkan; preview capture repeated 7×):

  | | Thumbnails off | Thumbnails on |
  |---|---|---|
  | preview capture, median | 0.416 s | 0.410 s |
  | preview capture, max | 0.494 s | 0.499 s |
  | re-encode after a display change | 6.0 ms | 10.2 ms |

  The difference in capture time is within run-to-run noise: one capture already holds all four
  passes, and the thumbnails are sampled down to about 128 rows before encoding. The thumbnails are
  therefore on by default. The 1080p/4K/8K capture and export times of the same run match the table
  above (8K: 2.3 s + 3.2 s).
- The chunked encoders (1 MiPx depth/normal chunks, streamed zlib for PNG, per-block EXR interleave)
  cut the 8K export peak from +5.3 GB to +3.7 GB in this scene: the export no longer adds memory on
  top of the capture.

### Large scenes (v0.3.1)

Blender 5.3.1, Vulkan, same machine, 1574 × 888, all passes, median of 5 captures. "Before" is the
v0.3.1 code without these changes. Depth, normal, ID and mask arrays, the ID map and the warnings are
bit-identical before and after, also for 42 combinations of ID mode, normal mode and edit mode with
objects that share a mesh but have their own modifiers or shape keys, and with different meshes made
and instanced inside geometry nodes.

| Scene | View | Before | After |
|---|---|---|---|
| 3000 linked duplicates of a 5120-triangle mesh (15.4 M triangles drawn) | whole scene | 1.77 s | 0.07 s |
| | close view | 1.72 s | 0.06 s |
| 12 separate triangle meshes, 3.9 M triangles | whole scene | 1.58 s | 0.55 s |
| | close view | 1.51 s | 0.24 s |
| 12 separate quad meshes, 3.8 M triangles | whole scene | 1.19 s | 0.78 s |
| | close view | 1.20 s | 0.54 s |
| 4000 separate small meshes | whole scene | 0.32 s | 0.23 s |
| | close view | 0.31 s | 0.17 s |
| 40 000 instances of one mesh | whole scene | 0.40 s | 0.31 s |
| | close view | 0.36 s | 0.28 s |

- Meshes are recognized by their final (evaluated) data, so objects that share it are read and uploaded
  once. The memory peak of the first scene fell from 2.2 GB to 0.25 GB.
- Corner indices are copied in one block (`.corner_vert` into a C `int` array). `loops.vertex_index`
  took 50 ms for 330 000 triangles, this takes 0.1 ms.
- Objects whose bounding box is completely beyond one side of the view are skipped
  (`projection.outside_view`). They keep their IDs and warnings.
- What remains is about 5 µs per instance in Python (`collect`): 400 000 instances take about 2 seconds.
- Auto Refresh turns itself off when a preview takes longer than 3 seconds.

The stress run above repeated with v0.3.1 ([`evidence/2026-12-16-stress/`](evidence/2026-12-16-stress/)):
capture at 1080p / 4K / 8K 0.47 / 0.64 / 1.95 s (Vulkan) and 0.42 / 0.58 / 1.35 s (OpenGL), preview
0.35 s and 0.33 s, with or without thumbnails.

### 0.3.2 candidate on Windows 11, Blender 5.3.1 and RTX 3060 Ti

The 1920 × 1080 complex scene in `tools/bench_inner.py` contains 1,103,042 triangles. Each of four
fresh Vulkan processes performed a cold capture followed by nine timed warm captures. Run order was
v0.3.1, candidate, candidate, v0.3.1 to reduce bias from changing machine load. The table excludes
file encoding. These numbers apply to this scene and driver (NVIDIA 610.88).

| Version | Warm median by process | Pooled warm median (18 captures) |
|---|---|---|
| v0.3.1 | 264.4 and 270.4 ms | 264.9 ms |
| 0.3.2 candidate | 219.1 and 225.9 ms | 222.7 ms |

The median capture time fell by about 16%. Shared smooth vertices, direct evaluated mesh reads and
fewer intermediate copies helped. Submitting both face windings costs extra index memory and GPU
work. Scenes limited by triangle processing can behave differently.

Depth EXR, depth PNG, ID PNG and mask PNG matched byte for byte across these four runs. Both
candidate normal PNGs matched the first baseline. The second baseline differed by one 8-bit level
in one red channel at one pixel. A separate `tools/benchmark.py --runs 1` comparison against Cycles
gave identical masks in both scenes. In the complex scene, p99 relative depth error was 4.30e-6,
median normal error 0.015° and interior ID agreement 99.9983%. At occlusion boundaries the maximum
relative depth difference reached 12.84%.

A separate `tools/stress.py` run on each backend used 40,401 Geometry Nodes instances. Both ran
1080p, 4K, 8K, repeated 4K captures, preview refresh and injected failure recovery. At 8K both used
tiles and sequential encoding. The CPU and available memory varied between runs, so these times
should not be used to rank the two backends.

| Backend | Free physical RAM at 8K check | 7680 × 4320 capture | Encode and write | Process peak through 8K |
|---|---|---|---|---|
| Vulkan | 1.2 GB | 3.00 s | 11.62 s | 3,209 MB |
| OpenGL | 1.9 GB | 1.55 s | 7.40 s | 2,843 MB |

### Memory guard

`viewprism/resources.py` estimates **160 bytes/pixel** of process memory for capture + export and
36 B/px on the GPU. The 160 B/px are 120 for the capture (112 B/px peak measured above) plus 40 for the
export. Encoding and writing all files added at most 36 B/px on top of the memory held after the capture;
the process peak of the whole 8K export never exceeded the capture peak. Policy (tests:
`tests/pure/test_resources.py`, GUI `t_resource_guard`):

- **refuse** with a clear message ("… lower the resolution or close other programs") when the estimate
  exceeds 90 % of the memory that can still be committed (free RAM + page file/swap);
- **warn** (export still runs) when it exceeds 80 % of the *free physical* memory, because the system
  may page;
- A warning selects sequential encoding. Above 8,388,608 pixels it also selects tiled drawing.
  A failed full-frame target allocation can trigger a single tiled retry. Mesh buffers, the CPU
  output arrays and driver-level failures remain outside the scope of that fallback.
- the resolution limits (16 384 px per side, 33.5 MP) are checked first, so an oversized request gets the
  size message rather than a memory message, and the low-memory warning appears once per export.

The 33.5 MP resolution limit is a hard sanity limit, not a memory guarantee: at 33.2 MP the export
needs ≈ 5.3 GB by the estimate (3.7 GB measured), which a machine with 8 GB RAM and a busy desktop may
not have. The guard decides that from the actual free memory. (Before the independent review of
2026-11-27 the export estimate was 100 B/px, i.e. 7.3 GB at 8K; it refused exports that fit.)

## Not yet measured

- Other GPUs/vendors (AMD, Intel), Metal; Linux/macOS hardware drivers (CI uses Mesa llvmpipe, which
  measures correctness, not speed).
- Scenes beyond ~3.5 M triangles / 40 000 instances; `collect` costs ≈ 6 µs per instance here, so
  100 000+ instances will take about a second per capture.
