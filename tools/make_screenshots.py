# SPDX-FileCopyrightText: 2026 marc2825
# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate README images from real ViewPrism output in a sandboxed GUI Blender.

Use tools/screenshots.py to set up the isolated profile and input file.

Opens a temporary copy of tests/viewprism.blend. Exports all four passes through the
operator, then captures the viewport and the panel in English and Japanese.
"""
import argparse
import os
import sys
import traceback

import bpy

ap = argparse.ArgumentParser()
ap.add_argument('--repo', required=True)
ap.add_argument('--out', required=True)
a = ap.parse_args(sys.argv[sys.argv.index('--') + 1:])
sys.path.insert(0, os.path.abspath(a.repo))
sys.path.insert(0, os.path.join(os.path.abspath(a.repo), 'tools'))
OUT = os.path.abspath(a.out)


def view3d():
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == 'VIEW_3D':
                region = next(r for r in area.regions if r.type == 'WINDOW')
                return dict(window=window, screen=window.screen, area=area, region=region,
                            space_data=area.spaces.active)


def grid_image(stem_dir, stem):
    import numpy as np
    from image_decoders import decode_png
    from viewprism import encode, png
    rd = lambda n: decode_png(open(os.path.join(stem_dir, f'{stem}_{n}'), 'rb').read())[0]
    depth = rd('depth.png')[..., 0]
    normal = rd('normal.png')
    ids = rd('id.png')[..., 0]
    mask = rd('mask.png')[..., 0]
    tiles = [np.repeat(depth[..., None], 3, -1), normal,
             (encode.id_colors(ids) * 255).astype(np.uint8),            # display colours for the README
             np.repeat(mask[..., None], 3, -1)]
    h, w = depth.shape
    gap = 6
    out = np.full((2 * h + gap, 2 * w + gap, 3), 255, np.uint8)
    for i, t in enumerate(tiles):
        r, c = divmod(i, 2)
        out[r * (h + gap):r * (h + gap) + h, c * (w + gap):c * (w + gap) + w] = t
    with open(os.path.join(OUT, 'passes_grid.png'), 'wb') as fh:
        fh.write(png.encode(out))


def ui_region(area):
    return next(r for r in area.regions if r.type == 'UI')


def steps():
    """Generator driven by a timer so simulated events get processed between steps."""
    assert os.environ.get('BLENDER_USER_RESOURCES'), 'run with an isolated BLENDER_USER_RESOURCES'
    os.makedirs(OUT, exist_ok=True)
    import viewprism
    viewprism.register()
    ov = view3d()
    space = ov['space_data']
    space.show_region_ui = True
    assert ov['region'].data.view_perspective == 'CAMERA'
    win = ov['window']
    win.event_simulate(type='ESC', value='PRESS')          # dismiss the splash screen
    win.event_simulate(type='ESC', value='RELEASE')
    yield 0.5
    s = bpy.context.window_manager.viewprism
    tmp = os.path.dirname(bpy.data.filepath)
    s.output_dir, s.base_name, s.numbering = '//viewprism/', 'shot', 'AUTO'
    s.use_depth = s.use_normal = s.use_object_id = s.use_mask = True
    s.resolution_mode, s.scale, s.camera_frame = 'VIEW', 100, True
    with bpy.context.temp_override(**ov):
        assert bpy.ops.viewprism.export() == {'FINISHED'}
    grid_image(os.path.join(tmp, 'viewprism'), 'shot_0001')
    # Click the ViewPrism sidebar tab (tab position is found by scanning the tab strip).
    ui = ui_region(ov['area'])
    x = ui.x + ui.width - 9
    for y in range(ui.y + ui.height - 20, ui.y + ui.height - 400, -12):
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
        win.event_simulate(type='LEFTMOUSE', value='PRESS', x=x, y=y)
        win.event_simulate(type='LEFTMOUSE', value='RELEASE', x=x, y=y)
        yield 0.15
        if ui.active_panel_category == 'ViewPrism':
            break
    assert ui.active_panel_category == 'ViewPrism', f'tab not activated: {ui.active_panel_category}'
    cx, cy = ov['region'].x + 300, ov['region'].y + 300       # park the mouse in the viewport
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=cx, y=cy)
    yield 0.3
    s.preview_scale = 100

    def shoot(fname):
        ui.tag_redraw()
        ov['area'].tag_redraw()
        yield 0.5
        with bpy.context.temp_override(**ov):
            bpy.ops.screen.screenshot_area(filepath=os.path.join(OUT, fname))
    # Large overlay of one pass + the four thumbnails (the eye button of that pass).
    for pass_name, fname in (('depth', 'ui_preview_depth.png'), ('normal', 'ui_preview_normal.png')):
        with bpy.context.temp_override(**ov):
            bpy.ops.viewprism.preview_show(pass_name=pass_name)
        yield from shoot(fname)
    # Same eye again: overlay off, thumbnails stay -> the panel with the file list and the result.
    with bpy.context.temp_override(**ov):
        bpy.ops.viewprism.preview_show(pass_name='normal')
    yield from shoot('ui_panel.png')
    # Japanese interface (README.ja).
    view = bpy.context.preferences.view
    view.language, view.use_translate_interface = 'ja_JP', True
    with bpy.context.temp_override(**ov):
        # Status messages are translated at export time. Show a real Japanese result too.
        assert bpy.ops.viewprism.export() == {'FINISHED'}
        bpy.ops.viewprism.preview_show(pass_name='normal')
    yield from shoot('ui_preview_normal_ja.png')
    view.language = 'en_US'
    with bpy.context.temp_override(**ov):
        bpy.ops.viewprism.preview_hide()
    viewprism.unregister()
    print('SHOTS OK', OUT)


_gen = None


def run():
    global _gen
    try:
        if _gen is None:
            _gen = steps()
        return next(_gen)
    except StopIteration:
        pass
    except Exception:
        traceback.print_exc()
        print('SHOTS FAIL')
    bpy.ops.wm.quit_blender()
    return None


bpy.app.timers.register(run, first_interval=1.5)
