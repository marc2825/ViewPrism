# SPDX-FileCopyrightText: 2026 marc2825
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run every ViewPrism check and store sanitised evidence in docs/evidence/<date>/.

    python tools/run_all_checks.py --blender <blender.exe> [--backends vulkan,opengl] [--bench]

Each requested step must run. Pure test results list platform skips separately.
  1. pure unit tests (Blender's bundled Python, no bpy)
  2. independent harness self-test (system Python)
  3. independent harness, background + GPU, once per GPU backend
  4. ViewPrism GUI/GPU suite, once per GPU backend
  5. extension validate/build/audit
  6. package install/enable/export/disable/uninstall in an isolated user directory
  7. (optional) benchmark + Cycles/EEVEE comparison
  8. privacy scan of the sanitised evidence (always)
Local user paths are replaced by placeholders before anything is written to docs/.
On machines without a usable GPU/display use `--harness-mode background --steps pure,selftest,harness,build`.
"""
import argparse
import datetime
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def home_variants():
    """The home directory as it can appear in logs: long and (Windows) 8.3 short form (GitHub's
    Windows runners put the short form, "RUNNER~1", into TEMP)."""
    home = str(Path.home())
    homes = {home}
    if os.name == 'nt':
        try:
            import ctypes
            buf = ctypes.create_unicode_buffer(32768)
            if ctypes.windll.kernel32.GetShortPathNameW(home, buf, len(buf)):
                homes.add(buf.value)
        except (OSError, AttributeError):
            pass
    return homes


def sanitise(text, homes=None):
    user = os.environ.get('USERNAME') or os.environ.get('USER') or ''
    variants = set()
    for home in (home_variants() if homes is None else homes):
        variants |= {home, home.replace('\\', '/'), home.replace('\\', '\\\\'), home.replace('/', '\\')}
    flags = re.I if os.name == 'nt' or homes is not None else 0     # Windows paths are case-insensitive
    for variant in sorted(variants, key=len, reverse=True):
        text = re.sub(re.escape(variant), '<HOME>', text, flags=flags)
    if user and len(user) > 2:
        text = re.sub(rf'(?i)(?<![A-Za-z0-9]){re.escape(user)}(?![A-Za-z0-9])', '<USER>', text)
    return text


def wrapper(blender, backend, tmp):
    """Launcher that forwards a GPU backend flag (the harness calls Blender directly)."""
    if os.name == 'nt':
        p = Path(tmp) / f'blender_{backend}.cmd'
        p.write_text(f'@echo off\r\n"{blender}" --gpu-backend {backend} %*\r\nexit /b %ERRORLEVEL%\r\n', encoding='utf-8')
    else:
        p = Path(tmp) / f'blender_{backend}.sh'
        p.write_text(f'#!/bin/sh\nexec "{blender}" --gpu-backend {backend} "$@"\n', encoding='utf-8')
        p.chmod(0o755)
    return str(p)


STEPS = ('pure', 'selftest', 'harness', 'gui', 'build', 'package', 'bench')
DEFAULT_STEPS = 'pure,selftest,harness,gui,build,package'


def bundled_python(blender):
    """Blender's bundled interpreter (has NumPy); ignores e.g. python3.13-config on Linux."""
    name = re.compile(r'^python(\.exe|3(\.\d+)?)$')
    exe_dir = Path(blender).resolve().parent
    # Windows/Linux: <dir>/<ver>/python/bin; macOS: Blender.app/Contents/Resources/<ver>/python/bin
    roots = [exe_dir / '*', exe_dir.parent / 'Resources' / '*']
    cands = [p for r in roots for p in glob.glob(str(r / 'python' / 'bin' / 'python*')) if name.match(Path(p).name)]
    return sorted(cands)[-1] if cands else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--blender', required=True)
    ap.add_argument('--backends', default='vulkan,opengl')
    ap.add_argument('--steps', default=DEFAULT_STEPS,
                    help=f'comma separated subset of {",".join(STEPS)}; only these are run and judged')
    ap.add_argument('--bench', action='store_true', help='same as adding "bench" to --steps')
    ap.add_argument('--harness-mode', choices=['all', 'background', 'gpu'], default='all',
                    help='independent harness mode (background only on machines without a GPU/display)')
    ap.add_argument('--out', type=Path)
    a = ap.parse_args()
    steps = {s for s in a.steps.split(',') if s} | ({'bench'} if a.bench else set())
    unknown = steps - set(STEPS)
    if unknown:
        ap.error(f'unknown steps: {sorted(unknown)}')
    backends = list(dict.fromkeys(a.backends.split(',')))
    if set(backends) - {'vulkan', 'opengl', 'metal'}:
        ap.error('--backends must list one or more of vulkan, opengl, metal')
    stamp = datetime.date.today().isoformat()
    out = (a.out or ROOT / 'docs' / 'evidence' / stamp).resolve()
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        if a.out:
            ap.error(f'choose an empty --out directory to preserve existing files: {out}')
        out = Path(tempfile.mkdtemp(prefix=f'{stamp}-', dir=out.parent))
    with tempfile.TemporaryDirectory(prefix='viewprism-checks-', ignore_cleanup_errors=True) as scratch:
        return check(a, steps, backends, stamp, out, Path(scratch))


def check(a, steps, backends, stamp, out, tmp):
    summary = []

    def record(name, ok, detail='', files=()):
        summary.append(dict(step=name, result='PASS' if ok else 'FAIL', detail=detail))
        for f in files:
            f = Path(f)
            if f.is_file():
                dst = out / f'{name}__{f.name}'
                dst.write_text(sanitise(f.read_text(encoding='utf-8', errors='replace')), encoding='utf-8')
        print(f'{name}: {"PASS" if ok else "FAIL"} {detail}', flush=True)

    env = dict(os.environ, BLENDER_USER_RESOURCES=str(tmp / 'user'),
               TMPDIR=str(tmp), TEMP=str(tmp), TMP=str(tmp))

    def run(cmd, log, **kw):
        with open(log, 'w', encoding='utf-8') as fh:
            return subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT, env=env, **kw).returncode

    ver = subprocess.run([a.blender, '--version'], capture_output=True, text=True).stdout.splitlines()[0]
    py = bundled_python(a.blender)
    # 1. pure
    log = tmp / 'pure.log'
    if 'pure' not in steps:
        pass
    elif py:
        code = run([py, '-m', 'unittest', 'discover', '-v', '-s', str(ROOT / 'tests' / 'pure'), '-p', 'test_*.py'], log, cwd=ROOT)
        txt = log.read_text(encoding='utf-8', errors='replace').strip()
        m = re.search(r'Ran (\d+) tests', txt)
        skipped = re.search(r'skipped=(\d+)', txt)
        total = int(m.group(1)) if m else 0
        detail = f'{total} tests'
        if skipped:
            detail += f', {skipped.group(1)} platform skips (see log)'
        record('pure_unit_tests', code == 0 and total > 0 and txt.splitlines()[-1].startswith('OK'), detail, [log])
    else:
        summary.append(dict(step='pure_unit_tests', result='NOT RUN', detail='bundled Python not found'))
    # 2. harness self-test
    if 'selftest' in steps:
        log = tmp / 'harness_selftest.log'
        code = run([sys.executable, '-m', 'unittest', 'discover', '-s', str(ROOT / 'viewpass-dev' / 'harness'), '-p', 'test_*.py'], log, cwd=ROOT)
        record('harness_selftest', code == 0, '', [log])
    for be in backends:
        exe = wrapper(a.blender, be, tmp)
        # 3. independent harness
        if 'harness' in steps:
            hout = tmp / f'harness_{be}'
            log = tmp / f'harness_{be}.log'
            code = run([sys.executable, str(ROOT / 'viewpass-dev' / 'harness' / 'run.py'), '--blender', exe,
                        '--mode', a.harness_mode,
                        '--out', str(hout)], log, cwd=ROOT)
            record(f'harness_{be}', code == 0, a.harness_mode, [log, hout / 'background.json', hout / 'gpu.json',
                                                    hout / 'background.log', hout / 'gpu.log'])
        # 4. GUI suite
        if 'gui' not in steps:
            continue
        gout = tmp / f'gui_{be}'
        log = tmp / f'gui_{be}.log'
        code = run([sys.executable, str(ROOT / 'tests' / 'run_blender_tests.py'), '--blender', a.blender, '--gpu-backend', be,
                    '--suite', 'gui', '--out', str(gout)], log, cwd=ROOT)
        try:
            res = json.loads((gout / 'gui.json').read_text(encoding='utf-8'))
            n = len(res.get('results', []))
            npass = sum(r['status'] == 'pass' for r in res.get('results', []))
        except (OSError, ValueError):
            n = npass = 0
        record(f'gui_suite_{be}', code == 0 and n == npass and n > 0,
               f'{npass}/{n} cases', [log, gout / 'gui.json', gout / 'gui.log'])
    # 5. build
    dist = tmp / 'dist'
    zips = []
    if 'build' in steps or 'package' in steps:
        log = tmp / 'build.log'
        code = run([sys.executable, str(ROOT / 'tools' / 'build_extension.py'), '--blender', a.blender, '--out', str(dist)], log, cwd=ROOT)
        zips = sorted(dist.glob('viewprism-*.zip')) if code == 0 else []
        record('extension_build', code == 0 and bool(zips), zips[0].name if zips else '', [log])
        if a.out and zips:
            shutil.copy2(zips[0], out / zips[0].name)
    # 6. package
    if 'package' not in steps:
        pass
    elif zips:
        pout = tmp / 'package'
        log = tmp / 'package_runner.log'
        code = run([sys.executable, str(ROOT / 'tests' / 'run_blender_tests.py'), '--blender', a.blender, '--suite', 'package',
                    '--zip', str(zips[0]), '--out', str(pout)], log, cwd=ROOT)
        record('package_lifecycle', code == 0, '', [log, pout / 'package.json', pout / 'package.log'])
    else:
        summary.append(dict(step='package_lifecycle', result='NOT RUN', detail='no ZIP'))
    # 7. benchmark
    if 'bench' in steps:
        bout = tmp / 'bench'
        log = tmp / 'bench.log'
        code = run([sys.executable, str(ROOT / 'tools' / 'benchmark.py'), '--blender', a.blender, '--runs', '5',
                    '--out', str(bout)], log, cwd=ROOT, timeout=3600)
        record('benchmark', code == 0, '', [log, bout / 'summary.json'])
    if not summary:
        summary.append(dict(step='(none)', result='NOT RUN', detail='no step selected'))
    # The evidence is published: scan the sanitised files for private data before declaring success.
    sys.path.insert(0, str(ROOT / 'tools'))
    from privacy_scan import scan_bytes
    leaks = [f for p in sorted(out.iterdir()) if p.is_file() for f in scan_bytes(p.read_bytes(), p.name)]
    summary.append(dict(step='evidence_privacy_scan', result='FAIL' if leaks else 'PASS',
                        detail=f'{len(leaks)} finding(s)' + ('' if not leaks else ': ' + '; '.join(leaks[:3]))))
    lines = [f'# ViewPrism check run {stamp}', '', f'- Blender: `{ver}`', f'- Platform: `{sys.platform}`',
             f'- Backends: {", ".join(backends)}', f'- Selected steps: {", ".join(s for s in STEPS if s in steps)}',
             '', '| Step | Result | Detail |', '|---|---|---|']
    lines += [f"| {s['step']} | {s['result']} | {s['detail']} |" for s in summary]
    lines +=['', 'Files in this folder are the raw logs/JSON of each step with local paths replaced by `<HOME>`/`<USER>`.']
    (out / 'SUMMARY.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print('\n'.join(lines))
    ok = all(s['result'] == 'PASS' for s in summary)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
