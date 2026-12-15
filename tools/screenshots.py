# SPDX-FileCopyrightText: 2026 marc2825
# SPDX-License-Identifier: GPL-3.0-or-later
"""Regenerate docs/images with an isolated, empty Blender user directory (no private data).

    python tools/screenshots.py --blender <blender.exe>
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

ap = argparse.ArgumentParser()
ap.add_argument('--blender', required=True)
a = ap.parse_args()
sys.path.insert(0, str(ROOT / 'tools'))
from privacy_scan import strip_png_metadata  # noqa: E402

with tempfile.TemporaryDirectory(prefix='viewprism-shots-') as temp:
    demo = Path(temp) / 'demo'
    demo.mkdir()
    sample = shutil.copyfile(ROOT / 'tests' / 'viewprism.blend', demo / 'viewprism.blend')
    env = dict(os.environ, BLENDER_USER_RESOURCES=str(Path(temp) / 'user'), TEMP=temp, TMP=temp, TMPDIR=temp)
    out = Path(temp) / 'images'
    cmd = [a.blender, '--factory-startup', '--disable-autoexec', '--enable-event-simulate', str(sample),
           '--python-exit-code', '1', '--python', str(ROOT / 'tools' / 'make_screenshots.py'), '--',
           '--repo', str(ROOT), '--out', str(out)]
    proc = subprocess.run(cmd, env=env, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=300)
    print(proc.stdout[-3000:], proc.stderr[-2000:])
    if proc.returncode or 'SHOTS OK' not in proc.stdout:
        sys.exit(1)
    expected = {'passes_grid.png', 'ui_preview_depth.png', 'ui_preview_normal.png',
                'ui_panel.png', 'ui_preview_normal_ja.png'}
    if {p.name for p in out.glob('*.png') if p.stat().st_size} != expected:
        sys.exit('Blender did not produce the complete screenshot set')
    for png in sorted(out.glob('*.png')):
        strip_png_metadata(png)
        shutil.copyfile(png, ROOT / 'docs' / 'images' / png.name)
