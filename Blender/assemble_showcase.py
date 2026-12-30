"""
Echo of Floor: Protocol B4 — Master Scene Assembler & Showcase Renderer
Blender 5.3.1 headless script.

Opens EchoOfFloor_Map.blend, appends all 17 props (preserving full child hierarchies
& rich PBR materials) from EchoOfFloor_Props.blend, places every prop at its exact
MapLayoutSpec.json anchor, appends rigged BlindStalker ("Слухач") from
EchoOfFloor_Stalker.blend, saves EchoOfFloor_CompleteScene.blend, and renders 3
1280x720 showcase PNGs to both the worker artifact dir and /home/honey/EchoOfFloor/Renders/.
"""

import json
import math
import os
import re
import sys

import bpy
from mathutils import Vector

PROJECT_ROOT = "/home/honey/EchoOfFloor"
MAP_BLEND = os.path.join(PROJECT_ROOT, "Blender", "EchoOfFloor_Map.blend")
PROPS_BLEND = os.path.join(PROJECT_ROOT, "Blender", "EchoOfFloor_Props.blend")
STALKER_BLEND = os.path.join(PROJECT_ROOT, "Blender", "EchoOfFloor_Stalker.blend")
COMPLETE_BLEND = os.path.join(PROJECT_ROOT, "Blender", "EchoOfFloor_CompleteScene.blend")
SPEC_JSON = os.path.join(PROJECT_ROOT, "Assets", "Data", "MapLayoutSpec.json")

RENDERS_DIR = os.path.join(PROJECT_ROOT, "Renders")
ARTIFACT_DIR = os.path.join(PROJECT_ROOT, "Build", "BlenderProofs")

os.makedirs(RENDERS_DIR, exist_ok=True)
os.makedirs(ARTIFACT_DIR, exist_ok=True)


def get_bsdf(mat):
    for node in mat.node_tree.nodes:
        if node.type == "BSDF_PRINCIPLED":
            return node
    return None


def configure_render(scene, samples=32, width=1280, height=720, force_cycles=False):
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.view_settings.view_transform = "AgX" if "AgX" in [i.identifier for i in scene.view_settings.bl_rna.properties["view_transform"].enum_items] else "Filmic"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast" if "AgX" in scene.view_settings.view_transform else "High Contrast"
    except Exception:
        pass
    scene.view_settings.exposure = 0.0

    if force_cycles:
        try:
            scene.render.engine = "CYCLES"
            scene.cycles.device = "CPU"
            scene.cycles.samples = samples
            scene.cycles.use_denoising = True
            return "CYCLES"
        except Exception:
            pass

    try:
        scene.render.engine = "BLENDER_EEVEE"
        scene.eevee.taa_render_samples = samples
        return "BLENDER_EEVEE"
    except Exception:
        try:
            scene.render.engine = "CYCLES"
            scene.cycles.device = "CPU"
            scene.cycles.samples = samples
            scene.cycles.use_denoising = True
            return "CYCLES"
        except Exception:
            scene.render.engine = "BLENDER_WORKBENCH"
            return "BLENDER_WORKBENCH"


def set_world_color(scene, color=(0.0, 0.0, 0.0), strength=1.0):
    if scene.world is None:
        world = bpy.data.worlds.new("World")
        scene.world = world
    else:
        world = scene.world
    world.use_nodes = True
    nt = world.node_tree
    bg = next((n for n in nt.nodes if n.type == "BACKGROUND"), None)
    if bg is None:
        bg = nt.nodes.new("ShaderNodeBackground")
        out = next((n for n in nt.nodes if n.type == "OUTPUT_WORLD"), None)
        if out is None:
            out = nt.nodes.new("ShaderNodeOutputWorld")
        nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    bg.inputs["Color"].default_value = (color[0], color[1], color[2], 1.0)
    bg.inputs["Strength"].default_value = strength


def look_at_camera(name, loc, target, lens=28.0, collection=None):
    cam_data = bpy.data.cameras.new(name)
    cam_data.lens = lens
    cam_data.clip_start = 0.05
    cam_data.clip_end = 250.0
    cam_obj = bpy.data.objects.new(name, cam_data)
    cam_obj.location = Vector(loc)
    direction = Vector(target) - cam_obj.location
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    (collection or bpy.context.scene.collection).objects.link(cam_obj)
    return cam_obj


def add_light(name, ltype, loc, color, energy, radius=0.4, size=1.5, target=None, collection=None):
    ld = bpy.data.lights.new(name, type=ltype)
    ld.color = color
    ld.energy = energy
    if ltype == "POINT":
        ld.shadow_soft_size = radius
    elif ltype == "AREA":
        ld.size = size
    elif ltype == "SPOT":
        ld.shadow_soft_size = radius
        ld.spot_size = math.radians(65.0)
        ld.spot_blend = 0.45
    lo = bpy.data.objects.new(name, ld)
    lo.location = Vector(loc)
    if target is not None:
        direction = Vector(target) - lo.location
        lo.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    (collection or bpy.context.scene.collection).objects.link(lo)
    return lo


def clear_collection_objects(coll):
    for obj in list(coll.objects):
        bpy.data.objects.remove(obj, do_unlink=True)


def make_collection(name, parent=None):
    coll = bpy.data.collections.get(name)
    if coll is None:
        coll = bpy.data.collections.new(name)
        if parent is None:
            bpy.context.scene.collection.children.link(coll)
        else:
            parent.children.link(coll)
    return coll


def load_prop_templates():
    """Append all prop roots and their child hierarchies from EchoOfFloor_Props.blend."""
    with bpy.data.libraries.load(PROPS_BLEND, link=False) as (data_from, data_to):
        want = [n for n in data_from.objects if n.startswith("Prop_") or n in {
            "DoorLeft", "DoorRight", "DoorPivot", "LockerDoor",
            "LeverPivot", "LeverHandle", "IndicatorLED", "PulseRingLED", "ChargeNeedle", "Phosphor"
        }]
        data_to.objects = want

    # Organize appended objects into templates dict keyed by root Prop_* name
    roots = {}
    children_map = {}
    for obj in data_to.objects:
        if obj is None:
            continue
        if obj.parent is None and obj.name.startswith("Prop_"):
            roots[obj.name] = obj
        else:
            parent_name = obj.parent.name if obj.parent else None
            if parent_name:
                children_map.setdefault(parent_name, []).append(obj)

    return roots, children_map


def instance_hierarchy(root_obj, children_map, name_prefix, loc, rot_z_deg, target_coll):
    """Deep-copy object hierarchy sharing mesh datablocks for low RAM & fast scene load."""
    def clone_rec(src, parent_clone=None, is_root=False):
        dup = src.copy()
        dup.name = name_prefix if is_root else f"{name_prefix}__{src.name}"
        target_coll.objects.link(dup)
        if is_root:
            dup.parent = None
            dup.location = Vector(loc)
            dup.rotation_euler = (0.0, 0.0, math.radians(rot_z_deg))
            dup.scale = (1.0, 1.0, 1.0)
        elif parent_clone is not None:
            dup.parent = parent_clone
            dup.matrix_parent_inverse = src.matrix_parent_inverse.copy()
            dup.location = src.location.copy()
            dup.rotation_euler = src.rotation_euler.copy()
            dup.scale = src.scale.copy()

        for ch in children_map.get(src.name, []):
            clone_rec(ch, dup, False)
        return dup

    return clone_rec(root_obj, None, True)


def resolve_prop_key(anchor_name):
    if anchor_name.startswith("Anchor_Breaker_"):
        return "Prop_BreakerBox"
    if anchor_name.startswith("Anchor_Locker_"):
        return "Prop_HidingLocker"
    if anchor_name == "Anchor_Elevator":
        return "Prop_ElevatorDoors"
    if anchor_name.startswith("Anchor_Prop_"):
        base = anchor_name[len("Anchor_Prop_"):]
        base = re.sub(r"_\d+$", "", base)
        return f"Prop_{base}"
    return None


def append_stalker(target_coll):
    with bpy.data.libraries.load(STALKER_BLEND, link=False) as (data_from, data_to):
        data_to.objects = [n for n in data_from.objects if n in ("BlindStalker_Rig", "BlindStalker_Mesh")]
        data_to.actions = list(data_from.actions)

    rig = None
    mesh = None
    for obj in data_to.objects:
        if obj is None:
            continue
        target_coll.objects.link(obj)
        if obj.name == "BlindStalker_Rig":
            rig = obj
        elif obj.name == "BlindStalker_Mesh":
            mesh = obj

    actions = {a.name: a for a in data_to.actions if a is not None}
    return rig, mesh, actions


def apply_action_frame(rig, action, frame):
    if rig is None or action is None:
        return
    if rig.animation_data is None:
        rig.animation_data_create()
    # Disable NLA temporarily so direct action controls exact pose cleanly
    old_nla_use = rig.animation_data.use_nla
    rig.animation_data.use_nla = False
    rig.animation_data.action = action
    if hasattr(action, "slots") and len(action.slots) > 0:
        try:
            rig.animation_data.action_slot = action.slots[0]
        except Exception:
            pass
    bpy.context.scene.frame_set(int(frame))
    bpy.context.view_layer.update()
    rig.animation_data.use_nla = old_nla_use


def save_and_copy_render(scene, filename):
    art_path = os.path.join(ARTIFACT_DIR, filename)
    ren_path = os.path.join(RENDERS_DIR, filename)
    scene.render.filepath = art_path
    bpy.ops.render.render(write_still=True)
    with open(art_path, "rb") as src, open(ren_path, "wb") as dst:
        dst.write(src.read())
    size_kb = os.path.getsize(ren_path) / 1024.0
    print(f"[Render] Saved {filename} ({size_kb:.1f} KB) -> Renders/ & artifact dir")
    return art_path


def create_sonar_shader_material(name, cyan_origin, cyan_radius, red_origin, red_radius, is_monster=False, is_water=False):
    """Procedural Blender shader replicating SonarURP.shader for the signature corridor preview."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.004, 0.008, 0.015, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.08 if is_water else 0.45
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.9 if is_water else 0.35
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = nt.nodes.new("ShaderNodeNewGeometry")

    # Helper to build radial wave ring + trailing grid factor
    def wave_group(origin, radius, width, color_rgb, strength, grid_scale=2.0, grid_amount=0.85):
        vec_sub = nt.nodes.new("ShaderNodeVectorMath")
        vec_sub.operation = "DISTANCE"
        vec_sub.inputs[1].default_value = origin
        nt.links.new(geom.outputs["Position"], vec_sub.inputs[0])

        # diff = radius - dist (positive behind the leading edge, negative ahead)
        sub = nt.nodes.new("ShaderNodeMath")
        sub.operation = "SUBTRACT"
        sub.inputs[0].default_value = radius
        nt.links.new(vec_sub.outputs["Value"], sub.inputs[1])

        # Leading edge gaussian-ish pulse: 1 - abs(dist - radius) / 0.42
        abs_d = nt.nodes.new("ShaderNodeMath")
        abs_d.operation = "ABSOLUTE"
        nt.links.new(sub.outputs["Value"], abs_d.inputs[0])

        lead_map = nt.nodes.new("ShaderNodeMapRange")
        lead_map.clamp = True
        lead_map.inputs["From Min"].default_value = 0.0
        lead_map.inputs["From Max"].default_value = 0.55
        lead_map.inputs["To Min"].default_value = 1.0
        lead_map.inputs["To Max"].default_value = 0.0
        nt.links.new(abs_d.outputs["Value"], lead_map.inputs["Value"])

        lead_pow = nt.nodes.new("ShaderNodeMath")
        lead_pow.operation = "POWER"
        lead_pow.inputs[1].default_value = 2.4
        nt.links.new(lead_map.outputs["Result"], lead_pow.inputs[0])

        # Trailing wake mask: 1 just behind edge (diff in [0, width]), fading to 0
        trail_mask = nt.nodes.new("ShaderNodeMapRange")
        trail_mask.clamp = True
        trail_mask.inputs["From Min"].default_value = width
        trail_mask.inputs["From Max"].default_value = 0.0
        trail_mask.inputs["To Min"].default_value = 0.0
        trail_mask.inputs["To Max"].default_value = 1.0
        nt.links.new(sub.outputs["Value"], trail_mask.inputs["Value"])

        # Hard zero ahead of wave (diff < -0.15)
        front_cut = nt.nodes.new("ShaderNodeMath")
        front_cut.operation = "GREATER_THAN"
        front_cut.inputs[1].default_value = -0.12
        nt.links.new(sub.outputs["Value"], front_cut.inputs[0])

        trail_valid = nt.nodes.new("ShaderNodeMath")
        trail_valid.operation = "MULTIPLY"
        nt.links.new(trail_mask.outputs["Result"], trail_valid.inputs[0])
        nt.links.new(front_cut.outputs["Value"], trail_valid.inputs[1])

        # World-space 3D scan grid (X, Y, Z thin lines)
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(geom.outputs["Position"], sep.inputs["Vector"])

        def axis_line(sock):
            mul = nt.nodes.new("ShaderNodeMath")
            mul.operation = "MULTIPLY"
            mul.inputs[1].default_value = grid_scale
            nt.links.new(sock, mul.inputs[0])
            frac = nt.nodes.new("ShaderNodeMath")
            frac.operation = "FRACT"
            nt.links.new(mul.outputs["Value"], frac.inputs[0])
            mr = nt.nodes.new("ShaderNodeMapRange")
            mr.clamp = True
            mr.inputs["From Min"].default_value = 0.0
            mr.inputs["From Max"].default_value = 0.08
            mr.inputs["To Min"].default_value = 1.0
            mr.inputs["To Max"].default_value = 0.0
            nt.links.new(frac.outputs["Value"], mr.inputs["Value"])
            return mr.outputs["Result"]

        gx = axis_line(sep.outputs["X"])
        gy = axis_line(sep.outputs["Y"])
        gz = axis_line(sep.outputs["Z"])
        g_xy = nt.nodes.new("ShaderNodeMath")
        g_xy.operation = "MAXIMUM"
        nt.links.new(gx, g_xy.inputs[0])
        nt.links.new(gy, g_xy.inputs[1])
        g_all = nt.nodes.new("ShaderNodeMath")
        g_all.operation = "MAXIMUM"
        nt.links.new(g_xy.outputs["Value"], g_all.inputs[0])
        nt.links.new(gz, g_all.inputs[1])

        # Subtle base fill + crisp grid inside trail
        grid_mul = nt.nodes.new("ShaderNodeMath")
        grid_mul.operation = "MULTIPLY"
        grid_mul.inputs[1].default_value = grid_amount
        nt.links.new(g_all.outputs["Value"], grid_mul.inputs[0])

        trail_pattern = nt.nodes.new("ShaderNodeMath")
        trail_pattern.operation = "ADD"
        trail_pattern.inputs[1].default_value = 0.035
        nt.links.new(grid_mul.outputs["Value"], trail_pattern.inputs[0])

        trail_lit = nt.nodes.new("ShaderNodeMath")
        trail_lit.operation = "MULTIPLY"
        nt.links.new(trail_valid.outputs["Value"], trail_lit.inputs[0])
        nt.links.new(trail_pattern.outputs["Value"], trail_lit.inputs[1])

        # Combine leading edge (razor sharp bright ring!) + subtle dark-grid trail
        lead_boost = nt.nodes.new("ShaderNodeMath")
        lead_boost.operation = "MULTIPLY"
        lead_boost.inputs[1].default_value = 3.8
        nt.links.new(lead_pow.outputs["Value"], lead_boost.inputs[0])

        total_fac = nt.nodes.new("ShaderNodeMath")
        total_fac.operation = "ADD"
        nt.links.new(lead_boost.outputs["Value"], total_fac.inputs[0])
        nt.links.new(trail_lit.outputs["Value"], total_fac.inputs[1])

        scaled = nt.nodes.new("ShaderNodeMath")
        scaled.operation = "MULTIPLY"
        scaled.inputs[1].default_value = strength
        nt.links.new(total_fac.outputs["Value"], scaled.inputs[0])

        col_mul = nt.nodes.new("ShaderNodeVectorMath")
        col_mul.operation = "SCALE"
        col_mul.inputs[0].default_value = color_rgb
        nt.links.new(scaled.outputs["Value"], col_mul.inputs["Scale"])
        return col_mul.outputs["Vector"]

    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.35

    cyan_out = wave_group(cyan_origin, cyan_radius, 8.8, (0.08, 0.88, 1.0), 1.65 if not is_water else 1.25, grid_scale=2.0, grid_amount=0.82)
    red_out = wave_group(red_origin, red_radius, 5.2, (1.0, 0.10, 0.15), 2.1, grid_scale=2.5, grid_amount=0.65)

    # Secondary farther faint cyan echo ring right around the player's feet
    cyan_near = wave_group((-8.6, -1.0, 0.25), 5.2, 3.6, (0.08, 0.92, 1.0), 1.15, grid_scale=2.0, grid_amount=0.65)

    add1 = nt.nodes.new("ShaderNodeVectorMath")
    add1.operation = "ADD"
    nt.links.new(cyan_out, add1.inputs[0])
    nt.links.new(red_out, add1.inputs[1])

    add2 = nt.nodes.new("ShaderNodeVectorMath")
    add2.operation = "ADD"
    nt.links.new(add1.outputs["Vector"], add2.inputs[0])
    nt.links.new(cyan_near, add2.inputs[1])

    # Fresnel edge rim so pipes, grates, arches, and props gleam against black
    fres_pow = nt.nodes.new("ShaderNodeMath")
    fres_pow.operation = "POWER"
    fres_pow.inputs[1].default_value = 2.6
    nt.links.new(lw.outputs["Facing"], fres_pow.inputs[0])

    if is_monster:
        # Ominous glowing crimson silhouette rim + inner pulse
        rim_vec = nt.nodes.new("ShaderNodeVectorMath")
        rim_vec.operation = "SCALE"
        rim_vec.inputs[0].default_value = (1.0, 0.08, 0.12)
        rim_scale = nt.nodes.new("ShaderNodeMath")
        rim_scale.operation = "MULTIPLY"
        rim_scale.inputs[1].default_value = 4.6
        nt.links.new(fres_pow.outputs["Value"], rim_scale.inputs[0])
        nt.links.new(rim_scale.outputs["Value"], rim_vec.inputs["Scale"])

        add_m = nt.nodes.new("ShaderNodeVectorMath")
        add_m.operation = "ADD"
        nt.links.new(add2.outputs["Vector"], add_m.inputs[0])
        nt.links.new(rim_vec.outputs["Vector"], add_m.inputs[1])
        final_col = add_m.outputs["Vector"]
        bsdf.inputs["Base Color"].default_value = (0.04, 0.005, 0.008, 1.0)
    else:
        rim_vec = nt.nodes.new("ShaderNodeVectorMath")
        rim_vec.operation = "SCALE"
        rim_vec.inputs[0].default_value = (0.07, 0.52, 0.72)
        rim_scale = nt.nodes.new("ShaderNodeMath")
        rim_scale.operation = "MULTIPLY"
        rim_scale.inputs[1].default_value = 0.52 if is_water else 0.24
        nt.links.new(fres_pow.outputs["Value"], rim_scale.inputs[0])
        nt.links.new(rim_scale.outputs["Value"], rim_vec.inputs["Scale"])

        add_r = nt.nodes.new("ShaderNodeVectorMath")
        add_r.operation = "ADD"
        nt.links.new(add2.outputs["Vector"], add_r.inputs[0])
        nt.links.new(rim_vec.outputs["Vector"], add_r.inputs[1])
        final_col = add_r.outputs["Vector"]

    if "Emission Color" in bsdf.inputs:
        nt.links.new(final_col, bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = 1.0
    elif "Emission" in bsdf.inputs:
        nt.links.new(final_col, bsdf.inputs["Emission"])

    return mat


def main():
    print("=== Echo of Floor: Master Scene Assembly ===")
    with open(SPEC_JSON, "r", encoding="utf-8") as f:
        spec = json.load(f)

    # 1. Open master Floor B4 map
    bpy.ops.wm.open_mainfile(filepath=MAP_BLEND)
    scene = bpy.context.scene

    # Hide colliders & duplicate trigger planes from renders (keep in file)
    coll_colliders = bpy.data.collections.get("FloorB4_Colliders")
    if coll_colliders:
        coll_colliders.hide_render = True
        coll_colliders.hide_viewport = True
    coll_wzones = bpy.data.collections.get("FloorB4_WaterZones")
    if coll_wzones:
        coll_wzones.hide_render = True

    props_coll = make_collection("Populated_Props")
    monster_coll = make_collection("Creature_BlindStalker")
    lights_coll = make_collection("Showcase_Lights")

    # 2. Append & place ALL props at exact MapLayoutSpec.json anchors
    prop_roots, children_map = load_prop_templates()
    placed_count = 0
    missing_props = []

    for anchor in spec.get("anchors", []):
        aname = anchor["name"]
        prop_key = resolve_prop_key(aname)
        if not prop_key:
            continue
        root_tpl = prop_roots.get(prop_key)
        if root_tpl is None:
            missing_props.append((aname, prop_key))
            continue

        pos = anchor["blender_pos"]
        rot_z = anchor.get("rot_z_deg", 0.0)
        instance_hierarchy(root_tpl, children_map, aname.replace("Anchor_", "Placed_"), pos, rot_z, props_coll)
        placed_count += 1

    # Unity and the Blender master share one survey for the suspended fixtures.
    with open(os.path.join(PROJECT_ROOT, "Assets/Data/StripLayout.json"), encoding="utf-8") as source:
        for index, lamp in enumerate(json.load(source)["lamps"], 1):
            instance_hierarchy(prop_roots["Prop_StripLight"], children_map, f"Strip_{index:02d}",
                               (-lamp["x"], -lamp["z"], 3.04), -lamp["yaw"], props_coll)
            placed_count += 1

    # Remove unplaced appended template objects from memory so blend stays clean
    for obj in list(prop_roots.values()):
        if obj.name not in [o.name for o in props_coll.objects]:
            bpy.data.objects.remove(obj, do_unlink=True)
    for plist in children_map.values():
        for obj in plist:
            if obj.name not in [o.name for o in props_coll.objects]:
                bpy.data.objects.remove(obj, do_unlink=True)

    print(f"[Assembly] Placed {placed_count} prop instances across Floor B4 (missing: {len(missing_props)})")
    if missing_props:
        print("[Assembly] Missing prop templates:", missing_props)

    # 3. Append BlindStalker ("Слухач") and place in Main Spine Corridor facing player (-X)
    rig, monster_mesh, actions = append_stalker(monster_coll)
    print(f"[Assembly] Appended BlindStalker with actions: {sorted(actions.keys())}")
    if rig is not None:
        rig.location = Vector((3.2, -1.0, 0.0))
        rig.rotation_euler = (0.0, 0.0, math.radians(-90.0))  # local -Y -> world -X (stalking toward camera!)
        if "Walk_Stalk" in actions:
            apply_action_frame(rig, actions["Walk_Stalk"], 18)

    bpy.ops.import_scene.fbx(filepath=os.path.join(PROJECT_ROOT, "Assets/Models/Map/FloorB4_Signs.fbx"))
    for key, rgb in {"Enamel": (0.012, 0.018, 0.023), "Power": (1, 0.47, 0.03),
                     "Letter": (0.75, 0.84, 0.89), "Index": (0.25, 0.65, 0.83)}.items():
        material = bpy.data.materials.get("Way_" + key)
        if material:
            material.diffuse_color = (*rgb, 1)
            shader = get_bsdf(material)
            if shader:
                shader.inputs["Base Color"].default_value = (*rgb, 1)
    scene.render.fps = 30
    # 4. Save clean populated master blend BEFORE render-only lighting/shader overrides
    bpy.ops.wm.save_as_mainfile(filepath=COMPLETE_BLEND)
    blend_mb = os.path.getsize(COMPLETE_BLEND) / (1024 * 1024)
    print(f"[Assembly] Saved {COMPLETE_BLEND} ({blend_mb:.2f} MB)")

    if os.environ.get("EOF_SKIP_PROOFS"):
        return
    engine = configure_render(scene, samples=32)
    print(f"[Render] Using engine: {engine}")

    # =========================================================================
    # RENDER 1: final_overview_populated.png (Cutaway isometric, all 9 rooms)
    # =========================================================================
    ceil_coll = bpy.data.collections.get("Ceiling_System")
    if ceil_coll:
        ceil_coll.hide_render = True

    set_world_color(scene, (0.02, 0.025, 0.035), 1.0)
    clear_collection_objects(lights_coll)

    # Atmospheric overhead fill + distinct room accent pools across ALL 22 rooms (78m x 62m)
    add_light("Ov_Key", "AREA", (-6.0, -10.0, 48.0), (0.76, 0.86, 1.0), 195000.0, size=48.0, target=(0.0, 0.0, 0.0), collection=lights_coll)
    add_light("Ov_Lobby", "POINT", (-16.0, -12.0, 4.8), (0.45, 0.88, 1.0), 1800.0, radius=1.2, collection=lights_coll)
    add_light("Ov_Security", "POINT", (-8.0, -11.0, 4.5), (1.0, 0.72, 0.36), 1400.0, radius=1.0, collection=lights_coll)
    add_light("Ov_Atrium", "POINT", (0.5, -9.0, 5.2), (0.75, 0.88, 1.0), 1900.0, radius=1.4, collection=lights_coll)
    add_light("Ov_SpineW", "POINT", (-6.0, -1.0, 4.8), (0.28, 0.85, 1.0), 2200.0, radius=1.2, collection=lights_coll)
    add_light("Ov_SpineE", "POINT", (4.5, -1.0, 4.8), (1.0, 0.25, 0.22), 2000.0, radius=1.2, collection=lights_coll)
    add_light("Ov_Gen", "POINT", (-16.0, 8.0, 5.0), (1.0, 0.65, 0.28), 2400.0, radius=1.2, collection=lights_coll)
    add_light("Ov_Anechoic", "POINT", (-2.0, 10.0, 5.0), (0.65, 0.78, 1.0), 2200.0, radius=1.4, collection=lights_coll)
    add_light("Ov_Contain", "POINT", (14.0, 10.5, 5.2), (1.0, 0.16, 0.18), 3400.0, radius=1.2, collection=lights_coll)
    add_light("Ov_Server", "POINT", (16.5, -3.5, 4.8), (0.25, 0.78, 1.0), 1800.0, radius=1.0, collection=lights_coll)
    add_light("Ov_Tunnel", "POINT", (12.0, -12.5, 4.6), (0.22, 0.90, 0.78), 2000.0, radius=1.2, collection=lights_coll)
    add_light("Ov_NorthDecon", "POINT", (0.0, 20.0, 5.0), (0.18, 0.82, 1.0), 3200.0, radius=1.4, collection=lights_coll)
    add_light("Ov_Cryo", "POINT", (-26.0, 25.0, 5.2), (0.25, 0.72, 1.0), 2800.0, radius=1.4, collection=lights_coll)
    add_light("Ov_Substation", "POINT", (24.0, 25.0, 5.2), (1.0, 0.68, 0.22), 2800.0, radius=1.4, collection=lights_coll)
    add_light("Ov_Medical", "POINT", (-31.0, 12.0, 5.2), (0.78, 0.92, 1.0), 2600.0, radius=1.4, collection=lights_coll)
    add_light("Ov_Barracks", "POINT", (-31.0, -8.0, 5.2), (1.0, 0.74, 0.42), 2600.0, radius=1.4, collection=lights_coll)
    add_light("Ov_DeepSump", "POINT", (32.0, 2.0, 5.2), (0.20, 0.92, 0.66), 3400.0, radius=1.6, collection=lights_coll)
    add_light("Ov_SouthArchive", "POINT", (0.0, -24.5, 5.2), (0.30, 0.76, 1.0), 2800.0, radius=1.4, collection=lights_coll)
    add_light("Ov_WestCargo", "POINT", (-28.0, -24.5, 5.2), (1.0, 0.66, 0.28), 2600.0, radius=1.4, collection=lights_coll)

    cam1 = look_at_camera("Cam_Overview", (-6.0, -58.0, 62.0), (0.0, -1.0, 0.0), lens=32.0, collection=lights_coll)
    scene.camera = cam1
    save_and_copy_render(scene, "final_overview_populated.png")

    # =========================================================================
    # RENDER 2: final_containment_bay.png (Rich PBR moody crimson horror shot)
    # =========================================================================
    if ceil_coll:
        ceil_coll.hide_render = False

    set_world_color(scene, (0.002, 0.002, 0.004), 1.0)
    clear_collection_objects(lights_coll)

    # Pose BlindStalker emerging from shattered ContainmentPod_Broken in Scream_Alert!
    if rig is not None:
        rig.location = Vector((14.0, 10.45, 0.0))
        rig.rotation_euler = (0.0, 0.0, math.radians(-16.0))  # angled slightly toward camera
        if "Scream_Alert" in actions:
            apply_action_frame(rig, actions["Scream_Alert"], 22)

    add_light("CB_PodCore", "POINT", (14.0, 12.15, 1.65), (1.0, 0.08, 0.10), 420.0, radius=0.45, collection=lights_coll)
    add_light("CB_PodFloorGlow", "POINT", (14.0, 11.4, 0.35), (1.0, 0.12, 0.08), 110.0, radius=0.5, collection=lights_coll)
    add_light("CB_EmergencyBack", "SPOT", (14.0, 15.6, 2.75), (1.0, 0.10, 0.12), 850.0, radius=0.25, target=(14.0, 10.5, 1.3), collection=lights_coll)
    add_light("CB_AnechoicRim", "AREA", (8.3, 9.6, 1.85), (0.14, 0.78, 1.0), 190.0, size=2.2, target=(14.0, 10.6, 1.5), collection=lights_coll)
    add_light("CB_FillLow", "POINT", (10.5, 7.2, 1.9), (0.18, 0.38, 0.58), 55.0, radius=0.9, collection=lights_coll)
    add_light("CB_StalkerJawKey", "SPOT", (12.4, 8.2, 2.3), (0.85, 0.94, 1.0), 180.0, radius=0.25, target=(14.0, 10.45, 1.95), collection=lights_coll)
    add_light("CB_PodLeft", "POINT", (10.5, 12.3, 1.4), (0.12, 0.72, 0.95), 95.0, radius=0.4, collection=lights_coll)
    add_light("CB_PodRight", "POINT", (17.5, 12.3, 1.4), (0.12, 0.72, 0.95), 95.0, radius=0.4, collection=lights_coll)

    cam3 = look_at_camera("Cam_Containment", (10.4, 5.7, 1.38), (14.1, 11.4, 1.55), lens=26.0, collection=lights_coll)
    scene.camera = cam3
    save_and_copy_render(scene, "final_containment_bay.png")

    # =========================================================================
    # RENDER 3: final_corridor_sonar_preview.png (Signature Sonar Shader Preview!)
    # =========================================================================
    set_world_color(scene, (0.0, 0.0, 0.0), 1.0)
    clear_collection_objects(lights_coll)

    if rig is not None:
        rig.location = Vector((2.6, -1.0, 0.0))
        rig.rotation_euler = (0.0, 0.0, math.radians(-90.0))  # stalking west toward camera!
        if "Walk_Stalk" in actions:
            apply_action_frame(rig, actions["Walk_Stalk"], 18)

    # Create signature sonar override materials (true pitch-black + razor-sharp waves!)
    mat_sonar_world = create_sonar_shader_material(
        "RenderOnly_SonarWorld",
        cyan_origin=(-8.6, -1.0, 1.25), cyan_radius=10.6,
        red_origin=(2.6, -1.0, 0.15), red_radius=4.1,
        is_monster=False, is_water=False
    )
    mat_sonar_water = create_sonar_shader_material(
        "RenderOnly_SonarWater",
        cyan_origin=(-8.6, -1.0, 1.25), cyan_radius=10.6,
        red_origin=(2.6, -1.0, 0.15), red_radius=4.1,
        is_monster=False, is_water=True
    )
    mat_sonar_monster = create_sonar_shader_material(
        "RenderOnly_SonarMonster",
        cyan_origin=(-8.6, -1.0, 1.25), cyan_radius=10.6,
        red_origin=(2.6, -1.0, 0.15), red_radius=4.1,
        is_monster=True, is_water=False
    )

    # Apply render-only material overrides across all visible meshes
    for obj in bpy.data.objects:
        if obj.type != "MESH" or obj.hide_render:
            continue
        if obj.name == "BlindStalker_Mesh":
            obj.data.materials.clear()
            obj.data.materials.append(mat_sonar_monster)
        elif "Water" in obj.name or "Puddle" in obj.name:
            obj.data.materials.clear()
            obj.data.materials.append(mat_sonar_water)
        else:
            obj.data.materials.clear()
            obj.data.materials.append(mat_sonar_world)

    # Skip specular mirror point lights so the floor stays pure pitch-black + pure sonar rings!
    # (Only a tiny grazing cyan bounce near the puddles for subtle depth)
    add_light("Son_SubtleRim", "AREA", (2.6, -1.0, 2.8), (1.0, 0.08, 0.12), 18.0, size=2.4, target=(2.6, -1.0, 0.5), collection=lights_coll)

    # Subtle Blender compositor bloom/glare (Blender 5.x safe)
    try:
        scene.use_nodes = True
        ct = scene.node_tree
        if ct is not None:
            ct.nodes.clear()
            rl = ct.nodes.new("CompositorNodeRLayers")
            glare = ct.nodes.new("CompositorNodeGlare")
            glare.glare_type = "FOG_GLOW"
            glare.quality = "MEDIUM"
            glare.threshold = 0.75
            glare.mix = -0.2
            comp = ct.nodes.new("CompositorNodeComposite")
            ct.links.new(rl.outputs["Image"], glare.inputs["Image"])
            ct.links.new(glare.outputs["Image"], comp.inputs["Image"])
    except Exception as e:
        print(f"[Render] Compositor glare skipped safely: {e}")

    cam2 = look_at_camera("Cam_CorridorSonar", (-10.6, -1.0, 1.50), (4.8, -1.0, 1.25), lens=24.0, collection=lights_coll)
    scene.camera = cam2
    save_and_copy_render(scene, "final_corridor_sonar_preview.png")

    print("=== Assembly & Showcase Rendering COMPLETE ===")


if __name__ == "__main__":
    main()
