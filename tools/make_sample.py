# SPDX-FileCopyrightText: 2026 marc2825
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the README scene with Blender 4.5 LTS. Run in a fresh background process.

    blender --background --factory-startup --disable-autoexec --python-exit-code 1 --python tools/make_sample.py
"""
import math
from pathlib import Path

import bpy
from mathutils import Vector

SAMPLE = Path(__file__).resolve().parents[1] / 'tests' / 'viewprism.blend'


def finish(obj, name, color, bevel=0):
    obj.name = obj.data.name = name
    obj.color = (*color, 1)
    if bevel:
        modifier = obj.modifiers.new('Soft edges', 'BEVEL')
        modifier.width = bevel
        modifier.segments = 5
        modifier.harden_normals = True
    return obj


def extrude(name, outline, thickness, location, yaw, color):
    """Extrude a counterclockwise XZ outline along Y."""
    n = len(outline)
    vertices = [(x, y, z) for y in (-thickness / 2, thickness / 2) for x, z in outline]
    faces = [list(range(n)), list(reversed(range(n, 2 * n)))]
    for i in range(n):
        j = (i + 1) % n
        faces.append((j, i, i + n, j + n))
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    obj.location, obj.rotation_euler.z = location, math.radians(yaw)
    return finish(obj, name, color, 0.055)


def arch():
    def arc(radius):
        return [(radius * math.cos(i * math.pi / 64), 1.94 + radius * math.sin(i * math.pi / 64))
                for i in range(65)]

    outline = [(1.05, 0), (1.59, 0), *arc(1.59), (-1.59, 0), (-1.05, 0), *reversed(arc(1.05))]
    extrude('Arch', outline, 0.8, (-0.66, 1.05, 0), -16, (0.34, 0.56, 0.96))


def steps():
    outline = [(-0.95, 0), (0.95, 0)]
    for i in range(5):
        z = (5 - i) * 0.35
        outline.extend([(0.95 - i * 0.38, z), (0.95 - (i + 1) * 0.38, z)])
    extrude('Steps', outline, 1.28, (-2.84, -0.26, 0), 22, (0.39, 0.83, 0.74))


def beads():
    """Geometry Nodes instances for comparing the Object and Instance ID modes."""
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=0.168)
    gem = finish(bpy.context.object, 'Bead', (0.97, 0.63, 0.21))
    gem.hide_set(True)
    gem.hide_render = True
    mesh = bpy.data.meshes.new('Row')
    mesh.from_pydata([(-2.32 + i * 0.475, -1.76 - i * 0.12, 0.168) for i in range(5)], [], [])
    host = bpy.data.objects.new('Bead row', mesh)
    bpy.context.collection.objects.link(host)
    group = bpy.data.node_groups.new('Repeat a bead', 'GeometryNodeTree')
    for direction in ('INPUT', 'OUTPUT'):
        group.interface.new_socket('Geometry', in_out=direction, socket_type='NodeSocketGeometry')
    source = group.nodes.new('GeometryNodeObjectInfo')
    source.location = (-300, -140)
    source.inputs['Object'].default_value = gem
    source.inputs['As Instance'].default_value = True
    points = group.nodes.new('NodeGroupInput')
    points.location = (-300, 60)
    repeat = group.nodes.new('GeometryNodeInstanceOnPoints')
    output = group.nodes.new('NodeGroupOutput')
    output.location = (240, 0)
    group.links.new(points.outputs[0], repeat.inputs['Points'])
    group.links.new(source.outputs['Geometry'], repeat.inputs['Instance'])
    group.links.new(repeat.outputs['Instances'], output.inputs[0])
    host.modifiers.new('Bead instances', 'NODES').node_group = group


def build():
    if not bpy.app.background or bpy.data.filepath or bpy.app.version[:2] != (4, 5):
        raise RuntimeError('Use a fresh background session of Blender 4.5 LTS')
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = 'ViewPrism'
    scene.render.resolution_x, scene.render.resolution_y = 640, 360
    scene.render.resolution_percentage = 100
    arch()
    steps()
    bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=0.86, depth=0.5, location=(-0.53, -0.38, 0.25))
    finish(bpy.context.object, 'Plinth', (0.83, 0.88, 0.98), 0.055)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=96, ring_count=48, radius=0.73, location=(-0.53, -0.38, 1.23))
    finish(bpy.context.object, 'Sphere', (1.0, 0.39, 0.16))
    bpy.ops.object.shade_smooth()
    bpy.ops.mesh.primitive_cube_add(size=1.36, location=(2.19, -0.62, 0.68), rotation=(0, 0, math.radians(28)))
    finish(bpy.context.object, 'Block', (0.67, 0.47, 0.97), 0.09)
    bpy.ops.mesh.primitive_torus_add(major_segments=96, minor_segments=40, major_radius=0.96,
                                     minor_radius=0.275, location=(2.32, -0.62, 2.51),
                                     rotation=(math.radians(66), 0, math.radians(47)))
    finish(bpy.context.object, 'Torus', (1.0, 0.32, 0.5))
    bpy.ops.object.shade_smooth()
    beads()
    bpy.ops.object.camera_add(location=(-0.2, -12.8, 5.66))
    camera = scene.camera = bpy.context.object
    camera.name = 'Teaser'
    camera.rotation_euler = (Vector((-0.2, 0, 1.5)) - camera.location).to_track_quat('-Z', 'Y').to_euler()
    camera.data.lens = 51
    camera.data.passepartout_alpha = 0.85
    bpy.ops.object.select_all(action='DESELECT')
    bpy.context.view_layer.objects.active = None
    for area in bpy.context.screen.areas:
        if area.type == 'VIEW_3D':
            space = area.spaces.active
            space.camera = camera
            space.region_3d.view_perspective = 'CAMERA'
            space.region_3d.view_camera_zoom = 15
            space.region_3d.view_camera_offset = (0.055, 0)
            space.shading.color_type = 'OBJECT'
            space.shading.show_cavity = True
            space.overlay.show_floor = space.overlay.show_axis_x = space.overlay.show_axis_y = False
            space.overlay.show_cursor = False
            space.show_region_toolbar = False
    # Even factory startup puts the user's Documents path in the Shading workspace.
    # Blender saves the entire fixed-size buffer, including bytes past the terminator.
    for screen in bpy.data.screens:
        for area in screen.areas:
            for space in area.spaces:
                if space.type == 'FILE_BROWSER' and space.params:
                    space.params.directory = b'/' * len(space.params.directory)
                    space.params.directory = b'//'
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(SAMPLE), check_existing=False, compress=False)


if __name__ == '__main__':
    build()
