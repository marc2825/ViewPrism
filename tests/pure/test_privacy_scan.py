# SPDX-FileCopyrightText: 2026 marc2825
# SPDX-License-Identifier: GPL-3.0-or-later
"""Negative fixtures for tools/privacy_scan.py. All sensitive-looking values are clearly synthetic and
assembled at runtime, so this file itself never contains a matchable value."""
import os
import struct
import sys
import tempfile
import unittest
import zlib

import numpy as np

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.abspath(os.path.join(HERE, '..', '..', 'tools')))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, '..', '..')))
import privacy_scan as ps  # noqa: E402
from image_decoders import decode_png  # noqa: E402
from viewprism import png  # noqa: E402

AT = '@'
BS = '\\'


def rules(text):
    return [f.split(': ')[1] for f in ps.scan_text(text, 'x')]


class Detects(unittest.TestCase):
    def test_check_runner_never_deletes_existing_output(self):
        from pathlib import Path
        import subprocess
        import run_all_checks as checks
        with tempfile.TemporaryDirectory() as d:
            sentinel = Path(d) / 'keep.txt'
            sentinel.write_text('keep', encoding='utf-8')
            proc = subprocess.run([sys.executable, checks.__file__, '--blender', 'unused',
                                   '--out', d, '--steps', 'build'], capture_output=True)
            self.assertEqual(proc.returncode, 2)
            self.assertIn(b'empty --out', proc.stderr)
            self.assertEqual(sentinel.read_text(encoding='utf-8'), 'keep')

    def test_blend_browser_paths_and_compression(self):
        path = 'C:' + BS + 'Users' + BS + 'tester' + BS + 'Documents'
        data = b'BLENDER-v405\0\xff' + path.encode() + b'\0'
        self.assertTrue(any('Windows user path' in s for s in ps.scan_bytes(data, 'sample.blend')))
        self.assertTrue(ps.scan_bytes(b'compressed', 'sample.blend'))
        self.assertEqual(ps.scan_bytes(b'BLENDER-v405\0//\0', 'sample.blend'), [])

    def test_build_failure_keeps_previous_package(self):
        from pathlib import Path
        import subprocess
        import build_extension as builder
        import re
        version = re.search(r'^version = "([^"]+)"', (builder.SRC / 'blender_manifest.toml').read_text(
            encoding='utf-8'), re.M).group(1)
        with tempfile.TemporaryDirectory() as d:
            previous = Path(d) / f'viewprism-{version}.zip'
            previous.write_bytes(b'keep')
            proc = subprocess.run([sys.executable, builder.__file__, '--blender', sys.executable, '--out', d],
                                  capture_output=True)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn(b'BUILD FAIL', proc.stdout)
            self.assertEqual(previous.read_bytes(), b'keep')

    def test_emails_any_provider(self):
        for addr in ('someone' + AT + 'mail.' + 'jp', 'first.last+tag' + AT + 'corp-mail.' + 'co.uk'):
            self.assertIn('email address', rules(f'contact {addr} please'), addr)

    def test_allowed_addresses(self):
        for addr in ('123+user' + AT + 'users.noreply.github.' + 'com', 'noreply' + AT + 'github.com',
                     'dev' + AT + 'example.' + 'org', 'a' + AT + 'b.' + 'invalid'):
            self.assertEqual(rules(addr), [], addr)

    def test_user_paths(self):
        cases = {
            'C:' + BS + 'Users' + BS + 'alice' + BS + 'x': 'Windows user path',
            'D:/' + 'Users' + '/bob/renders': 'Windows user path',
            '/' + 'Users' + '/carol/Desktop': 'macOS user path',
            '/' + 'home' + '/dave/.config': 'Linux home path',
            BS + BS + 'wsl$' + BS + 'Ubuntu' + BS + 'home': 'WSL path',
        }
        for text, rule in cases.items():
            self.assertIn(rule, rules(text), text)

    def test_placeholders_are_fine(self):
        for text in ('<HOME>' + BS + 'AppData', 'C:' + BS + 'Users' + BS + '<name>' + BS + 'x',
                     '/' + 'home' + '/runner/work', '/' + 'Users' + '/Shared/x'):
            self.assertEqual(rules(text), [], text)

    def test_credential_formats(self):
        cases = {
            'gh' + 'p_' + 'A' * 36: 'GitHub token',
            'AK' + 'IA' + 'A' * 16: 'AWS access key',
            '-----BEGIN ' + 'OPENSSH ' + 'PRIVATE KEY-----': 'private key',
            'api_' + 'key = "' + 'Z' * 20 + '"': 'credential assignment',
        }
        for text, rule in cases.items():
            self.assertIn(rule, rules(text), rule)

    def test_values_are_masked(self):
        token = 'gh' + 'p_' + 'B' * 36
        out = ' '.join(ps.scan_text(f'token {token}', 'x'))
        self.assertNotIn(token, out)


class EvidenceSanitiser(unittest.TestCase):
    def test_long_short_and_slash_forms_of_home(self):
        import run_all_checks as rac
        long_home = 'C:' + BS + 'Users' + BS + 'Some Body'
        short_home = 'C:' + BS + 'Users' + BS + 'SOMEBO~1'
        log = '\n'.join([long_home + BS + 'AppData' + BS + 'Local' + BS + 'Temp' + BS + 'x.zip',
                         short_home + BS + 'AppData' + BS + 'Local' + BS + 'Temp' + BS + 'build',
                         long_home.replace(BS, '/').lower() + '/blender',
                         long_home.replace(BS, BS + BS) + BS + BS + 'y'])
        out = rac.sanitise(log, homes=[long_home, short_home])
        self.assertEqual(ps.scan_text(out, 'log'), [], out)
        self.assertEqual(out.count('<HOME>'), 4, out)

    def test_home_variants_include_home(self):          # + the 8.3 short form when Windows has one
        import run_all_checks as rac
        homes = rac.home_variants()
        self.assertIn(os.path.expanduser('~'), homes)


class PngMetadata(unittest.TestCase):
    def _with_text_chunk(self):
        data = png.encode(np.zeros((2, 2), np.uint8))
        body = b'Author\x00someone'
        chunk = struct.pack('>I', len(body)) + b'tEXt' + body + struct.pack('>I', zlib.crc32(b'tEXt' + body) & 0xFFFFFFFF)
        i = data.index(b'IDAT') - 4
        return data[:i] + chunk + data[i:]

    def test_detect_and_strip(self):
        data = self._with_text_chunk()
        self.assertEqual(len(ps.png_metadata(data, 'a.png')), 1)
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'a.png')
            with open(p, 'wb') as fh:
                fh.write(data)
            self.assertEqual(ps.strip_png_metadata(p), ['tEXt'])
            with open(p, 'rb') as fh:
                stripped = fh.read()
            self.assertEqual(ps.png_metadata(stripped, 'a.png'), [])
            np.testing.assert_array_equal(decode_png(stripped)[0], decode_png(data)[0])   # pixels intact

    def test_own_encoder_writes_no_metadata(self):
        self.assertEqual(ps.png_metadata(png.encode(np.zeros((3, 3, 3), np.uint8)), 'b.png'), [])


if __name__ == '__main__':
    unittest.main()
