# Security, privacy and rights

An engineering inventory (2026-11-26, updated for 0.3.2), **not legal advice**. License, name and
publication decisions are the owner's.

## What the add-on does

| Topic | Behaviour |
|---|---|
| Network | No automatic connections, downloads or telemetry. The Documentation menu item asks Blender to open the GitHub README (`wm.url_open`) |
| External programs | None. The folder button asks the OS file manager to open the output folder (`wm.path_open`) |
| Native code | None bundled. One `ctypes` call on Windows, `GlobalMemoryStatusEx` (kernel32), for the memory check; Python has no function for it |
| Background work | No thread outlives an export: the encoding pool is shut down before the operator returns, and its threads run only NumPy, zlib and file writes. The preview's timer, draw handler and depsgraph handler exist only while a preview is shown. A one-off timer frees kept GPU textures after 30 s. Two file-load handlers stay registered: one closes the preview, one applies the saved defaults |
| Dynamic code | No `eval`, `exec`, `pickle` or `__import__`, no `sys.path` changes, no auto-update |
| Dependencies | The Python standard library, NumPy bundled with Blender, and Blender's modules. No wheels |
| File writes | Only inside the chosen folder; names are validated and the resolved path must stay in the folder. Each file goes through a temporary file in the same folder and is published without replacing anything (Windows: no-replace rename; elsewhere a hard link, or a verified exclusive placeholder where hard links are missing). Overwriting needs Name Only and Overwrite. Numbers are reserved with exclusive lock files. Nothing is written into the add-on folder |
| File reads | Directory entries and file metadata for the collision check; `/proc/meminfo` on Linux |
| Scene and .blend | Read-only use of the evaluated depsgraph. Settings live on the window manager and are not saved in .blend files. No datablocks and no undo steps are created |
| Metadata JSON | Blender version, matrices, resolution, frame, object names (the ID map), warnings, timings and file names. **No absolute paths, user names or .blend paths** (tested): failures are stored as error codes with fixed messages, and free text is path-redacted. *Anonymized* replaces object and camera names. Images, file names and camera geometry can still reveal scene content |
| Manifest permission | `files` only, with a one-sentence reason |

## Repository and CI

| Measure | Where |
|---|---|
| Only GitHub-owned actions, pinned to full commit SHAs with the version in a comment; Dependabot updates both weekly | `.github/workflows/`, `.github/dependabot.yml` |
| Python tools installed with `--require-hashes`, one folder per tool or Python version (NumPy 2.5 dropped Python 3.11, so that folder stays on 2.4) | `ci/` |
| Read-only default token, `persist-credentials: false` on every checkout | all workflows |
| Releases: the build job is read-only; the publish job alone has `contents: write`, runs no repository code and checks the checksums again; manual runs are dry runs | `release.yml` |
| Blender versions and archive SHA-256s pinned from the official checksum lists; every archive, cached or downloaded, is verified before extraction | `ci/blender.lock`, `.github/scripts/fetch_blender.sh`, `blender-versions.yml` |
| gitleaks (pinned SHA-256) over all refs with redacted output; a fresh canary in a throw-away repository must be reported, or the job fails | CI job "Secrets and privacy scan", `.gitleaks.toml` |
| Privacy scan of the tree and every reachable blob: e-mail addresses, user paths of every OS, tokens, private keys, credential assignments, PNG metadata; values masked. Reviewed history findings are allowlisted | `tools/privacy_scan.py`, `tools/privacy_allowlist.txt` |
| Evidence is sanitised (home folder including its Windows 8.3 short form, user name) and scanned before a run passes; the ZIP is scanned at build time | `tools/run_all_checks.py`, `tools/build_extension.py` |
| Synthetic negative tests for the scanner and the sanitiser, assembled at run time | `tests/pure/test_privacy_scan.py` |

Repository settings: `main` changes only through pull requests with every CI job passing (strict),
no force pushes or deletion, resolved conversations, and an admin bypass for emergencies. Secret
scanning with push protection, private vulnerability reporting, CodeQL default setup and Dependabot
security updates are on. Fork pull requests from first-time contributors need approval before CI
runs. GitHub's non-provider patterns and validity checks could not be enabled for this personal
repository through the API; gitleaks and the privacy scan cover generic patterns instead.

## Code and assets

- All code in `viewprism/`, `tests/` and `tools/` was written for this project (documented origin, not
  verified by a third party). Competitors were studied from public pages and source to describe
  approaches only; nothing was copied ([COMPETITORS.md](COMPETITORS.md)).
- The PNG and OpenEXR encoders and decoders follow the public format specifications.
- The ZIP holds no images or other binary assets. The sample scene stays uncompressed under `tests/`
  so the privacy scan can read its saved paths.
- The README images use the camera of [the sample](../tests/viewprism.blend), built by
  `tools/make_sample.py` from original meshes and Blender primitives. The UI screenshots show
  Blender's interface without the splash or logo, taken with an empty, isolated user profile.
- `viewpass-dev/` (specification and harness) is the owner's input; the harness is kept unchanged.
  The development prompt and research brief were removed from the tree on 2026-11-26 and remain in
  the history.
- The scans find leaks, not copied code: they do not prove provenance.

## License

- **GPL-3.0-or-later**, approved by the owner on 2026-11-26. `LICENSE` is the current FSF text. Every
  source has SPDX headers; the manifest declares `license = ["SPDX:GPL-3.0-or-later"]` and
  `copyright = ["2026 marc2825"]`.
- The ZIP includes `LICENSE`; `tools/build_extension.py` fails if it is missing or differs.
- Blender Extensions requires GPL-3.0-or-later for add-ons and CC0 for bundled binary assets (terms
  of service, checked 2026-11-26). The ZIP bundles no such assets.
- Not bundled: Blender (GPL) and NumPy (BSD-3-Clause, shipped with Blender). CI tools are not
  distributed.
- The v0.1.0 ZIP was built before `LICENSE` existed. Its manifest declares GPL-3.0-or-later and its
  release notes point to the license; later releases include the file.

## Privacy items in the history

| Item | Where | Note |
|---|---|---|
| `memo.txt` with a local WSL path to a home folder named after the GitHub handle | commits `447936f`, `e86658a`, removed from the tree | Only the public GitHub handle |
| Old `bl_info` URLs with the handle | same commits | Harmless, removed from the tree |
| Commit author name and e-mail | older commits | The Git identity at the time; newer commits use the GitHub noreply address |

**Decision (owner, 2026-11-26):** the published e-mail address and the old local path are accepted,
and the history is not rewritten. Keeping credentials and third-party data out stays mandatory: the
scans above run on every pull request and on `main`.

## Patents and trademarks

- Rasterising depth, normal and ID buffers is long established (Blender, game engines, research
  code). No specific risk was identified; this was not a legal search.
- The name "ViewPrism" was kept after a review of similar names without an official trademark search
  or legal opinion ([NAMING.md](NAMING.md)).
