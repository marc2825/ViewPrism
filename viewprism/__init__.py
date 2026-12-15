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


def _cleanup(callback, *args):
    """Report a broken Blender handle without leaving the remaining registrations behind."""
    try:
        callback(*args)
    except Exception:
        import traceback
        traceback.print_exc()


def _unregister(modules):
    import bpy
    from . import gpu_draw
    for m in reversed(modules):
        if hasattr(m, 'unregister'):
            _cleanup(m.unregister)
        # Class registration can fail halfway through a module.
        for cls in reversed(getattr(m, 'classes', ())):
            if cls.is_registered:
                _cleanup(bpy.utils.unregister_class, cls)
    _cleanup(gpu_draw.free_resources)


def register():
    global _modules
    if _modules:
        return
    import bpy
    from . import capture
    mods = _load()
    done = []
    try:
        for m in mods:
            done.append(m)
            for cls in getattr(m, 'classes', ()):
                bpy.utils.register_class(cls)
            if hasattr(m, 'register'):
                m.register()
        capture.remember_windows(bpy.context)
    except Exception:
        _unregister(done)
        raise
    _modules = mods


def unregister():
    global _modules
    _unregister(_modules)
    _modules = []
