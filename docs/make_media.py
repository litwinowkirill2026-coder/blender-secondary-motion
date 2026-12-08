"""Build the demo scene and render the README frames.

    blender --background --factory-startup --python docs/make_media.py -- <repo> <out_dir>
"""
import importlib.util
import math
import os
import sys

import bpy

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
REPO = argv[0] if argv else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = argv[1] if len(argv) > 1 else os.path.join(REPO, "docs", "frames")
os.makedirs(OUT, exist_ok=True)

spec = importlib.util.spec_from_file_location("secondary_motion", os.path.join(REPO, "__init__.py"),
                                              submodule_search_locations=[REPO])
mod = importlib.util.module_from_spec(spec)
sys.modules["secondary_motion"] = mod
spec.loader.exec_module(mod)
mod.register()

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
N = 72
scene.frame_start, scene.frame_end = 1, N
scene.render.fps = 24
scene.render.engine = "BLENDER_EEVEE"
scene.render.resolution_x, scene.render.resolution_y = 720, 405
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"


def mat(name, rgb, rough=0.5, metal=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgb, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    return m


def cube(name, size, loc, material, parent=None, bevel=0.04):
    me = bpy.data.meshes.new(name)
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bm.to_mesh(me)
    bm.free()
    ob.scale = size
    ob.location = loc
    ob.parent = parent
    me.materials.append(material)
    m = ob.modifiers.new("Bevel", "BEVEL")
    m.width, m.segments = bevel, 3
    for p in me.polygons:
        p.use_smooth = True
    return ob


world = bpy.data.worlds.new("W")
scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.045, 0.05, 0.06, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 0.6

ground = bpy.data.objects.new("Ground", bpy.data.meshes.new("Ground"))
ground.data.from_pydata([(-40, -40, 0), (40, -40, 0), (40, 40, 0), (-40, 40, 0)], [], [(0, 1, 2, 3)])
ground.data.materials.append(mat("Ground", (0.09, 0.09, 0.1), 0.8))
scene.collection.objects.link(ground)

orange = mat("Paint", (0.9, 0.32, 0.05), 0.35)
dark = mat("Dark", (0.03, 0.03, 0.035), 0.6)
steel = mat("Steel", (0.7, 0.7, 0.72), 0.25, 1.0)

rig = bpy.data.objects.new("Rig", None)
scene.collection.objects.link(rig)
body = cube("Body", (3.2, 1.5, 0.7), (0, 0, 1.0), orange, rig)
cab = cube("Cab", (1.0, 1.4, 0.8), (1.05, 0, 1.75), orange, rig)
bed = cube("Bed", (1.9, 1.4, 0.12), (-0.55, 0, 1.41), dark, rig, 0.02)
for i, x in enumerate((-1.1, 0, 1.1)):
    for y in (-0.95, 0.95):
        w = bpy.data.objects.new(f"Wheel{i}{y}", bpy.data.meshes.new("W"))
        scene.collection.objects.link(w)
        import bmesh
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=32, radius1=0.46, radius2=0.46, depth=0.32)
        bm.to_mesh(w.data)
        bm.free()
        w.rotation_euler.x = math.pi / 2
        w.location = (x, y * 0.92, 0.46)
        w.data.materials.append(dark)
        w.parent = rig

# Bumpy drive that loops: surge, bounce and pitch.
for f in range(1, N + 2):
    t = (f - 1) / N
    rig.location = (0.35 * math.sin(2 * math.pi * t), 0, 0.06 * abs(math.sin(4 * math.pi * t)))
    rig.rotation_euler = (0.03 * math.sin(6 * math.pi * t), 0.05 * math.sin(2 * math.pi * t + 1.0), 0)
    rig.keyframe_insert("location", frame=f)
    rig.keyframe_insert("rotation_euler", frame=f)


def rod(name, length, radius, loc, parent, material):
    ob = bpy.data.objects.new(name, bpy.data.meshes.new(name))
    scene.collection.objects.link(ob)
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=12, radius1=radius, radius2=radius * 0.8, depth=length)
    bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, length / 2))
    bm.to_mesh(ob.data)
    bm.free()
    ob.location = loc
    ob.parent = parent
    ob.data.materials.append(material)
    return ob


links = []
parent = rig
for i in range(5):
    link = rod(f"Antenna{i}", 0.38, 0.028 - i * 0.004, (-1.3, 0.55, 1.47) if i == 0 else (0, 0, 0.38), parent, steel)
    link.smb.frequency, link.smb.damping, link.smb.strength = 1.8 + i * 0.3, 0.12, 0.9
    links.append(link)
    parent = link

whip = rod("Whip", 1.5, 0.014, (-1.4, -0.55, 1.47), rig, steel)
whip.smb.frequency, whip.smb.damping, whip.smb.strength = 1.0, 0.08, 1.0
flag = cube("Flag", (0.5, 0.02, 0.32), (-0.26, 0, 1.32), mat("Flag", (0.95, 0.85, 0.2), 0.7), whip, 0.0)

sel = links + [whip]
with bpy.context.temp_override(selected_objects=sel, active_object=sel[0]):
    bpy.ops.secondary_motion.bake()

cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
scene.collection.objects.link(cam)
cam.location = (7.5, -9.0, 3.4)
cam.data.lens = 50
tgt = bpy.data.objects.new("Tgt", None)
scene.collection.objects.link(tgt)
tgt.location = (-0.2, 0, 1.5)
c = cam.constraints.new("TRACK_TO")
c.target = tgt
scene.camera = cam

sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
sun.data.energy = 4.0
sun.data.angle = 0.1
sun.rotation_euler = (math.radians(50), 0, math.radians(30))
scene.collection.objects.link(sun)
rim = bpy.data.objects.new("Rim", bpy.data.lights.new("Rim", "AREA"))
rim.data.energy, rim.data.size = 900, 4
rim.location = (-5, 4, 4)
rim.rotation_euler = (math.radians(-60), 0, math.radians(-130))
scene.collection.objects.link(rim)

for f in range(1, N + 1):
    scene.frame_set(f)
    scene.render.filepath = os.path.join(OUT, f"f_{f:03d}.png")
    bpy.ops.render.render(write_still=True)
print("DONE", OUT)
