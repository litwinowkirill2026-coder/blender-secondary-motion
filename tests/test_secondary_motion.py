"""Run with the `bpy` module from PyPI:  python tests/test_secondary_motion.py"""
import math
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(ROOT))
PKG = os.path.basename(ROOT).replace("-", "_")


def load():
    import importlib.util
    spec = importlib.util.spec_from_file_location(PKG, os.path.join(ROOT, "__init__.py"),
                                                  submodule_search_locations=[ROOT])
    mod = importlib.util.module_from_spec(spec)
    sys.modules[PKG] = mod
    spec.loader.exec_module(mod)
    return mod


def test_solver():
    if PKG not in sys.modules:
        load()
    solver = sys.modules[PKG + ".solver"]
    n, dt, f0, z = 240, 1 / 24, 1.3, 0.2
    t = np.arange(n) * dt
    force = np.sin(2 * math.pi * 3 * t / (n * dt)) + 0.3 * np.cos(2 * math.pi * 7 * t / (n * dt))
    x = solver.solve_periodic(force, dt, f0, z)
    # Residual of the ODE with periodic finite differences must be small.
    w0 = 2 * math.pi * f0
    xd = (np.roll(x, -1) - np.roll(x, 1)) / (2 * dt)
    xdd = (np.roll(x, -1) - 2 * x + np.roll(x, 1)) / dt ** 2
    res = xdd + 2 * z * w0 * xd + w0 ** 2 * x - force
    assert np.abs(res).max() < 0.1 * np.abs(force).max(), np.abs(res).max()
    # Transient starts at rest and stays bounded.
    y = solver.solve_transient(np.ones(n), dt, f0, z)
    assert y[0] == 0.0 and abs(y[-1] - 1 / w0 ** 2) < 0.05 / w0 ** 2
    assert abs(solver.snap_period(5.0, 25.0) - 5.0) < 1e-9
    assert abs(solver.snap_period(4.0, 25.0) - 25.0 / 6) < 1e-9
    print("solver ok")


def test_bake():
    import bpy
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mod = load()
    mod.register()
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end = 1, 96
    scene.render.fps = 24

    body = bpy.data.objects.new("Body", None)
    scene.collection.objects.link(body)
    for f in range(1, 97):
        body.location.x = 2.0 * math.sin(2 * math.pi * (f - 1) / 96)
        body.keyframe_insert("location", index=0, frame=f)

    links = []
    parent = body
    for i in range(3):
        mesh = bpy.data.meshes.new(f"L{i}")
        mesh.from_pydata([(0, 0, 0), (0.05, 0, 0), (0, 0.05, 0), (0, 0, 0.5)], [], [(0, 1, 3), (1, 2, 3), (2, 0, 3)])
        ob = bpy.data.objects.new(f"Link{i}", mesh)
        scene.collection.objects.link(ob)
        ob.parent = parent
        ob.location.z = 0.5 if i else 1.0
        ob.smb.frequency = 1.5
        links.append(ob)
        parent = ob
    ob_q = links[-1]
    ob_q.rotation_mode = "QUATERNION"

    for ob in bpy.context.view_layer.objects:
        ob.select_set(ob.name.startswith("Link"))
    bpy.context.view_layer.objects.active = links[0]

    def op(fn):
        # Headless sessions have no window, so pass the selection explicitly.
        with bpy.context.temp_override(selected_objects=links, active_object=links[0]):
            return fn()

    assert op(bpy.ops.secondary_motion.bake) == {"FINISHED"}
    # Accelerating along X must tilt about Y; the loop must close.
    vals = []
    for f in (1, 25, 49, 97):
        scene.frame_set(f)
        vals.append(links[0].delta_rotation_euler.y)
    assert max(abs(v) for v in vals) > 0.01, vals
    assert abs(vals[0] - vals[3]) < 1e-5, vals
    scene.frame_set(30)
    assert links[2].delta_rotation_quaternion[0] < 0.99999  # quaternion object baked too
    assert scene.frame_current == 30

    # One-shot mode and wind.
    scene.smb_settings.mode = "SHOT"
    scene.smb_settings.wind_strength = 4.0
    assert op(bpy.ops.secondary_motion.bake) == {"FINISHED"}
    scene.frame_set(1)
    assert abs(links[0].delta_rotation_euler.y) < 1e-6  # starts at rest

    assert op(bpy.ops.secondary_motion.clear) == {"FINISHED"}
    scene.frame_set(40)
    assert links[0].delta_rotation_euler.y == 0.0
    mod.unregister()
    print("bake ok")


if __name__ == "__main__":
    test_solver()
    test_bake()
    print("ALL PASSED")
