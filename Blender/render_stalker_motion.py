"""Blender proof of both new actions on the original 57-bone rig, at 30 fps."""
import os
import sys
from pathlib import Path
import bpy

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'Blender'))
from build_monster import add_area_light, add_camera, get_principled, setup_world

bpy.ops.wm.open_mainfile(filepath=str(ROOT / "Blender/EchoOfFloor_Stalker.blend"))
scene = bpy.context.scene
col = scene.collection
rig = bpy.data.objects['BlindStalker_Rig']
rig.animation_data.action = None
rig.animation_data.use_nla = True
for tr in rig.animation_data.nla_tracks:
    tr.mute = True
track = rig.animation_data.nla_tracks.new()
for name, start in (('Listen_Triangulate', 1), ('Track_Low', 67)):
    strip = track.strips.new(name, start, bpy.data.actions[name])
    strip.extrapolation = 'NOTHING'
    strip.use_auto_blend = False

# Both clips are in place for NavMesh. Advance the tracking shot at its planted foot speed.
traveller = bpy.data.objects.new("Tracking dolly", None)
col.objects.link(traveller)
rig.parent = traveller
traveller.driver_add("location", 1).driver.expression = "-max(0,frame-67)*4.16/42"

def finish(name, base, rough, metal, glow=0):
    material = bpy.data.materials.new(name)
    bsdf = get_principled(material)
    bsdf.inputs["Base Color"].default_value = (*base, 1)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    bsdf.inputs["Emission Color"].default_value = (*base, 1)
    bsdf.inputs["Emission Strength"].default_value = glow
    return material

def block(position, size, material):
    bpy.ops.mesh.primitive_cube_add(size=1, location=position)
    obj = bpy.context.object
    obj.dimensions = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(material)
    bevel = obj.modifiers.new("Rolled steel", "BEVEL")
    bevel.width, bevel.segments = 0.009, 2

steel = finish("Cast iron", (0.042,0.064,0.076), 0.31, 0.64)
enamel = finish("Enamel", (0.105,0.145,0.16), 0.44, 0.32)
strip = finish("Tube", (0.21,0.79,1.0), 0.28, 0.12, 4)
warning = finish("Emergency", (0.95,0.053,0.016), 0.3, 0.1, 3)
for i in range(-9,10):
    block((0,i,-0.072), (5,0.985,0.14), steel)
    for side in (-1,1):
        block((2.48*side,i,1.62), (0.11,0.986,3.24), enamel)
        block((2.34*side,i,0.34), (0.20,0.98,0.63), steel)
        if i%2==0:
            block((2.27*side,i,1.67), (0.21,0.175,3.32), steel)
            block((2.155*side,i,1.77), (0.025,0.06,1.6), warning if side == 1 else strip)
            block((0,i,3.26), (4.7,0.17,0.15), steel)
            block((0,i,3.17), (1.4,0.11,0.045), strip)
    block((0,i,3.48), (5,0.99,0.20), steel)
block((0,10,1.55), (5,0.2,3.6), enamel)
setup_world((0.028,0.042,0.057),0.31)
for idx in range(-2,4):
    add_area_light(col, "Overhead", (0,idx*2,3.1), (0,idx*2,0), (0.26,0.66,0.87), 38, 1.3)
for loc, target, tint, energy, size in [
    ((-1.28,0.95,2.5), (0,-0.23,1.8), (0.12,0.81,1), 255,1.3),
    ((1.73,0.4,2.2), (0,-0.32,1.6), (1,0.085,0.038),185,1.0),
    ((-0.85,-2.4,2.47), (0,-0.2,1.85), (0.63,0.80,1),33,1.2)]:
    add_area_light(col, "Tracking light", loc, target, tint, energy, size).parent = traveller
portrait = add_camera(col, "Dish", (-0.82,-3.15,1.97), (0,-0.32,1.82), lens=37)
chase = add_camera(col, "Pursuit", (1.84,-4.20,0.95), (0,-0.28,1.22), lens=30)
chase.parent = traveller
scene.camera = portrait
scene.timeline_markers.clear()
scene.timeline_markers.new('Listen',frame=1).camera = portrait
scene.timeline_markers.new('Track',frame=67).camera = chase
scene.render.engine = 'BLENDER_EEVEE'
scene.eevee.taa_render_samples = 8
scene.render.fps = 30
scene.view_settings.view_transform = 'AgX'
scene.view_settings.look = 'AgX - Medium High Contrast'
scene.render.resolution_x = 960
scene.render.resolution_y = 540
scene.render.resolution_percentage = 100
scene.frame_start, scene.frame_end = 1,108
scene.render.image_settings.file_format = "PNG"
scene.render.filepath = str(ROOT / 'Build/Motion/frame_')
if os.environ.get("EOF_PREVIEW"):
    for frame in (14, 84):
        scene.frame_set(frame)
        bpy.ops.render.render(write_still=True)
        bpy.data.images['Render Result'].save_render(str(ROOT / f"Build/Motion/test_{frame}.png"))
else:
    bpy.ops.render.render(animation=True)
