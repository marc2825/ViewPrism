# Security, privacy and rights inventory (2026-11-26, updated for 0.3.2)

This is an engineering inventory, **not legal advice**. License, name and publication decisions are
the owner's.

## Behaviour of the add-on

| Topic | Status |
|---|---|
| Network access | no automatic connections, downloads or telemetry. On request, Blender opens the GitHub README via `wm.url_open` |
| External processes | none (`bpy.ops.wm.path_open` opens the output folder in the OS file manager on request) |
| Native code | none bundled. One `ctypes` call on Windows: `GlobalMemoryStatusEx` (kernel32) for the memory check before a capture; Python and Blender have no function for it |
| Background work | no thread outlives an export: encoding uses a single worker under memory pressure or a thread pool that is shut down before the operator returns; its threads run only NumPy, zlib and file writes, never Blender's API. The preview's timer, draw handler and depsgraph handler exist only while a preview is shown. A one-off timer frees kept GPU textures 30 seconds after the last capture. Two file-load handlers stay registered: one closes the preview, one applies the saved defaults |
| Dynamic code | no `eval`/`exec`/`pickle`/`__import__`, no `sys.path` changes, no downloads, no auto-update |
| Dependencies | Python standard library (`zlib`, `struct`, `json`, `os`, `re`, `secrets`, `datetime`, `concurrent.futures`, …), NumPy bundled with Blender, Blender modules (`bpy`, `gpu`, `gpu_extras`, `mathutils`, `blf`). No wheels, no pip |
| File writes | no-clobber publication (Windows: no-replace rename; elsewhere a hard link; without hard links an exclusive placeholder that is verified before the atomic swap, so only a program that itself replaces the placeholder within that instant could be overwritten), AUTO numbers reserved with an exclusive lock file; only inside the folder the user chose; names validated (no separators, reserved Windows names, control characters); resolved path must stay inside the folder; temporary file in the same folder + `os.replace`; never overwrites unless "Exact Name + Overwrite" is chosen; nothing written into the add-on directory |
| File reads | directory entries and metadata for collision detection, Linux memory figures from `/proc/meminfo`. Test decoders stay outside the ZIP |
| Scene / .blend | read-only use of the evaluated depsgraph; settings on the WindowManager (not saved into .blend files); no datablocks created; no undo steps |
| Metadata JSON | contains Blender version, matrices, resolution, frame, object names (ID map), warnings, timings and file names. **No absolute paths, user names or .blend paths** (tested). Failures are stored as error codes with fixed messages; free text is path-redacted. Object/camera names are written on purpose in *Full* mode; *Anonymized* mode replaces them (tested). Images, chosen file names and camera geometry can still reveal scene content |
| Manifest permission | `files` only, with a one-sentence reason |

## Repository and CI

- GitHub Actions may use only GitHub-owned actions, pinned to full commit SHAs (Dependabot updates the pin
  and the version comment). The default workflow token is read-only; checkouts do not persist it. Only
  the release *publish* job requests `contents: write`; it runs no repository code and only uploads the
  files the read-only build job produced, after re-verifying their checksums.
- Python tools in CI (NumPy, ruff) are installed from hashed requirement files, one directory per tool /
  Python version (`ci/*/requirements.txt`, `--require-hashes`).
- CI downloads official Blender builds (Linux, Windows; macOS in the manual probe) from
  download.blender.org. The versions and the archives' SHA-256s are pinned in `ci/blender.lock` (taken
  from the official checksum lists); every archive, cached or freshly downloaded, is verified against
  the pinned hash before extraction, and a mismatching cache entry is deleted
  (`.github/scripts/fetch_blender.sh`). A weekly read-only workflow reports newer patch releases.
  gitleaks is downloaded with a pinned SHA-256. This is CI tooling only; the add-on itself never
  downloads anything.
- Secret scanning in CI (job "Secrets and privacy scan"): gitleaks over all refs with redacted output,
  proven by a freshly generated canary that it must detect, plus `tools/privacy_scan.py` over the tree
  and every reachable blob (reviewed historical findings in `tools/privacy_allowlist.txt`).
- GitHub settings: Dependabot alerts and security updates, secret scanning with push protection,
  private vulnerability reporting (see `SECURITY.md`) and CodeQL code scanning are enabled.
  *Non-provider patterns* and *validity checks* could not be enabled for this personal repository
  through the API (GitHub reports them as disabled); gitleaks and the repository scan cover generic
  patterns instead.
- CI evidence is sanitised the same way as local evidence (`<HOME>`/`<USER>`, including the Windows 8.3
  short form of the home directory) and scanned before a run can pass.

## Code and asset origin

- **Documented origin (not independently verified by a third party):** all product and test code in
  `viewprism/`, `tests/`, `tools/` was written for this project. Competitors were studied from public pages and source **to describe approaches only**; no
  code or assets were copied (see `docs/COMPETITORS.md`).
- PNG and OpenEXR encoders/decoders were implemented from the public format specifications (PNG spec;
  OpenEXR file layout, ZIP predictor/reordering).
- The ZIP contains no images or other binary assets. The uncompressed sample stays under `tests/` so the privacy scan can inspect saved paths.
- README images (`docs/images/`) use the camera in [the sample](../tests/viewprism.blend), made with
  `tools/make_sample.py` in Blender 4.5 LTS. The scene uses original meshes and Blender primitives (no Suzanne, no third-party assets). The UI screenshots show Blender's interface
  (GPL software) without the splash or the Blender logo. They are produced with an empty, isolated
  user directory so no recent-file names or paths appear.
- The development starter kit (`viewpass-dev/`) is the owner's input. Its harness is kept unchanged;
  the development prompt and research brief were removed from the tree on 2026-11-26 (still in history).
- **Automated checks:** `tools/privacy_scan.py` scans the tree, the git history, the ZIP and the
  evidence for private data, credentials and PNG metadata. gitleaks scans the full history in CI.
  Neither proves provenance: they find leaks, not copied code.

## License

- **GPL-3.0-or-later**, approved by the owner on 2026-11-26. Canonical text in `LICENSE` (current FSF
  text, identical to the copy shipped with Blender apart from http→https URLs). SPDX headers in every
  project source; manifest `license = ["SPDX:GPL-3.0-or-later"]` and `copyright = ["2026 marc2825"]`.
- The extension ZIP **includes `LICENSE`** (GPL requires distributed copies to carry the license text).
  `tools/build_extension.py` fails if it is missing or differs from the repository copy.
- Blender Extensions requires GPL-3.0-or-later for add-ons and CC0 for bundled binary assets (Terms of
  Service, checked 2026-11-26). The ZIP bundles no binary assets.
- Runtime dependencies are not bundled: Blender (GPL) and NumPy (BSD-3-Clause, shipped with Blender).
  CI-only tools (ruff, gitleaks, GitHub Actions) are not distributed.
- The published v0.1.0 pre-release was built before `LICENSE` existed. Its ZIP declares
  GPL-3.0-or-later in the manifest, and the release notes now point to the license; later releases
  include the file.

## Privacy items found in the repository history (not rewritten)

| Item | Where | Note |
|---|---|---|
| `memo.txt` with a local WSL network path to a home directory named after the GitHub handle | commits `447936f`, `e86658a` (removed from the tree) | only the already-public GitHub handle; no other personal data. Not worth a history rewrite |
| Old `bl_info` URLs pointing to `github.com/<handle>/Blender_Depth_Renderer` | same commits | harmless, removed from the tree |
| Commit author name/e-mail | older commits | the owner's configured Git identity at the time; newer commits use the GitHub noreply address |

**Decision (owner, 2026-11-26):** the published e-mail address and the old local path are accepted;
the history is not rewritten. Preventing credentials and third-party confidential data from entering
the repository stays mandatory: gitleaks (all refs) and `tools/privacy_scan.py` (tree + history) run
on every pull request and on `main`, and GitHub secret scanning with push protection is enabled.

No secrets, tokens or credentials were found in the tree or history file list.

## Patent / trademark

- Rasterising depth/normal/ID buffers is a long-established technique (used in Blender, game engines and
  research code). No specific risk was identified (not a legal search).
- The product name "ViewPrism" was chosen by the owner and kept after a follow-up review of similar
  names (PRISMVIEW, PRISM VIEW, PRISMA RenderPass, Prism Pipeline: different goods, customers or
  technical approach). No official trademark database was searched and no legal opinion was obtained;
  details in `docs/NAMING.md`.
