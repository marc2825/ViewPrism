# SPDX-FileCopyrightText: 2026 marc2825
# SPDX-License-Identifier: GPL-3.0-or-later
"""ViewPrism GUI/GPU test suite. Runs only in a fresh GUI Blender started by tests/run_blender_tests.py.

Expected values come from analytic geometry or from Blender's own functions
(RegionView3D.perspective_matrix, bpy_extras.object_utils.world_to_camera_view,
bpy.data.images.load), never from ViewPrism output.
"""
import argparse
import ctypes
import json
import math
import os
import struct
import sys
import tempfile
import time
import traceback
from pathlib import Path

import bpy
import numpy as np
from mathutils import Euler, Matrix, Quaternion, Vector

p = argparse.ArgumentParser()
p.add_argument('--repo', required=True)
p.add_argument('--result', required=True, type=Path)
p.add_argument('--only', default='')
a = p.parse_args(sys.argv[sys.argv.index('--') + 1:])
sys.path.insert(0, a.repo)
sys.path.insert(0, os.path.join(a.repo, 'tools'))

W, H = 200, 150


# ----------------------------------------------------------------------------- helpers

def check(cond, msg):
    if not cond:
        raise AssertionError(msg)


def clear_scene():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    for coll in list(bpy.data.collections):
        bpy.data.collections.remove(coll)
    for me in list(bpy.data.meshes):
        bpy.data.meshes.remove(me)
    for ng in list(bpy.data.node_groups):
        bpy.data.node_groups.remove(ng)
    bpy.context.view_layer.update()


def plane(name, center, half, coll=None, scale=(1, 1, 1), rot=(0, 0, 0)):
    hx, hy = half
    me = bpy.data.meshes.new(name + '_mesh')
    me.from_pydata([(-hx, -hy, 0), (hx, -hy, 0), (hx, hy, 0), (-hx, hy, 0)], [], [(0, 1, 2, 3)])
    me.update()
    ob = bpy.data.objects.new(name, me)
    (coll or bpy.context.scene.collection).objects.link(ob)
    ob.location, ob.scale, ob.rotation_euler = center, scale, rot
    return ob


def cube(name, center, size, scale=(1, 1, 1)):
    s = size / 2
    v = [(-s, -s, -s), (s, -s, -s), (s, s, -s), (-s, s, -s), (-s, -s, s), (s, -s, s), (s, s, s), (-s, s, s)]
    f = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]  # outward
    me = bpy.data.meshes.new(name + '_mesh')
    me.from_pydata(v, [], f)
    me.update()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    ob.location, ob.scale = center, scale
    return ob


def persp(fov_y, aspect, n, f):
    t = 1 / math.tan(fov_y / 2)
    return np.array([[t / aspect, 0, 0, 0], [0, t, 0, 0], [0, 0, -(f + n) / (f - n), -2 * f * n / (f - n)],
                     [0, 0, -1, 0]])


def ortho(half_h, aspect, n, f):
    return np.array([[1 / (half_h * aspect), 0, 0, 0], [0, 1 / half_h, 0, 0],
                     [0, 0, -2 / (f - n), -(f + n) / (f - n)], [0, 0, 0, 1]])


def pix(clip_m, point, w, h):
    c = clip_m @ np.array([*point, 1.0])
    x, y = c[0] / c[3], c[1] / c[3]
    return int((1 - y) * h / 2), int((x + 1) * w / 2)


def req(view, projm, w=W, h=H, passes=('depth', 'normal', 'object_id', 'mask'), **kw):
    return dict(width=w, height=h, view_matrix=np.asarray(view).tolist(),
                projection_matrix=np.asarray(projm).tolist(), passes=list(passes), **kw)


def name_at(res, r, c):
    i = int(res['object_id'][r, c])
    return res['id_map'].get(i) if i else None


def private_bytes():
    """Process memory for leak trends: Windows private bytes, Linux RSS; None if unavailable."""
    if sys.platform.startswith('linux'):
        try:
            with open('/proc/self/status', encoding='ascii') as fh:
                for line in fh:
                    if line.startswith('VmRSS:'):
                        return int(line.split()[1]) * 1024
        except OSError:
            return None
        return None
    if os.name != 'nt':
        return None
    from ctypes import wintypes

    class PMC(ctypes.Structure):
        _fields_ = [('cb', wintypes.DWORD), ('PageFaultCount', wintypes.DWORD)] + \
                   [(n, ctypes.c_size_t) for n in ('PeakWorkingSetSize', 'WorkingSetSize', 'QuotaPeakPagedPoolUsage',
                                                   'QuotaPagedPoolUsage', 'QuotaPeakNonPagedPoolUsage',
                                                   'QuotaNonPagedPoolUsage', 'PagefileUsage', 'PeakPagefileUsage')]
    pmc = PMC()
    pmc.cb = ctypes.sizeof(PMC)
    k32 = ctypes.windll.kernel32
    k32.GetCurrentProcess.restype = wintypes.HANDLE
    k32.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
    k32.K32GetProcessMemoryInfo.restype = wintypes.BOOL
    check(k32.K32GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb), 'GetProcessMemoryInfo')
    return pmc.PagefileUsage


def snapshot():
    s = bpy.context.scene
    vl = bpy.context.view_layer
    ids = {}
    for coll_name in ('objects', 'meshes', 'materials', 'images', 'cameras', 'node_groups', 'collections',
                      'textures', 'worlds', 'lights', 'scenes', 'texts', 'actions'):
        ids[coll_name] = tuple(sorted(x.name for x in getattr(bpy.data, coll_name)))
    obs = tuple(sorted((o.name, tuple(v for row in o.matrix_world for v in row), o.hide_get(), o.select_get(),
                        o.hide_viewport, o.display_type, len(o.modifiers), tuple(o.keys()))
                       for o in s.objects))
    r = s.render
    render = (r.engine, r.resolution_x, r.resolution_y, r.resolution_percentage, r.film_transparent,
              r.use_compositing, r.filepath, s.display_settings.display_device, s.view_settings.view_transform)
    passes = tuple(getattr(vl, n) for n in ('use_pass_z', 'use_pass_normal', 'use_pass_mist',
                                            'use_pass_object_index') if hasattr(vl, n))
    comp = getattr(s, 'compositing_node_group', None)
    comp = (comp.name, len(comp.nodes)) if comp is not None else None
    return dict(ids=ids, obs=obs, render=render, passes=passes, comp=comp, frame=s.frame_current,
                camera=s.camera.name if s.camera else None, mode=bpy.context.mode,
                active=vl.objects.active.name if vl.objects.active else None, scene_props=tuple(s.keys()))


def find_view3d():
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == 'VIEW_3D':
                region = next(r for r in area.regions if r.type == 'WINDOW')
                return window, area, region
    raise AssertionError('no 3D view')


def override(window, area, region):
    return dict(window=window, screen=window.screen, area=area, region=region, space_data=area.spaces.active)


def set_view(area, region, *, location=(0, 0, 0), rotation=(1, 0, 0, 0), distance=5.0, perspective='PERSP'):
    rv3d = region.data
    rv3d.view_perspective = perspective
    rv3d.view_location = location
    rv3d.view_rotation = Quaternion(rotation)
    rv3d.view_distance = distance
    rv3d.update()
    return rv3d


def settings_for_test(s, outdir):
    s.use_depth = s.use_normal = s.use_object_id = s.use_mask = True
    s.depth_png, s.depth_exr = 'PNG16', True
    s.normal_png, s.normal_exr = 'PNG8', True
    s.id_png, s.id_exr = True, True
    s.output_dir = outdir + os.sep
    s.base_name = 'gui'
    s.numbering = 'AUTO'
    s.resolution_mode = 'CUSTOM'
    s.width, s.lock_aspect = 240, True


# ----------------------------------------------------------------------------- tests

def t_registration(ctx, vp):
    for op in ('export', 'export_as', 'preview', 'preview_show', 'preview_hide', 'open_folder'):
        check(hasattr(bpy.ops.viewprism, op), f'operator {op} missing')
    check(hasattr(bpy.types, 'VIEWPRISM_PT_main'), 'panel missing')
    check(hasattr(bpy.context.window_manager, 'viewprism'), 'settings missing')
    return 'operators, panel, settings registered'


def t_empty_scene(ctx, vp):
    clear_scene()
    res = vp.capture.capture(ctx, req(np.eye(4), persp(math.radians(60), W / H, .1, 100)))
    check(not res['mask'].any() and np.isnan(res['depth']).all() and (res['object_id'] == 0).all()
          and (res['normal'] == 0).all() and res['id_map'] == {}, 'empty scene must be all background')
    check(any('nothing visible' in w for w in res['warnings']), 'empty capture should warn')
    return 'all background, warning present'


def t_visibility(ctx, vp):
    clear_scene()
    plane('Visible', (-1, 0, -5), (.5, .5))
    hid = plane('HiddenEye', (1, 0, -5), (.5, .5))
    hid.hide_set(True)
    ex = bpy.data.collections.new('Excluded')
    ctx.scene.collection.children.link(ex)
    plane('InExcluded', (0, 1.2, -5), (.5, .3), coll=ex)
    ctx.view_layer.layer_collection.children['Excluded'].exclude = True
    hc = bpy.data.collections.new('HiddenColl')
    ctx.scene.collection.children.link(hc)
    plane('InHiddenColl', (0, -1.2, -5), (.5, .3), coll=hc)
    ctx.view_layer.layer_collection.children['HiddenColl'].hide_viewport = True
    dv = plane('DisabledVP', (2.5, 0, -5), (.4, .4))
    dv.hide_viewport = True
    wire = plane('WireDisplay', (-2.5, 0, -5), (.4, .4))
    wire.display_type = 'WIRE'
    ctx.view_layer.update()
    projm = persp(math.radians(70), W / H, .1, 100)
    res = vp.capture.capture(ctx, req(np.eye(4), projm))
    names = set(res['id_map'].values())
    check(names == {'Visible'}, f'only Visible expected, got {names}')
    for pt in [(1, 0, -5), (0, 1.2, -5), (0, -1.2, -5), (2.5, 0, -5), (-2.5, 0, -5)]:
        r, c = pix(projm, pt, W, H)
        check(not res['mask'][r, c], f'hidden geometry leaked at {pt}')
    r, c = pix(projm, (-1, 0, -5), W, H)
    check(name_at(res, r, c) == 'Visible' and abs(res['depth'][r, c] - 5) < 1e-4, 'visible plane wrong')
    check(any('Wire' in w for w in res['warnings']), 'wire display skip should be reported')
    return 'hide, exclude, hidden collection, disabled, wire display'


def t_local_view(ctx, vp):
    clear_scene()
    a_ = plane('LocalA', (-1, 0, -5), (.5, .5))
    plane('LocalB', (1, 0, -5), (.5, .5))
    window, area, region = find_view3d()
    for o in ctx.scene.objects:
        o.select_set(o is a_)
    ctx.view_layer.objects.active = a_
    with ctx.temp_override(**override(window, area, region)):
        bpy.ops.view3d.localview(frame_selected=False)
    try:
        check(area.spaces.active.local_view is not None, 'local view not entered')
        with ctx.temp_override(**override(window, area, region)):
            res = vp.capture.capture(bpy.context, req(np.eye(4), persp(math.radians(70), W / H, .1, 100)))
        check(set(res['id_map'].values()) == {'LocalA'}, f'local view not respected: {res["id_map"]}')
    finally:
        with ctx.temp_override(**override(window, area, region)):
            bpy.ops.view3d.localview(frame_selected=False)
    return 'only local-view objects captured'


def t_modifier_and_scale(ctx, vp):
    clear_scene()
    ob = plane('Arrayed', (-1, 0, -6), (.4, .4))
    m = ob.modifiers.new('arr', 'ARRAY')
    m.count, m.use_relative_offset, m.relative_offset_displace = 2, True, (2.5, 0, 0)   # copy at x + 2.0
    cube('Mirrored', (0, -1.6, -6), 1.0, scale=(-1.5, 1, 1))
    plane('Tilted', (0, 1.6, -6), (.5, .3), scale=(2, 1, .5), rot=(0, math.radians(30), 0))
    ctx.view_layer.update()
    projm = persp(math.radians(70), W / H, .1, 100)
    res = vp.capture.capture(ctx, req(np.eye(4), projm))
    r, c = pix(projm, (-1 + 2.0, 0, -6), W, H)
    check(name_at(res, r, c) == 'Arrayed' and abs(res['depth'][r, c] - 6) < 1e-4, 'array copy missing/wrong')
    # mirrored closed cube: front face (z = -6 + .5) normal must face the viewer (+Z)
    r, c = pix(projm, (0, -1.6, -5.5), W, H)
    check(name_at(res, r, c) == 'Mirrored', 'mirrored cube not visible')
    check(abs(res['depth'][r, c] - 5.5) < 1e-4, f"mirrored depth {res['depth'][r, c]}")
    check(np.allclose(res['normal'][r, c], (0, 0, 1), atol=1e-4), f"negative scale normal {res['normal'][r, c]}")
    # tilted + non-uniform scale: analytic inverse-transpose normal
    M = Matrix.LocRotScale(None, Euler((0, math.radians(30), 0)), Vector((2, 1, .5))).to_3x3()
    n = (M.inverted().transposed() @ Vector((0, 0, 1))).normalized()
    r, c = pix(projm, (0, 1.6, -6), W, H)
    check(np.allclose(res['normal'][r, c], tuple(n), atol=2e-3), f"tilted normal {res['normal'][r, c]} vs {tuple(n)}")
    return 'array modifier evaluated, mirrored outward normals, inverse-transpose normals'


def _gn_scatter(host, src):
    ng = bpy.data.node_groups.new('VP_scatter', 'GeometryNodeTree')
    ng.interface.new_socket('Geometry', in_out='INPUT', socket_type='NodeSocketGeometry')
    ng.interface.new_socket('Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
    n = ng.nodes
    gi, go = n.new('NodeGroupInput'), n.new('NodeGroupOutput')
    oi = n.new('GeometryNodeObjectInfo')
    oi.inputs['Object'].default_value = src
    oi.inputs['As Instance'].default_value = True
    iop = n.new('GeometryNodeInstanceOnPoints')
    ng.links.new(gi.outputs[0], iop.inputs['Points'])
    ng.links.new(oi.outputs['Geometry'], iop.inputs['Instance'])
    ng.links.new(iop.outputs[0], go.inputs[0])
    host.modifiers.new('scatter', 'NODES').node_group = ng


def t_instances(ctx, vp):
    clear_scene()
    src_coll = bpy.data.collections.new('Src')
    ctx.scene.collection.children.link(src_coll)
    src = plane('SrcPlane', (0, 0, 0), (.3, .3), coll=src_coll)
    ctx.view_layer.layer_collection.children['Src'].hide_viewport = True   # hidden source, instances visible
    for i, x in enumerate((-1.5, 0.0)):
        e = bpy.data.objects.new(f'CI_{i}', None)
        e.instance_type, e.instance_collection = 'COLLECTION', src_coll
        e.location = (x, 1.0, -6)
        ctx.scene.collection.objects.link(e)
    me = bpy.data.meshes.new('pts')
    me.from_pydata([(1.5, -1.0, -6), (0.0, -1.0, -6)], [], [])
    host = bpy.data.objects.new('Scatter', me)
    ctx.scene.collection.objects.link(host)
    _gn_scatter(host, src)
    ctx.view_layer.update()
    projm = persp(math.radians(70), W / H, .1, 100)
    pts = [(-1.5, 1, -6), (0, 1, -6), (1.5, -1, -6), (0, -1, -6)]
    out = {}
    for mode in ('OBJECT', 'INSTANCER', 'INSTANCE'):
        res = vp.capture.capture(ctx, req(np.eye(4), projm, id_mode=mode))
        got = []
        for pt in pts:
            r, c = pix(projm, pt, W, H)
            check(res['mask'][r, c] and abs(res['depth'][r, c] - 6) < 1e-4, f'{mode}: instance missing at {pt}')
            got.append(name_at(res, r, c))
        out[mode] = got
    check(set(out['OBJECT']) == {'SrcPlane'}, f"OBJECT ids {out['OBJECT']}")
    check(out['INSTANCER'] == ['CI_0', 'CI_1', 'Scatter', 'Scatter'], f"INSTANCER ids {out['INSTANCER']}")
    check(len(set(out['INSTANCE'])) == 4, f"INSTANCE ids not unique {out['INSTANCE']}")
    return f"collection + GN instances; ids {out}"


def t_large_scene_savings(ctx, vp):
    """What keeps large scenes fast must not change the image: objects with the same final mesh share one
    upload, objects with their own modifiers do not, and objects outside the image are not drawn."""
    from viewprism import gpu_draw
    clear_scene()
    first = plane('Plain', (-2, 1, -6), (.4, .4))

    def linked(name, loc):
        ob = bpy.data.objects.new(name, first.data)
        ob.location = loc
        ctx.scene.collection.objects.link(ob)
        return ob
    linked('Linked', (0, 1, -6))
    array = linked('Array', (-2, -1, -6)).modifiers.new('Array', 'ARRAY')
    array.use_relative_offset, array.use_constant_offset = False, True
    array.count, array.constant_offset_displace = 2, (2, 0, 0)
    projm = persp(math.radians(70), W / H, .1, 100)
    half_w = 6 / projm[0][0]                                  # half the width of the view at that depth
    linked('Edge', (half_w + .2, 0, -6))                      # its centre is outside the image, a part is inside
    linked('Outside', (half_w + 5, 0, -6))
    linked('Behind', (0, 0, 6))
    ctx.view_layer.update()
    real, drawn = gpu_draw.render, []

    def recording_render(w, h, projection, items, *args, **kw):
        drawn[:] = [it.key for it in items]
        return real(w, h, projection, items, *args, **kw)
    gpu_draw.render = recording_render
    try:
        res = vp.capture.capture(ctx, req(np.eye(4), projm))
    finally:
        gpu_draw.render = real
    for pt, name in (((-2, 1, -6), 'Plain'), ((0, 1, -6), 'Linked'), ((-2, -1, -6), 'Array'), ((0, -1, -6), 'Array')):
        r, c = pix(projm, pt, W, H)
        check(name_at(res, r, c) == name, f'{name} expected at {pt}, got {name_at(res, r, c)}')
    check(name_at(res, H // 2, W - 1) == 'Edge', 'an object crossing the image edge is missing')
    check(res['stats']['unique_meshes'] == 2, f"plain and array mesh expected: {res['stats']}")
    check(sorted(drawn) == ['Array', 'Edge', 'Linked', 'Plain'], f'drawn: {drawn}')
    check(set(res['id_map'].values()) == {'Array', 'Behind', 'Edge', 'Linked', 'Outside', 'Plain'},
          f"objects outside the image keep their IDs: {res['id_map']}")
    return 'one upload for 5 linked duplicates, 4 of 6 objects drawn, all IDs kept'


def t_viewport_matrices(ctx, vp):
    clear_scene()
    plane('Target', (0.7, -0.4, 0.0), (.6, .4))
    plane('Back', (0, 0, -3.0), (6, 6))
    ctx.view_layer.update()
    window, area, region = find_view3d()
    space = area.spaces.active
    settings = vp.props.settings(ctx)
    settings.resolution_mode, settings.scale = 'VIEW', 50
    results = {}
    for mode in ('PERSP', 'ORTHO'):
        q = Euler((math.radians(25), 0, math.radians(15))).to_quaternion()
        rv3d = set_view(area, region, location=(0.2, -0.1, -0.5), rotation=q, distance=7.0, perspective=mode)
        with ctx.temp_override(**override(window, area, region)):
            view = vp.viewport.resolve(bpy.context)
            request, source = vp.viewport.build_request(view, ctx.scene, bpy.context.evaluated_depsgraph_get(),
                                                        settings, ['depth', 'normal', 'object_id', 'mask'])
            res = vp.capture.capture(bpy.context, request)
        w, h = request['width'], request['height']
        check((w, h) == (round(region.width * .5), round(region.height * .5)), 'scale not applied')
        pm = np.array([list(r) for r in rv3d.perspective_matrix])        # Blender's own view-projection
        vm = np.array([list(r) for r in rv3d.view_matrix])
        shift = space.clip_end / 2 if mode == 'ORTHO' else 0.0             # Blender ortho near = -clip_end/2
        pt = np.array([0.7, -0.4, 0.0])
        c = pm @ np.array([*pt, 1])
        nx, ny = c[0] / c[3], c[1] / c[3]
        # pixel of a point measured with the region's aspect (output is a scaled region)
        r_, c_ = int((1 - ny) * h / 2), int((nx + 1) * w / 2)
        check(name_at(res, r_, c_) == 'Target', f'{mode}: target not at Blender-projected pixel')
        exp_depth = -(vm @ np.array([*pt, 1]))[2] + shift
        check(abs(res['depth'][r_, c_] - exp_depth) < 2e-3 * max(1, exp_depth), f"{mode}: depth {res['depth'][r_, c_]} vs {exp_depth}")
        n_view = vm[:3, :3] @ np.array([0, 0, 1.0])
        check(np.allclose(res['normal'][r_, c_], n_view, atol=2e-3), f"{mode}: view normal {res['normal'][r_, c_]} vs {n_view}")
        check((res['depth'][res['mask']] > 0).all(), f'{mode}: non-positive depth in UI capture')
        results[mode] = dict(size=[w, h], depth=float(res['depth'][r_, c_]), shift=source['ortho_depth_origin_shift'])
    return results


def t_camera_view(ctx, vp):
    from bpy_extras.object_utils import world_to_camera_view
    clear_scene()
    plane('CamTarget', (0.5, 0.3, 0.0), (.4, .3))
    plane('CamBack', (0, 0, -2.0), (8, 8))
    cam_data = bpy.data.cameras.new('TestCam')
    cam_data.lens, cam_data.shift_x = 40, 0.1
    cam = bpy.data.objects.new('TestCam', cam_data)
    ctx.scene.collection.objects.link(cam)
    cam.location = (1.0, -6.0, 3.0)
    cam.rotation_euler = (math.radians(65), 0, math.radians(10))
    ctx.scene.camera = cam
    ctx.scene.render.resolution_x, ctx.scene.render.resolution_y, ctx.scene.render.resolution_percentage = 320, 180, 100
    ctx.view_layer.update()
    window, area, region = find_view3d()
    region.data.view_perspective = 'CAMERA'
    region.data.update()
    settings = vp.props.settings(ctx)
    settings.resolution_mode, settings.scale, settings.camera_frame = 'VIEW', 100, True
    before = snapshot()
    with ctx.temp_override(**override(window, area, region)):
        view = vp.viewport.resolve(bpy.context)
        request, source = vp.viewport.build_request(view, ctx.scene, bpy.context.evaluated_depsgraph_get(),
                                                    settings, ['depth', 'normal', 'object_id', 'mask'])
        res = vp.capture.capture(bpy.context, request)
    check(snapshot() == before, 'camera capture changed the scene')
    check((request['width'], request['height']) == (320, 180) and source['kind'] == 'camera', 'camera framing')
    dg = ctx.evaluated_depsgraph_get()
    # Blender's camera frame corners in camera space (lens, sensor fit and shift included)
    frame = [Vector(v) for v in cam.data.view_frame(scene=ctx.scene)]   # tr, br, bl, tl
    tr, br, bl, tl = frame
    mw = cam.matrix_world.normalized()
    for pt, plane_z, name in [((0.5, 0.3, 0.0), 0.0, 'CamTarget'), ((0.8, 0.5, 0.0), 0.0, 'CamTarget'),
                              ((-2.0, 1.0, -2.0), -2.0, 'CamBack')]:
        co = world_to_camera_view(ctx.scene, cam.evaluated_get(dg), Vector(pt))   # Blender: (x, y in 0..1, depth)
        r_, c_ = int((1 - co.y) * 180), int(co.x * 320)
        check(0 <= r_ < 180 and 0 <= c_ < 320, 'sample outside frame')
        check(res['mask'][r_, c_] and name_at(res, r_, c_) == name, f'{name} not at Blender-projected pixel')
        u, v = (c_ + 0.5) / 320, 1 - (r_ + 0.5) / 180                     # pixel centre, v up
        top = tl.lerp(tr, u)
        bottom = bl.lerp(br, u)
        d_cam = bottom.lerp(top, v)                                       # ray direction in camera space
        origin = mw.translation
        d_world = (mw.to_3x3() @ d_cam)
        t = (plane_z - origin.z) / d_world.z
        hit_cam = mw.inverted() @ (origin + d_world * t)
        exp = -hit_cam.z
        check(abs(res['depth'][r_, c_] - exp) < 1e-4 * exp, f"camera depth {res['depth'][r_, c_]} vs ray {exp}")
    # With a percentage scale the passes have exactly the size of the image Blender renders.
    r = ctx.scene.render
    saved = (r.engine, r.filepath, r.image_settings.file_format)
    sizes = []
    try:
        r.engine = 'BLENDER_WORKBENCH'
        for x, y, percent in ((320, 180, 33), (321, 181, 50), (1000, 333, 67), (127, 63, 75)):
            r.resolution_x, r.resolution_y, r.resolution_percentage = x, y, percent
            r.filepath = os.path.join(tempfile.mkdtemp(prefix='viewprism-render-'), 'r.png')
            r.image_settings.file_format = 'PNG'
            bpy.ops.render.render(write_still=True)
            with open(r.filepath, 'rb') as fh:
                rendered = struct.unpack('>II', fh.read(24)[16:24])          # PNG header
            with ctx.temp_override(**override(window, area, region)):
                view = vp.viewport.resolve(bpy.context)
                request, _ = vp.viewport.build_request(view, ctx.scene, bpy.context.evaluated_depsgraph_get(),
                                                       settings, ['mask'])
            check((request['width'], request['height']) == rendered,
                  f"{x}x{y} at {percent} %: {request['width']}x{request['height']}, Blender renders {rendered}")
            sizes.append('x'.join(map(str, rendered)))
    finally:
        r.engine, r.filepath, r.image_settings.file_format = saved
        r.resolution_percentage = 100
    # A panorama cannot be represented by one projection matrix.
    cam.data.type = 'PANO'
    ctx.view_layer.update()
    with ctx.temp_override(**override(window, area, region)):
        try:
            vp.viewport.build_request(vp.viewport.resolve(bpy.context), ctx.scene, ctx.evaluated_depsgraph_get(),
                                      settings, ['depth'])
            raise AssertionError('panorama silently exported as perspective')
        except vp.viewport.ViewError as exc:
            check('perspective and orthographic' in str(exc), str(exc))
    cam.data.type = 'PERSP'
    region.data.view_perspective = 'PERSP'
    region.data.update()
    return f'camera frame matches world_to_camera_view (with lens shift); same sizes as renders {sizes}'


def t_repeat_and_leak(ctx, vp):
    clear_scene()
    for i in range(6):
        cube(f'C{i}', ((i % 3) - 1, (i // 3) - .5, -6 - i * .3), .8)
    ctx.view_layer.update()
    r = req(np.eye(4), persp(math.radians(60), 4 / 3, .1, 100), 640, 480)
    base = vp.capture.capture(ctx, r)
    mem, mem_noredraw, times = [], [], []
    for i in range(20):                         # back-to-back (no redraw between captures)
        res = vp.capture.capture(ctx, r)
        mem_noredraw.append(private_bytes())
        del res
    ov = override(*find_view3d())
    for i in range(40):                         # like interactive use: the UI redraws between captures
        t0 = time.perf_counter()
        with bpy.context.temp_override(**ov):
            res = vp.capture.capture(bpy.context, r)
        times.append(time.perf_counter() - t0)
        for k in ('depth', 'normal', 'object_id', 'mask'):
            check(np.array_equal(res[k], base[k], equal_nan=True), f'repeat {i}: {k} differs')
        del res
        bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP', iterations=1)
        mem.append(private_bytes())
    # large captures are not kept: allocation per capture, released afterwards
    big = req(np.eye(4), persp(math.radians(60), 16 / 9, .1, 100), 2560, 1440)
    with bpy.context.temp_override(**ov):
        vp.capture.capture(bpy.context, big)
    from viewprism import gpu_draw
    check(gpu_draw._targets is None, 'large render targets must not be kept')
    detail = dict(median_ms=round(1000 * float(np.median(times)), 2),
                  p95_ms=round(1000 * float(np.percentile(times, 95)), 2))
    if any(m is None for m in mem + mem_noredraw):
        detail['memory'] = 'NOT MEASURED on this OS (no process memory API); determinism checked only'
        return detail
    # Leak criterion: no growth trend in steady state. A per-capture leak (even 1 MB) sets a new
    # high-water mark on nearly every capture; allocator chunks and RSS oscillation (Linux) do not.
    # So: <= 3 new highs (> 1 MB above the previous maximum) and < 32 MB net over the last 20
    # captures. (The 640x480 targets alone are 11 MB.)
    tail = np.array(mem[-21:], dtype=np.float64) / 1e6
    steps = int(sum(tail[i] > tail[:i].max() + 1.0 for i in range(1, len(tail))))
    growth = float(tail[-1] - tail[0])
    burst = (mem_noredraw[-1] - mem_noredraw[0]) / 1e6
    print('MEM noredraw MB', [round(m / 1e6) for m in mem_noredraw])
    print('MEM redraw MB', [round(m / 1e6) for m in mem])
    check(steps <= 3 and growth < 32, f'memory trend: {steps} new highs, {growth:.1f} MB over the last 20 captures')
    check(burst < 64, f'back-to-back captures grew {burst:.1f} MB (render targets should be reused)')
    detail.update(memory_source='VmRSS' if sys.platform.startswith('linux') else 'private bytes',
                  mem_steady_growth_mb_last20=round(growth, 2), new_highs_last20=steps,
                  mem_ramp_mb=round((max(mem) - mem[0]) / 1e6, 2), mem_growth_mb_20_back_to_back=round(burst, 2))
    return detail


def t_fault_injection(ctx, vp):
    import gpu
    clear_scene()
    plane('F', (0, 0, -4), (1, 1))
    ctx.view_layer.update()
    r = req(np.eye(4), persp(math.radians(60), W / H, .1, 100))
    good = vp.capture.capture(ctx, r)
    before = (gpu.state.depth_test_get(), gpu.state.depth_mask_get(), gpu.state.blend_get(), gpu.state.viewport_get())
    snap = snapshot()

    def boom():
        raise RuntimeError('injected GPU failure')
    try:
        vp.capture.capture(ctx, r, _after_draw=boom)
        raise AssertionError('fault was not raised')
    except RuntimeError as exc:
        check('injected' in str(exc), 'unexpected error')
    after = (gpu.state.depth_test_get(), gpu.state.depth_mask_get(), gpu.state.blend_get(), gpu.state.viewport_get())
    check(before == after, f'GPU state not restored: {before} -> {after}')
    check(snapshot() == snap, 'scene changed after failure')
    from viewprism import gpu_draw
    check(gpu_draw._targets is None, 'targets kept after a failure')
    again = vp.capture.capture(ctx, r)
    for k in ('depth', 'normal', 'object_id', 'mask'):
        check(np.array_equal(again[k], good[k], equal_nan=True), f'retry differs: {k}')
    return 'state restored, retry identical'


def t_culling_and_tiles(ctx, vp):
    """Opposite face windings, non-default caller state and an odd-sized, off-centre tile boundary."""
    import gpu
    from unittest.mock import patch
    from viewprism import gpu_draw

    clear_scene()
    plane('Left', (-1, 0, -4), (.75, 1))
    plane('Right', (1, 0, -4), (.75, 1), scale=(-1, 1, 1))
    ctx.view_layer.update()
    w, h = 769, 499
    request = req(np.eye(4), ortho(1.5, w / h, .1, 10), w, h)
    # Independent orthographic pixel-centre test, including the seam and background.
    x = ((np.arange(w) + .5) - w / 2) * 3 / h
    y = ((np.arange(h) + .5) - h / 2) * 3 / h
    inside = (np.abs(y[:, None]) < 1) & (np.abs(np.abs(x) - 1) < .75)
    real = gpu_draw._get_targets

    def small_targets(width, height):
        if width > 512:
            raise MemoryError('injected full-frame allocation failure')
        return real(width, height)

    try:
        for mode in ('FRONT', 'BACK', 'NONE'):
            gpu.state.face_culling_set(mode)
            with patch.object(gpu_draw, '_get_targets', small_targets), \
                    patch.object(gpu.state, 'face_culling_set', side_effect=AssertionError('culling changed')):
                res = vp.capture.capture(ctx, request)
            check(any('tiles' in warning for warning in res['warnings']), 'fallback not reported')
            np.testing.assert_array_equal(res['mask'], inside)
            np.testing.assert_array_equal(res['object_id'], np.where(inside, np.where(x < 0, 1, 2), 0))
            np.testing.assert_allclose(res['depth'], np.where(inside, 4, np.nan), atol=1e-5)
            np.testing.assert_allclose(res['normal'][..., 2], inside, atol=1e-5)
    finally:
        gpu.state.face_culling_set('NONE')
    return 'both sides rendered without changing culling. Four tiles match analytic pixels'


def t_sizes(ctx, vp):
    clear_scene()
    plane('S', (0.25, 0.25, -4), (.5, .5))
    ctx.view_layer.update()
    for w, h in ((1, 1), (3, 7), (640, 160), (160, 640), (1920, 1080)):
        projm = persp(math.radians(60), w / h, .1, 100)
        res = vp.capture.capture(ctx, req(np.eye(4), projm, w, h))
        check(res['depth'].shape == (h, w), f'{w}x{h} shape')
        if w >= 3:
            r_, c_ = pix(projm, (0.25, 0.25, -4), w, h)
            check(res['mask'][r_, c_] and abs(res['depth'][r_, c_] - 4) < 1e-4, f'{w}x{h} sample')
    for bad in (dict(width=0, height=10), dict(width=20000, height=10), dict(width=8000, height=8000)):
        try:
            vp.capture.capture(ctx, req(np.eye(4), persp(1, 1, .1, 10), **{}) | bad)
            raise AssertionError(f'size {bad} accepted')
        except vp.capture.RequestError:
            pass
    try:
        vp.capture.capture(ctx, req(np.eye(4), np.zeros((4, 4))))
        raise AssertionError('singular projection accepted')
    except vp.capture.RequestError:
        pass
    return '1x1, 3x7, wide, tall, 1080p; oversize and singular rejected'


def t_multi_area(ctx, vp):
    clear_scene()
    plane('Left', (-1.5, 0, 0), (.5, .5))
    ctx.view_layer.update()
    window, area, region = find_view3d()
    with ctx.temp_override(**override(window, area, region)):
        bpy.ops.screen.area_split(direction='VERTICAL', factor=0.5)
    areas = [a_ for a_ in window.screen.areas if a_.type == 'VIEW_3D']
    check(len(areas) >= 2, 'split failed')
    a1, a2 = areas[0], areas[1]
    r1 = next(r for r in a1.regions if r.type == 'WINDOW')
    r2 = next(r for r in a2.regions if r.type == 'WINDOW')
    set_view(a1, r1, rotation=(1, 0, 0, 0), distance=8)                              # looking down -Z
    set_view(a2, r2, rotation=tuple(Euler((0, 0, math.pi)).to_quaternion()), distance=8)   # rotated 180 deg
    settings = vp.props.settings(ctx)
    settings.resolution_mode, settings.scale = 'VIEW', 50
    cols = []
    for ar, rg in ((a1, r1), (a2, r2)):
        with ctx.temp_override(**override(window, ar, rg)):
            view = vp.viewport.resolve(bpy.context)
            check(view.area == ar, 'resolve picked the wrong area')
            request, _ = vp.viewport.build_request(view, ctx.scene, bpy.context.evaluated_depsgraph_get(),
                                                   settings, ['depth', 'mask', 'object_id'])
            vmat = np.array(request['view_matrix'])
            check(np.allclose(vmat, np.array([list(r) for r in rg.data.view_matrix])), 'matrices from wrong view')
            res = vp.capture.capture(bpy.context, request)
        ys, xs = np.nonzero(res['mask'])
        check(xs.size > 0, 'object not visible')
        cols.append(xs.mean() / request['width'])
    check(cols[0] < 0.5 < cols[1], f'object should be left in view 1 and right in view 2: {cols}')
    with ctx.temp_override(**override(window, a2, r2)):
        bpy.ops.screen.area_close()
    return f'each view captured from its own matrices (centroid x {cols[0]:.2f} / {cols[1]:.2f})'


def t_precision(ctx, vp):
    clear_scene()
    plane('Far', (0, 0, -100.0), (300, 300))
    plane('Near5mm', (0, 0, -99.995), (300, 300))
    ctx.view_layer.update()
    res = vp.capture.capture(ctx, req(np.eye(4), persp(math.radians(60), W / H, .01, 1000)))
    names = {res['id_map'][int(i)] for i in np.unique(res['object_id'][res['mask']])}
    check(names == {'Near5mm'}, f'z-fighting: {names}')
    check(np.allclose(res['depth'][res['mask']], 99.995, atol=1e-3), 'depth value')
    return 'surfaces 5 mm apart at 100 m ordered correctly (clip 0.01..1000)'


def t_edit_mode(ctx, vp):
    clear_scene()
    ob = plane('Editing', (0, 0, -5), (.5, .5))
    ctx.view_layer.objects.active = ob
    ob.select_set(True)
    window, area, region = find_view3d()
    with ctx.temp_override(**override(window, area, region)):
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.transform.translate(value=(0, 0, 1.0))      # edit-mode move: plane now at z = -4
    try:
        with ctx.temp_override(**override(window, area, region)):
            mode_before = bpy.context.mode
            res = vp.capture.capture(bpy.context, req(np.eye(4), persp(math.radians(60), W / H, .1, 100)))
            check(bpy.context.mode == mode_before == 'EDIT_MESH', 'mode changed')
        r_, c_ = pix(persp(math.radians(60), W / H, .1, 100), (0, 0, -4), W, H)
        check(abs(res['depth'][r_, c_] - 4.0) < 1e-4, f"edit-mode geometry not used: {res['depth'][r_, c_]}")
    finally:
        with ctx.temp_override(**override(window, area, region)):
            bpy.ops.object.mode_set(mode='OBJECT')
    return 'edit-mode edits captured, mode untouched'


def t_operator_export(ctx, vp):
    from image_decoders import decode_exr, decode_png
    clear_scene()
    plane('OpNear', (-0.4, 0.2, -0.5), (.5, .4))
    plane('OpFar', (0.3, -0.2, -2.5), (1.2, .9))
    ctx.view_layer.update()
    window, area, region = find_view3d()
    set_view(area, region, rotation=(1, 0, 0, 0), distance=6)
    out = tempfile.mkdtemp(prefix='viewprism-gui-')
    s = vp.props.settings(ctx)
    settings_for_test(s, out)
    before = snapshot()
    n_images = len(bpy.data.images)
    with ctx.temp_override(**override(window, area, region)):
        r1 = bpy.ops.viewprism.export()
        r2 = bpy.ops.viewprism.export()
    check(r1 == {'FINISHED'} and r2 == {'FINISHED'}, f'operator failed: {vp.operators.status}')
    check(snapshot() == before and len(bpy.data.images) == n_images, 'export changed scene/datablocks')
    files = sorted(os.listdir(out))
    check(sum(f.startswith('gui_0001_') for f in files) == 8 and sum(f.startswith('gui_0002_') for f in files) == 8,
          f'unexpected files {files}')
    # Reference arrays through the same UI path (request from the same view)
    with ctx.temp_override(**override(window, area, region)):
        view = vp.viewport.resolve(bpy.context)
        request, _ = vp.viewport.build_request(view, ctx.scene, bpy.context.evaluated_depsgraph_get(), s,
                                               ['depth', 'normal', 'object_id', 'mask'])
        ref = vp.capture.capture(bpy.context, request)
    rd = lambda n: open(os.path.join(out, 'gui_0001_' + n), 'rb').read()
    z = decode_exr(rd('depth.exr'))[0]['Z']
    check(np.array_equal(z, ref['depth'], equal_nan=True), 'EXR depth != capture')
    ids = decode_png(rd('id.png'))[0][..., 0]
    check(np.array_equal(ids, ref['object_id']), 'ID PNG != capture')
    meta = json.loads(rd('meta.json'))
    check(meta['resolution'] == [request['width'], request['height']], 'meta resolution')
    check(set(meta['id_map'].values()) == {'OpNear', 'OpFar'}, 'meta id_map')
    # Independent decoder: Blender's image loader (temporary datablocks, removed afterwards)
    loaded = {}
    for name in ('mask.png', 'depth.png', 'normal.exr'):
        img = bpy.data.images.load(os.path.join(out, 'gui_0001_' + name), check_existing=False)
        try:
            img.colorspace_settings.is_data = True
            px = np.empty(img.size[0] * img.size[1] * img.channels, np.float32)
            img.pixels.foreach_get(px)
            loaded[name] = (px.reshape(img.size[1], img.size[0], img.channels)[::-1], img.depth, img.is_float)
        finally:
            bpy.data.images.remove(img)
    mpx = loaded['mask.png'][0][..., 0] > 0.5
    check(np.array_equal(mpx, ref['mask']), 'Blender-read mask differs (orientation?)')
    dpx, ddepth, dfloat = loaded['depth.png']
    check(dfloat, f'16-bit PNG should load into a float buffer (depth={ddepth})')
    ours = decode_png(rd('depth.png'))[0][..., 0].astype(np.float64) / 65535
    check(np.allclose(dpx[..., 0], ours, atol=1 / 65535 + 1e-6), 'Blender-read 16-bit depth differs')
    npx, _, isf = loaded['normal.exr']
    check(isf and np.allclose(npx[..., :3][ref['mask']], ref['normal'][ref['mask']], atol=1e-6),
          'Blender-read normal EXR differs')
    # collision handling: exact name exists -> error, nothing overwritten
    s.numbering, s.base_name, s.overwrite = 'NONE', 'gui_0001', False
    stamp = os.path.getmtime(os.path.join(out, 'gui_0001_depth.exr'))
    def refused(fn, needle):
        # bpy.ops raises RuntimeError when an operator reports an ERROR and cancels
        try:
            ret = fn()
        except RuntimeError as exc:
            check(needle in str(exc), f'unexpected error text: {exc}')
            return True
        return ret == {'CANCELLED'}
    with ctx.temp_override(**override(window, area, region)):
        check(refused(lambda: bpy.ops.viewprism.export(), 'already exist'), 'collision not refused')
    check(os.path.getmtime(os.path.join(out, 'gui_0001_depth.exr')) == stamp, 'existing file was touched')
    # export_as without invoke must refuse (view must be frozen before the browser)
    with ctx.temp_override(**override(window, area, region)):
        check(refused(lambda: bpy.ops.viewprism.export_as('EXEC_DEFAULT', filepath=os.path.join(out, 'x')),
                      '3D Viewport'), 'export_as without invoke should fail explicitly')
    check(not any(f.startswith('x_') for f in os.listdir(out)), 'export_as wrote files')
    # anonymized metadata through the real operator: no object names, same ids
    s.numbering, s.base_name, s.metadata_privacy = 'AUTO', 'anon', 'ANONYMIZED'
    with ctx.temp_override(**override(window, area, region)):
        check(bpy.ops.viewprism.export() == {'FINISHED'}, 'anonymized export failed')
    anon_meta = open(os.path.join(out, 'anon_0001_meta.json'), encoding='utf-8').read()
    check('OpNear' not in anon_meta and 'OpFar' not in anon_meta, 'object names leaked in anonymized metadata')
    check(set(json.loads(anon_meta)['id_map']) == set(meta['id_map']), 'anonymized ids differ')
    s.metadata_privacy = 'FULL'
    check(snapshot() == before and len(bpy.data.images) == n_images, 'scene changed')
    return f'16 files, EXR/PNG equal capture, Blender loader agrees, collision refused ({out})'


def t_view_lost(ctx, vp):
    window, area, region = find_view3d()
    with ctx.temp_override(**override(window, area, region)):
        bpy.ops.screen.area_split(direction='HORIZONTAL', factor=0.5)
    areas = [a_ for a_ in window.screen.areas if a_.type == 'VIEW_3D']
    a2 = areas[-1]
    r2 = next(r for r in a2.regions if r.type == 'WINDOW')
    ptrs = (window.as_pointer(), a2.as_pointer(), r2.as_pointer())
    check(vp.viewport.find(ptrs).area == a2, 'find failed for live view')
    with ctx.temp_override(**override(window, a2, r2)):
        bpy.ops.screen.area_close()
    try:
        vp.viewport.find(ptrs)
        raise AssertionError('closed view still found')
    except vp.viewport.ViewError as exc:
        check('closed' in str(exc), 'error message should say the view was closed')
    return 'closed view -> explicit ViewError'


def t_preview_lifecycle(ctx, vp):
    from unittest.mock import patch
    clear_scene()
    plane('Prev', (0, 0, 0), (1, 1))
    ctx.view_layer.update()
    window, area, region = find_view3d()
    set_view(area, region, distance=6)
    pv = vp.preview
    before = snapshot()
    with patch.object(pv, '_upload', side_effect=MemoryError('injected preview upload failure')):
        try:
            pv.refresh(ctx, vp.viewport.resolve(ctx))
            raise AssertionError('injected preview failure ignored')
        except MemoryError as exc:
            check('injected' in str(exc), str(exc))
    check(not pv.state.active and pv.state.raw is None and pv._draw_handle is None,
          'failed preview kept data or a handler')
    with ctx.temp_override(**override(window, area, region)):
        check(bpy.ops.viewprism.preview() == {'FINISHED'}, 'preview failed')
    check(pv.state.active and pv.state.texture is not None, 'preview texture missing')
    check(pv._draw_handle is not None and bpy.app.timers.is_registered(pv._tick), 'handler/timer missing')
    check(pv._on_depsgraph_update in bpy.app.handlers.depsgraph_update_post, 'depsgraph handler missing')
    for name in ('depth', 'normal', 'object_id', 'mask'):
        vp.props.settings(ctx).preview_pass = name        # re-encode without capture
        check(pv.state.texture is not None, f'texture for {name}')
    check(snapshot() == before and not any('viewprism' in i.name.lower() for i in bpy.data.images), 'preview created data')
    with ctx.temp_override(**override(window, area, region)):
        bpy.ops.viewprism.preview_hide()
    check(not pv.state.active and pv.state.texture is None and pv.state.raw is None, 'hide did not free')
    check(pv._draw_handle is None and pv._on_depsgraph_update not in bpy.app.handlers.depsgraph_update_post,
          'handlers must exist only while a preview is shown')
    # closing the source view releases the preview via the timer
    with ctx.temp_override(**override(window, area, region)):
        bpy.ops.screen.area_split(direction='VERTICAL', factor=0.5)
    a2 = [a_ for a_ in window.screen.areas if a_.type == 'VIEW_3D'][-1]
    r2 = next(r for r in a2.regions if r.type == 'WINDOW')
    with ctx.temp_override(**override(window, a2, r2)):
        bpy.ops.viewprism.preview()
    check(pv.state.active, 'preview on second view')
    with ctx.temp_override(**override(window, a2, r2)):
        bpy.ops.screen.area_close()
    pv._tick()
    check(not pv.state.active and pv.state.texture is None, 'closed view did not release preview')
    # load_pre releases as well
    with ctx.temp_override(**override(window, area, region)):
        bpy.ops.viewprism.preview()
    pv._on_load_pre()
    check(not pv.state.active, 'load_pre did not clear')
    return 'refresh, re-encode, hide, closed view and file load release resources'


def t_preview_debounce(ctx, vp):
    """Auto refresh waits for stillness: no blocking capture while the view keeps moving or the scene
    keeps changing (issue #5, preview responsiveness). Drives the timer callback with a fake clock."""
    clear_scene()
    plane('Deb', (0, 0, 0), (1, 1))
    ctx.view_layer.update()
    window, area, region = find_view3d()
    set_view(area, region, distance=6)
    pv = vp.preview
    s = vp.props.settings(ctx)
    auto_before = s.preview_auto
    s.preview_auto = True
    with ctx.temp_override(**override(window, area, region)):
        check(bpy.ops.viewprism.preview() == {'FINISHED'}, 'preview failed')
    real_refresh, real_time = pv.refresh, pv.time
    clock = [1000.0]
    calls = []

    def counting_refresh(c, view):
        calls.append(clock[0])
        return real_refresh(c, view)
    pv.refresh = counting_refresh
    pv.time = argparse.Namespace(monotonic=lambda: clock[0])
    try:
        def tick(dt=0.1):
            clock[0] += dt
            with ctx.temp_override(**override(window, area, region)):
                pv._tick()
        tick()                                            # syncs the window set
        settle = max(pv.DEBOUNCE, pv.state.last_seconds)
        for i in range(25):                               # 2.5 s of continuous navigation
            set_view(area, region, distance=6 + 0.05 * (i + 1))
            tick()
        check(calls == [], f'refreshed {len(calls)} time(s) while the view was still moving')
        last_move = clock[0]
        for _ in range(int(settle / 0.1) + 4):
            tick()
        check(len(calls) == 1, f'expected one refresh after the view settled, got {len(calls)}')
        check(calls[0] - last_move >= settle - 1e-9, f'refreshed {calls[0] - last_move:.2f}s after the last move')
        calls.clear()
        for _ in range(25):                               # continuous scene edits (e.g. dragging an object)
            clock[0] += 0.1
            pv._on_depsgraph_update(None, None)
            with ctx.temp_override(**override(window, area, region)):
                pv._tick()
        check(calls == [], f'refreshed {len(calls)} time(s) during continuous scene edits')
        last_edit = clock[0]
        settle = max(pv.DEBOUNCE, pv.state.last_seconds)
        for _ in range(int(settle / 0.1) + 4):
            tick()
        check(len(calls) == 1, f'expected one refresh after the edits stopped, got {len(calls)}')
        check(calls[0] - last_edit >= settle - 1e-9, f'refreshed {calls[0] - last_edit:.2f}s after the last edit')
        check(s.preview_auto and not pv.state.error, 'Auto Refresh stopped in a fast scene')
        real_limit, pv.AUTO_LIMIT = pv.AUTO_LIMIT, 0.0        # every capture counts as too slow
        try:
            pv._on_depsgraph_update(None, None)
            for _ in range(int(settle / 0.1) + 4):
                tick()
        finally:
            pv.AUTO_LIMIT = real_limit
        check(not s.preview_auto and pv.state.error and len(calls) == 2,
              f'a slow preview must turn Auto Refresh off: {s.preview_auto}, {pv.state.error!r}, {len(calls)}')
        check(pv.state.active and not pv.state.stale, 'the last preview must stay visible')
    finally:
        pv.refresh, pv.time = real_refresh, real_time
        with ctx.temp_override(**override(window, area, region)):
            bpy.ops.viewprism.preview_hide()
        s.preview_auto = auto_before
    return f'no capture during 2.5 s of navigation or edits; one refresh {settle:.2f} s after stillness; stops if slow'


def _ui_region(area):
    return next(r for r in area.regions if r.type == 'UI')


def t_panel_states(ctx, vp):
    """Blender really draws every panel, sub-panel, popover and the menu, in every state the layout
    branches on, in English and Japanese, without a Python error (errors in draw() are otherwise
    only printed). The real classes are subclassed into the sidebar tab that is currently shown."""
    import traceback
    from viewprism import ui
    clear_scene()
    plane('Pan', (0, 0, 0), (1, 1))
    ctx.view_layer.update()
    window, area, region = find_view3d()
    set_view(area, region, distance=6)
    area.spaces.active.show_region_ui = True
    uir = _ui_region(area)
    category = ''
    for _ in range(20):                                      # wait until the sidebar has an active tab
        area.tag_redraw()
        yield 0.1
        category = getattr(uir, 'active_panel_category', '') or ''
        if category and category != 'UNSUPPORTED':
            break
    check(category and category != 'UNSUPPORTED', f'sidebar has no active tab ({category!r})')
    draws, errors = {}, []

    def wrap(base, name):
        def draw(self, context):
            try:
                base.draw(self, context)
                draws[name] = draws.get(name, 0) + 1
            except Exception:
                errors.append(f'{name}: {traceback.format_exc()}')
        attrs = dict(bl_idname=f'VPTEST_PT_{name}', bl_label=f'test {name}', bl_space_type='VIEW_3D',
                     bl_region_type='UI', bl_category=category, bl_options=set(), draw=draw)
        if hasattr(base, 'draw_header_preset'):
            attrs['draw_header_preset'] = base.draw_header_preset
        return type(f'VPTEST_PT_{name}', (base,) if base is not ui.VIEWPRISM_MT_panel_menu else
                    (bpy.types.Panel,), attrs)
    bases = {'main': ui.VIEWPRISM_PT_main, 'preview': ui.VIEWPRISM_PT_preview,
             'details': ui.VIEWPRISM_PT_output_details, 'depth': ui.VIEWPRISM_PT_depth,
             'normal': ui.VIEWPRISM_PT_normal, 'object_id': ui.VIEWPRISM_PT_object_id,
             'menu': ui.VIEWPRISM_MT_panel_menu}
    temp = []
    for name, base in bases.items():
        cls = wrap(base, name)
        cls.bl_parent_id = ''
        bpy.utils.register_class(cls)
        temp.append(cls)
    s = vp.props.settings(ctx)
    out = tempfile.mkdtemp(prefix='viewprism-panel-')
    saved = {k: getattr(s, k) for k in ('output_dir', 'base_name', 'numbering', 'overwrite', 'resolution_mode',
                                        'lock_aspect', 'depth_range', 'depth_background', 'use_depth', 'use_normal',
                                        'use_object_id', 'use_mask', 'normal_png', 'normal_exr')}
    prefs_view = ctx.preferences.view
    lang = (prefs_view.language, prefs_view.use_translate_interface)
    states = []

    def drawn(label, before):
        missing = [n for n in bases if draws.get(n, 0) <= before.get(n, 0)]
        check(not errors, f'{label}: draw error\n' + '\n'.join(errors[:2]))
        check(not missing, f'{label}: not drawn: {missing} (region {uir.width}x{uir.height}, tab {category})')
        states.append(label)

    def export_now():
        with ctx.temp_override(**override(window, area, region)):
            check(bpy.ops.viewprism.export() == {'FINISHED'}, 'export failed')

    def name_only_existing():
        vp.operators.invalidate_plan()
        s.numbering, s.base_name = 'NONE', marks['stem']
        vp.operators.invalidate_plan()
        plan = vp.operators.planned_files(s)
        check(plan['files'] and all(e for _k, _n, e in plan['files']), f'existing files not flagged: {plan}')
        with ctx.temp_override(**override(window, area, region)):
            check(not bpy.ops.viewprism.export.poll(), 'export must be disabled while the files exist')
            s.overwrite = True
            check(bpy.ops.viewprism.export.poll(), 'overwrite must enable export again')
            s.overwrite = False

    def no_file_type():
        s.normal_png, s.normal_exr = 'NONE', False
        with ctx.temp_override(**override(window, area, region)):
            check(not bpy.ops.viewprism.export.poll(), 'export must be disabled without a file type')

    def no_pass():
        s.use_depth = s.use_normal = s.use_object_id = s.use_mask = False
        with ctx.temp_override(**override(window, area, region)):
            check(not bpy.ops.viewprism.export.poll(), 'export must be disabled without passes')

    def preview_on():
        s.use_depth = True
        with ctx.temp_override(**override(window, area, region)):
            check(bpy.ops.viewprism.preview_show(pass_name='normal') == {'FINISHED'}, 'eye button failed')

    def japanese():
        check('ja_JP' in bpy.app.translations.locales, f'Japanese locale missing: {bpy.app.translations.locales}')
        prefs_view.language = 'ja_JP'
        prefs_view.use_translate_interface = True
        from viewprism.i18n import iface
        check(iface('Passes') == 'パス' and iface('Depth') == '深度', f'not translated: {iface("Passes")}')
        check(bpy.app.translations.pgettext_iface('Near is White') == 'Near is White',
              'add-on strings leaked into the default context')
        from viewprism.i18n import message
        s.base_name = ''                                   # the file list shows the name error
        check(message(vp.operators.planned_files(s)['error']) == '名前が空です', 'core message not translated')

    def remember_stem():
        vp.operators.invalidate_plan()
        marks['stem'] = vp.operators.planned_files(s)['stem']
        export_now()

    marks = {}
    steps = [
        ('defaults', lambda: setattr(s, 'base_name', 'pan')),
        ('custom size, fixed depth range, gray background',
         lambda: [setattr(s, k, v) for k, v in (('resolution_mode', 'CUSTOM'), ('lock_aspect', False),
                                                ('depth_range', 'FIXED'), ('depth_background', 'VALUE'))]),
        ('after a successful export', remember_stem),
        ('name only, files exist', name_only_existing),
        ('overwrite on', lambda: setattr(s, 'overwrite', True)),
        ('normal pass without file type', no_file_type),
        ('no pass selected', no_pass),
        ('preview with overlay and thumbnails', preview_on),
        ('preview outdated', lambda: set_view(area, region, distance=7)),
        ('Japanese interface', japanese),
    ]
    try:
        s.output_dir = out + os.sep
        yield 0.4                                            # the newly shown sidebar gets laid out
        for label, apply in steps:
            apply()
            before = dict(draws)
            for _ in range(10):                              # let Blender redraw the sidebar
                uir.tag_redraw()
                yield 0.1
                if all(draws.get(n, 0) > before.get(n, 0) for n in bases) or errors:
                    break
            drawn(label, before)
    finally:
        prefs_view.language, prefs_view.use_translate_interface = lang
        for k, v in saved.items():
            setattr(s, k, v)
        with ctx.temp_override(**override(window, area, region)):
            bpy.ops.viewprism.preview_hide()
        vp.operators.status.update(text='', signature=None)
        for cls in reversed(temp):
            bpy.utils.unregister_class(cls)
    return f'{len(states)} states drawn without errors (incl. Japanese): ' + '; '.join(states)


def t_planned_files(ctx, vp):
    """The file list shown before exporting is exactly what Export writes."""
    clear_scene()
    plane('Plan', (0, 0, 0), (1, 1))
    ctx.view_layer.update()
    window, area, region = find_view3d()
    set_view(area, region, distance=6)
    out = tempfile.mkdtemp(prefix='viewprism-plan-')
    s = vp.props.settings(ctx)
    settings_for_test(s, out)
    s.overwrite = True
    opts = vp.operators.writer_options(s, {}, numbering='NONE')
    check(not opts['overwrite'], 'Export As reactivated the disabled Overwrite checkbox')
    s.numbering = 'NONE'
    check(vp.operators.writer_options(s, {}, numbering='NONE')['overwrite'], 'explicit overwrite ignored')
    s.overwrite, s.numbering = False, 'AUTO'
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder) / 'wall_normal.png'
        check(vp.operators.export_as_target(str(target))[1] == 'wall_normal', 'new stem shortened')
        target.touch()
        check(vp.operators.export_as_target(str(target))[1] == 'wall', 'existing pass suffix duplicated')
        s.output_dir = str(target)
        check(vp.operators.planned_files(s)['error'], 'file used as output folder')
        try:
            vp.operators.output_directory(s.output_dir)
            raise AssertionError('existing file accepted as an export directory')
        except vp.operators.export.ExportError:
            pass
    s.output_dir = 'plain-relative-folder'
    check(vp.operators.planned_files(s)['error'], 'unsafe relative folder accepted')
    s.output_dir = out + os.sep
    s.base_name = 'plan'
    vp.operators.invalidate_plan()
    first = vp.operators.planned_files(s)
    check(first['error'] is None and first['stem'] == 'plan_0001', f'unexpected prediction {first}')
    with ctx.temp_override(**override(window, area, region)):
        check(bpy.ops.viewprism.export() == {'FINISHED'}, 'export failed')
    written = sorted(os.listdir(out))
    predicted = sorted(n for _k, n, _e in first['files'])
    check(written == predicted, f'prediction {predicted} != written {written}')
    check(vp.operators.status['signature'] == vp.props.signature(s), 'status not tied to the settings')
    second = vp.operators.planned_files(s)                   # invalidated by the export
    check(second['stem'] == 'plan_0002' and not any(e for _k, _n, e in second['files']), f'next number {second}')
    s.depth_exr = not s.depth_exr
    check(vp.operators.status['signature'] != vp.props.signature(s), 'changed settings not detected')
    s.depth_exr = not s.depth_exr
    s.base_name = 'bad/name'
    vp.operators.invalidate_plan()
    check(vp.operators.planned_files(s)['error'], 'invalid name not reported')
    s.base_name = 'plan'
    if not bpy.data.filepath:
        s.output_dir = '//relative/'
        unsaved = vp.operators.planned_files(s)
        check(unsaved['unsaved'] and unsaved['stem'] == 'plan', f'unsaved .blend: Export As writes the name as is {unsaved}')
    vp.operators.status.update(text='', signature=None)
    return f'prediction equals the written files ({len(written)}); next number and errors predicted'


def t_preview_thumbnails(ctx, vp):
    """Plan C preview: four thumbnails from one capture; the eye button toggles the large overlay;
    the thumbnails add little time (measured)."""
    clear_scene()
    plane('Thumb', (0, 0, 0), (1, 1))
    ctx.view_layer.update()
    window, area, region = find_view3d()
    set_view(area, region, distance=6)
    pv = vp.preview
    s = vp.props.settings(ctx)
    thumbs_before, scale_before = s.preview_thumbnails, s.preview_scale
    s.preview_thumbnails = True
    before = snapshot()
    try:
        with ctx.temp_override(**override(window, area, region)):
            check(bpy.ops.viewprism.preview_show(pass_name='normal') == {'FINISHED'}, 'eye failed')
        check(pv.state.overlay and s.preview_pass == 'normal' and pv.state.texture is not None, 'overlay not shown')
        check(set(pv.state.thumbs) == set(vp.capture.PASSES), f'thumbnails {sorted(pv.state.thumbs)}')
        small_h = pv.state.small['mask'].shape[0]
        check(small_h <= 2 * pv.THUMB_TEXTURE_HEIGHT, f'thumbnail source too large: {small_h}')
        with ctx.temp_override(**override(window, area, region)):
            bpy.ops.viewprism.preview_show(pass_name='normal')        # same eye again: overlay off
        check(not pv.state.overlay and pv.state.texture is None and len(pv.state.thumbs) == 4,
              'second click must hide only the overlay')
        with ctx.temp_override(**override(window, area, region)):
            bpy.ops.viewprism.preview_show(pass_name='depth')
        check(pv.state.overlay and s.preview_pass == 'depth', 'switching pass failed')
        check(pv.thumbnail_layout(1000, 600, 1600, 900, 1.0) and not pv.thumbnail_layout(60, 40, 1600, 900, 1.0),
              'thumbnail layout must fit or disappear')
        times = {}
        for on in (False, True):
            s.preview_thumbnails = on
            samples = []
            for _ in range(7):
                t0 = time.perf_counter()
                pv._rebuild_texture(s)
                samples.append(time.perf_counter() - t0)
            times[on] = float(np.median(samples))
        extra = times[True] - times[False]
        check(extra < 0.05, f'thumbnails cost {extra * 1000:.1f} ms per update')
        # review findings: a mode change marks the preview outdated only while it differs; display
        # settings still apply meanwhile; a new preview resolution asks for a capture
        s.preview_thumbnails = True
        shading = s.normal_mode
        s.normal_mode = 'FLAT' if shading == 'SHADED' else 'SHADED'
        check(pv.modes_differ(s), 'normal shading change not detected')
        s.preview_thumbnails = False
        check(pv.state.thumbs == {}, 'thumbnails must switch off even while the shading differs')
        s.normal_mode = shading
        check(not pv.modes_differ(s) and not pv.state.stale, 'switching back must make the preview current again')
        pv.state.dirty = False
        s.preview_scale = 30 if s.preview_scale != 30 else 40
        check(pv.state.dirty, 'a new preview resolution must ask for a capture')
        # nothing visible (no overlay, no thumbnails): the preview stops instead of capturing in vain
        with ctx.temp_override(**override(window, area, region)):
            bpy.ops.viewprism.preview_show(pass_name=s.preview_pass)
        check(not pv.state.active, 'a preview showing nothing must stop')
        # layout keeps the image aspect and leaves room for the sidebar
        wide = pv.thumbnail_layout(1900, 400, 4750, 1000, 1.0)
        check(wide and abs(wide[0][2] / wide[0][3] - 4.75) < 0.01, f'wide thumbnails squashed: {wide[:1]}')
        tall = pv.thumbnail_layout(400, 1000, 400, 1000, 1.0)
        check(tall, 'thumbnails of a tall view must not vanish')
        full = pv.thumbnail_layout(700, 500, 1600, 900, 1.0)
        side = pv.thumbnail_layout(700, 500, 1600, 900, 1.0, 0, 280)
        check(side and side[-1][0] + side[-1][2] <= 700 - 280, f'thumbnails under the sidebar: {side[-1:]}')
        check(full[-1][2] >= side[-1][2], 'sidebar inset must not enlarge thumbnails')
    finally:
        s.preview_thumbnails, s.preview_scale = thumbs_before, scale_before
        with ctx.temp_override(**override(window, area, region)):
            bpy.ops.viewprism.preview_hide()
    check(snapshot() == before, 'preview changed the scene')
    return (f'overlay toggles, 4 thumbnails; re-encode {times[False] * 1000:.1f} ms without, '
            f'{times[True] * 1000:.1f} ms with thumbnails')


def t_preview_stays_current(ctx, vp):
    """Changing add-on settings (pass shown, thumbnails, opacity) must not mark the preview outdated;
    a scene change must. Found in the UI review: the eye button showed a fresh preview as outdated."""
    clear_scene()
    ob = plane('Cur', (0, 0, 0), (1, 1))
    ctx.view_layer.update()
    window, area, region = find_view3d()
    set_view(area, region, distance=6)
    pv = vp.preview
    s = vp.props.settings(ctx)
    with ctx.temp_override(**override(window, area, region)):
        check(bpy.ops.viewprism.preview_show(pass_name='depth') == {'FINISHED'}, 'preview failed')
    try:
        yield 0.3
        check(not pv.state.stale, 'a fresh preview is marked outdated')
        for name, value in (('preview_pass', 'normal'), ('preview_opacity', 0.5), ('preview_thumbnails', False),
                            ('preview_thumbnails', True), ('use_mask', not s.use_mask)):
            setattr(s, name, value)
            yield 0.2
            check(not pv.state.stale, f'changing {name} marked the preview outdated')
        ob.location.x += 0.5
        yield 0.3
        check(pv.state.stale, 'moving an object did not mark the preview outdated')
    finally:
        s.preview_opacity = 1.0
        with ctx.temp_override(**override(window, area, region)):
            bpy.ops.viewprism.preview_hide()
    from viewprism import ui
    for text, width in (('Saved 6 files as shot_0001_* (1920 × 963 px, 90 ms).', 20),
                        ('同じ名前のファイルが 6 個あります。「番号を付ける」を選ぶか、上書きをオンにしてください。', 20)):
        lines = ui.wrap(text, width)
        check(all(ui.text_width(line) <= width for line in lines) and ''.join(lines).replace(' ', '')
              == text.replace(' ', ''), f'wrap lost or overflowed text: {lines}')
    check(ui.short_folder(os.path.join('a', 'b', 'c', 'demo', 'viewprism')).endswith(
        os.path.join('demo', 'viewprism') + os.sep), 'short folder')
    return 'settings changes keep the preview current; scene changes mark it outdated; wrapping keeps all text'


def t_multi_window(ctx, vp):
    clear_scene()
    plane('MW', (0, 0, 0), (1, 1))
    ctx.view_layer.update()
    before = {w.as_pointer() for w in bpy.context.window_manager.windows}
    window, area, region = find_view3d()
    print('MW: window_new', flush=True)
    with ctx.temp_override(**override(window, area, region)):
        bpy.ops.wm.window_new()
    print('MW: window created', flush=True)
    new = [w for w in bpy.context.window_manager.windows if w.as_pointer() not in before]
    check(len(new) == 1, 'second window not created')
    win2 = new[0]
    a2 = next((x for x in win2.screen.areas if x.type == 'VIEW_3D'), None)
    if a2 is None:
        # New Window copies the editor type of the largest area; earlier tests that split and close areas
        # can leave another editor larger than the 3D view. Make the new window a 3D view.
        a2 = win2.screen.areas[0]
        a2.type = 'VIEW_3D'
        yield 0.3
    check(a2.type == 'VIEW_3D', f'second window has no 3D view: {[x.type for x in win2.screen.areas]}')
    r2 = next(r for r in a2.regions if r.type == 'WINDOW')
    set_view(a2, r2, rotation=tuple(Euler((math.radians(30), 0, 0)).to_quaternion()), distance=7)
    s = vp.props.settings(ctx)
    s.resolution_mode, s.scale = 'VIEW', 50
    try:
        with ctx.temp_override(**override(win2, a2, r2)):
            view = vp.viewport.resolve(bpy.context)
            check(view.window == win2 and view.area == a2, 'resolved the wrong window')
            request, _ = vp.viewport.build_request(view, ctx.scene, bpy.context.evaluated_depsgraph_get(), s,
                                                   ['depth', 'mask'])
            check(np.allclose(np.array(request['view_matrix']), np.array([list(r) for r in r2.data.view_matrix])),
                  'matrices not from the second window')
            print('MW: capture in second window', flush=True)
            res = vp.capture.capture(bpy.context, request)
        check(res['mask'].any(), 'nothing captured in the second window')
    finally:
        print('MW: window_close', flush=True)
        with ctx.temp_override(window=win2, screen=win2.screen):
            bpy.ops.wm.window_close()
        print('MW: closed', flush=True)
    plane('MW_front', (0.3, -0.2, -4), (.5, .5))
    ctx.view_layer.update()
    projm = persp(math.radians(60), W / H, .1, 100)
    r_, c_ = pix(projm, (0.3, -0.2, -4), W, H)

    def capture_ok(label):
        window, area, region = find_view3d()
        with bpy.context.temp_override(**override(window, area, region)):
            res = vp.capture.capture(bpy.context, req(np.eye(4), projm))
        check(name_at(res, r_, c_) == 'MW_front' and abs(res['depth'][r_, c_] - 4) < 1e-4, f'{label}: wrong capture')

    notes = []
    # Same tick as the close: no current GPU context until Blender redraws, and GPU objects made
    # in the closed window's context are gone. ViewPrism must redraw first and must not reuse a
    # framebuffer from the closed window (Blender 4.5 crashed on that).
    print('MW: capture in the same tick as the close', flush=True)
    capture_ok('same tick as window close')
    notes.append('same-tick capture after close works')
    # Realistic sequence: Blender processes events and redraws, then the user/timer captures.
    yield 0.5
    print('MW: capture after the event loop ran', flush=True)
    capture_ok('after window close')
    print('MW: done', flush=True)
    notes.append('capture after closing a window works')
    return 'second main window uses its own view; ' + '; '.join(notes)


def t_resource_guard(ctx, vp):
    """Too little free memory or a GPU allocation failure must end in a clear error, not a crash."""
    from viewprism import gpu_draw, resources
    clear_scene()
    plane('RG', (0, 0, -4), (1, 1))
    ctx.view_layer.update()
    window, area, region = find_view3d()
    out = tempfile.mkdtemp(prefix='viewprism-guard-')
    s = vp.props.settings(ctx)
    settings_for_test(s, out)
    before = snapshot()
    real_avail = resources.available_memory
    resources.available_memory = lambda: dict(physical=1_000_000, commit=1_000_000)   # pretend 1 MB
    try:
        try:
            vp.capture.capture(ctx, req(np.eye(4), persp(math.radians(60), W / H, .1, 100)))
            raise AssertionError('capture was not refused')
        except vp.capture.ResourceLimitError as exc:
            check('lower the resolution' in str(exc), f'unclear message: {exc}')
        try:
            with ctx.temp_override(**override(window, area, region)):
                ret = bpy.ops.viewprism.export()
            check(ret == {'CANCELLED'}, f'export returned {ret}')
        except RuntimeError as exc:                         # operator reported the error
            check('lower the resolution' in str(exc), f'unclear operator error: {exc}')
    finally:
        resources.available_memory = real_avail
    check(os.listdir(out) == [], 'files written despite the memory guard')
    real_step, resources.GeometryGuard.STEP = resources.GeometryGuard.STEP, 1      # ask for every mesh
    resources.available_memory = lambda: dict(physical=None, commit=200)           # less than one plane needs
    try:
        vp.capture.capture(ctx, req(np.eye(4), persp(math.radians(60), W / H, .1, 100)), memory_checked=True)
        raise AssertionError('a scene that does not fit into memory was not refused')
    except vp.capture.ResourceLimitError as exc:
        check('hide objects' in str(exc), f'unclear message: {exc}')
    finally:
        resources.available_memory, resources.GeometryGuard.STEP = real_avail, real_step
    real_targets = gpu_draw._get_targets

    def no_gpu_memory(w, h):
        raise RuntimeError('GPU out of memory (injected)')
    gpu_draw._get_targets = no_gpu_memory
    try:
        try:
            vp.capture.capture(ctx, req(np.eye(4), persp(math.radians(60), W / H, .1, 100)))
            raise AssertionError('GPU failure not raised')
        except vp.capture.GPUCaptureError as exc:
            check('lower resolution' in str(exc), f'unclear GPU message: {exc}')
    finally:
        gpu_draw._get_targets = real_targets
    res = vp.capture.capture(ctx, req(np.eye(4), persp(math.radians(60), W / H, .1, 100)))
    check(res['mask'].any(), 'capture after recovery failed')
    # low free RAM but enough swap: the export runs and warns exactly once (not once per check)
    resources.available_memory = lambda: dict(physical=1_000_000, commit=10 ** 13)
    try:
        s.base_name, s.numbering = 'lowmem', 'AUTO'
        with ctx.temp_override(**override(window, area, region)):
            check(bpy.ops.viewprism.export() == {'FINISHED'}, 'export with a low-memory warning failed')
    finally:
        resources.available_memory = real_avail
    with open(os.path.join(out, 'lowmem_0001_meta.json'), encoding='utf-8') as fh:
        warns = [w for w in json.load(fh)['warnings'] if 'may be slow' in w]
    check(len(warns) == 1, f'expected one low-memory warning, got {warns}')
    check(snapshot() == before, 'scene changed')
    return ('memory guard refuses capture/export cleanly, warns once when RAM is low; GPU allocation failure '
            '-> GPUCaptureError; recovery ok')


def t_reregister_clean(ctx, vp):
    import viewprism

    def ours():
        """Handlers of the add-on, in any handler list of Blender."""
        return [f'{name}: {fn.__name__}' for name in dir(bpy.app.handlers)
                if isinstance(getattr(bpy.app.handlers, name), list)
                for fn in getattr(bpy.app.handlers, name) if fn.__module__.startswith('viewprism')]
    # disable while a preview (auto refresh on) is showing
    clear_scene()
    plane('RR', (0, 0, 0), (1, 1))
    window, area, region = find_view3d()
    vp.props.settings(ctx).preview_auto = True
    with ctx.temp_override(**override(window, area, region)):
        check(bpy.ops.viewprism.preview() == {'FINISHED'}, 'preview before unregister')
    check(vp.preview.state.active and vp.preview._draw_handle is not None, 'preview not active')
    check(len(ours()) == 3, f'expected the load_pre, load_post and depsgraph handlers: {ours()}')
    viewprism.unregister()
    check(not hasattr(bpy.ops.viewprism, 'export') or not hasattr(bpy.types, 'VIEWPRISM_PT_main'), 'still registered')
    check(not ours(), f'handlers not removed: {ours()}')
    check(vp.preview._draw_handle is None, f'draw handle left: {vp.preview._draw_handle}')
    check(not bpy.app.timers.is_registered(vp.preview._tick), 'timer left')
    check(vp.preview._tick() is None, 'tick must stop when inactive')
    from viewprism import gpu_draw
    check(gpu_draw._targets is None and gpu_draw._shader is None, 'GPU resources kept after unregister')
    check(not bpy.app.timers.is_registered(gpu_draw._idle_release), 'idle-release timer left')
    viewprism.register()
    check(hasattr(bpy.types, 'VIEWPRISM_PT_main'), 're-register failed')
    # one module failing to unregister must not leave the others registered
    real = vp.operators.unregister

    def fails():
        real()
        raise RuntimeError('expected by t_reregister_clean')
    from contextlib import redirect_stderr
    from io import StringIO
    from unittest.mock import patch
    errors = StringIO()
    with patch.object(vp.operators, 'unregister', fails), redirect_stderr(errors):
        viewprism.unregister()
    check('expected by t_reregister_clean' in errors.getvalue(), 'cleanup failure was not reported')
    check(errors.getvalue().count('Traceback') == 1, 'unexpected cleanup errors: ' + errors.getvalue())
    check(not hasattr(bpy.types, 'VIEWPRISM_PT_main') and not hasattr(ctx.window_manager, 'viewprism') and not ours(),
          'a failing module kept others registered')
    real_register = bpy.utils.register_class

    def fail_midway(cls):
        if cls is vp.operators.classes[2]:
            raise RuntimeError('injected class registration failure')
        return real_register(cls)

    with patch.object(bpy.utils, 'register_class', fail_midway):
        try:
            viewprism.register()
            raise AssertionError('failed registration ignored')
        except RuntimeError as exc:
            check('injected' in str(exc), str(exc))
    check(not any(cls.is_registered for cls in vp.operators.classes + vp.props.classes), 'partial registration')
    check(not hasattr(ctx.window_manager, 'viewprism') and not ours(), 'settings or handlers left after failure')
    viewprism.register()
    check(hasattr(bpy.types, 'VIEWPRISM_PT_main'), 're-register after a failure')
    return 'unregister removes handlers, draw callbacks, timers (also if one module fails); re-register works'


def t_deviation_warnings(ctx, vp):
    clear_scene()
    a_ = plane('SubdivDiff', (-1, 0, -5), (.4, .4))
    m = a_.modifiers.new('sub', 'SUBSURF')
    m.levels, m.render_levels = 1, 3
    b = plane('AlphaMat', (0, 0, -5), (.4, .4))
    mat = bpy.data.materials.new('VP_alpha')
    mat.use_nodes = True
    mat.node_tree.nodes['Principled BSDF'].inputs['Alpha'].default_value = 0.5
    b.data.materials.append(mat)
    c = plane('Displaced', (1, 0, -5), (.4, .4))
    dmat = bpy.data.materials.new('VP_disp')
    dmat.use_nodes = True
    dmat.displacement_method = 'DISPLACEMENT'
    nt = dmat.node_tree
    disp = nt.nodes.new('ShaderNodeDisplacement')
    nt.links.new(disp.outputs[0], nt.nodes['Material Output'].inputs['Displacement'])
    c.data.materials.append(dmat)
    plain = plane('Plain', (0, 1, -5), (.3, .3))
    pmat = bpy.data.materials.new('VP_default')          # a default material must not be flagged
    pmat.use_nodes = True
    plain.data.materials.append(pmat)
    ctx.view_layer.update()
    res = vp.capture.capture(ctx, req(np.eye(4), persp(math.radians(70), W / H, .1, 100)))
    text = ' | '.join(res['warnings'])
    check('SubdivDiff' in text and 'viewport/render' in text, f'render-diff warning missing: {text}')
    check('1 object(s) may use transparency' in text and 'AlphaMat' in text,
          f'transparency warning missing or with false positives: {text}')
    check('Displaced' in text and 'displacement' in text, f'displacement warning missing: {text}')
    check('Plain' not in text, f'false positive: {text}')
    for mname in ('VP_alpha', 'VP_disp', 'VP_default'):
        bpy.data.materials.remove(bpy.data.materials[mname])
    return text


TESTS = [t_registration, t_empty_scene, t_deviation_warnings, t_visibility, t_local_view, t_modifier_and_scale, t_instances,
         t_large_scene_savings,
         t_viewport_matrices, t_camera_view, t_repeat_and_leak, t_fault_injection, t_culling_and_tiles, t_sizes, t_multi_area,
         t_precision, t_edit_mode, t_operator_export, t_view_lost, t_preview_lifecycle, t_preview_debounce,
         t_preview_thumbnails, t_preview_stays_current, t_planned_files, t_panel_states,
         t_multi_window,
         t_resource_guard, t_reregister_clean]


def write(status, **extra):
    import gpu
    info = dict(status=status, blender=bpy.app.version_string,
                gpu={k: getattr(gpu.platform, k)() for k in ('backend_type_get', 'vendor_get', 'renderer_get',
                                                            'version_get') if hasattr(gpu.platform, k)}, **extra)
    a.result.write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding='utf-8')
    print('VIEWPRISM_SUITE', 'running ' + extra['running'] if extra.get('incomplete') else status, flush=True)


start = time.monotonic()


def _step(gen):
    """Advance a test generator by one step inside a fresh 3D-view context override."""
    w0, ar0, rg0 = find_view3d()
    with bpy.context.temp_override(**override(w0, ar0, rg0)):
        return next(gen)


def suite():
    """Generator driven by a timer: tests that `yield <seconds>` hand control back to Blender's
    event loop (events, redraws) before continuing, like real interactive use."""
    import inspect
    results = []
    try:
        import importlib
        import viewprism
        viewprism.register()
        vp = argparse.Namespace(**{m: importlib.import_module(f'viewprism.{m}') for m in
                                   ('capture', 'viewport', 'props', 'preview', 'operators')})
        only = set(filter(None, a.only.split(',')))
        unknown = only - {test.__name__ for test in TESTS}
        check(not unknown, f'unknown GUI tests: {sorted(unknown)}')
        for t in TESTS:
            if only and t.__name__ not in only:
                continue
            # Incremental, always-failing record: if Blender crashes inside a test, the result file
            # still names the test that was running.
            write('fail', incomplete=True, running=t.__name__, results=results)
            t0 = time.perf_counter()
            try:
                if inspect.isgeneratorfunction(t):
                    gen = t(bpy.context, vp)
                    while True:
                        try:
                            delay = _step(gen)
                        except StopIteration as stop:
                            detail = stop.value
                            break
                        yield delay
                else:
                    w0, ar0, rg0 = find_view3d()
                    with bpy.context.temp_override(**override(w0, ar0, rg0)):
                        detail = t(bpy.context, vp)
                results.append(dict(test=t.__name__, status='pass', detail=detail,
                                    seconds=round(time.perf_counter() - t0, 3)))
            except Exception:
                results.append(dict(test=t.__name__, status='fail', traceback=traceback.format_exc()))
            print('TEST', results[-1]['test'], results[-1]['status'], flush=True)
        viewprism.unregister()
        ok = results and all(r['status'] == 'pass' for r in results)
        write('pass' if ok else 'fail', results=results)
    except Exception:
        write('fail', results=results, traceback=traceback.format_exc())


_gen = None


def run():
    global _gen
    if _gen is None:
        ready = any(area.type == 'VIEW_3D' and any(r.type == 'WINDOW' and r.width > 0 for r in area.regions)
                    for window in bpy.context.window_manager.windows for area in window.screen.areas)
        if not ready:
            if time.monotonic() - start > 30:
                write('fail', reason='no 3D view')
                bpy.ops.wm.quit_blender()
                return None
            return 0.5
        _gen = suite()
    try:
        return next(_gen)
    except StopIteration:
        pass
    except Exception:
        write('fail', traceback=traceback.format_exc())
    bpy.ops.wm.quit_blender()
    return None


check(not bpy.app.background, 'GUI required')
bpy.app.timers.register(run, first_interval=1.0)
