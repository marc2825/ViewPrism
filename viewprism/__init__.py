# SPDX-FileCopyrightText: 2026 marc2825
# SPDX-License-Identifier: GPL-3.0-or-later
"""ViewPrism - export pixel-aligned Depth / Normal / Object ID / Mask from the current 3D viewport.

Pure modules (projection, encode, png, exr, export, writer, resources, i18n_data) do not import bpy, so they can be
unit-tested outside Blender. Blender-facing modules are imported lazily in register().
"""

_modules = []


def _load():
    from . import i18n, props, operators, preview, ui
    return [i18n, props, operators, preview, ui]


def _unregister(modules):
    """Unregister in reverse order. A failure is printed and does not keep the rest registered."""
    for m in reversed(modules):
        try:
            m.unregister()
        except Exception:
            import traceback
            traceback.print_exc()


def register():
    global _modules
    mods = _load()
    done = []
    try:
        for m in mods:
            m.register()
            done.append(m)
    except Exception:
        _unregister(done)
        raise
    _modules = mods
    import bpy
    from . import capture
    capture.remember_windows(bpy.context)


def unregister():
    global _modules
    from . import gpu_draw
    _unregister(_modules)
    _modules = []
    gpu_draw.free_resources()
