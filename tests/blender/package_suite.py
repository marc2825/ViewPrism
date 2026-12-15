# SPDX-FileCopyrightText: 2026 marc2825
# SPDX-License-Identifier: GPL-3.0-or-later
"""Install the built extension ZIP into an isolated user directory and exercise it in a GUI session.

Started by tests/run_blender_tests.py with BLENDER_USER_RESOURCES pointing at a fresh temporary
directory, so the real user configuration is never touched.
"""
import argparse
import json
import os
import sys
import tempfile
import traceback
from pathlib import Path

import bpy
import numpy as np

p = argparse.ArgumentParser()
p.add_argument('--repo', required=True)
p.add_argument('--result', required=True, type=Path)
p.add_argument('--zip', required=True)
a = p.parse_args(sys.argv[sys.argv.index('--') + 1:])
MODULE = 'bl_ext.user_default.viewprism'


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)


def enabled():
    import addon_utils
    return addon_utils.check(MODULE)[1]


def view3d():
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == 'VIEW_3D':
                region = next(r for r in area.regions if r.type == 'WINDOW')
                return dict(window=window, screen=window.screen, area=area, region=region,
                            space_data=area.spaces.active)
    raise AssertionError('no 3D view')


def export_once(out):
    s = bpy.context.window_manager.viewprism
    s.output_dir, s.base_name = out + os.sep, 'pkg'
    s.use_depth = s.use_normal = s.use_object_id = s.use_mask = True
    with bpy.context.temp_override(**view3d()):
        ret = bpy.ops.viewprism.export()
    check(ret == {'FINISHED'}, f'export returned {ret}')
    return sorted(os.listdir(out))


def check_sample():
    """Exercise the shipped README sample through the installed ZIP, outside the repository."""
    sys.path.insert(0, str(Path(a.repo) / 'tools'))
    from image_decoders import decode_exr, decode_png
    sample = Path(a.repo) / 'tests' / 'viewprism.blend'
    opened = bpy.ops.wm.open_mainfile(filepath=str(sample), load_ui=True, use_scripts=False)
    check(opened == {'FINISHED'} and bpy.data.version[:2] == (4, 5), 'expected a Blender 4.5 sample')
    check(not bpy.utils.blend_paths() and not bpy.data.texts, 'external dependencies or scripts in sample')
    check(view3d()['region'].data.view_perspective == 'CAMERA', 'sample did not open in camera view')
    with tempfile.TemporaryDirectory(prefix='viewprism-sample-') as folder:
        files = export_once(folder)
        check(len(files) == 6, f'expected six files, got {files}')
        read = lambda name: (Path(folder) / f'pkg_0001_{name}').read_bytes()
        meta = json.loads(read('meta.json'))
        check(meta['resolution'] == [640, 360] and meta['camera']['source']['camera'] == 'Teaser',
              'sample camera framing')
        check(set(meta['id_map'].values()) == {'Arch', 'Bead', 'Block', 'Plinth', 'Sphere', 'Steps', 'Torus'},
              f"unexpected sample IDs: {meta['id_map']}")
        check(meta['stats']['instances'] == 5, 'expected five bead instances')
        ids = decode_png(read('id.png'))[0][..., 0]
        mask = decode_png(read('mask.png'))[0][..., 0] == 255
        z = decode_exr(read('depth.exr'))[0]['Z']
        normal = decode_png(read('normal.png'))[0]
        check(mask.shape == (360, 640) and set(np.unique(ids)) == set(range(8)), 'incomplete sample')
        np.testing.assert_array_equal(mask, ids > 0)
        np.testing.assert_array_equal(mask, np.isfinite(z))
        np.testing.assert_array_equal(mask, normal.any(axis=2))
        check(np.all(z[mask] > 0) and not mask[0].any() and not mask[-1].any(), 'sample depth or framing')
    return 'README sample opened with five instances and four aligned 640 x 360 passes'


def check_saved_defaults(out):
    """Saved defaults apply from the start, before any panel was drawn, and again after opening a file
    with Load UI and after File > New, which reset the window manager. Without Load UI the current
    settings are kept."""
    def settings():
        return bpy.context.window_manager.viewprism
    bpy.ops.preferences.addon_disable(module=MODULE)
    bpy.ops.preferences.addon_enable(module=MODULE)
    defaults = bpy.context.preferences.addons[MODULE].preferences.defaults
    defaults.base_name, defaults.output_dir, defaults.use_mask = 'fromdefaults', out + os.sep, True
    bpy.context.window_manager.viewprism.base_name = 'unsaved'
    blend = os.path.join(tempfile.mkdtemp(prefix='viewprism-blend-'), 'a.blend')
    bpy.ops.wm.save_as_mainfile(filepath=blend)
    bpy.ops.wm.open_mainfile(filepath=blend, load_ui=True)
    check(settings().base_name == 'fromdefaults' and settings().use_mask, f'open file: {settings().base_name!r}')
    with bpy.context.temp_override(**view3d()):                       # like View > Export Passes
        check(bpy.ops.viewprism.export() == {'FINISHED'}, 'export with the saved defaults failed')
    files = sorted(os.listdir(out))
    check(files and all(f.startswith('fromdefaults_0001_') for f in files), f'defaults not used: {files}')
    settings().base_name = 'session'
    bpy.ops.wm.open_mainfile(filepath=blend, load_ui=False)
    check(settings().base_name == 'session', f'open file without UI: {settings().base_name!r}')
    bpy.ops.wm.read_homefile(app_template='')
    check(settings().base_name == 'fromdefaults', f'new file: {settings().base_name!r}')
    with open(blend, 'rb') as fh:
        check(b'fromdefaults' not in fh.read(), 'settings were written into the .blend file')
    defaults = bpy.context.preferences.addons[MODULE].preferences.defaults
    defaults.property_unset('base_name')
    bpy.ops.preferences.addon_disable(module=MODULE)
    bpy.ops.preferences.addon_enable(module=MODULE)
    check(settings().base_name == 'viewprism', f'enabled again: {settings().base_name!r}')
    return 'saved defaults used without the panel, after opening a file and after File > New'


def steps():
    log = []
    user = bpy.utils.resource_path('USER')
    check(os.environ.get('BLENDER_USER_RESOURCES') and Path(user).resolve() == Path(os.environ['BLENDER_USER_RESOURCES']).resolve(),
          f'user resources not isolated: {user}')
    log.append(f'isolated user dir {user}')
    check(not sys.modules.get('viewprism'), 'repo copy must not be importable/used here')
    ret = bpy.ops.extensions.package_install_files(filepath=a.zip, repo='user_default', enable_on_install=True)
    check(ret == {'FINISHED'}, f'install returned {ret}')
    check(enabled(), 'not enabled after install')
    mod = sys.modules[MODULE]
    check(str(Path(mod.__file__).resolve()).startswith(str(Path(user).resolve())), f'loaded from {mod.__file__}')
    log.append(f'installed + enabled from {Path(mod.__file__).parent.name}')
    bpy.ops.mesh.primitive_monkey_add(location=(0, 0, 0))
    out = tempfile.mkdtemp(prefix='viewprism-pkg-')
    files = export_once(out)
    check(len(files) >= 5 and any(f.endswith('_depth.exr') for f in files), f'files {files}')
    log.append(f'export ok: {len(files)} files')
    prefs = bpy.context.preferences.addons[MODULE].preferences
    check(prefs.defaults.base_name == 'viewprism', 'preferences not available')
    bpy.ops.preferences.addon_disable(module=MODULE)
    check(not enabled() and not hasattr(bpy.types, 'VIEWPRISM_PT_main'), 'disable failed')
    check(not hasattr(bpy.context.window_manager, 'viewprism'), 'settings left after disable')
    log.append('disabled cleanly')
    bpy.ops.preferences.addon_enable(module=MODULE)
    check(enabled() and hasattr(bpy.types, 'VIEWPRISM_PT_main'), 're-enable failed')
    out2 = tempfile.mkdtemp(prefix='viewprism-pkg-')
    export_once(out2)
    log.append('re-enabled and exported again')
    log.append(check_saved_defaults(tempfile.mkdtemp(prefix='viewprism-pkg-')))
    log.append(check_sample())
    repo_index = next(i for i, r in enumerate(bpy.context.preferences.extensions.repos) if r.module == 'user_default')
    ret = bpy.ops.extensions.package_uninstall(repo_index=repo_index, pkg_id='viewprism')
    check(ret == {'FINISHED'}, f'uninstall returned {ret}')
    check(not enabled() and not hasattr(bpy.types, 'VIEWPRISM_PT_main'), 'still registered after uninstall')
    pkg_dir = Path(user) / 'extensions' / 'user_default' / 'viewprism'
    check(not pkg_dir.exists(), f'package directory left: {pkg_dir}')
    log.append('uninstalled, directory removed')
    return log


def run():
    try:
        detail = steps()
        a.result.write_text(json.dumps(dict(status='pass', blender=bpy.app.version_string,
                                             results=[dict(test='package_lifecycle', status='pass',
                                                           detail='; '.join(detail))]), indent=2), encoding='utf-8')
    except Exception:
        a.result.write_text(json.dumps(dict(status='fail', blender=bpy.app.version_string,
                                             results=[dict(test='package_lifecycle', status='fail',
                                                           traceback=traceback.format_exc())]), indent=2),
                            encoding='utf-8')
    # Loading a file in a timer leaves the context without a window, and quitting without one crashes
    # Blender 5.1 and older.
    window = bpy.context.window
    print('context window before quitting:', window, flush=True)
    with bpy.context.temp_override(window=window or bpy.context.window_manager.windows[0]):
        bpy.ops.wm.quit_blender()


bpy.app.timers.register(run, first_interval=1.0, persistent=True)      # survives loading files
