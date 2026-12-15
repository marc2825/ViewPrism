# SPDX-FileCopyrightText: 2026 marc2825
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the ViewPrism Blender test suites in fresh Blender processes.

    python tests/run_blender_tests.py --blender <blender.exe> [--suite gui|package|all] [--gpu-backend vulkan|opengl]

A suite passes only if Blender exits with code 0 and writes JSON with status == "pass".
Timeouts, missing results and skips are failures. Logs and JSON are kept in --out.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
SUITES = {'gui': HERE / 'blender' / 'gui_suite.py', 'package': HERE / 'blender' / 'package_suite.py'}


def crash_reports(since, scratch):
    """Text of the crash reports Blender wrote to the temporary directory since then."""
    reports = [p for p in scratch.glob('*.crash.txt') if p.stat().st_mtime >= since - 1]
    return ''.join(f'\n===== {p.name}\n' + p.read_text(encoding='utf-8', errors='replace') for p in sorted(reports))


def run(blender, suite, out, timeout, backend, only, extra):
    with tempfile.TemporaryDirectory(prefix='viewprism-suite-') as scratch:
        return _run(blender, suite, out, timeout, backend, only, extra, Path(scratch))


def _run(blender, suite, out, timeout, backend, only, extra, scratch):
    result = out / f'{suite}.json'
    log = out / f'{suite}.log'
    cmd = [blender, '--factory-startup', '--disable-autoexec']
    if backend:
        cmd += ['--gpu-backend', backend]
    # Isolate preferences, recovery files, test exports and crash logs from other Blender sessions.
    env = dict(os.environ, BLENDER_USER_RESOURCES=str(scratch / 'user'),
               TEMP=str(scratch), TMP=str(scratch), TMPDIR=str(scratch))
    result.unlink(missing_ok=True)  # a previous pass must not hide a missing result
    cmd += ['--python-exit-code', '1', '--python', str(SUITES[suite]), '--',
            '--repo', str(HERE.parent), '--result', str(result)]
    if only:
        cmd += ['--only', only]
    cmd += extra
    print('Running', suite, cmd, flush=True)
    start = time.time()
    try:
        with log.open('w', encoding='utf-8') as fh:
            code = subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT, timeout=timeout, env=env).returncode
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f'{suite}: FAIL ({exc}); log {log}')
        return False
    crash = crash_reports(start, scratch) if code else ''
    if crash:
        with log.open('a', encoding='utf-8') as fh:
            fh.write(crash)
        print(f'{suite}: Blender crashed, its report is at the end of the log')
    try:
        data = json.loads(result.read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        print(f'{suite}: FAIL (no result: {exc}); log {log}')
        return False
    results = data.get('results') if isinstance(data, dict) else None
    if not isinstance(results, list) or not results or not all(
            isinstance(r, dict) and r.get('test') and r.get('status') for r in results):
        print(f'{suite}: FAIL (empty or invalid test results: {data!r}); log {log}')
        return False
    ok = code == 0 and data.get('status') == 'pass' and all(r['status'] == 'pass' for r in results)
    for r in results:
        line = f"  {r['status'].upper():4} {r['test']}"
        if r['status'] == 'pass':
            line += f"  {r.get('seconds', '')}s  {r.get('detail', '')}"
        print(line)
        if r['status'] != 'pass':
            print('    ' + r.get('traceback', '').strip().replace('\n', '\n    '))
    if 'traceback' in data:
        print(data['traceback'])
    print(f"{suite}: {'PASS' if ok else 'FAIL'} (exit {code}, gpu {data.get('gpu')}); log {log}")
    return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--blender', required=True)
    ap.add_argument('--suite', choices=['gui', 'package', 'all'], default='all')
    ap.add_argument('--gpu-backend', choices=['vulkan', 'opengl', 'metal'])
    ap.add_argument('--only', default='', help='comma separated test names (gui suite)')
    ap.add_argument('--zip', help='extension ZIP for the package suite')
    ap.add_argument('--out', type=Path)
    ap.add_argument('--timeout', type=int, default=600)
    a = ap.parse_args()
    out = a.out.resolve() if a.out else Path(tempfile.mkdtemp(prefix='viewprism-tests-'))
    out.mkdir(parents=True, exist_ok=True)
    print('Results:', out)
    suites = ['gui', 'package'] if a.suite == 'all' else [a.suite]
    ok = True
    for s in suites:
        extra = ['--zip', str(Path(a.zip).resolve())] if (s == 'package' and a.zip) else []
        if s == 'package' and not a.zip:
            print('package: FAIL (--zip is required; build it with tools/build_extension.py)')
            ok = False
            continue
        ok &= run(a.blender, s, out, a.timeout, a.gpu_backend, a.only if s == 'gui' else '', extra)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
