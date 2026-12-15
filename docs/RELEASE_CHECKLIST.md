# Blender Extensions readiness for 0.3.2

[Windows evidence](QA_REPORT.md) covers 4.5.17 LTS and 5.3.1.
The [release workflow](../.github/workflows/release.yml) publishes the ZIP and its checksum on a version tag.

Legend: ✅ done and verified · ⏳ open, can be done without the owner · 🔒 needs the owner

## Product gates

| Item | State |
|---|---|
| Independent harness (background + GPU) | ✅ Windows 11, RTX 3060 Ti, 4.5.17 OpenGL and 5.3.1 Vulkan + OpenGL |
| GUI/GPU suite | ✅ 28/28 on each of the three configurations |
| Pure tests | ✅ 113 passed, four Windows platform skips per version. All 117 passed in Ubuntu under WSL |
| 8K export and GPU failure recovery | ✅ [Vulkan and OpenGL on 5.3.1](PERFORMANCE.md) |
| 0.3.2 CI, review and release | ✅ [PR #24](https://github.com/marc2825/ViewPrism/actions/runs/49608879806), [main](https://github.com/marc2825/ViewPrism/actions/runs/49609409003) and [tag](https://github.com/marc2825/ViewPrism/actions/runs/49609961959) |
| Non-destructiveness, file re-read, Cycles cross-check | ✅ |
| macOS (Metal), AMD/Intel GPUs, Linux hardware drivers | ⏳ not tested; stated in README and listing (issue #9). Not a publication requirement (owner, 2026-11-26) |
| Hands-on QA by a person | 🔒 owner, before submitting (`docs/EXTENSION_SUBMISSION.ja.md` §2, issue #9) |

## Package

| Item | State |
|---|---|
| Manifest validates (source and built ZIP), version 0.3.2 = `operators.VERSION` | ✅ checked by `tools/build_extension.py`. The release workflow also checks the tag |
| ZIP contains only add-on files + `LICENSE`; privacy scan of the ZIP | ✅ |
| Install / enable / export / disable / re-enable / uninstall in a clean user dir | ✅ `tests/blender/package_suite.py` with the sample on 4.5.17 and 5.3.1 |
| `permissions`: `files` only, with reason; no network, wheels or binaries | ✅ |
| Tag → validated ZIP + SHA-256 as GitHub pre-release | ✅ v0.1.0, v0.2.0 (released ZIP re-downloaded: SHA-256, contents, privacy and install/export/uninstall checked); v0.3.0 (2026-11-27): same checks passed on the released ZIP. ✅ v0.3.1 (2026-12-16): SHA-256, files identical to the tag, install/export/uninstall checked on the released ZIP |

## Rights and naming

| Item | State |
|---|---|
| License GPL-3.0-or-later (`LICENSE`, SPDX headers, manifest, inside the ZIP) | ✅ |
| Name "ViewPrism" | ✅ kept by the owner after the follow-up review (`docs/NAMING.md`); no formal trademark clearance |
| Logo and listing media: original, no Blender logo, metadata stripped | ✅ |
| Git history (author e-mail, old local path) | ✅ accepted by the owner; no rewrite. Secret scanning of all history stays in CI |

## Publication

| Item | State |
|---|---|
| GitHub pre-releases | ✅ v0.2.0 (2026-11-27); v0.3.0 with the redesigned UI (2026-11-27, owner: release the newest version and submit that one). ✅ v0.3.1 (2026-12-16). ✅ [v0.3.2](https://github.com/marc2825/ViewPrism/releases/tag/v0.3.2) verified against the checksum, Git tag and Blender 5.3.1 package tests |
| Listing text, media, review answers | ✅ `docs/EXTENSION_LISTING.md` (0.3.2 draft). Verified the [sample](../tests/viewprism.blend) against the tag |
| Submission procedure and owner checks | ✅ `docs/EXTENSION_SUBMISSION.ja.md` |
| Upload to extensions.blender.org | 🔒 owner, after the hands-on check |
