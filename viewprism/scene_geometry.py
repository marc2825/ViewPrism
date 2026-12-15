# SPDX-FileCopyrightText: 2026 marc2825
# SPDX-License-Identifier: GPL-3.0-or-later
"""Collect drawable, visible geometry from the evaluated depsgraph (read-only).

Visibility follows what the given 3D viewport shows (see docs/decisions/0001-renderer.md):

* only depsgraph instances with ``show_self``;
* the object in the view layer (the instancer for instances) must pass
  ``Object.visible_get(view_layer, viewport)`` - this covers hide (eye), collection
  exclusion / hiding, local view and per-viewport local collections;
* the viewport's object-type visibility filter is respected;
* objects displayed as Wire / Bounds are not solid in the viewport and are skipped;
* surface types are converted with the evaluated ``to_mesh()`` (modifiers, geometry
  nodes, shape keys, edit-mode edits). Curves (hair), point clouds, volumes and grease
  pencil are reported as unsupported.

Read evaluated meshes directly. Temporary conversions of other surface types are
owned by the evaluated object and released immediately with ``to_mesh_clear()``.
"""
from collections import Counter

import numpy as np

from . import resources

SURFACE_TYPES = {'MESH', 'CURVE', 'SURFACE', 'FONT', 'META'}
UNSUPPORTED_VISIBLE = {'CURVES', 'POINTCLOUD', 'VOLUME', 'GREASEPENCIL', 'GPENCIL'}
_TYPE_FILTER = {
    'MESH': 'show_object_viewport_mesh', 'CURVE': 'show_object_viewport_curve',
    'SURFACE': 'show_object_viewport_surf', 'FONT': 'show_object_viewport_font',
    'META': 'show_object_viewport_meta',
}
ID_MODES = ('OBJECT', 'INSTANCER', 'INSTANCE')
NORMAL_MODES = ('SHADED', 'FLAT')


class MeshData:
    __slots__ = ('pos', 'nor', 'tris', 'lo', 'hi')

    def __init__(self, pos, nor, tris, lo, hi):
        self.pos, self.nor, self.tris = pos, nor, tris
        self.lo, self.hi = lo, hi          # bounding box of the vertices

    @property
    def ntris(self):
        return len(self.tris)


class DrawItem:
    __slots__ = ('key', 'mesh_key', 'matrix', 'sort_key', 'id')

    def __init__(self, key, mesh_key, matrix, sort_key):
        self.key, self.mesh_key, self.matrix, self.sort_key = key, mesh_key, matrix, sort_key
        self.id = 0


def _corner_vertices(me, n):
    """Vertex index of every face corner. Blender copies the attribute in one block if the array has the
    C type int (np.int32 is 'long' on Windows), several hundred times faster than loops.vertex_index."""
    out = np.empty(n, np.intc)
    attribute = me.attributes.get('.corner_vert')
    if attribute is not None and len(attribute.data) == n:
        attribute.data.foreach_get('value', out)
    else:
        me.loops.foreach_get('vertex_index', out)
    return out


def _triangles(me, ntri, ncorners):
    """Corner indices (N,3) of the triangles."""
    if ncorners == 3 * len(me.polygons):            # only triangles: nothing to look up
        return np.arange(ncorners, dtype=np.int32).reshape(-1, 3)
    out = np.empty(ntri * 3, np.int32)
    me.loop_triangles.foreach_get('loops', out)
    return out.reshape(-1, 3)


def _bounds(co):
    if len(co) < 2000:
        return np.minimum.reduce(co), np.maximum.reduce(co)
    columns = [co[:, i] for i in range(3)]          # ten times faster than along the short rows
    return np.array([c.min() for c in columns]), np.array([c.max() for c in columns])


def extract_mesh(ob_eval, normal_mode='SHADED', *, guard=None):
    """Copy only the arrays used by the GPU. Keep the edit-mode conversion for live edits."""
    convert = ob_eval.type != 'MESH' or ob_eval.data.is_editmode
    me = ob_eval.to_mesh() if convert else ob_eval.data
    try:
        if me is None:
            return None
        if guard is not None:
            guard.add(len(me.loops))
        ntri = len(me.loop_triangles)
        if ntri == 0:
            return None
        nv, nl = len(me.vertices), len(me.loops)
        co = np.empty(nv * 3, np.float32)
        me.vertices.foreach_get('co', co)
        corner_vert = _corner_vertices(me, nl)
        co = co.reshape(-1, 3)
        # A fully smooth mesh has one normal per vertex. Index the vertices directly instead
        # of duplicating both arrays once per corner. Split/custom normals still use corners.
        if normal_mode == 'SHADED' and nv < nl and getattr(me, 'normals_domain', '') == 'POINT':
            nor = np.empty(nv * 3, np.float32)
            me.vertex_normals.foreach_get('vector', nor)
            if nl == 3 * len(me.polygons):
                tris = corner_vert.reshape(-1, 3)
            else:
                tris = corner_vert[_triangles(me, ntri, nl)]
            return MeshData(co, nor.reshape(-1, 3), tris, *_bounds(co))
        tris = _triangles(me, ntri, nl)
        if normal_mode == 'FLAT':
            npoly = len(me.polygons)
            pn = np.empty(npoly * 3, np.float32)
            me.polygon_normals.foreach_get('vector', pn)
            totals = np.empty(npoly, np.int32)
            me.polygons.foreach_get('loop_total', totals)
            starts = np.empty(npoly, np.int32)
            me.polygons.foreach_get('loop_start', starts)
            faces = pn.reshape(-1, 3)
            if np.any(starts[1:] < starts[:-1]):
                order = np.argsort(starts, kind='stable')
                faces, totals = faces[order], totals[order]
            nor = np.repeat(faces, totals, axis=0)
        else:
            nor = np.empty(nl * 3, np.float32)
            me.corner_normals.foreach_get('vector', nor)
            nor = nor.reshape(-1, 3)
        return MeshData(np.take(co, corner_vert, axis=0), np.ascontiguousarray(nor, np.float32), tris, *_bounds(co))
    finally:
        if convert:
            ob_eval.to_mesh_clear()


def _type_visible(space, ob_type):
    attr = _TYPE_FILTER.get(ob_type)
    return True if (space is None or attr is None) else bool(getattr(space, attr, True))


def _instance_key(instancer, name, persistent_id):
    pid = '.'.join(str(v) for v in persistent_id if v != 0x7FFFFFFF)
    return f'{instancer}|{name}|{pid}'


def _material_flags(mat, cache):
    """(transparent?, displaced?) for a material, by inspecting its settings and node tree."""
    key = mat.as_pointer()
    if key in cache:
        return cache[key]
    if hasattr(mat, 'surface_render_method'):     # Blender 4.2+ (legacy blend_method defaults to HASHED)
        transparent = mat.surface_render_method == 'BLENDED'
    else:
        transparent = getattr(mat, 'blend_method', 'OPAQUE') in {'BLEND', 'CLIP', 'HASHED'}
    displaced = False
    tree = mat.node_tree if getattr(mat, 'use_nodes', True) else None
    if tree is not None:
        for node in tree.nodes:
            if node.bl_idname == 'ShaderNodeBsdfTransparent':
                transparent = True
            alpha = node.inputs.get('Alpha') if hasattr(node, 'inputs') else None
            if alpha is not None and node.bl_idname.startswith('ShaderNodeBsdf'):
                if alpha.is_linked or getattr(alpha, 'default_value', 1.0) < 1.0:
                    transparent = True
            if node.bl_idname == 'ShaderNodeOutputMaterial':
                disp = node.inputs.get('Displacement')
                if disp is not None and disp.is_linked and \
                        getattr(mat, 'displacement_method', 'BUMP') in {'DISPLACEMENT', 'BOTH'}:
                    displaced = True
    cache[key] = (transparent, displaced)
    return cache[key]


def deviation_warnings(objects):
    """Warn where the geometry pass can differ from a final render (README, "Limitations")."""
    render_diff, transparent, displaced = [], [], []
    mat_cache = {}
    for ob in objects:
        for m in getattr(ob, 'modifiers', ()):
            levels_differ = hasattr(m, 'render_levels') and hasattr(m, 'levels') and m.levels != m.render_levels
            if m.show_viewport != m.show_render or levels_differ:
                render_diff.append(ob.name)
                break
        t = d = False
        for slot in getattr(ob, 'material_slots', ()):
            if slot.material is not None:
                ft, fd = _material_flags(slot.material, mat_cache)
                t, d = t or ft, d or fd
        if t:
            transparent.append(ob.name)
        if d:
            displaced.append(ob.name)

    def fmt(names, text):
        # (with object names for the UI, without names for anonymized metadata)
        shown = ', '.join(sorted(names)[:3]) + (' ...' if len(names) > 3 else '')
        return f'{len(names)} object(s) {text}: {shown}', f'{len(names)} object(s) {text}'
    out = []
    if render_diff:
        out.append(fmt(render_diff, 'have different viewport/render modifier settings (viewport result exported)'))
    if displaced:
        out.append(fmt(displaced, 'use shader displacement (not included: geometry only)'))
    if transparent:
        out.append(fmt(transparent, 'may use transparency (exported as opaque surfaces)'))
    return out


def collect(depsgraph, view_layer, space, *, normal_mode='SHADED', id_mode='OBJECT'):
    """Returns (items, meshes, warnings, stats).

    items: list[DrawItem] sorted deterministically; meshes: mesh_key -> MeshData.
    Raises resources.ResourceError if the geometry does not fit into memory.
    """
    if normal_mode not in NORMAL_MODES:
        raise ValueError(f'normal_mode must be one of {NORMAL_MODES}')
    if id_mode not in ID_MODES:
        raise ValueError(f'id_mode must be one of {ID_MODES}')
    items, meshes = [], {}
    skipped = Counter()
    failed = []
    vis_cache = {}
    type_shown = {t: _type_visible(space, t) for t in SURFACE_TYPES}
    sources = {}
    guard = resources.GeometryGuard()
    n_inst = triangles = 0
    # This loop runs once per instance, and every attribute of `inst` and `ob` is a call into Blender:
    # read each only once. Nothing can be cached by `ob`: Blender reuses a few temporary objects for all
    # geometry instances.
    for inst in depsgraph.object_instances:
        if not inst.show_self:
            continue
        ob = inst.object
        is_instance = inst.is_instance
        parent = inst.parent if is_instance else None
        owner_orig = (ob if parent is None else parent).original
        okey = owner_orig.as_pointer()
        visible = vis_cache.get(okey)
        if visible is None:
            visible = bool(owner_orig.visible_get(view_layer=view_layer, viewport=space))
            vis_cache[okey] = visible
        if not visible:
            continue
        ob_type = ob.type
        if ob_type not in SURFACE_TYPES:
            if ob_type in UNSUPPORTED_VISIBLE:
                skipped[f'unsupported type {ob_type}'] += 1
            continue
        if not type_shown[ob_type]:
            continue
        display = ob.display_type
        if display in {'WIRE', 'BOUNDS'}:
            skipped[f'display as {display.title()}'] += 1
            continue
        data = ob.data
        # The data of an evaluated mesh object is its final mesh: linked duplicates share it, and an
        # object with modifiers of its own has its own. Other types are converted per object.
        mesh_key = (0 if ob_type == 'MESH' else ob.as_pointer(), data.as_pointer() if data is not None else 0, ob_type)
        if mesh_key not in meshes:
            if ob_type == 'MESH':
                guard.add(len(data.loops))  # before even copying the mesh
            try:
                # Curves, text and metaballs only expose their corner count after conversion.
                meshes[mesh_key] = extract_mesh(ob, normal_mode, guard=None if ob_type == 'MESH' else guard)
            except RuntimeError as exc:  # e.g. objects that cannot be converted
                meshes[mesh_key] = None
                failed.append(f'{ob.name}: {exc}')
        mesh = meshes[mesh_key]
        if mesh is None:
            continue
        n_inst += is_instance
        triangles += mesh.ntris
        src = owner_orig if parent is None else ob.original
        sources.setdefault(src.as_pointer(), src)
        pid = tuple(inst.persistent_id)
        owner_name = owner_orig.name_full
        if id_mode == 'INSTANCER' or not is_instance:
            key = owner_name
        elif id_mode == 'INSTANCE':
            key = _instance_key('?' if parent is None else owner_name, src.name_full, pid)
        else:
            key = src.name_full
        items.append(DrawItem(key, mesh_key, np.array(inst.matrix_world, dtype=np.float64),
                              (key, is_instance, pid, owner_name)))
    items.sort(key=lambda it: it.sort_key)
    # Pairs (text with object names, text without names).
    warnings = [(f'{n} object(s) skipped: {why}',) * 2 for why, n in sorted(skipped.items())]
    warnings += [(f'could not convert {msg}', 'an object could not be converted to a mesh') for msg in failed]
    warnings += deviation_warnings(sources.values())
    used = {it.mesh_key for it in items}
    stats = dict(draw_items=len(items), instances=n_inst, unique_meshes=len(used), triangles=triangles)
    return items, {k: v for k, v in meshes.items() if k in used}, warnings, stats
