"""Blender-side bake logic: sample pivots, solve, write keyframes."""

from __future__ import annotations

import math
from dataclasses import dataclass

import bpy
import numpy as np
from bpy_extras import anim_utils
from mathutils import Euler

from . import solver

DELTA_EULER = "delta_rotation_euler"
DELTA_QUAT = "delta_rotation_quaternion"


class BakeError(RuntimeError):
    pass


@dataclass
class BakeReport:
    objects: int
    frames: int
    peak_deg: float


def _depth(obj) -> int:
    d = 0
    p = obj.parent
    while p is not None:
        d += 1
        p = p.parent
    return d


def _uses_quaternion(obj) -> bool:
    return obj.rotation_mode in {"QUATERNION", "AXIS_ANGLE"}


def _channelbag(obj, create: bool):
    ad = obj.animation_data
    if ad is None or ad.action is None:
        if not create:
            return None
        # Inserting one key creates the action and assigns a slot in a way
        # that works for both layered (4.4+) and newer action systems.
        path = DELTA_QUAT if _uses_quaternion(obj) else DELTA_EULER
        obj.keyframe_insert(path, index=0, frame=bpy.context.scene.frame_current)
        ad = obj.animation_data
    if ad.action_slot is None:
        return None
    if create:
        return anim_utils.action_ensure_channelbag_for_slot(ad.action, ad.action_slot)
    return anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot)


def clear(obj) -> bool:
    """Remove baked delta rotations. Returns True if anything was removed."""
    removed = False
    cb = _channelbag(obj, create=False)
    if cb is not None:
        for fc in [f for f in cb.fcurves if f.data_path in (DELTA_EULER, DELTA_QUAT)]:
            cb.fcurves.remove(fc)
            removed = True
    obj.delta_rotation_euler = (0.0, 0.0, 0.0)
    obj.delta_rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
    return removed


def _write_track(obj, frames: np.ndarray, angles: np.ndarray, loop: bool) -> None:
    """Write an (N, 2) X/Y tilt track as dense keyframes."""
    cb = _channelbag(obj, create=True)
    for fc in [f for f in cb.fcurves if f.data_path in (DELTA_EULER, DELTA_QUAT)]:
        cb.fcurves.remove(fc)

    if loop:
        # Close the cycle so a Cycles modifier repeats it without a seam.
        frames = np.append(frames, frames[-1] + 1)
        angles = np.vstack([angles, angles[:1]])

    if _uses_quaternion(obj):
        quats = np.array([Euler((ax, ay, 0.0), "XYZ").to_quaternion()[:] for ax, ay in angles])
        channels = [(DELTA_QUAT, i, quats[:, i]) for i in range(4)]
    else:
        channels = [(DELTA_EULER, 0, angles[:, 0]), (DELTA_EULER, 1, angles[:, 1])]

    for path, index, values in channels:
        fc = cb.fcurves.new(path, index=index)
        fc.keyframe_points.add(len(frames))
        co = np.empty(len(frames) * 2, dtype=np.float32)
        co[0::2] = frames
        co[1::2] = values
        fc.keyframe_points.foreach_set("co", co)
        fc.keyframe_points.foreach_set("interpolation", [1] * len(frames))  # LINEAR
        fc.update()
        if loop:
            fc.modifiers.new("CYCLES")


def _lever_length(obj) -> float:
    if obj.smb.length > 0.0:
        return obj.smb.length
    h = obj.dimensions.z
    return h if h > 1e-3 else 0.5


def bake(context, objects, start: int, end: int) -> BakeReport:
    scene = context.scene
    settings = scene.smb_settings
    loop = settings.mode == "LOOP"
    fps = scene.render.fps / scene.render.fps_base
    dt = 1.0 / fps
    frames = np.arange(start, end + 1, dtype=float)
    n = len(frames)
    loop_s = n * dt

    wind = np.zeros(n)
    if settings.wind_strength > 0.0:
        period = settings.wind_period
        if loop:
            period = solver.snap_period(period, loop_s)
        wind = solver.wind_force(n, dt, settings.wind_strength, settings.wind_gust, period)
    wind_dir = np.array([math.cos(settings.wind_direction), math.sin(settings.wind_direction), 0.0])

    original_frame = scene.frame_current
    peak = 0.0
    baked = 0

    levels: dict[int, list] = {}
    for obj in objects:
        levels.setdefault(_depth(obj), []).append(obj)

    try:
        for depth in sorted(levels):
            group = levels[depth]
            for obj in group:
                clear(obj)

            pos = {o.name: np.zeros((n, 3)) for o in group}
            rot = {o.name: np.zeros((n, 3, 3)) for o in group}
            for i, f in enumerate(frames):
                scene.frame_set(int(f))
                for o in group:
                    m = o.matrix_world
                    pos[o.name][i] = m.translation[:]
                    r = np.array(m.to_3x3().normalized())
                    rot[o.name][i] = r

            for o in group:
                acc_world = solver.acceleration(pos[o.name], dt, periodic=loop)
                # World -> object-local acceleration and wind, frame by frame.
                r_t = np.transpose(rot[o.name], (0, 2, 1))
                acc_local = np.einsum("nij,nj->ni", r_t, acc_world)
                wind_local = np.einsum("nij,j->ni", r_t, wind_dir) * wind[:, None]

                forcing = solver.tilt_from_local_accel(acc_local, _lever_length(o)) * o.smb.strength
                # Wind pushes the tip along the wind: tip to +Y is -X rotation, tip to +X is +Y rotation.
                forcing[:, 0] += -wind_local[:, 1] * o.smb.wind_response
                forcing[:, 1] += wind_local[:, 0] * o.smb.wind_response

                if loop:
                    ang = solver.solve_periodic(forcing, dt, o.smb.frequency, o.smb.damping)
                else:
                    ang = solver.solve_transient(forcing, dt, o.smb.frequency, o.smb.damping)
                ang = solver.soft_clamp(ang, o.smb.max_angle)
                if o.smb.axes == "X":
                    ang[:, 1] = 0.0
                elif o.smb.axes == "Y":
                    ang[:, 0] = 0.0

                _write_track(o, frames, ang, loop)
                peak = max(peak, float(np.abs(ang).max()))
                baked += 1
    finally:
        scene.frame_set(original_frame)

    if baked == 0:
        raise BakeError("Nothing to bake")
    return BakeReport(objects=baked, frames=n, peak_deg=math.degrees(peak))
