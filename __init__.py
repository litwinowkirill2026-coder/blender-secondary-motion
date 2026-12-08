"""Secondary Motion Baker - physically based follow-through for props.

Select the objects that should react to motion (antennas, chains, hoses,
mirrors on stalks, hanging signs) and bake. Each one is treated as a damped
angular spring driven by the acceleration of its pivot. The result is written
to ``delta_rotation_euler`` keyframes, so the original animation is untouched
and the bake can be cleared at any time.

Chains work out of the box: parent the links to each other and bake them
together. Links are solved from the root outwards, so every link reacts to
the already-baked motion of the one above it and the chain whips naturally.
"""

import bpy
from bpy.props import (BoolProperty, EnumProperty, FloatProperty, IntProperty,
                       PointerProperty)
from bpy.types import Operator, Panel, PropertyGroup

from . import core

AXES = [
    ("XY", "X and Y", "Tilt in both directions"),
    ("X", "X only", "Sway forward and back (rotation about local X)"),
    ("Y", "Y only", "Sway side to side (rotation about local Y)"),
]


class SMB_PG_object(PropertyGroup):
    """Per-object spring parameters."""

    frequency: FloatProperty(
        name="Frequency", description="Natural sway frequency. Low = heavy and floppy, high = stiff",
        default=1.2, min=0.05, soft_max=6.0, unit="NONE", subtype="NONE")
    damping: FloatProperty(
        name="Damping", description="How fast the motion settles. 0.05 = rings for long, 1 = no overshoot",
        default=0.18, min=0.01, max=2.0)
    strength: FloatProperty(
        name="Strength", description="Multiplier on the physical response",
        default=1.0, min=0.0, soft_max=5.0)
    max_angle: FloatProperty(
        name="Max Angle", description="Soft limit for the tilt; motion eases into it instead of clipping",
        default=0.6, min=0.0, max=3.14159, subtype="ANGLE")
    length: FloatProperty(
        name="Length", description="Lever length from pivot to the mass. 0 = use the object's height",
        default=0.0, min=0.0, unit="LENGTH")
    axes: EnumProperty(name="Axes", items=AXES, default="XY")
    wind_response: FloatProperty(
        name="Wind Response", description="How much this object catches the wind (a flag: high, a steel rod: low)",
        default=1.0, min=0.0, soft_max=5.0)


class SMB_PG_scene(PropertyGroup):
    """Bake-wide settings."""

    mode: EnumProperty(
        name="Solve",
        items=[
            ("LOOP", "Seamless Loop", "Frequency-domain solve: the motion is exactly periodic over the range"),
            ("SHOT", "One-Shot", "Integrate from rest: for shots that start and stop"),
        ],
        default="LOOP")
    use_scene_range: BoolProperty(name="Scene Range", default=True)
    frame_start: IntProperty(name="Start", default=1)
    frame_end: IntProperty(name="End", default=250)
    wind_strength: FloatProperty(
        name="Wind", description="Steady wind push (angular acceleration, rad/s²)", default=0.0, min=0.0, soft_max=20.0)
    wind_direction: FloatProperty(
        name="Direction", description="Where the wind blows towards, measured from world +X",
        default=0.0, subtype="ANGLE")
    wind_gust: FloatProperty(name="Gust", description="Gust amplitude relative to the steady part",
                             default=0.35, min=0.0, max=2.0)
    wind_period: FloatProperty(
        name="Gust Period", description="Seconds per gust; snapped to fit the loop a whole number of times",
        default=5.0, min=0.1, unit="TIME_ABSOLUTE")


def _frame_range(scene):
    s = scene.smb_settings
    if s.use_scene_range:
        return scene.frame_start, scene.frame_end
    return s.frame_start, max(s.frame_end, s.frame_start + 2)


class SMB_OT_bake(Operator):
    """Bake secondary motion for the selected objects"""

    bl_idname = "secondary_motion.bake"
    bl_label = "Bake Secondary Motion"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and bool(context.selected_objects)

    def execute(self, context):
        scene = context.scene
        start, end = _frame_range(scene)
        if end - start < 3:
            self.report({"ERROR"}, "Frame range is too short")
            return {"CANCELLED"}
        try:
            report = core.bake(context, list(context.selected_objects), start, end)
        except core.BakeError as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        self.report({"INFO"}, f"Baked {report.objects} object(s) over {report.frames} frames, "
                              f"peak tilt {report.peak_deg:.1f}°")
        return {"FINISHED"}


class SMB_OT_clear(Operator):
    """Remove baked secondary motion from the selected objects"""

    bl_idname = "secondary_motion.clear"
    bl_label = "Clear Bake"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return bool(context.selected_objects)

    def execute(self, context):
        n = 0
        for obj in context.selected_objects:
            if core.clear(obj):
                n += 1
        self.report({"INFO"}, f"Cleared {n} object(s)")
        return {"FINISHED"}


class SMB_OT_copy_settings(Operator):
    """Copy spring settings from the active object to the other selected ones"""

    bl_idname = "secondary_motion.copy_settings"
    bl_label = "Copy to Selected"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return context.active_object is not None and len(context.selected_objects) > 1

    def execute(self, context):
        src = context.active_object.smb
        for obj in context.selected_objects:
            if obj is context.active_object:
                continue
            for key in src.bl_rna.properties.keys():
                if key not in {"rna_type", "name"}:
                    setattr(obj.smb, key, getattr(src, key))
        return {"FINISHED"}


class SMB_PT_main(Panel):
    bl_label = "Secondary Motion"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Animate"

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        scene = context.scene
        if scene is None:
            return
        s = scene.smb_settings

        col = layout.column()
        col.prop(s, "mode")
        col.prop(s, "use_scene_range")
        if not s.use_scene_range:
            sub = col.column(align=True)
            sub.prop(s, "frame_start")
            sub.prop(s, "frame_end")

        obj = context.active_object
        if obj is not None:
            box = layout.box()
            box.label(text=f"Spring: {obj.name}", icon="FORCE_HARMONIC")
            o = obj.smb
            box.prop(o, "frequency", text="Frequency (Hz)")
            box.prop(o, "damping")
            box.prop(o, "strength")
            box.prop(o, "max_angle")
            box.prop(o, "length")
            box.prop(o, "axes")
            box.prop(o, "wind_response")
            box.operator("secondary_motion.copy_settings", icon="COPYDOWN")

        row = layout.row(align=True)
        row.scale_y = 1.4
        row.operator("secondary_motion.bake", icon="REC")
        row.operator("secondary_motion.clear", icon="X", text="")


class SMB_PT_wind(Panel):
    bl_label = "Wind"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Animate"
    bl_parent_id = "SMB_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.smb_settings
        layout.prop(s, "wind_strength")
        col = layout.column()
        col.active = s.wind_strength > 0.0
        col.prop(s, "wind_direction")
        col.prop(s, "wind_gust")
        col.prop(s, "wind_period")


classes = (
    SMB_PG_object,
    SMB_PG_scene,
    SMB_OT_bake,
    SMB_OT_clear,
    SMB_OT_copy_settings,
    SMB_PT_main,
    SMB_PT_wind,
)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.Object.smb = PointerProperty(type=SMB_PG_object)
    bpy.types.Scene.smb_settings = PointerProperty(type=SMB_PG_scene)


def unregister():
    del bpy.types.Scene.smb_settings
    del bpy.types.Object.smb
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
