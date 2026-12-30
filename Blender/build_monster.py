"""
Echo of Floor (Эхо Этажа) — «Слухач» (The Blind Acoustic Stalker)
AAA-grade Blender 5.3.1 procedural builder:
  - Detailed eyeless acoustic horror creature (~2.35m hunched, facing -Y, Z=0 floor)
  - 57-bone articulated skeleton (56 deform bones + Root)
  - Region-isolated smooth anatomical weights (0 unweighted, strictly <= 4 influences/vert)
  - Analytical digitigrade leg IK solver for zero-slide grounded footsteps
  - 13 smooth 30fps animation clips with overlapping secondary motion (all pushed to NLA)
  - FBX export verified by re-import + EEVEE showcase & rig/animation proof renders

Run headless:
    /usr/bin/blender --background --python /home/honey/EchoOfFloor/Blender/build_monster.py
"""

import math
import os
import bpy
import bmesh
from mathutils import Vector, Matrix, Euler, Quaternion

try:
    from PIL import Image, ImageDraw
    HAS_PIL = True
except Exception:
    HAS_PIL = False


# =============================================================================
# PATHS & CONSTANTS
# =============================================================================
OUTPUT_BLEND = "/home/honey/EchoOfFloor/Blender/EchoOfFloor_Stalker.blend"
OUTPUT_FBX = "/home/honey/EchoOfFloor/Assets/Models/Creatures/BlindStalker.fbx"
RENDERS_DIR = "/home/honey/EchoOfFloor/Renders"

TURNAROUND_PNG = os.path.join(RENDERS_DIR, "stalker_turnaround.png")
DRAMATIC_PNG = os.path.join(RENDERS_DIR, "stalker_dramatic.png")
SKEL_ANIMS_PNG = os.path.join(RENDERS_DIR, "stalker_skeleton_anims.png")
CUTSCENE_ANIMS_PNG = os.path.join(RENDERS_DIR, "stalker_cutscene_anims.png")

FPS = 30
MAT_SKIN = "Mat_StalkerSkin"
MAT_TENDON = "Mat_StalkerTendon"
MAT_CORE = "Mat_StalkerAcousticCore"
MAT_TEETH = "Mat_StalkerTeeth"
MAT_NAMES = [MAT_SKIN, MAT_TENDON, MAT_CORE, MAT_TEETH]
MAT_IDX = {name: i for i, name in enumerate(MAT_NAMES)}


# Shared anatomical landmarks so mesh AND bones align perfectly!
def get_claw_specs(side):
    """Returns list of 4 dicts for Claw1(thumb)..Claw4(ring/pinky) on side (+1 L, -1 R)."""
    sx = float(side)
    palm_end = Vector((sx * 0.39, -0.25, 0.53))
    specs = [
        # (idx, knuckle_off, finger_dir, finger_len, claw_len, claw_curve, r_base)
        (1, Vector((-sx * 0.042, -0.018, 0.055)), Vector((-sx * 0.38, -0.58, -0.72)), 0.095, 0.108, Vector(( sx * 0.45, 0.28, 0.20)), 0.015),
        (2, Vector((-sx * 0.038, -0.025, 0.005)), Vector((-sx * 0.16, -0.38, -0.91)), 0.145, 0.158, Vector(( sx * 0.30, 0.65, 0.10)), 0.016),
        (3, Vector(( 0.000,      -0.026, 0.000)), Vector(( sx * 0.02, -0.34, -0.94)), 0.165, 0.178, Vector(( sx * 0.08, 0.72, 0.10)), 0.017),
        (4, Vector(( sx * 0.040, -0.016, 0.006)), Vector(( sx * 0.24, -0.28, -0.93)), 0.140, 0.150, Vector((-sx * 0.26, 0.62, 0.10)), 0.015),
    ]
    out = []
    for idx, off, fdir, flen, clen, ccurve, rb in specs:
        fd = fdir.normalized()
        cc = ccurve.normalized()
        k0 = palm_end + off
        k1 = k0 + fd * (flen * 0.52)
        k2 = k1 + (fd + cc * 0.22).normalized() * (flen * 0.48)
        tip = k2 + (k2 - k1).normalized() * clen + cc * (clen * 0.42)
        out.append({
            "idx": idx,
            "k0": k0,
            "k1": k1,
            "k2": k2,
            "tip": tip,
            "curve": cc,
            "clen": clen,
            "rb": rb,
        })
    return out


def build_bone_defs():
    """
    49-bone articulated horror skeleton (48 deform bones + Root).
    Creature faces -Y (Unity +Z after FBX axis_forward='-Z', axis_up='Y'), Left is +X, floor Z=0.
    """
    defs = [
        # Spine & Head (15 bones)
        ("Root",           None,           Vector((0.00,  0.00, 0.00)), Vector((0.00,  0.00, 0.22)), 0.0),
        ("Pelvis",         "Root",         Vector((0.00,  0.10, 1.18)), Vector((0.00,  0.13, 1.32)), 0.0),
        ("Spine1",         "Pelvis",       Vector((0.00,  0.13, 1.32)), Vector((0.00,  0.09, 1.56)), 0.0),
        ("Spine2",         "Spine1",       Vector((0.00,  0.09, 1.56)), Vector((0.00,  0.01, 1.79)), 0.0),
        ("Spine3_Chest",   "Spine2",       Vector((0.00,  0.01, 1.79)), Vector((0.00, -0.09, 1.98)), 0.0),
        ("Neck1",          "Spine3_Chest", Vector((0.00, -0.09, 1.98)), Vector((0.00, -0.20, 2.06)), 0.0),
        ("Neck2",          "Neck1",        Vector((0.00, -0.20, 2.06)), Vector((0.00, -0.30, 2.13)), 0.0),
        ("Head",           "Neck2",        Vector((0.00, -0.30, 2.13)), Vector((0.00, -0.58, 2.20)), 0.0),
        ("Jaw",            "Head",         Vector((0.00, -0.36, 2.04)), Vector((0.00, -0.60, 1.88)), 0.0),
    ]

    # Ear frills (4) & Ribcage breathers (2)
    for sx, pfx in ((1.0, "L"), (-1.0, "R")):
        defs.extend([
            (f"{pfx}_EarFrill_Base", "Head",         Vector((sx * 0.095, -0.34, 2.15)), Vector((sx * 0.225, -0.295, 2.20)), 0.0),
            (f"{pfx}_EarFrill_Tip",  f"{pfx}_EarFrill_Base", Vector((sx * 0.225, -0.295, 2.20)), Vector((sx * 0.365, -0.235, 2.34)), 0.0),
            (f"{pfx}_RibCage",       "Spine3_Chest", Vector((sx * 0.04,   0.04, 1.78)), Vector((sx * 0.245, -0.125, 1.73)), 0.0),
        ])

    # Arms + individual articulated 2-bone claw chains (12 per side = 24)
    for sx, pfx in ((1.0, "L"), (-1.0, "R")):
        shoulder = Vector((sx * 0.29, -0.05, 1.94))
        elbow = Vector((sx * 0.43,  0.05, 1.32))
        wrist = Vector((sx * 0.41, -0.19, 0.68))
        palm_end = Vector((sx * 0.39, -0.25, 0.53))
        defs.extend([
            (f"{pfx}_Clavicle", "Spine3_Chest", Vector((sx * 0.05, -0.14, 1.97)), shoulder, 0.0),
            (f"{pfx}_UpperArm", f"{pfx}_Clavicle", shoulder, elbow, 0.0),
            (f"{pfx}_Forearm",  f"{pfx}_UpperArm", elbow, wrist, 0.0),
            (f"{pfx}_Hand",     f"{pfx}_Forearm",  wrist, palm_end, 0.0),
        ])
        for c in get_claw_specs(sx):
            ci = c["idx"]
            defs.append((f"{pfx}_Claw{ci}_Base", f"{pfx}_Hand", c["k0"], c["k2"], 0.0))
            defs.append((f"{pfx}_Claw{ci}_Tip",  f"{pfx}_Claw{ci}_Base", c["k2"], c["tip"], 0.0))

    # Digitigrade legs (5 per side = 10)
    for sx, pfx in ((1.0, "L"), (-1.0, "R")):
        hip = Vector((sx * 0.17,  0.09, 1.22))
        knee = Vector((sx * 0.23, -0.21, 0.78))
        ankle = Vector((sx * 0.21,  0.17, 0.34))
        ball = Vector((sx * 0.21, -0.09, 0.045))
        toe_mid = Vector((sx * 0.21, -0.26, 0.024))
        toe_tip = Vector((sx * 0.21, -0.41, 0.008))
        defs.extend([
            (f"{pfx}_Thigh",      "Pelvis",            hip,   knee,    0.0),
            (f"{pfx}_Shin",       f"{pfx}_Thigh",      knee,  ankle,   0.0),
            (f"{pfx}_Metatarsal", f"{pfx}_Shin",       ankle, ball,    0.0),
            (f"{pfx}_Foot",       f"{pfx}_Metatarsal", ball,  toe_mid, 0.0),
            (f"{pfx}_Toe",        f"{pfx}_Foot",       toe_mid, toe_tip, 0.0),
        ])

    # Horror anatomy secondary bones (8): flexing scapulae, bristling dorsal crest spikes, stretching jaw tendons, vestigial tail
    defs.extend([
        ("L_ShoulderBlade",   "Spine3_Chest",  Vector(( 0.08,  0.04, 1.84)), Vector(( 0.25,  0.22, 1.98)), 0.0),
        ("R_ShoulderBlade",   "Spine3_Chest",  Vector((-0.08,  0.04, 1.84)), Vector((-0.25,  0.22, 1.98)), 0.0),
        ("Spine_Spike_Mid",   "Spine2",        Vector(( 0.00,  0.09, 1.66)), Vector(( 0.00,  0.31, 1.76)), 0.0),
        ("Spine_Spike_Upper", "Spine3_Chest",  Vector(( 0.00,  0.00, 1.92)), Vector(( 0.00,  0.22, 2.11)), 0.0),
        ("L_JawTendon",       "Head",          Vector(( 0.085, -0.35, 2.10)), Vector(( 0.092, -0.50, 1.97)), 0.0),
        ("R_JawTendon",       "Head",          Vector((-0.085, -0.35, 2.10)), Vector((-0.092, -0.50, 1.97)), 0.0),
        ("Tail_Vestige_1",    "Pelvis",        Vector(( 0.00,  0.17, 1.21)), Vector(( 0.00,  0.36, 1.07)), 0.0),
        ("Tail_Vestige_2",    "Tail_Vestige_1", Vector((0.00,  0.36, 1.07)), Vector(( 0.00,  0.53, 0.90)), 0.0),
    ])

    return defs


BONE_DEFS = build_bone_defs()
BONE_MAP = {name: (parent, head, tail) for name, parent, head, tail, _ in BONE_DEFS}


# =============================================================================
# UTILITIES & MATERIALS (zero deprecation warnings in Blender 5.3.1)
# =============================================================================
def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = FPS
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 1.0


def ensure_dirs():
    for d in (os.path.dirname(OUTPUT_BLEND), os.path.dirname(OUTPUT_FBX), RENDERS_DIR):
        os.makedirs(d, exist_ok=True)


def get_principled(mat):
    return next(n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')


def make_materials():
    mats = {}

    def new_mat(name):
        mat = bpy.data.materials.new(name=name)
        if mat.node_tree is None:
            mat.use_nodes = True
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        bsdf = get_principled(mat)
        return mat, nodes, links, bsdf

    # 1. Pale scarred cadaverous ash-grey flesh (darker, grittier horror value)
    mat, nodes, links, bsdf = new_mat(MAT_SKIN)
    tc = nodes.new("ShaderNodeTexCoord")
    noise1 = nodes.new("ShaderNodeTexNoise")
    noise1.inputs["Scale"].default_value = 11.0
    noise1.inputs["Detail"].default_value = 9.0
    noise1.inputs["Roughness"].default_value = 0.68
    links.new(tc.outputs["Object"], noise1.inputs["Vector"])

    vor = nodes.new("ShaderNodeTexVoronoi")
    vor.feature = 'DISTANCE_TO_EDGE'
    vor.inputs["Scale"].default_value = 15.0
    links.new(tc.outputs["Object"], vor.inputs["Vector"])

    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.22
    ramp.color_ramp.elements[0].color = (0.09, 0.068, 0.072, 1.0)
    em = ramp.color_ramp.elements.new(0.54)
    em.color = (0.24, 0.225, 0.215, 1.0)
    ramp.color_ramp.elements[1].position = 0.85
    ramp.color_ramp.elements[1].color = (0.38, 0.355, 0.33, 1.0)
    links.new(noise1.outputs["Fac"], ramp.inputs["Fac"])

    ao = nodes.new("ShaderNodeAmbientOcclusion")
    ao.inputs["Distance"].default_value = 0.26
    mix_ao = nodes.new("ShaderNodeMix")
    mix_ao.data_type = 'RGBA'
    mix_ao.blend_type = 'MULTIPLY'
    mix_ao.inputs["Factor"].default_value = 0.62
    links.new(ramp.outputs["Color"], mix_ao.inputs[6])
    links.new(ao.outputs["Color"], mix_ao.inputs[7])
    links.new(mix_ao.outputs[2], bsdf.inputs["Base Color"])

    rr = nodes.new("ShaderNodeValToRGB")
    rr.color_ramp.elements[0].position = 0.2
    rr.color_ramp.elements[0].color = (0.34, 0.34, 0.34, 1.0)
    rr.color_ramp.elements[1].position = 0.85
    rr.color_ramp.elements[1].color = (0.72, 0.72, 0.72, 1.0)
    links.new(noise1.outputs["Fac"], rr.inputs["Fac"])
    links.new(rr.outputs["Color"], bsdf.inputs["Roughness"])

    bm_add = nodes.new("ShaderNodeMath")
    bm_add.operation = 'MULTIPLY_ADD'
    bm_add.inputs[1].default_value = 0.65
    links.new(noise1.outputs["Fac"], bm_add.inputs[0])
    links.new(vor.outputs["Distance"], bm_add.inputs[2])
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.45
    bump.inputs["Distance"].default_value = 0.014
    links.new(bm_add.outputs["Value"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    if "Subsurface Weight" in bsdf.inputs:
        bsdf.inputs["Subsurface Weight"].default_value = 0.22
    if "Subsurface Radius" in bsdf.inputs:
        bsdf.inputs["Subsurface Radius"].default_value = (0.85, 0.32, 0.25)
    if "Subsurface Scale" in bsdf.inputs:
        bsdf.inputs["Subsurface Scale"].default_value = 0.025
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.22
    if "Coat Roughness" in bsdf.inputs:
        bsdf.inputs["Coat Roughness"].default_value = 0.28
    mats[MAT_SKIN] = mat

    # 2. Dark slick obsidian-brown chitinous sinew / claws / vertebrae
    mat, nodes, links, bsdf = new_mat(MAT_TENDON)
    tc = nodes.new("ShaderNodeTexCoord")
    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 18.0
    noise.inputs["Detail"].default_value = 6.0
    links.new(tc.outputs["Object"], noise.inputs["Vector"])

    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.25
    ramp.color_ramp.elements[0].color = (0.042, 0.030, 0.026, 1.0)
    ramp.color_ramp.elements[1].position = 0.80
    ramp.color_ramp.elements[1].color = (0.145, 0.095, 0.080, 1.0)
    links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    bsdf.inputs["Roughness"].default_value = 0.24
    bsdf.inputs["Metallic"].default_value = 0.10
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.60
    if "Coat Roughness" in bsdf.inputs:
        bsdf.inputs["Coat Roughness"].default_value = 0.16
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.28
    bump.inputs["Distance"].default_value = 0.008
    links.new(noise.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    mats[MAT_TENDON] = mat

    # 3. Deep wet blood-red inner auditory membranes, gums, throat
    mat, nodes, links, bsdf = new_mat(MAT_CORE)
    tc = nodes.new("ShaderNodeTexCoord")
    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 16.0
    noise.inputs["Detail"].default_value = 7.0
    links.new(tc.outputs["Object"], noise.inputs["Vector"])

    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.20
    ramp.color_ramp.elements[0].color = (0.17, 0.014, 0.022, 1.0)
    ramp.color_ramp.elements[1].position = 0.82
    ramp.color_ramp.elements[1].color = (0.54, 0.048, 0.062, 1.0)
    links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    bsdf.inputs["Roughness"].default_value = 0.14
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.90
    if "Coat Roughness" in bsdf.inputs:
        bsdf.inputs["Coat Roughness"].default_value = 0.07
    if "Subsurface Weight" in bsdf.inputs:
        bsdf.inputs["Subsurface Weight"].default_value = 0.42
    if "Subsurface Radius" in bsdf.inputs:
        bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.18, 0.15)
    if "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = (0.72, 0.055, 0.075, 1.0)
    if "Emission Strength" in bsdf.inputs:
        bsdf.inputs["Emission Strength"].default_value = 0.42
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.34
    bump.inputs["Distance"].default_value = 0.008
    links.new(noise.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    mats[MAT_CORE] = mat

    # 4. Yellowed bone ivory teeth
    mat, nodes, links, bsdf = new_mat(MAT_TEETH)
    bsdf.inputs["Base Color"].default_value = (0.78, 0.71, 0.52, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.24
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.36
    if "Subsurface Weight" in bsdf.inputs:
        bsdf.inputs["Subsurface Weight"].default_value = 0.16
    mats[MAT_TEETH] = mat

    return mats


# =============================================================================
# ORGANIC SCULPT BUILDER
# =============================================================================
def stable_frame(tangent, up_hint=Vector((0, 0, 1))):
    t = tangent.normalized()
    if abs(t.dot(up_hint)) > 0.94:
        up_hint = Vector((1, 0, 0)) if abs(t.x) < 0.8 else Vector((0, 1, 0))
    n = up_hint.cross(t).normalized()
    b = t.cross(n).normalized()
    return n, b


def catmull_rom(pts, samples_per_seg=4):
    if len(pts) < 2:
        return list(pts)
    ext = [pts[0] + (pts[0] - pts[1])] + list(pts) + [pts[-1] + (pts[-1] - pts[-2])]
    out = []
    for i in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
        steps = samples_per_seg if i < len(ext) - 3 else samples_per_seg + 1
        for s in range(steps):
            t = s / samples_per_seg
            t2, t3 = t * t, t * t * t
            pos = 0.5 * (
                (2.0 * p1)
                + (-p0 + p2) * t
                + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
                + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
            )
            out.append(pos)
    return out


class CreatureBuilder:
    def __init__(self):
        self.bm = bmesh.new()
        self.weight_tag_layer = self.bm.verts.layers.int.new("weight_region")
        self.regions = [
            "TORSO", "PELVIS", "SPINE1", "SPINE2", "SPINE3",
            "NECK", "HEAD", "JAW",
            "L_EAR", "R_EAR",
            "L_SCAP", "R_SCAP", "SPK_MID", "SPK_UP", "L_JAWT", "R_JAWT", "TAIL1", "TAIL2",
            "L_RIB", "R_RIB",
            "L_CLAV", "R_CLAV",
            "L_ARM", "L_HAND",
            "L_CLAW1", "L_CLAW2", "L_CLAW3", "L_CLAW4",
            "R_ARM", "R_HAND",
            "R_CLAW1", "R_CLAW2", "R_CLAW3", "R_CLAW4",
            "L_LEG", "L_FOOT", "L_TOE",
            "R_LEG", "R_FOOT", "R_TOE",
        ]
        self.region_id = {name: i for i, name in enumerate(self.regions)}

    def _tag_verts(self, verts, region_name):
        rid = self.region_id[region_name]
        for v in verts:
            v[self.weight_tag_layer] = rid

    def add_tube(self, centers, radii, sides=12, mat_name=MAT_SKIN, region="TORSO",
                 cap_start=True, cap_end=True, twist=0.0, ridge_amp=0.0, ridge_freq=0,
                 smooth=True, up_hint=Vector((0, 0, 1)), ellipse_x=1.0, ellipse_y=1.0, ridge_phase=0.0):
        n_rings = len(centers)
        rings = []
        mat_i = MAT_IDX[mat_name]
        created = []
        for i in range(n_rings):
            p = centers[i]
            tang = (centers[1] - centers[0]) if i == 0 else (
                (centers[-1] - centers[-2]) if i == n_rings - 1 else (centers[i + 1] - centers[i - 1])
            )
            if tang.length < 1e-6:
                tang = Vector((0, 0, 1))
            u, v = stable_frame(tang, up_hint)
            t_param = i / max(1, n_rings - 1)
            r = radii[i]
            rx, ry = (r[0], r[1]) if isinstance(r, (tuple, list)) else (r * ellipse_x, r * ellipse_y)
            ring = []
            for s in range(sides):
                ang = (2.0 * math.pi * s) / sides + twist * t_param
                rmod = 1.0 + (ridge_amp * math.cos(ang * ridge_freq + ridge_phase) if (ridge_amp and ridge_freq) else 0.0)
                pos = p + u * (math.cos(ang) * rx * rmod) + v * (math.sin(ang) * ry * rmod)
                vert = self.bm.verts.new(pos)
                ring.append(vert)
                created.append(vert)
            rings.append(ring)

        for i in range(n_rings - 1):
            r0, r1 = rings[i], rings[i + 1]
            for s in range(sides):
                sn = (s + 1) % sides
                try:
                    f = self.bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
                    f.material_index = mat_i
                    f.smooth = smooth
                except ValueError:
                    pass
        if cap_start:
            c0 = self.bm.verts.new(centers[0])
            created.append(c0)
            for s in range(sides):
                sn = (s + 1) % sides
                try:
                    f = self.bm.faces.new((rings[0][sn], rings[0][s], c0))
                    f.material_index = mat_i
                    f.smooth = smooth
                except ValueError:
                    pass
        if cap_end:
            c1 = self.bm.verts.new(centers[-1])
            created.append(c1)
            for s in range(sides):
                sn = (s + 1) % sides
                try:
                    f = self.bm.faces.new((rings[-1][s], rings[-1][sn], c1))
                    f.material_index = mat_i
                    f.smooth = smooth
                except ValueError:
                    pass
        self._tag_verts(created, region)
        return rings

    def add_smooth_tube(self, ctrl_pts, ctrl_radii, segs=4, sides=12, **kwargs):
        centers = catmull_rom(ctrl_pts, segs)
        n = len(centers)
        radii = []
        for i in range(n):
            u = (i / max(1, n - 1)) * (len(ctrl_radii) - 1)
            idx = min(len(ctrl_radii) - 2, int(u))
            f = u - idx
            r0, r1 = ctrl_radii[idx], ctrl_radii[idx + 1]
            if isinstance(r0, (tuple, list)):
                radii.append((r0[0] * (1 - f) + r1[0] * f, r0[1] * (1 - f) + r1[1] * f))
            else:
                radii.append(r0 * (1 - f) + r1 * f)
        return self.add_tube(centers, radii, sides=sides, **kwargs)

    def add_claw(self, base, direction, curve_dir, length=0.14, r_base=0.014,
                 segs=6, sides=6, mat_name=MAT_TENDON, region="L_CLAW2"):
        d = direction.normalized()
        cd = curve_dir.normalized()
        pts = [base + d * (length * (i / segs)) + cd * (length * 0.42 * (i / segs) ** 2) for i in range(segs + 1)]
        rads = [max(0.0012, r_base * ((1.0 - i / segs) ** 1.15)) for i in range(segs + 1)]
        self.add_tube(pts, rads, sides=sides, mat_name=mat_name, region=region,
                      cap_start=True, cap_end=True, smooth=False)

    def add_tooth(self, base, direction, curve_back, length=0.055, r_base=0.007,
                  mat_name=MAT_TEETH, region="HEAD"):
        d = direction.normalized()
        cb = curve_back.normalized()
        pts = [
            base,
            base + d * (length * 0.45) + cb * (length * 0.06),
            base + d * (length * 0.80) + cb * (length * 0.20),
            base + d * length + cb * (length * 0.34),
        ]
        rads = [r_base, r_base * 0.65, r_base * 0.28, 0.0008]
        self.add_tube(pts, rads, sides=6, mat_name=mat_name, region=region,
                      cap_start=True, cap_end=True, smooth=False)

    def add_sphere_blob(self, center, scale_xyz, segs=12, rings=8, mat_name=MAT_SKIN,
                        region="HEAD", rot_euler=None, deform_fn=None, smooth=True):
        mat_i = MAT_IDX[mat_name]
        bm_tmp = bmesh.new()
        bmesh.ops.create_uvsphere(bm_tmp, u_segments=segs, v_segments=rings, radius=1.0)
        rot_m = Euler(rot_euler).to_matrix().to_4x4() if rot_euler else Matrix.Identity(4)
        for v in bm_tmp.verts:
            p = Vector((v.co.x * scale_xyz[0], v.co.y * scale_xyz[1], v.co.z * scale_xyz[2]))
            if deform_fn is not None:
                p = deform_fn(p)
            v.co = (rot_m @ p) + center
        vert_map = {}
        new_verts = []
        for v in bm_tmp.verts:
            nv = self.bm.verts.new(v.co)
            vert_map[v] = nv
            new_verts.append(nv)
        for f in bm_tmp.faces:
            try:
                nf = self.bm.faces.new([vert_map[v] for v in f.verts])
                nf.material_index = mat_i
                nf.smooth = smooth
            except ValueError:
                pass
        bm_tmp.free()
        self._tag_verts(new_verts, region)

    def add_acoustic_dish(self, side):
        """
        Signature flared parabolic ear-dish lobes (tagged L_EAR / R_EAR).
        Deep glistening blood-red CONCAVE inner auditory tissue faces FORWARD (-Y)!
        Outer pale skin shell & dark chitinous radial struts wrap cleanly behind (+Y)!
        """
        sx = float(side)
        ear_reg = "L_EAR" if side > 0 else "R_EAR"
        # Offset wider laterally so Left & Right acoustic baffles form dramatic twin predator ears
        root = Vector((sx * 0.125, -0.34, 2.16))
        u_steps, v_steps = 12, 26
        inner_grid, outer_grid = [], []

        # Dish faces forward-outward (-Y, ±X)
        forward_n = Vector((sx * 0.30, -0.95, 0.04)).normalized()
        lat_u = Vector((sx * 0.95, 0.30, 0.08)).normalized()
        lat_v = forward_n.cross(lat_u).normalized()
        if lat_v.z < 0:
            lat_v = -lat_v

        rim_pts = []
        for iu in range(u_steps):
            t = iu / (u_steps - 1)
            in_ring, out_ring = [], []
            for iv in range(v_steps):
                ang = (2.0 * math.pi * iv) / v_steps
                ca, sa = math.cos(ang), math.sin(ang)
                # Sweeping flared radar/bat-ear silhouette opening OUTWARD from skull side
                rx = 0.255 * (1.28 if ca > 0 else 0.34)
                rz = 0.215 * (1.26 if sa > 0 else 0.78)
                scallop = 1.0 + 0.065 * (t ** 1.5) * math.sin(ang * 6.0 + 0.4)
                peak = 1.0 + 0.38 * (t ** 1.35) * max(0.0, ca * 0.72 + sa * 0.69)

                lx = ca * rx * t * scallop * peak
                lz = sa * rz * t * scallop * peak
                # Positive along forward_n moves rim TOWARD camera (-Y), forming a true concave dish facing -Y!
                rim_cup = 0.115 * (t ** 1.55)
                # Subtle concentric acoustic baffle ripples inside the crimson membrane
                ripple = 0.011 * math.sin(t * math.pi * 7.0) * (0.14 < t < 0.92)
                # Shell thickness pushed BACKWARD (-forward_n) so inner crimson membrane is ALWAYS front-facing!
                thick = 0.024 * (1.0 - 0.58 * t) + 0.008 * math.sin(t * math.pi)
                curl = -0.018 * (t ** 4)

                base_p = root + lat_u * lx + lat_v * lz
                vi = self.bm.verts.new(base_p + forward_n * (rim_cup + ripple + curl))
                vo = self.bm.verts.new(base_p + forward_n * (rim_cup - thick + curl))
                in_ring.append(vi)
                out_ring.append(vo)
                if iu == u_steps - 1:
                    rim_pts.append(vi.co * 0.55 + vo.co * 0.45)
            inner_grid.append(in_ring)
            outer_grid.append(out_ring)

        self._tag_verts([v for ring in inner_grid + outer_grid for v in ring], ear_reg)

        for iu in range(u_steps - 1):
            mat_in = MAT_IDX[MAT_SKIN] if iu >= u_steps - 2 else MAT_IDX[MAT_CORE]
            for iv in range(v_steps):
                ivn = (iv + 1) % v_steps
                try:
                    fi = self.bm.faces.new((
                        inner_grid[iu][iv], inner_grid[iu][ivn],
                        inner_grid[iu + 1][ivn], inner_grid[iu + 1][iv]
                    ))
                    fi.material_index = mat_in
                    fi.smooth = True
                except ValueError:
                    pass
                try:
                    fo = self.bm.faces.new((
                        outer_grid[iu][iv], outer_grid[iu + 1][iv],
                        outer_grid[iu + 1][ivn], outer_grid[iu][ivn]
                    ))
                    fo.material_index = MAT_IDX[MAT_SKIN]
                    fo.smooth = True
                except ValueError:
                    pass

        for iv in range(v_steps):
            ivn = (iv + 1) % v_steps
            try:
                fr = self.bm.faces.new((
                    inner_grid[-1][iv], inner_grid[-1][ivn],
                    outer_grid[-1][ivn], outer_grid[-1][iv]
                ))
                fr.material_index = MAT_IDX[MAT_TENDON]
                fr.smooth = True
            except ValueError:
                pass

        # Radial dark chitinous struts fanning across the OUTER back (+Y) of the dish!
        for k_ang in (0.10, 0.62, 1.18, 1.85, 2.75, 3.85, 4.75, 5.55):
            strut_pts, strut_rads = [], []
            for s in range(6):
                t = 0.08 + 0.90 * (s / 5.0)
                ca, sa = math.cos(k_ang), math.sin(k_ang)
                rx = 0.255 * (1.28 if ca > 0 else 0.34)
                rz = 0.215 * (1.26 if sa > 0 else 0.78)
                scallop = 1.0 + 0.065 * (t ** 1.5) * math.sin(k_ang * 6.0 + 0.4)
                peak = 1.0 + 0.38 * (t ** 1.35) * max(0.0, ca * 0.72 + sa * 0.69)
                lx = ca * rx * t * scallop * peak
                lz = sa * rz * t * scallop * peak
                rim_cup = 0.115 * (t ** 1.55)
                thick = 0.027 * (1.0 - 0.50 * t) + 0.008 * math.sin(t * math.pi)
                curl = -0.018 * (t ** 4)
                strut_pts.append(root + lat_u * lx + lat_v * lz + forward_n * (rim_cup - thick + curl))
                strut_rads.append(0.011 * (1.0 - 0.48 * t) + 0.003)
            self.add_tube(strut_pts, strut_rads, sides=6, mat_name=MAT_TENDON, region=ear_reg)

        # Crisp dark chitinous rim border
        rim_loop = rim_pts + [rim_pts[0]]
        self.add_tube(rim_loop, [0.011] * len(rim_loop), sides=6, mat_name=MAT_TENDON,
                      region=ear_reg, cap_start=False, cap_end=False)

        # Deep glistening vertical ear-slit canal nestled inside inner crimson membrane
        slit_top = root + lat_u * (sx * 0.020) + lat_v * 0.075 + forward_n * 0.022
        slit_bot = root + lat_u * (sx * 0.030) - lat_v * 0.070 + forward_n * 0.018
        self.add_tube([slit_top, root + forward_n * 0.008, slit_bot],
                      [0.013, 0.024, 0.012], sides=8, mat_name=MAT_TENDON, region="HEAD")

        # Lower cheek acoustic lappet framing jaw
        lap_pts = [
            Vector((sx * 0.110, -0.35, 2.04)),
            Vector((sx * 0.188, -0.31, 1.98)),
            Vector((sx * 0.232, -0.24, 1.90)),
        ]
        self.add_smooth_tube(lap_pts, [(0.022, 0.012), (0.036, 0.014), (0.013, 0.008)],
                             segs=3, sides=8, mat_name=MAT_SKIN, region=ear_reg)
        self.add_smooth_tube([p + Vector((0, -0.013, 0)) for p in lap_pts],
                             [0.011, 0.018, 0.007], segs=3, sides=6, mat_name=MAT_CORE, region=ear_reg)

    def build_torso(self):
        spine_pts = [
            Vector((0.0,  0.10, 1.07)),  # tapered organic pelvis crotch
            Vector((0.0,  0.11, 1.17)),
            Vector((0.0,  0.13, 1.30)),
            Vector((0.0,  0.12, 1.46)),
            Vector((0.0,  0.07, 1.63)),
            Vector((0.0, -0.02, 1.82)),
            Vector((0.0, -0.09, 1.98)),
            Vector((0.0, -0.14, 2.05)),
        ]
        spine_rads = [
            (0.082, 0.078),  # smooth organic groin taper
            (0.168, 0.118),
            (0.188, 0.122),
            (0.106, 0.086),
            (0.155, 0.122),
            (0.205, 0.158),
            (0.222, 0.145),
            (0.132, 0.104),
        ]
        self.add_smooth_tube(spine_pts, spine_rads, segs=3, sides=16,
                             mat_name=MAT_SKIN, region="TORSO",
                             up_hint=Vector((0, 1, 0)), ridge_amp=0.055, ridge_freq=6)

        for sx in (-1.0, 1.0):
            crest = [
                Vector((sx * 0.06,  0.16, 1.25)),
                Vector((sx * 0.19,  0.09, 1.28)),
                Vector((sx * 0.21, -0.03, 1.22)),
                Vector((sx * 0.09, -0.05, 1.13)),
            ]
            self.add_smooth_tube(crest, [0.030, 0.038, 0.032, 0.022], segs=3, sides=8,
                                 mat_name=MAT_SKIN, region="PELVIS")

        # 7 pairs of prominent sculpted ribcage arches tagged L_RIB / R_RIB for visceral breathing!
        for i in range(7):
            frac = i / 6.0
            z_back = 1.50 + frac * 0.44
            y_back = 0.16 - frac * 0.14
            width = 0.158 + 0.095 * math.sin(frac * math.pi * 0.85 + 0.25)
            z_front = z_back - 0.065 + 0.015 * frac
            y_front = -0.05 - 0.148 * math.sin(frac * math.pi * 0.85 + 0.20)
            r_rib = 0.016 + 0.008 * math.sin(frac * math.pi)
            for sx in (-1.0, 1.0):
                rib_reg = "L_RIB" if sx > 0 else "R_RIB"
                rib_pts = [
                    Vector((sx * 0.035, y_back, z_back)),
                    Vector((sx * width * 0.88, y_back - 0.05, z_back - 0.015)),
                    Vector((sx * width * 1.07, (y_back + y_front) * 0.52, (z_back + z_front) * 0.52)),
                    Vector((sx * width * 0.65, y_front - 0.015, z_front - 0.012)),
                    Vector((sx * (0.022 if i >= 2 else 0.075), y_front - 0.01, z_front)),
                ]
                self.add_smooth_tube(rib_pts, [r_rib * 0.85, r_rib * 1.15, r_rib * 1.14, r_rib * 0.90, r_rib * 0.68],
                                     segs=3, sides=8, mat_name=MAT_SKIN, region=rib_reg)
                if i % 2 == 0:
                    self.add_smooth_tube([p + Vector((0, 0.004, -0.011)) for p in rib_pts[1:4]],
                                         [0.007, 0.008, 0.006], segs=2, sides=6,
                                         mat_name=MAT_TENDON, region=rib_reg)

        # Sternum keel
        self.add_smooth_tube([
            Vector((0.0, -0.178, 1.56)),
            Vector((0.0, -0.218, 1.72)),
            Vector((0.0, -0.222, 1.88)),
            Vector((0.0, -0.186, 1.98)),
        ], [(0.026, 0.018), (0.036, 0.022), (0.042, 0.024), (0.028, 0.018)],
            segs=2, sides=8, mat_name=MAT_SKIN, region="SPINE3")

        # Clavicles & scapulae tagged to L_CLAV / R_CLAV
        for sx in (-1.0, 1.0):
            clav_reg = "L_CLAV" if sx > 0 else "R_CLAV"
            self.add_smooth_tube([
                Vector((sx * 0.03, -0.18, 1.97)),
                Vector((sx * 0.16, -0.16, 1.99)),
                Vector((sx * 0.29, -0.07, 1.96)),
            ], [0.018, 0.022, 0.027], segs=2, sides=8, mat_name=MAT_SKIN, region=clav_reg)
            self.add_smooth_tube([
                Vector((sx * 0.09,  0.19, 1.78)),
                Vector((sx * 0.17,  0.22, 1.89)),
                Vector((sx * 0.26,  0.12, 1.96)),
                Vector((sx * 0.30, -0.01, 1.95)),
            ], [(0.025, 0.012), (0.056, 0.018), (0.050, 0.018), (0.032, 0.022)],
                segs=3, sides=8, mat_name=MAT_SKIN, region=clav_reg)
            self.add_smooth_tube([
                Vector((sx * 0.26,  0.07, 1.98)),
                Vector((sx * 0.16,  0.16, 2.02)),
                Vector((sx * 0.07, -0.05, 2.08)),
            ], [0.012, 0.014, 0.010], segs=2, sides=6, mat_name=MAT_TENDON, region=clav_reg)
            self.add_smooth_tube([
                Vector((sx * 0.27,  0.02, 1.88)),
                Vector((sx * 0.22,  0.13, 1.72)),
                Vector((sx * 0.10,  0.17, 1.50)),
            ], [0.012, 0.013, 0.009], segs=2, sides=6, mat_name=MAT_TENDON, region="TORSO")

        # Abdominal tendon cords
        for sx in (-1.0, 1.0):
            self.add_smooth_tube([
                Vector((sx * 0.048, -0.045, 1.58)),
                Vector((sx * 0.038,  0.022, 1.42)),
                Vector((sx * 0.042,  0.032, 1.24)),
            ], [0.013, 0.011, 0.013], segs=2, sides=6, mat_name=MAT_TENDON, region="TORSO")

        # 14 Dorsal vertebrae & curved horror spikes along spine ridge
        for i in range(14):
            t = i / 13.0
            z = 1.20 + t * 0.88
            y = 0.21 + 0.065 * math.sin(t * math.pi * 0.85) - 0.16 * (t ** 1.8)
            reg = "PELVIS" if t < 0.20 else ("SPINE1" if t < 0.45 else ("SPINE2" if t < 0.72 else "SPINE3"))
            spike_len = 0.036 + 0.092 * math.sin(t * math.pi)
            base = Vector((0.0, y, z))
            tip = Vector((0.0, y + spike_len * 0.96, z + spike_len * 0.34))
            self.add_tube([base, base * 0.45 + tip * 0.55, tip],
                          [0.022, 0.013, 0.0025], sides=6, mat_name=MAT_TENDON,
                          region=reg, smooth=False)

    def build_neck_and_head(self):
        self.add_smooth_tube([
            Vector((0.0, -0.09, 1.98)),
            Vector((0.0, -0.19, 2.06)),
            Vector((0.0, -0.30, 2.13)),
        ], [(0.092, 0.095), (0.072, 0.078), (0.078, 0.085)],
            segs=3, sides=12, mat_name=MAT_SKIN, region="NECK",
            up_hint=Vector((0, 0, 1)), ridge_amp=0.08, ridge_freq=5)

        for sx in (-1.0, 1.0):
            self.add_smooth_tube([
                Vector((sx * 0.035, -0.19, 1.98)),
                Vector((sx * 0.068, -0.22, 2.06)),
                Vector((sx * 0.082, -0.31, 2.13)),
            ], [0.013, 0.012, 0.011], segs=2, sides=6, mat_name=MAT_TENDON, region="NECK")
            self.add_smooth_tube([
                Vector((sx * 0.045, -0.01, 2.04)),
                Vector((sx * 0.055, -0.14, 2.14)),
                Vector((sx * 0.065, -0.28, 2.21)),
            ], [0.015, 0.013, 0.012], segs=2, sides=6, mat_name=MAT_TENDON, region="NECK")

        # Wet crimson throat cavity
        self.add_smooth_tube(
            [Vector((0.0, -0.22, 1.96)), Vector((0.0, -0.33, 2.02)), Vector((0.0, -0.44, 2.04))],
            [(0.042, 0.036), (0.048, 0.040), (0.040, 0.025)],
            segs=2, sides=10, mat_name=MAT_CORE, region="HEAD"
        )

        # Eyeless elongated skull dome
        def skull_deform(p):
            if p.y < 0:
                t = min(1.0, -p.y / 0.23)
                p.x *= (1.0 - 0.34 * t)
                p.z *= (1.0 - 0.22 * t)
                if p.z < -0.02:
                    p.z *= 0.55
            if -0.14 < p.y < -0.02 and 0.0 < p.z < 0.06:
                p.x *= 0.88
            crest = max(0.0, 1.0 - abs(p.x) / 0.04) * max(0.0, p.z / 0.11)
            p.z += crest * 0.028
            return p

        self.add_sphere_blob(Vector((0.0, -0.39, 2.19)), (0.118, 0.225, 0.118),
                             segs=16, rings=12, mat_name=MAT_SKIN, region="HEAD", deform_fn=skull_deform)

        for sx in (-1.0, 1.0):
            self.add_smooth_tube([
                Vector((sx * 0.02, -0.57, 2.18)),
                Vector((sx * 0.075, -0.49, 2.22)),
                Vector((sx * 0.105, -0.37, 2.23)),
                Vector((sx * 0.078, -0.26, 2.21)),
            ], [0.011, 0.018, 0.021, 0.015], segs=2, sides=6, mat_name=MAT_TENDON, region="HEAD")

        for i in range(4):
            t = i / 3.0
            base = Vector((0.0, -0.50 + t * 0.28, 2.275 + 0.025 * math.sin(t * math.pi)))
            tip = base + Vector((0.0, 0.045, 0.060 + 0.032 * t))
            self.add_tube([base, (base + tip) * 0.5, tip],
                          [0.016, 0.010, 0.002], sides=6, mat_name=MAT_TENDON, region="HEAD", smooth=False)

        snout_arch = [
            Vector((-0.075, -0.38, 2.09)),
            Vector((-0.068, -0.50, 2.095)),
            Vector((-0.038, -0.585, 2.105)),
            Vector(( 0.000, -0.610, 2.110)),
            Vector(( 0.038, -0.585, 2.105)),
            Vector(( 0.068, -0.50, 2.095)),
            Vector(( 0.075, -0.38, 2.09)),
        ]
        self.add_smooth_tube(snout_arch, [0.022, 0.021, 0.019, 0.020, 0.019, 0.021, 0.022],
                             segs=2, sides=8, mat_name=MAT_CORE, region="HEAD")

        upper_pts = catmull_rom(snout_arch, 3)
        for i in range(1, len(upper_pts) - 1):
            p = upper_pts[i]
            u = i / (len(upper_pts) - 1)
            fang = math.exp(-((u - 0.34) / 0.08) ** 2) + math.exp(-((u - 0.66) / 0.08) ** 2)
            self.add_tooth(
                p + Vector((0, 0, -0.008)),
                Vector((p.x * 0.4, -0.18, -1.0)),
                Vector((0.0, 0.35, 0.08)),
                length=0.044 + 0.038 * fang + 0.010 * (1.0 - abs(u - 0.5) * 1.8),
                r_base=0.0056 + 0.003 * fang,
                region="HEAD"
            )

        for sx in (-1.0, 1.0):
            self.add_tube([Vector((sx * 0.024, -0.585, 2.155)), Vector((sx * 0.030, -0.560, 2.190))],
                          [0.007, 0.005], sides=6, mat_name=MAT_CORE, region="HEAD")

        self.add_acoustic_dish(+1)
        self.add_acoustic_dish(-1)

        # Unhinged lower jaw (strictly JAW region — zero tearing with cranium!)
        jaw_arch = [
            Vector((-0.072, -0.35, 2.04)),
            Vector((-0.068, -0.46, 1.94)),
            Vector((-0.040, -0.56, 1.895)),
            Vector(( 0.000, -0.595, 1.882)),
            Vector(( 0.040, -0.56, 1.895)),
            Vector(( 0.068, -0.46, 1.94)),
            Vector(( 0.072, -0.35, 2.04)),
        ]
        self.add_smooth_tube(jaw_arch, [0.022, 0.024, 0.021, 0.025, 0.021, 0.024, 0.022],
                             segs=2, sides=8, mat_name=MAT_SKIN, region="JAW")
        gum_pts = [p + Vector((0, 0.008, 0.015)) for p in jaw_arch]
        self.add_smooth_tube(gum_pts, [0.016, 0.016, 0.015, 0.016, 0.015, 0.016, 0.016],
                             segs=2, sides=8, mat_name=MAT_CORE, region="JAW")
        self.add_tube([Vector((0.0, -0.57, 1.878)), Vector((0.0, -0.60, 1.838))],
                      [0.016, 0.003], sides=6, mat_name=MAT_TENDON, region="JAW", smooth=False)
        self.add_smooth_tube(
            [Vector((0.0, -0.37, 2.01)), Vector((0.0, -0.48, 1.94)), Vector((0.0, -0.555, 1.915))],
            [(0.028, 0.014), (0.024, 0.012), (0.009, 0.006)],
            segs=2, sides=8, mat_name=MAT_CORE, region="JAW"
        )
        lower_pts = catmull_rom(gum_pts, 3)
        for i in range(1, len(lower_pts) - 1):
            p = lower_pts[i]
            u = i / (len(lower_pts) - 1)
            fang = math.exp(-((u - 0.36) / 0.08) ** 2) + math.exp(-((u - 0.64) / 0.08) ** 2)
            self.add_tooth(
                p + Vector((0, 0, 0.006)),
                Vector((p.x * 0.25, -0.20, 1.0)),
                Vector((0.0, 0.32, -0.05)),
                length=0.038 + 0.035 * fang + 0.008 * (1.0 - abs(u - 0.5) * 1.8),
                r_base=0.0052 + 0.0028 * fang,
                region="JAW"
            )
        for sx in (-1.0, 1.0):
            for k in (0.0, 0.5, 1.0):
                p_top = Vector((sx * (0.068 + 0.008 * k), -0.40 - 0.06 * k, 2.085))
                p_bot = Vector((sx * (0.066 + 0.006 * k), -0.39 - 0.05 * k, 1.995 - 0.03 * k))
                self.add_tube([p_top, (p_top + p_bot) * 0.5 + Vector((-sx * 0.012, 0.015, 0)), p_bot],
                              [0.008, 0.005, 0.008], sides=6, mat_name=MAT_CORE, region="JAW")

    def build_arm(self, side):
        sx = float(side)
        pfx = "L" if side > 0 else "R"
        arm_reg = f"{pfx}_ARM"
        hand_reg = f"{pfx}_HAND"

        shoulder = Vector((sx * 0.29, -0.05, 1.94))
        elbow = Vector((sx * 0.43,  0.05, 1.32))
        wrist = Vector((sx * 0.41, -0.19, 0.68))
        palm_end = Vector((sx * 0.39, -0.25, 0.53))

        # Sculpted deltoid cap + ONE continuous seamless tapered arm tube (zero joint seams!)
        self.add_sphere_blob(shoulder, (0.086, 0.090, 0.096), segs=12, rings=8, mat_name=MAT_SKIN, region=arm_reg)
        arm_pts = [
            shoulder,
            shoulder * 0.66 + elbow * 0.34 + Vector((sx * 0.02, -0.015, 0)),
            shoulder * 0.28 + elbow * 0.72 + Vector((sx * 0.01,  0.010, 0)),
            elbow,
            elbow * 0.72 + wrist * 0.28 + Vector((sx * 0.02, -0.01, 0)),
            elbow * 0.30 + wrist * 0.70,
            wrist,
        ]
        arm_rads = [0.072, 0.054, 0.044, 0.049, 0.045, 0.031, 0.028]
        self.add_smooth_tube(arm_pts, arm_rads, segs=3, sides=12, mat_name=MAT_SKIN, region=arm_reg,
                             ridge_amp=0.06, ridge_freq=4)
        self.add_smooth_tube([
            shoulder + Vector((sx * 0.055, 0.02, 0.0)),
            (shoulder + elbow) * 0.5 + Vector((sx * 0.055, 0.03, 0.0)),
            elbow + Vector((sx * 0.032, 0.042, -0.02)),
        ], [0.014, 0.011, 0.012], segs=2, sides=6, mat_name=MAT_TENDON, region=arm_reg)
        self.add_tube([elbow + Vector((sx * 0.01, 0.02, 0.0)), elbow + Vector((sx * 0.028, 0.095, 0.035))],
                      [0.024, 0.005], sides=6, mat_name=MAT_TENDON, region=arm_reg, smooth=False)
        self.add_smooth_tube([
            elbow + Vector((sx * 0.038, 0.04, -0.03)),
            elbow * 0.55 + wrist * 0.45 + Vector((sx * 0.055, 0.03, 0.0)),
            wrist + Vector((sx * 0.022, 0.022, 0.04)),
        ], [0.012, 0.018, 0.008], segs=2, sides=6, mat_name=MAT_TENDON, region=arm_reg)
        self.add_smooth_tube([wrist, (wrist + palm_end) * 0.5, palm_end],
                             [(0.032, 0.024), (0.046, 0.025), (0.056, 0.022)],
                             segs=2, sides=10, mat_name=MAT_SKIN, region=hand_reg)

        # 4 articulated splayed claws using shared exact landmark coords
        for c in get_claw_specs(side):
            creg = f"{pfx}_CLAW{c['idx']}"
            rb = c["rb"]
            self.add_smooth_tube([c["k0"], c["k1"], c["k2"]], [rb, rb * 0.85, rb * 0.72],
                                 segs=2, sides=6, mat_name=MAT_SKIN, region=creg)
            self.add_sphere_blob(c["k0"], (rb * 1.15, rb * 1.15, rb * 1.15), segs=8, rings=6,
                                 mat_name=MAT_TENDON, region=creg)
            self.add_claw(c["k2"], (c["k2"] - c["k1"]).normalized(), c["curve"],
                          length=c["clen"], r_base=rb * 0.82, mat_name=MAT_TENDON, region=creg)

    def build_leg(self, side):
        sx = float(side)
        pfx = "L" if side > 0 else "R"
        leg_reg = f"{pfx}_LEG"
        foot_reg = f"{pfx}_FOOT"
        toe_reg = f"{pfx}_TOE"

        hip = Vector((sx * 0.17,  0.09, 1.22))
        knee = Vector((sx * 0.23, -0.21, 0.78))
        ankle = Vector((sx * 0.21,  0.17, 0.34))
        ball = Vector((sx * 0.21, -0.09, 0.045))

        # Sculpted glute/hip blend + ONE continuous seamless digitigrade leg tube (zero knee/ankle seams!)
        self.add_sphere_blob(hip + Vector((0, 0.015, 0.02)), (0.105, 0.118, 0.112),
                             segs=12, rings=8, mat_name=MAT_SKIN, region=leg_reg)
        leg_pts = [
            hip,
            hip * 0.65 + knee * 0.35 + Vector((sx * 0.015, -0.035, 0.02)),
            hip * 0.28 + knee * 0.72 + Vector((sx * 0.010, -0.018, 0.0)),
            knee,
            knee * 0.68 + ankle * 0.32 + Vector((sx * 0.01, 0.025, 0.0)),
            knee * 0.25 + ankle * 0.75,
            ankle,
            (ankle + ball) * 0.5,
            ball,
        ]
        leg_rads = [
            (0.112, 0.125), (0.094, 0.112), (0.068, 0.075),
            (0.058, 0.064), (0.058, 0.068), (0.038, 0.044),
            (0.040, 0.046), (0.032, 0.036), (0.044, 0.042),
        ]
        self.add_smooth_tube(leg_pts, leg_rads, segs=3, sides=12, mat_name=MAT_SKIN, region=leg_reg,
                             ridge_amp=0.05, ridge_freq=4)
        self.add_smooth_tube([
            knee + Vector((0, 0.08, -0.08)),
            ankle + Vector((0, 0.052, 0.015)),
            ball + Vector((0, 0.065, 0.04)),
        ], [0.013, 0.014, 0.011], segs=3, sides=6, mat_name=MAT_TENDON, region=leg_reg)
        self.add_tube([ankle + Vector((0, 0.03, 0.0)), ankle + Vector((0, 0.105, 0.028))],
                      [0.024, 0.005], sides=6, mat_name=MAT_TENDON, region=leg_reg, smooth=False)

        self.add_sphere_blob(Vector((ball.x, ball.y - 0.01, 0.032)),
                             (0.058, 0.068, 0.032), segs=10, rings=8, mat_name=MAT_SKIN, region=foot_reg)

        # 3 gripping toes + talon claws
        for tx, ty, clen in ((-sx * 0.055, -0.22, 0.085), (0.0, -0.27, 0.105), (sx * 0.058, -0.21, 0.082)):
            t0 = Vector((ball.x + tx * 0.55, ball.y - 0.02, 0.030))
            t1 = Vector((ball.x + tx * 1.15, ball.y + ty * 0.62, 0.024))
            t2 = Vector((ball.x + tx * 1.48, ball.y + ty, 0.016))
            self.add_smooth_tube([t0, t1], [0.023, 0.019], segs=2, sides=8, mat_name=MAT_SKIN, region=foot_reg)
            self.add_smooth_tube([t1, t2], [0.019, 0.016], segs=2, sides=8, mat_name=MAT_SKIN, region=toe_reg)
            self.add_claw(t2, Vector((tx * 0.9, ty, -0.025)), Vector((0.0, 0.05, -0.35)),
                          length=clen, r_base=0.014, mat_name=MAT_TENDON, region=toe_reg)

        dew0 = Vector((ball.x, ball.y + 0.055, 0.042))
        dew1 = Vector((ball.x, ball.y + 0.135, 0.026))
        self.add_tube([dew0, dew1], [0.016, 0.010], sides=6, mat_name=MAT_SKIN, region=foot_reg)
        self.add_claw(dew1, Vector((0, 1, -0.35)), Vector((0, -0.1, -0.5)),
                      length=0.055, r_base=0.009, mat_name=MAT_TENDON, region=foot_reg)

    def build_horror_details(self):
        """Adds high-detail horror anatomy bound to the 8 extra secondary bones + joint bone spurs."""
        # 1. Winged protruding scapulae (shoulder blades)
        for sx, reg in ((1.0, "L_SCAP"), (-1.0, "R_SCAP")):
            pts = [
                Vector((sx * 0.08, 0.05, 1.82)),
                Vector((sx * 0.17, 0.15, 1.89)),
                Vector((sx * 0.25, 0.23, 1.98)),
                Vector((sx * 0.29, 0.29, 2.05)),
            ]
            self.add_smooth_tube(pts, [0.048, 0.036, 0.022, 0.005], segs=4, sides=10, mat_name=MAT_SKIN, region=reg)
            # Dark chitin crest ridge along scapula edge
            ridge = [p + Vector((sx * 0.012, 0.028, 0.018)) for p in pts[:3]] + [pts[3] + Vector((sx * 0.01, 0.03, 0.025))]
            self.add_smooth_tube(ridge, [0.014, 0.016, 0.011, 0.003], segs=3, sides=8, mat_name=MAT_TENDON, region=reg)

        # 2. Bristling dorsal crest bone spikes
        for base, tip, reg in (
            (Vector((0.0, 0.08, 1.59)), Vector((0.0, 0.28, 1.66)), "SPK_MID"),
            (Vector((0.0, 0.06, 1.68)), Vector((0.0, 0.34, 1.79)), "SPK_MID"),
            (Vector((0.0, 0.02, 1.78)), Vector((0.0, 0.28, 1.93)), "SPK_MID"),
            (Vector((0.0, -0.02, 1.88)), Vector((0.0, 0.24, 2.07)), "SPK_UP"),
            (Vector((0.0, -0.07, 1.96)), Vector((0.0, 0.18, 2.16)), "SPK_UP"),
        ):
            mid = base.lerp(tip, 0.55) + Vector((0.0, 0.025, 0.02))
            self.add_smooth_tube([base, mid, tip], [0.024, 0.013, 0.003], segs=3, sides=8, mat_name=MAT_TENDON, region=reg)

        # 3. Wet stretching jaw-hinge sinew cords & sternocleidomastoid neck tendons
        for sx, reg in ((1.0, "L_JAWT"), (-1.0, "R_JAWT")):
            jpts = [
                Vector((sx * 0.088, -0.34, 2.10)),
                Vector((sx * 0.098, -0.43, 2.03)),
                Vector((sx * 0.090, -0.51, 1.96)),
            ]
            self.add_smooth_tube(jpts, [0.013, 0.009, 0.011], segs=3, sides=8, mat_name=MAT_CORE, region=reg)
            npts = [
                Vector((sx * 0.075, -0.10, 1.96)),
                Vector((sx * 0.088, -0.22, 2.04)),
                Vector((sx * 0.076, -0.32, 2.12)),
            ]
            self.add_smooth_tube(npts, [0.016, 0.012, 0.014], segs=3, sides=8, mat_name=MAT_TENDON, region="NECK")
            # Protruding collar bone ridge
            cpts = [
                Vector((sx * 0.03, -0.16, 1.95)),
                Vector((sx * 0.16, -0.12, 1.97)),
                Vector((sx * 0.28, -0.06, 1.94)),
            ]
            self.add_smooth_tube(cpts, [0.022, 0.017, 0.024], segs=3, sides=8, mat_name=MAT_SKIN, region=f"{'L' if sx > 0 else 'R'}_CLAV")

        # 4. Segmented bony vestigial tail
        t1_pts = [Vector((0.0, 0.16, 1.21)), Vector((0.0, 0.27, 1.15)), Vector((0.0, 0.36, 1.07))]
        t2_pts = [Vector((0.0, 0.36, 1.07)), Vector((0.0, 0.45, 0.99)), Vector((0.0, 0.54, 0.89))]
        self.add_smooth_tube(t1_pts, [0.044, 0.032, 0.025], segs=4, sides=10, mat_name=MAT_SKIN, region="TAIL1")
        self.add_smooth_tube(t2_pts, [0.025, 0.015, 0.004], segs=4, sides=8, mat_name=MAT_TENDON, region="TAIL2")
        for p, r, reg in (
            (Vector((0.0, 0.24, 1.19)), 0.012, "TAIL1"),
            (Vector((0.0, 0.33, 1.11)), 0.011, "TAIL1"),
            (Vector((0.0, 0.44, 1.01)), 0.009, "TAIL2"),
        ):
            self.add_smooth_tube([p, p + Vector((0.0, 0.04, 0.05))], [r, 0.003], segs=2, sides=6, mat_name=MAT_TENDON, region=reg)

        # 5. Elbow & heel bone spurs + gnarled knuckle nodes for terrifying silhouette
        for sx in (1.0, -1.0):
            pfx = "L" if sx > 0 else "R"
            elbow = Vector((sx * 0.43, 0.05, 1.32))
            self.add_smooth_tube([elbow, elbow + Vector((sx * 0.045, 0.085, 0.055))], [0.022, 0.004], segs=2, sides=7, mat_name=MAT_TENDON, region=f"{pfx}_ARM")
            heel = Vector((sx * 0.21, 0.17, 0.34))
            self.add_smooth_tube([heel, heel + Vector((0.0, 0.085, 0.045))], [0.020, 0.004], segs=2, sides=7, mat_name=MAT_TENDON, region=f"{pfx}_LEG")
            for c in get_claw_specs(sx):
                self.add_sphere_blob(c["k0"], (0.019, 0.019, 0.019), segs=8, rings=6, mat_name=MAT_TENDON, region=f"{pfx}_CLAW{c['idx']}")

    def finalize_mesh(self, mats):
        self.bm.verts.ensure_lookup_table()
        min_z = min(v.co.z for v in self.bm.verts)
        if abs(min_z) > 1e-5:
            bmesh.ops.translate(self.bm, verts=self.bm.verts, vec=Vector((0.0, 0.0, -min_z)))
        vert_regions = [self.regions[v[self.weight_tag_layer]] for v in self.bm.verts]
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces)

        mesh = bpy.data.meshes.new("BlindStalker_MeshData")
        self.bm.to_mesh(mesh)
        self.bm.free()

        obj = bpy.data.objects.new("BlindStalker_Mesh", mesh)
        bpy.context.scene.collection.objects.link(obj)
        for name in MAT_NAMES:
            obj.data.materials.append(mats[name])

        bpy.ops.object.select_all(action='DESELECT')
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.008)
        bpy.ops.object.mode_set(mode='OBJECT')

        return obj, vert_regions


# =============================================================================
# ARMATURE + REGION-ISOLATED NORMALIZED SKINNING (<= 4 INFLUENCES, 0 UNWEIGHTED)
# =============================================================================
def build_armature():
    arm_data = bpy.data.armatures.new("BlindStalker_RigData")
    arm_obj = bpy.data.objects.new("BlindStalker_Rig", arm_data)
    bpy.context.scene.collection.objects.link(arm_obj)
    bpy.ops.object.select_all(action='DESELECT')
    arm_obj.select_set(True)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode='EDIT')

    eb = arm_data.edit_bones
    created = {}
    for name, parent, head, tail, roll in BONE_DEFS:
        b = eb.new(name)
        b.head = head.copy()
        b.tail = tail.copy()
        b.use_deform = (name != "Root")
        d = (tail - head).normalized()
        # Deterministic anatomical roll: enforce local +X axis aligned along world +X
        # for EVERY spine, neck, head, jaw, arm, claw, and leg bone!
        # Right-hand rule around +X:
        #   bone +Z (spine/neck): +X pitches BACK (+Y), -X pitches FORWARD (-Y)
        #   bone -Y (head/jaw):   +X pitches DOWN (-Z), -X pitches UP (+Z)
        #   bone -Z (arm/leg):    +X swings FORWARD (-Y), -X swings BACK (+Y)
        if "EarFrill" in name:
            b.align_roll(Vector((0, 0, 1)))
        elif "RibCage" in name or "Clavicle" in name:
            b.align_roll(Vector((0, 0, 1)))
        else:
            # Project world +X perpendicular to bone axis, compute target +Z = (+X) x (d)
            x_proj = Vector((1, 0, 0)) - d * d.x
            if x_proj.length > 0.05:
                x_proj.normalize()
                z_tgt = x_proj.cross(d).normalized()
                b.align_roll(z_tgt)
                # Verify local +X actually aligns with world +X
                if b.x_axis.x < 0.0:
                    b.roll += math.pi
        if parent is not None:
            b.parent = created[parent]
            if (b.head - created[parent].tail).length < 1e-4:
                b.use_connect = True
        created[name] = b

    bpy.ops.object.mode_set(mode='OBJECT')
    arm_obj.show_in_front = True
    return arm_obj


def seg_dist(p, a, b):
    ab = b - a
    denom = ab.dot(ab)
    if denom < 1e-10:
        return (p - a).length, 0.0
    t = max(0.0, min(1.0, (p - a).dot(ab) / denom))
    return (p - (a + ab * t)).length, t


def assign_anatomical_weights(mesh_obj, arm_obj, vert_regions):
    deform_bones = [name for name, *_ in BONE_DEFS if name != "Root"]
    vgroups = {name: mesh_obj.vertex_groups.new(name=name) for name in deform_bones}

    region_chains = {
        "TORSO":   ["Pelvis", "Spine1", "Spine2", "Spine3_Chest"],
        "PELVIS":  ["Pelvis", "Spine1"],
        "SPINE1":  ["Pelvis", "Spine1", "Spine2"],
        "SPINE2":  ["Spine1", "Spine2", "Spine3_Chest"],
        "SPINE3":  ["Spine2", "Spine3_Chest"],
        "NECK":    ["Spine3_Chest", "Neck1", "Neck2", "Head"],
        "HEAD":    ["Head"],
        "JAW":     ["Jaw"],
        "L_EAR":   ["Head", "L_EarFrill_Base", "L_EarFrill_Tip"],
        "R_EAR":   ["Head", "R_EarFrill_Base", "R_EarFrill_Tip"],
        "L_SCAP":  ["Spine3_Chest", "L_ShoulderBlade"],
        "R_SCAP":  ["Spine3_Chest", "R_ShoulderBlade"],
        "SPK_MID": ["Spine2", "Spine_Spike_Mid"],
        "SPK_UP":  ["Spine3_Chest", "Spine_Spike_Upper"],
        "L_JAWT":  ["Head", "Jaw", "L_JawTendon"],
        "R_JAWT":  ["Head", "Jaw", "R_JawTendon"],
        "TAIL1":   ["Pelvis", "Tail_Vestige_1", "Tail_Vestige_2"],
        "TAIL2":   ["Tail_Vestige_1", "Tail_Vestige_2"],
        "L_RIB":   ["Spine2", "Spine3_Chest", "L_RibCage"],
        "R_RIB":   ["Spine2", "Spine3_Chest", "R_RibCage"],
        "L_CLAV":  ["Spine3_Chest", "L_Clavicle", "L_UpperArm"],
        "R_CLAV":  ["Spine3_Chest", "R_Clavicle", "R_UpperArm"],
        "L_ARM":   ["L_Clavicle", "L_UpperArm", "L_Forearm", "L_Hand"],
        "L_HAND":  ["L_Forearm", "L_Hand"],
        "R_ARM":   ["R_Clavicle", "R_UpperArm", "R_Forearm", "R_Hand"],
        "R_HAND":  ["R_Forearm", "R_Hand"],
        "L_LEG":   ["Pelvis", "L_Thigh", "L_Shin", "L_Metatarsal", "L_Foot"],
        "L_FOOT":  ["L_Metatarsal", "L_Foot", "L_Toe"],
        "L_TOE":   ["L_Foot", "L_Toe"],
        "R_LEG":   ["Pelvis", "R_Thigh", "R_Shin", "R_Metatarsal", "R_Foot"],
        "R_FOOT":  ["R_Metatarsal", "R_Foot", "R_Toe"],
        "R_TOE":   ["R_Foot", "R_Toe"],
    }
    for pfx in ("L", "R"):
        for ci in range(1, 5):
            region_chains[f"{pfx}_CLAW{ci}"] = [f"{pfx}_Hand", f"{pfx}_Claw{ci}_Base", f"{pfx}_Claw{ci}_Tip"]

    for vi, v in enumerate(mesh_obj.data.vertices):
        reg = vert_regions[vi]
        chain = region_chains[reg]
        if len(chain) == 1:
            vgroups[chain[0]].add([vi], 1.0, 'REPLACE')
            continue

        p = v.co
        raw = []
        for bname in chain:
            _, h, t = BONE_MAP[bname]
            d, _ = seg_dist(p, h, t)
            if "CLAW" in reg or "EAR" in reg:
                power = 4.6
                bias = 0.25 if bname in ("Head", "L_Hand", "R_Hand") else 1.0
            elif "RIB" in reg:
                power = 3.6
                bias = 1.65 if bname.endswith("RibCage") else 0.72
            elif reg in ("L_ARM", "R_ARM", "L_LEG", "R_LEG", "L_FOOT", "R_FOOT"):
                power = 4.2
                bias = 1.0
            else:
                power = 3.2
                bias = 2.0 if (reg == bname.upper() or (reg == "SPINE3" and bname == "Spine3_Chest")) else 1.0
            w = bias / ((d + 0.028) ** power)
            raw.append((bname, w))

        raw.sort(key=lambda x: x[1], reverse=True)
        top = raw[:4]
        total = sum(w for _, w in top)
        for bname, w in top:
            nw = w / total
            if nw > 0.004:
                vgroups[bname].add([vi], nw, 'REPLACE')

    # Re-normalize strictly after threshold pruning
    for v in mesh_obj.data.vertices:
        groups = [g for g in v.groups if g.weight > 0.0]
        s = sum(g.weight for g in groups)
        if s > 1e-8:
            for g in groups:
                g.weight /= s

    mesh_obj.parent = arm_obj
    mod = mesh_obj.modifiers.new(name="Armature", type='ARMATURE')
    mod.object = arm_obj
    mod.use_vertex_groups = True

    unweighted = 0
    max_inf = 0
    max_sum_err = 0.0
    for v in mesh_obj.data.vertices:
        nz = [g.weight for g in v.groups if g.weight > 1e-5]
        if not nz:
            unweighted += 1
        max_inf = max(max_inf, len(nz))
        max_sum_err = max(max_sum_err, abs(sum(nz) - 1.0))

    assert unweighted == 0, f"Unweighted vertices: {unweighted}"
    assert max_inf <= 4, f"Max influences exceeded 4: {max_inf}"
    assert max_sum_err < 1e-3, f"Normalization error: {max_sum_err}"
    return unweighted, max_inf, max_sum_err


# =============================================================================
# ANALYTICAL FK + DIGITIGRADE 3-SEGMENT LEG IK SOLVER (ZERO FOOT SLIDING!)
# =============================================================================
def euler_q(rx_deg, ry_deg, rz_deg):
    return Euler((math.radians(rx_deg), math.radians(ry_deg), math.radians(rz_deg)), 'XYZ').to_quaternion()


def arm_rot_q(arm_data, wm, bname, rx_deg=0.0, ry_deg=0.0, rz_deg=0.0):
    """
    Rotate bone around EXACT ARMATURE-SPACE axes (X=pitch, Y=roll, Z=yaw)
    completely independent of EditBone roll!
      Right-hand rule around +X (creature faces -Y, up +Z, left +X):
        Spine/Neck (+Z): +rx pitches FORWARD (-Y), -rx arches BACK (+Y)
        Head/Jaw   (-Y): +rx pitches DOWN (-Z / opens jaw), -rx pitches UP (+Z)
        Arms       (-Z): -rx swings FORWARD (-Y), +rx swings BACK (+Y)
    """
    parent = BONE_MAP[bname][0]
    b_rest = arm_data.bones[bname].matrix_local
    if parent is None:
        unrot = b_rest.to_3x3().normalized()
    else:
        p_rest = arm_data.bones[parent].matrix_local
        unrot = (wm[parent] @ (p_rest.inverted() @ b_rest)).to_3x3().normalized()
    r_arm = Euler((math.radians(rx_deg), math.radians(ry_deg), math.radians(rz_deg)), 'XYZ').to_matrix()
    return (unrot.inverted() @ r_arm @ unrot).to_quaternion()


def set_arm_rot(arm_data, pl, pq, bname, rx_deg=0.0, ry_deg=0.0, rz_deg=0.0):
    """Compute live parent world mats and apply exact armature-space rotation to bname."""
    wm = compute_bone_world_mats(arm_data, pq, pl)
    pq[bname] = arm_rot_q(arm_data, wm, bname, rx_deg, ry_deg, rz_deg)


def solve_two_bone_ik(a, b, len1, len2, pole_dir):
    """Exact law-of-cosines 2-bone IK returning world knee position."""
    vec = b - a
    d = vec.length
    d_clamped = max(abs(len1 - len2) + 0.005, min(len1 + len2 - 0.005, d))
    axis = vec.normalized() if d > 1e-6 else Vector((0, 0, -1))
    cos_a = max(-1.0, min(1.0, (len1 * len1 + d_clamped * d_clamped - len2 * len2) / (2.0 * len1 * d_clamped)))
    sin_a = math.sqrt(max(0.0, 1.0 - cos_a * cos_a))
    bend = (pole_dir - axis * pole_dir.dot(axis))
    if bend.length < 1e-5:
        bend = Vector((0, -1, 0))
    bend.normalize()
    return a + axis * (len1 * cos_a) + bend * (len1 * sin_a)


def compute_bone_world_mats(arm_data, pose_quats, pose_locs):
    """Compute armature-space posed 4x4 matrix for every bone."""
    world = {}
    for name, parent, _, _, _ in BONE_DEFS:
        b = arm_data.bones[name]
        b_rest = b.matrix_local
        if parent is None:
            local_rest = b_rest
            p_world = Matrix.Identity(4)
        else:
            p_rest = arm_data.bones[parent].matrix_local
            local_rest = p_rest.inverted() @ b_rest
            p_world = world[parent]
        loc = pose_locs.get(name, Vector((0, 0, 0)))
        q = pose_quats.get(name, Quaternion((1, 0, 0, 0)))
        basis = Matrix.Translation(loc) @ q.to_matrix().to_4x4()
        world[name] = p_world @ local_rest @ basis
    return world


def aim_bone_quat(arm_data, world_mats, bname, desired_dir_arm):
    """Compute local pose quaternion aligning bone's +Y axis to desired_dir_arm."""
    _, parent, _, _, _ = next(d for d in BONE_DEFS if d[0] == bname)
    b_rest = arm_data.bones[bname].matrix_local
    p_rest = arm_data.bones[parent].matrix_local
    unrot = world_mats[parent] @ (p_rest.inverted() @ b_rest)
    unrot_rot = unrot.to_3x3().normalized()
    cur_dir = (unrot_rot @ Vector((0, 1, 0))).normalized()
    tgt = desired_dir_arm.normalized()
    q_arm = cur_dir.rotation_difference(tgt)
    rot_local = unrot_rot.inverted() @ q_arm.to_matrix() @ unrot_rot
    return rot_local.to_quaternion()


def apply_digitigrade_leg_ik(arm_data, pose_quats, pose_locs, side, ball_target, toe_pitch_deg=0.0):
    """
    Solves L/R Thigh -> Shin -> Metatarsal -> Foot -> Toe so the ball of the foot
    locks onto ball_target (exact world Z=0.045 when planted on floor = zero sliding!).
    """
    sx = float(side)
    pfx = "L" if side > 0 else "R"
    th, sh, mt, ft, to = f"{pfx}_Thigh", f"{pfx}_Shin", f"{pfx}_Metatarsal", f"{pfx}_Foot", f"{pfx}_Toe"

    len_th = (BONE_MAP[th][2] - BONE_MAP[th][1]).length
    len_sh = (BONE_MAP[sh][2] - BONE_MAP[sh][1]).length
    len_mt = (BONE_MAP[mt][2] - BONE_MAP[mt][1]).length
    rest_mt_vec = BONE_MAP[mt][1] - BONE_MAP[mt][2]  # ball -> ankle offset

    # Recompute current pelvis world matrix to get live hip position
    wm = compute_bone_world_mats(arm_data, pose_quats, pose_locs)
    hip_cur = (wm["Pelvis"] @ (arm_data.bones["Pelvis"].matrix_local.inverted() @ arm_data.bones[th].matrix_local)).translation

    # Keep hock/ankle naturally tilted slightly backward (+Y) and raised above ball
    lift_t = max(0.0, min(1.0, (ball_target.z - 0.045) / 0.22))
    ankle_off = Vector((0.0, 0.26 - 0.05 * lift_t, 0.295 - 0.04 * lift_t))
    ankle_target = ball_target + ankle_off.normalized() * len_mt
    # Prevent leg over-extension if pelvis rises slightly
    max_reach = len_th + len_sh - 0.025
    if (ankle_target - hip_cur).length > max_reach:
        ankle_target = hip_cur + (ankle_target - hip_cur).normalized() * max_reach

    pole = Vector((sx * 0.20, -1.0, 0.14)).normalized()
    knee_pos = solve_two_bone_ik(hip_cur, ankle_target, len_th, len_sh, pole)

    # Set Thigh
    q_th = aim_bone_quat(arm_data, wm, th, knee_pos - hip_cur)
    pose_quats[th] = q_th
    wm = compute_bone_world_mats(arm_data, pose_quats, pose_locs)

    # Set Shin
    q_sh = aim_bone_quat(arm_data, wm, sh, ankle_target - knee_pos)
    pose_quats[sh] = q_sh
    wm = compute_bone_world_mats(arm_data, pose_quats, pose_locs)

    # Set Metatarsal -> ball
    q_mt = aim_bone_quat(arm_data, wm, mt, ball_target - ankle_target)
    pose_quats[mt] = q_mt
    wm = compute_bone_world_mats(arm_data, pose_quats, pose_locs)

    # Set Foot flat on floor when planted (or pitched downward slightly when airborne)
    rad_p = math.radians(toe_pitch_deg)
    foot_dir = Vector((0.0, -math.cos(rad_p), -math.sin(rad_p)))
    q_ft = aim_bone_quat(arm_data, wm, ft, foot_dir)
    pose_quats[ft] = q_ft
    wm = compute_bone_world_mats(arm_data, pose_quats, pose_locs)

    toe_dir = Vector((0.0, -math.cos(rad_p * 1.25), -math.sin(rad_p * 1.25)))
    pose_quats[to] = aim_bone_quat(arm_data, wm, to, toe_dir)


# =============================================================================
# 13 PROCEDURAL ANIMATION CLIPS
# =============================================================================
def reset_pose(arm_obj):
    for pb in arm_obj.pose.bones:
        pb.rotation_mode = 'QUATERNION'
        pb.location = (0.0, 0.0, 0.0)
        pb.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
        pb.scale = (1.0, 1.0, 1.0)


def smoothstep(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def swing_foot_curve(u, stride_half, lift_height):
    """
    u in [0, 1):
      [0.0, 0.5): stance phase (ball glides straight backward from -stride_half to +stride_half at Z=0.045)
      [0.5, 1.0): swing phase (smooth forward arc lifting up by lift_height)
    """
    if u < 0.5:
        s = u / 0.5
        y = -0.09 - stride_half * (1.0 - 2.0 * s)
        z = 0.045
        pitch = 4.0 * max(0.0, (s - 0.72) / 0.28)
    else:
        s = (u - 0.5) / 0.5
        y = -0.09 + stride_half * (1.0 - 2.0 * smoothstep(s))
        z = 0.045 + lift_height * math.sin(s * math.pi)
        pitch = 22.0 * math.sin(s * math.pi) - 6.0 * (1.0 - s)
    return y, z, pitch


def set_claw_pose(pose_quats, pfx, base_curl, tip_curl, splay=0.0, phase=0.0, twitch=0.0):
    """Individually curl, splay & twitch all 4 articulated claws on one hand."""
    sx = 1.0 if pfx == "L" else -1.0
    for ci in range(1, 5):
        off = (ci - 2.5) * splay * sx
        wobble = twitch * math.sin(phase + ci * 1.45)
        pose_quats[f"{pfx}_Claw{ci}_Base"] = euler_q(base_curl + wobble, 0.0, off)
        pose_quats[f"{pfx}_Claw{ci}_Tip"] = euler_q(tip_curl + wobble * 1.35, 0.0, off * 0.4)


def bake_clip(arm_obj, name, n_frames, eval_fn, step=2, loop=True):
    """Evaluates pose_fn(u) densely & inserts clean normalized quaternion keyframes."""
    act = bpy.data.actions.new(name=name)
    act.use_fake_user = True
    arm_obj.animation_data.action = act
    reset_pose(arm_obj)

    arm_data = arm_obj.data
    frames = list(range(1, n_frames + 1, step))
    if frames[-1] != n_frames:
        frames.append(n_frames)
    if loop:
        # Include exact loop closure frame (n_frames + 1) matching frame 1 for looping clips
        end_frame = n_frames + 1
        if end_frame not in frames:
            frames.append(end_frame)
    else:
        end_frame = n_frames

    prev_q = {}
    for f in frames:
        if loop:
            u = 0.0 if f == end_frame else (f - 1) / float(n_frames)
        else:
            u = (f - 1) / float(max(1, n_frames - 1))
        pose_locs = {}
        pose_quats = {}
        eval_fn(arm_data, u, pose_locs, pose_quats)

        for bname, *_ in BONE_DEFS:
            pb = arm_obj.pose.bones[bname]
            pb.rotation_mode = 'QUATERNION'
            q = pose_quats.get(bname, Quaternion((1, 0, 0, 0))).normalized()
            # Keep quaternion hemisphere consistent (prevents 360° flips!)
            if bname in prev_q and prev_q[bname].dot(q) < 0.0:
                q = Quaternion((-q.w, -q.x, -q.y, -q.z))
            prev_q[bname] = q
            pb.rotation_quaternion = q
            pb.keyframe_insert(data_path="rotation_quaternion", frame=f)

            if bname in ("Root", "Pelvis"):
                pb.location = pose_locs.get(bname, Vector((0, 0, 0)))
                pb.keyframe_insert(data_path="location", frame=f)

    act.use_frame_range = True
    act.frame_start = 1
    act.frame_end = end_frame

    track = arm_obj.animation_data.nla_tracks.new()
    track.name = name
    strip = track.strips.new(name, 1, act)
    strip.action_frame_start = 1
    strip.action_frame_end = end_frame
    strip.frame_end = end_frame
    track.mute = True
    arm_obj.animation_data.action = None
    return act


def build_all_animations(arm_obj):
    arm_obj.animation_data_create()
    actions = []

    def set_extra_horror_bones(pq, bristle=0.0, scap_flare=0.0, jaw_t=0.0, tail_sway=0.0, tail_curl=0.0):
        pq["L_ShoulderBlade"] = euler_q(-scap_flare * 0.5, -scap_flare * 0.4,  scap_flare)
        pq["R_ShoulderBlade"] = euler_q(-scap_flare * 0.5,  scap_flare * 0.4, -scap_flare)
        pq["Spine_Spike_Mid"] = euler_q(bristle, 0.0, 0.0)
        pq["Spine_Spike_Upper"] = euler_q(bristle * 1.15, 0.0, 0.0)
        pq["L_JawTendon"] = euler_q(jaw_t, 0.0, -jaw_t * 0.15)
        pq["R_JawTendon"] = euler_q(jaw_t, 0.0,  jaw_t * 0.15)
        pq["Tail_Vestige_1"] = euler_q(tail_curl, tail_sway * 0.5, tail_sway)
        pq["Tail_Vestige_2"] = euler_q(tail_curl * 1.25, tail_sway * 0.6, tail_sway * 1.3)

    # 1. Idle_Listen (90f seamless loop, 3.0s @ 30fps)
    # Exact armature-space rotations via set_arm_rot:
    #   Spine/Neck (+Z): +rx FORWARD (-Y), -rx BACK (+Y)
    #   Head/Jaw   (-Y): +rx DOWN (-Z / opens jaw), -rx UP (+Z)
    #   Arms       (-Z): -rx FORWARD (-Y), +rx BACK (+Y)
    def anim_idle(arm_data, u, pl, pq):
        w = 2.0 * math.pi * u
        breath = math.sin(w * 2.0)
        cock = (
            math.exp(-((u - 0.24) / 0.08) ** 2) * 1.0
            - math.exp(-((u - 0.68) / 0.09) ** 2) * 0.92
        )
        twitch = math.sin(w * 11.0) * math.exp(-((u - 0.28) / 0.06) ** 2)
        pl["Pelvis"] = Vector((0.015 * math.sin(w), 0.0, 0.022 * breath))
        set_arm_rot(arm_data, pl, pq, "Pelvis", 2.0 * breath, 1.5 * math.sin(w), 2.5 * math.sin(w))
        set_arm_rot(arm_data, pl, pq, "Spine1", 3.0 - 3.0 * breath, 0.0, -2.0 * math.sin(w))
        set_arm_rot(arm_data, pl, pq, "Spine2", 3.5 - 4.0 * breath, 0.0, -2.0 * math.sin(w))
        set_arm_rot(arm_data, pl, pq, "Spine3_Chest", 4.0 - 5.0 * breath, 0.0, 1.5 * cock)
        rib_exp = 6.5 * breath
        pq["L_RibCage"] = euler_q(-rib_exp * 0.35, -rib_exp, rib_exp * 0.45)
        pq["R_RibCage"] = euler_q(-rib_exp * 0.35,  rib_exp, -rib_exp * 0.45)
        set_arm_rot(arm_data, pl, pq, "Neck1", 3.0 + 3.0 * breath, 5.0 * cock, -4.0 * cock)
        set_arm_rot(arm_data, pl, pq, "Neck2", -2.0, 8.0 * cock, -8.0 * cock)
        set_arm_rot(arm_data, pl, pq, "Head", -3.0 + 4.0 * abs(cock), 20.0 * cock + 4.0 * twitch, -14.0 * cock)
        set_arm_rot(arm_data, pl, pq, "Jaw", 10.0 + 6.0 * (0.5 + 0.5 * breath) + 3.5 * math.sin(w * 13.0) ** 2, 0.0, 0.0)
        ear_t_l = 12.0 * math.sin(w * 3.0) + 14.0 * math.exp(-((u - 0.27) / 0.04) ** 2)
        ear_t_r = 11.0 * math.sin(w * 3.0 + 1.8) + 15.0 * math.exp(-((u - 0.70) / 0.04) ** 2)
        pq["L_EarFrill_Base"] = euler_q(4.0, 0.0, -8.0 - ear_t_l * 0.7)
        pq["L_EarFrill_Tip"] = euler_q(0.0, 0.0, -6.0 - ear_t_l * 1.1)
        pq["R_EarFrill_Base"] = euler_q(4.0, 0.0,  8.0 + ear_t_r * 0.7)
        pq["R_EarFrill_Tip"] = euler_q(0.0, 0.0,  6.0 + ear_t_r * 1.1)
        set_arm_rot(arm_data, pl, pq, "L_UpperArm", -8.0 - 3.0 * breath, 6.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "L_Forearm", -14.0 - 4.0 * math.sin(w - 0.4), 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "L_Hand", 6.0 * math.sin(w - 0.8), 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "R_UpperArm", -8.0 - 3.0 * breath, -6.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "R_Forearm", -14.0 - 4.0 * math.sin(w - 0.2), 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "R_Hand", 6.0 * math.sin(w - 0.6), 0.0, 0.0)
        set_claw_pose(pq, "L", 14.0 + 5.0 * breath, 22.0 + 6.0 * breath, splay=4.0, phase=w * 2.0, twitch=7.0)
        set_claw_pose(pq, "R", 14.0 + 5.0 * breath, 22.0 + 6.0 * breath, splay=4.0, phase=w * 2.0 + 1.1, twitch=7.0)
        set_extra_horror_bones(pq, bristle=4.0 * breath, scap_flare=6.0 + 4.0 * breath, jaw_t=6.0 * (0.5 + 0.5 * breath), tail_sway=8.0 * math.sin(w), tail_curl=5.0 * breath)
        apply_digitigrade_leg_ik(arm_data, pq, pl, +1, Vector(( 0.21, -0.09, 0.045)), 0.0)
        apply_digitigrade_leg_ik(arm_data, pq, pl, -1, Vector((-0.21, -0.09, 0.045)), 0.0)

    actions.append(bake_clip(arm_obj, "Idle_Listen", 90, anim_idle, step=2))

    # 2. Walk_Stalk (48f seamless loop, 1.6s @ 30fps)
    def anim_walk(arm_data, u, pl, pq):
        w = 2.0 * math.pi * u
        sway = math.sin(w)
        bob = -0.045 + 0.042 * abs(math.cos(w))
        pl["Pelvis"] = Vector((0.045 * sway, 0.0, bob))
        set_arm_rot(arm_data, pl, pq, "Pelvis", 5.0, -4.0 * sway, -8.0 * sway)
        set_arm_rot(arm_data, pl, pq, "Spine1", 6.0, 2.0 * sway, 5.5 * sway)
        set_arm_rot(arm_data, pl, pq, "Spine2", 7.0, 2.5 * sway, 6.5 * sway)
        set_arm_rot(arm_data, pl, pq, "Spine3_Chest", 6.0, 1.5 * sway, 5.0 * sway)
        br = math.sin(w * 2.0)
        pq["L_RibCage"] = euler_q(-2.0 * br, -4.5 * br, 2.0 * br)
        pq["R_RibCage"] = euler_q(-2.0 * br,  4.5 * br, -2.0 * br)
        set_arm_rot(arm_data, pl, pq, "Neck1", -4.0, 0.0, -4.0 * sway)
        set_arm_rot(arm_data, pl, pq, "Neck2", -6.0, 6.0 * sway, -8.0 * sway)
        set_arm_rot(arm_data, pl, pq, "Head", -12.0, 10.0 * sway, -12.0 * sway)
        set_arm_rot(arm_data, pl, pq, "Jaw", 14.0 + 4.0 * br, 0.0, 0.0)
        pq["L_EarFrill_Base"] = euler_q(6.0, 0.0, -10.0 - 8.0 * math.sin(w * 2.0))
        pq["L_EarFrill_Tip"] = euler_q(0.0, 0.0, -10.0 - 6.0 * math.sin(w * 2.0 - 0.5))
        pq["R_EarFrill_Base"] = euler_q(6.0, 0.0,  10.0 + 8.0 * math.sin(w * 2.0 + 1.0))
        pq["R_EarFrill_Tip"] = euler_q(0.0, 0.0,  10.0 + 6.0 * math.sin(w * 2.0 + 0.5))
        set_arm_rot(arm_data, pl, pq, "L_UpperArm", -24.0 * math.cos(w) - 16.0, 8.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "L_Forearm", -26.0 - 12.0 * math.sin(w), 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "L_Hand", 12.0 * math.cos(w - 0.7), 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "R_UpperArm",  24.0 * math.cos(w) - 16.0, -8.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "R_Forearm", -26.0 + 12.0 * math.sin(w), 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "R_Hand", -12.0 * math.cos(w - 0.7), 0.0, 0.0)
        set_claw_pose(pq, "L", 18.0 + 6.0 * math.sin(w - 0.5), 24.0, splay=6.0, phase=w, twitch=5.0)
        set_claw_pose(pq, "R", 18.0 - 6.0 * math.sin(w - 0.5), 24.0, splay=6.0, phase=w + 1.5, twitch=5.0)
        set_extra_horror_bones(pq, bristle=8.0 + 3.0 * br, scap_flare=10.0 + 4.0 * br, jaw_t=9.0, tail_sway=14.0 * sway, tail_curl=-6.0)
        ly, lz, lp = swing_foot_curve(u, stride_half=0.28, lift_height=0.19)
        ry, rz, rp = swing_foot_curve((u + 0.5) % 1.0, stride_half=0.28, lift_height=0.19)
        apply_digitigrade_leg_ik(arm_data, pq, pl, +1, Vector(( 0.21, ly, lz)), lp)
        apply_digitigrade_leg_ik(arm_data, pq, pl, -1, Vector((-0.21, ry, rz)), rp)

    actions.append(bake_clip(arm_obj, "Walk_Stalk", 48, anim_walk, step=2))

    # 3. Run_Chase (24f seamless loop, 0.8s @ 30fps)
    def anim_run(arm_data, u, pl, pq):
        w = 2.0 * math.pi * u
        sway = math.sin(w)
        bound = abs(math.cos(w))
        pl["Pelvis"] = Vector((0.055 * sway, -0.06, -0.14 + 0.14 * bound))
        set_arm_rot(arm_data, pl, pq, "Pelvis", 14.0, -5.0 * sway, -10.0 * sway)
        set_arm_rot(arm_data, pl, pq, "Spine1", 12.0, 0.0, 8.0 * sway)
        set_arm_rot(arm_data, pl, pq, "Spine2", 12.0, 0.0, 8.0 * sway)
        set_arm_rot(arm_data, pl, pq, "Spine3_Chest", 10.0, 0.0, 6.0 * sway)
        pq["L_RibCage"] = euler_q(-3.0 * bound, -7.0 * bound, 3.0)
        pq["R_RibCage"] = euler_q(-3.0 * bound,  7.0 * bound, -3.0)
        set_arm_rot(arm_data, pl, pq, "Neck1", -12.0, 0.0, -4.0 * sway)
        set_arm_rot(arm_data, pl, pq, "Neck2", -12.0, 0.0, -4.0 * sway)
        set_arm_rot(arm_data, pl, pq, "Head", -18.0, 4.0 * sway, -6.0 * sway)
        set_arm_rot(arm_data, pl, pq, "Jaw", 44.0 + 8.0 * bound, 0.0, 0.0)
        pq["L_EarFrill_Base"] = euler_q(-12.0, -14.0, -28.0)
        pq["L_EarFrill_Tip"] = euler_q(-10.0, -12.0, -20.0)
        pq["R_EarFrill_Base"] = euler_q(-12.0,  14.0,  28.0)
        pq["R_EarFrill_Tip"] = euler_q(-10.0,  12.0,  20.0)
        set_arm_rot(arm_data, pl, pq, "L_UpperArm", -50.0 * math.cos(w) - 24.0, 14.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "L_Forearm", -48.0 - 16.0 * math.sin(w), 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "L_Hand", 18.0 * math.cos(w - 0.6), 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "R_UpperArm",  50.0 * math.cos(w) - 24.0, -14.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "R_Forearm", -48.0 + 16.0 * math.sin(w), 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "R_Hand", -18.0 * math.cos(w - 0.6), 0.0, 0.0)
        set_claw_pose(pq, "L", 28.0, 36.0, splay=10.0, phase=w * 2.0, twitch=6.0)
        set_claw_pose(pq, "R", 28.0, 36.0, splay=10.0, phase=w * 2.0 + 1.0, twitch=6.0)
        set_extra_horror_bones(pq, bristle=24.0 + 6.0 * bound, scap_flare=18.0 + 6.0 * bound, jaw_t=26.0, tail_sway=18.0 * sway, tail_curl=-18.0)
        ly, lz, lp = swing_foot_curve(u, stride_half=0.40, lift_height=0.28)
        ry, rz, rp = swing_foot_curve((u + 0.5) % 1.0, stride_half=0.40, lift_height=0.28)
        apply_digitigrade_leg_ik(arm_data, pq, pl, +1, Vector(( 0.22, ly, lz)), lp)
        apply_digitigrade_leg_ik(arm_data, pq, pl, -1, Vector((-0.22, ry, rz)), rp)

    actions.append(bake_clip(arm_obj, "Run_Chase", 24, anim_run, step=1))

    # 4. Attack_Lunge (36f, 1.2s @ 30fps) — coil back -> explosive FORWARD double-claw slash + wide jaw snap -> recover!
    def anim_attack(arm_data, u, pl, pq):
        if u < 0.30:
            t = smoothstep(u / 0.30)
            pel_y, pel_z = 0.22 * t, -0.22 * t
            sp_fwd, hd_up, jaw_p = -10.0 * t, -12.0 * t, 4.0 * t
            arm_fwd, arm_out, fa_fwd = 36.0 * t, 38.0 * t, -34.0 * t
            rib, ear_f, c_base, c_tip, splay = -4.0 * t, 18.0 * t, -12.0 * t, -6.0 * t, 16.0 * t
            r_ball = Vector((-0.23, -0.18 * t - 0.09, 0.045))
        elif u < 0.52:
            t = smoothstep((u - 0.30) / 0.22)
            pel_y, pel_z = 0.22 - 0.62 * t, -0.22 + 0.26 * t
            sp_fwd, hd_up, jaw_p = -10.0 + 26.0 * t, -12.0 - 12.0 * t, 4.0 + 54.0 * t
            arm_fwd, arm_out, fa_fwd = 36.0 - 128.0 * t, 38.0 - 52.0 * t, -34.0 - 18.0 * t
            rib, ear_f, c_base, c_tip, splay = -4.0 + 14.0 * t, 18.0 + 20.0 * t, -12.0 + 42.0 * t, -6.0 + 52.0 * t, 16.0 - 6.0 * t
            r_ball = Vector((-0.23, -0.27 - 0.14 * t, 0.045 + 0.06 * math.sin(t * math.pi)))
        elif u < 0.72:
            t = smoothstep((u - 0.52) / 0.20)
            pel_y, pel_z = -0.40 + 0.12 * t, 0.04 - 0.14 * t
            sp_fwd, hd_up, jaw_p = 16.0 - 6.0 * t, -24.0 + 28.0 * t, 58.0 - 30.0 * t
            arm_fwd, arm_out, fa_fwd = -92.0 + 68.0 * t, -14.0 - 8.0 * t, -52.0 + 22.0 * t
            rib, ear_f, c_base, c_tip, splay = 10.0 - 6.0 * t, 38.0 - 16.0 * t, 30.0 + 12.0 * t, 46.0, 10.0 - 4.0 * t
            r_ball = Vector((-0.23, -0.41 + 0.12 * t, 0.045))
        else:
            t = smoothstep((u - 0.72) / 0.28)
            pel_y, pel_z = -0.28 * (1.0 - t), -0.10 * (1.0 - t)
            sp_fwd, hd_up, jaw_p = 10.0 * (1.0 - t), 4.0 * (1.0 - t), 28.0 * (1.0 - t)
            arm_fwd, arm_out, fa_fwd = -24.0 * (1.0 - t), -22.0 * (1.0 - t), -30.0 * (1.0 - t)
            rib, ear_f, c_base, c_tip, splay = 4.0 * (1.0 - t), 22.0 * (1.0 - t), 42.0 * (1.0 - t) + 12.0 * t, 46.0 * (1.0 - t) + 20.0 * t, 6.0
            r_ball = Vector((-0.23, -0.29 * (1.0 - t) - 0.09 * t, 0.045))

        pl["Pelvis"] = Vector((0.0, pel_y, pel_z))
        set_arm_rot(arm_data, pl, pq, "Pelvis", sp_fwd * 0.45, 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "Spine1", sp_fwd * 0.55, 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "Spine2", sp_fwd * 0.65, 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "Spine3_Chest", sp_fwd * 0.65, 0.0, 0.0)
        pq["L_RibCage"] = euler_q(-rib * 0.3, -rib, rib * 0.3)
        pq["R_RibCage"] = euler_q(-rib * 0.3,  rib, -rib * 0.3)
        set_arm_rot(arm_data, pl, pq, "Neck1", -sp_fwd * 0.35, 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "Neck2", hd_up * 0.35, 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "Head", hd_up, 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "Jaw", jaw_p, 0.0, 0.0)
        pq["L_EarFrill_Base"] = euler_q(0.0, 0.0, ear_f * 0.5)
        pq["L_EarFrill_Tip"] = euler_q(0.0, 0.0, ear_f * 0.7)
        pq["R_EarFrill_Base"] = euler_q(0.0, 0.0, -ear_f * 0.5)
        pq["R_EarFrill_Tip"] = euler_q(0.0, 0.0, -ear_f * 0.7)
        set_arm_rot(arm_data, pl, pq, "L_UpperArm", arm_fwd, arm_out, 0.0)
        set_arm_rot(arm_data, pl, pq, "L_Forearm", fa_fwd, 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "L_Hand", -12.0, 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "R_UpperArm", arm_fwd, -arm_out, 0.0)
        set_arm_rot(arm_data, pl, pq, "R_Forearm", fa_fwd, 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "R_Hand", -12.0, 0.0, 0.0)
        set_claw_pose(pq, "L", c_base, c_tip, splay=splay)
        set_claw_pose(pq, "R", c_base, c_tip, splay=splay)
        set_extra_horror_bones(pq, bristle=26.0, scap_flare=22.0, jaw_t=max(0.0, jaw_p * 0.55), tail_sway=0.0, tail_curl=-14.0)
        apply_digitigrade_leg_ik(arm_data, pq, pl, +1, Vector((0.23, -0.09, 0.045)), 0.0)
        apply_digitigrade_leg_ik(arm_data, pq, pl, -1, r_ball, 0.0)

    actions.append(bake_clip(arm_obj, "Attack_Lunge", 36, anim_attack, step=1))

    # 5. Scream_Alert (48f, 1.6s @ 30fps) — rears UP TALL (-rx spine), head thrown BACK (-rx head), jaw unhinges 60° (+rx jaw)!
    def anim_scream(arm_data, u, pl, pq):
        w = 2.0 * math.pi * u
        if u < 0.24:
            e = smoothstep(u / 0.24)
            trem = 0.0
        elif u < 0.78:
            e = 1.0
            trem = math.sin(w * 14.0)
        else:
            e = 1.0 - smoothstep((u - 0.78) / 0.22)
            trem = 0.0
        pl["Pelvis"] = Vector((0.0, -0.04 * e, 0.14 * e + 0.012 * trem))
        set_arm_rot(arm_data, pl, pq, "Pelvis", -7.0 * e, 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "Spine1", -9.0 * e + 1.8 * trem, 0.0, 2.0 * trem)
        set_arm_rot(arm_data, pl, pq, "Spine2", -11.0 * e + 2.2 * trem, 0.0, -2.0 * trem)
        set_arm_rot(arm_data, pl, pq, "Spine3_Chest", -9.0 * e + 2.5 * trem, 0.0, 1.5 * trem)
        rib = 13.0 * e + 2.5 * trem
        pq["L_RibCage"] = euler_q(-rib * 0.35, -rib, rib * 0.5)
        pq["R_RibCage"] = euler_q(-rib * 0.35,  rib, -rib * 0.5)
        set_arm_rot(arm_data, pl, pq, "Neck1", -10.0 * e + 2.0 * trem, 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "Neck2", -10.0 * e + 2.5 * trem, 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "Head", -24.0 * e + 3.5 * trem, 0.0, 2.8 * trem)
        set_arm_rot(arm_data, pl, pq, "Jaw", 60.0 * e + 3.5 * trem, 0.0, 0.0)
        frill = 34.0 * e + 7.5 * trem
        pq["L_EarFrill_Base"] = euler_q(10.0 * e, 16.0 * e,  frill * 0.65)
        pq["L_EarFrill_Tip"] = euler_q(8.0 * e, 14.0 * e,  frill * 0.90)
        pq["R_EarFrill_Base"] = euler_q(10.0 * e, -16.0 * e, -frill * 0.65)
        pq["R_EarFrill_Tip"] = euler_q(8.0 * e, -14.0 * e, -frill * 0.90)
        set_arm_rot(arm_data, pl, pq, "L_UpperArm", -34.0 * e, 48.0 * e + 3.0 * trem, 0.0)
        set_arm_rot(arm_data, pl, pq, "L_Forearm", -40.0 * e, 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "L_Hand", -16.0 * e, 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "R_UpperArm", -34.0 * e, -48.0 * e - 3.0 * trem, 0.0)
        set_arm_rot(arm_data, pl, pq, "R_Forearm", -40.0 * e, 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "R_Hand", -16.0 * e, 0.0, 0.0)
        set_claw_pose(pq, "L", -8.0 * e + 10.0, 10.0 + 14.0 * e, splay=18.0 * e + 4.0, phase=w * 8.0, twitch=5.0 * e)
        set_claw_pose(pq, "R", -8.0 * e + 10.0, 10.0 + 14.0 * e, splay=18.0 * e + 4.0, phase=w * 8.0 + 1.2, twitch=5.0 * e)
        set_extra_horror_bones(pq, bristle=34.0 * e + 5.0 * trem, scap_flare=28.0 * e + 4.0 * trem, jaw_t=36.0 * e, tail_sway=6.0 * trem, tail_curl=18.0 * e)
        apply_digitigrade_leg_ik(arm_data, pq, pl, +1, Vector(( 0.25, -0.10, 0.045)), 0.0)
        apply_digitigrade_leg_ik(arm_data, pq, pl, -1, Vector((-0.25, -0.10, 0.045)), 0.0)

    actions.append(bake_clip(arm_obj, "Scream_Alert", 48, anim_scream, step=1))

    # 6. Investigate_Sniff (72f seamless loop, 2.4s @ 30fps)
    def anim_sniff(arm_data, u, pl, pq):
        w = 2.0 * math.pi * u
        arc = math.sin(w)
        sniff = math.sin(w * 6.0) * 0.5 + 0.5
        crouch = -0.24 + 0.025 * math.sin(w * 2.0)
        pl["Pelvis"] = Vector((0.03 * arc, -0.04, crouch))
        set_arm_rot(arm_data, pl, pq, "Pelvis", 10.0, 2.5 * arc, 6.0 * arc)
        set_arm_rot(arm_data, pl, pq, "Spine1", 10.0, 0.0, 4.0 * arc)
        set_arm_rot(arm_data, pl, pq, "Spine2", 12.0, 0.0, 5.0 * arc)
        set_arm_rot(arm_data, pl, pq, "Spine3_Chest", 10.0, 0.0, 6.0 * arc)
        rib = 4.5 * sniff
        pq["L_RibCage"] = euler_q(-rib * 0.3, -rib, rib * 0.3)
        pq["R_RibCage"] = euler_q(-rib * 0.3,  rib, -rib * 0.3)
        set_arm_rot(arm_data, pl, pq, "Neck1", 6.0 + 3.0 * sniff, 0.0, 12.0 * arc)
        set_arm_rot(arm_data, pl, pq, "Neck2", 4.0, 12.0 * arc, 14.0 * arc)
        set_arm_rot(arm_data, pl, pq, "Head", -12.0 + 6.0 * sniff, 14.0 * arc, 22.0 * arc)
        set_arm_rot(arm_data, pl, pq, "Jaw", 12.0 + 6.0 * sniff, 0.0, 0.0)
        et_l = 18.0 * math.exp(-((u - 0.18) / 0.04) ** 2) + 14.0 * math.exp(-((u - 0.62) / 0.05) ** 2)
        et_r = 18.0 * math.exp(-((u - 0.42) / 0.04) ** 2) + 14.0 * math.exp(-((u - 0.84) / 0.05) ** 2)
        pq["L_EarFrill_Base"] = euler_q(10.0, 8.0,  et_l * 0.7)
        pq["L_EarFrill_Tip"] = euler_q(6.0,  6.0,  et_l * 1.1)
        pq["R_EarFrill_Base"] = euler_q(10.0, -8.0, -et_r * 0.7)
        pq["R_EarFrill_Tip"] = euler_q(6.0, -6.0, -et_r * 1.1)
        set_arm_rot(arm_data, pl, pq, "L_UpperArm", -34.0 - 8.0 * arc, 14.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "L_Forearm", -36.0, 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "L_Hand", 12.0, 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "R_UpperArm", -34.0 + 8.0 * arc, -14.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "R_Forearm", -36.0, 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "R_Hand", 12.0, 0.0, 0.0)
        set_claw_pose(pq, "L", 22.0, 32.0, splay=9.0, phase=w * 3.0, twitch=8.0)
        set_claw_pose(pq, "R", 22.0, 32.0, splay=9.0, phase=w * 3.0 + 1.4, twitch=8.0)
        set_extra_horror_bones(pq, bristle=12.0 * sniff, scap_flare=10.0 + 5.0 * sniff, jaw_t=10.0 * sniff, tail_sway=12.0 * arc, tail_curl=4.0)
        apply_digitigrade_leg_ik(arm_data, pq, pl, +1, Vector(( 0.24, -0.14, 0.045)), 0.0)

        apply_digitigrade_leg_ik(arm_data, pq, pl, -1, Vector((-0.24, -0.04, 0.045)), 0.0)

    actions.append(bake_clip(arm_obj, "Investigate_Sniff", 72, anim_sniff, step=2))

    # 7. Search_Sweep (60f seamless loop, 2.0s @ 30fps) — predatory scan for a hidden player
    def anim_search_sweep(arm_data, u, pl, pq):
        w = 2.0 * math.pi * u
        sweep = math.sin(w)
        click = math.sin(w * 9.0) ** 2
        pl["Pelvis"] = Vector((0.06 * sweep, -0.02, -0.12 + 0.03 * math.cos(w * 2.0)))
        set_arm_rot(arm_data, pl, pq, "Pelvis", 7.0, 3.0 * sweep, 10.0 * sweep)
        set_arm_rot(arm_data, pl, pq, "Spine1", 8.0, 0.0, 9.0 * sweep)
        set_arm_rot(arm_data, pl, pq, "Spine2", 9.0, 0.0, 11.0 * sweep)
        set_arm_rot(arm_data, pl, pq, "Spine3_Chest", 8.0, 0.0, 12.0 * sweep)
        br = math.sin(w * 2.0)
        pq["L_RibCage"] = euler_q(-2.0 * br, -5.5 * br, 2.5 * br)
        pq["R_RibCage"] = euler_q(-2.0 * br,  5.5 * br, -2.5 * br)
        set_arm_rot(arm_data, pl, pq, "Neck1", 4.0, 0.0, 16.0 * sweep)
        set_arm_rot(arm_data, pl, pq, "Neck2", 2.0, 10.0 * sweep, 18.0 * sweep)
        set_arm_rot(arm_data, pl, pq, "Head", -10.0, 14.0 * sweep, 26.0 * sweep)
        set_arm_rot(arm_data, pl, pq, "Jaw", 16.0 + 12.0 * click, 0.0, 0.0)
        pq["L_EarFrill_Base"] = euler_q(8.0, 10.0,  16.0 + 14.0 * math.sin(w * 4.0))
        pq["L_EarFrill_Tip"] = euler_q(4.0,  8.0,  14.0 + 12.0 * math.sin(w * 4.0 + 0.6))
        pq["R_EarFrill_Base"] = euler_q(8.0, -10.0, -16.0 - 14.0 * math.sin(w * 4.0 + 1.2))
        pq["R_EarFrill_Tip"] = euler_q(4.0, -8.0, -14.0 - 12.0 * math.sin(w * 4.0 + 1.8))
        set_arm_rot(arm_data, pl, pq, "L_UpperArm", -38.0 - 14.0 * sweep, 22.0 + 10.0 * abs(sweep), 0.0)
        set_arm_rot(arm_data, pl, pq, "L_Forearm", -42.0, 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "L_Hand", -8.0, 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "R_UpperArm", -38.0 + 14.0 * sweep, -22.0 - 10.0 * abs(sweep), 0.0)
        set_arm_rot(arm_data, pl, pq, "R_Forearm", -42.0, 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "R_Hand", -8.0, 0.0, 0.0)
        set_claw_pose(pq, "L", 26.0, 34.0, splay=12.0, phase=w * 2.5, twitch=9.0)
        set_claw_pose(pq, "R", 26.0, 34.0, splay=12.0, phase=w * 2.5 + 1.3, twitch=9.0)
        set_extra_horror_bones(pq, bristle=18.0 + 6.0 * abs(sweep), scap_flare=14.0 + 5.0 * abs(sweep), jaw_t=14.0 * click, tail_sway=22.0 * sweep, tail_curl=6.0)
        apply_digitigrade_leg_ik(arm_data, pq, pl, +1, Vector(( 0.24, -0.10, 0.045)), 0.0)
        apply_digitigrade_leg_ik(arm_data, pq, pl, -1, Vector((-0.24, -0.10, 0.045)), 0.0)

    actions.append(bake_clip(arm_obj, "Search_Sweep", 60, anim_search_sweep, step=2))

    # Helper for the 4 new dramatic clips: exact world-space pelvis displacement (+X left, -Y fwd, +Z up)
    def set_pelvis_world(arm_data, pl, dx, dy, dz):
        pl["Pelvis"] = arm_data.bones["Pelvis"].matrix_local.to_3x3().inverted() @ Vector((dx, dy, dz))

    def lerp(a, b, t):
        return a + (b - a) * t

    def apply_arm_ik(arm_data, pq, pl, side, wrist_target_world, pole_dir, hand_dir_world=None):
        pfx = "L" if side > 0 else "R"
        ua, fa, hd = f"{pfx}_UpperArm", f"{pfx}_Forearm", f"{pfx}_Hand"
        clav = f"{pfx}_Clavicle"
        len_ua = (BONE_MAP[ua][2] - BONE_MAP[ua][1]).length
        len_fa = (BONE_MAP[fa][2] - BONE_MAP[fa][1]).length
        wm = compute_bone_world_mats(arm_data, pq, pl)
        sh_cur = (wm[clav] @ (arm_data.bones[clav].matrix_local.inverted() @ arm_data.bones[ua].matrix_local)).translation
        max_reach = len_ua + len_fa - 0.025
        tgt = wrist_target_world
        if (tgt - sh_cur).length > max_reach:
            tgt = sh_cur + (tgt - sh_cur).normalized() * max_reach
        elbow_pos = solve_two_bone_ik(sh_cur, tgt, len_ua, len_fa, pole_dir)
        pq[ua] = aim_bone_quat(arm_data, wm, ua, elbow_pos - sh_cur)
        wm = compute_bone_world_mats(arm_data, pq, pl)
        pq[fa] = aim_bone_quat(arm_data, wm, fa, tgt - elbow_pos)
        wm = compute_bone_world_mats(arm_data, pq, pl)
        if hand_dir_world is not None:
            pq[hd] = aim_bone_quat(arm_data, wm, hd, hand_dir_world)

    def head_anchor(arm_data, pq, pl, offset_local):
        """Return world point relative to live Head (offset_local: +X left, +Y forward/-worldY, +Z up)."""
        wm = compute_bone_world_mats(arm_data, pq, pl)
        h_mat = wm["Head"]
        h_pos = h_mat.translation
        h_left = (h_mat.to_3x3() @ Vector((1, 0, 0))).normalized()
        h_fwd = (h_mat.to_3x3() @ Vector((0, 1, 0))).normalized()
        h_up = (h_mat.to_3x3() @ Vector((0, 0, -1))).normalized()
        return h_pos + h_left * offset_local.x + h_fwd * offset_local.y + h_up * offset_local.z

    # 8. Cutscene_PodBreakout (90f, 3.0s @ 30fps, one-shot)
    # Crouched inside pod -> explosive shoulder slam outward -> claws tearing glass L/R ->
    # head snapping up screaming -> heavy predatory landing crouch forward on floor.
    def anim_pod_breakout(arm_data, u, pl, pq):
        w = 2.0 * math.pi * u
        if u < 0.18:
            # Compressed inside containment pod, quivering before breakout
            t = smoothstep(u / 0.18)
            trem = math.sin(u * 95.0) * t
            px, py, pz = 0.012 * trem, 0.20, -0.34 - 0.03 * t
            sp_p = 14.0 + 4.0 * t
            sp_yaw, sp_roll = 0.0, 2.0 * trem
            nk_p, hd_p, hd_yaw, hd_roll = 10.0, 12.0 + 4.0 * t, 4.0 * trem, 0.0
            jaw_p = 8.0 + 10.0 * t + 3.0 * abs(trem)
            # Arms hunched tightly over chest/glass
            l_arm = (-58.0, 26.0, 0.0)
            r_arm = (-58.0, -26.0, 0.0)
            l_fa, r_fa = -82.0, -82.0
            l_hd, r_hd = 14.0, 14.0
            l_cl, r_cl, splay = (38.0, 52.0), (38.0, 52.0), 4.0
            ear_f = -24.0
            rib = -6.0 + 3.0 * t
            bristle, scap = 6.0 + 10.0 * t, 6.0
            l_foot = Vector(( 0.20,  0.04, 0.045))
            r_foot = Vector((-0.20,  0.04, 0.045))
            lf_p, rf_p = 0.0, 0.0
        elif u < 0.34:
            # Violent shoulder slam outward bursting pod seal!
            t = smoothstep((u - 0.18) / 0.16)
            px, py, pz = 0.0, lerp(0.20, -0.04, t), lerp(-0.37, -0.08, t)
            sp_p = lerp(18.0, 4.0, t)
            sp_yaw, sp_roll = 0.0, 0.0
            nk_p, hd_p, hd_yaw, hd_roll = lerp(10.0, -6.0, t), lerp(16.0, -10.0, t), 0.0, 0.0
            jaw_p = lerp(18.0, 34.0, t)
            # Shoulders slam brutally wide outward (-ry left, +ry right)
            l_arm = (lerp(-58.0, -48.0, t), lerp(26.0, -54.0, t), 0.0)
            r_arm = (lerp(-58.0, -48.0, t), lerp(-26.0, 54.0, t), 0.0)
            l_fa, r_fa = lerp(-82.0, -32.0, t), lerp(-82.0, -32.0, t)
            l_hd, r_hd = lerp(14.0, -18.0, t), lerp(14.0, -18.0, t)
            l_cl, r_cl = (lerp(38.0, 8.0, t), lerp(52.0, 22.0, t)), (lerp(38.0, 8.0, t), lerp(52.0, 22.0, t))
            splay = lerp(4.0, 22.0, t)
            ear_f = lerp(-24.0, 22.0, t)
            rib = lerp(-3.0, 14.0, t)
            bristle, scap = lerp(16.0, 32.0, t), lerp(6.0, 34.0, t)
            l_foot = Vector((lerp( 0.20,  0.29, t), lerp(0.04, -0.04, t), 0.045))
            r_foot = Vector((lerp(-0.20, -0.29, t), lerp(0.04, -0.10, t), 0.045))
            lf_p, rf_p = 0.0, 0.0
        elif u < 0.46:
            # Right claw rips violently across glass/frame -> right-to-outward slash
            t = smoothstep((u - 0.34) / 0.12)
            px, py, pz = lerp(0.0, -0.08, t), lerp(-0.04, -0.14, t), lerp(-0.08, -0.16, t)
            sp_p = lerp(4.0, 10.0, t)
            sp_yaw = lerp(0.0, -16.0, t)
            sp_roll = lerp(0.0, -6.0, t)
            nk_p, hd_p = -6.0, lerp(-10.0, -4.0, t)
            hd_yaw, hd_roll = lerp(0.0, 14.0, t), lerp(0.0, -8.0, t)
            jaw_p = lerp(34.0, 46.0, t)
            # Right drives high forward & tears outward; left holds glass wide
            l_arm = (lerp(-48.0, -76.0, t), lerp(-54.0, -34.0, t), 0.0)
            r_arm = (lerp(-48.0, -96.0, t), lerp(54.0, 18.0, t), 0.0)
            l_fa, r_fa = lerp(-32.0, -48.0, t), lerp(-32.0, -24.0, t)
            l_hd, r_hd = -18.0, lerp(-18.0, 16.0, t)
            l_cl = (18.0, 32.0)
            r_cl = (lerp(8.0, 44.0, t), lerp(22.0, 56.0, t))
            splay = 18.0
            ear_f = 28.0
            rib = 11.0
            bristle, scap = 30.0, 28.0
            l_foot = Vector(( 0.29, -0.04, 0.045))
            r_foot = Vector((-0.31, lerp(-0.10, -0.22, t), 0.045 + 0.08 * math.sin(t * math.pi)))
            lf_p, rf_p = 0.0, 10.0 * math.sin(t * math.pi)
        elif u < 0.58:
            # Left claw wrenches frame outward & snaps free
            t = smoothstep((u - 0.46) / 0.12)
            px, py, pz = lerp(-0.08, 0.08, t), lerp(-0.14, -0.18, t), lerp(-0.16, -0.10, t)
            sp_p = lerp(10.0, 6.0, t)
            sp_yaw = lerp(-16.0, 18.0, t)
            sp_roll = lerp(-6.0, 6.0, t)
            nk_p, hd_p = -6.0, lerp(-4.0, -14.0, t)
            hd_yaw, hd_roll = lerp(14.0, -14.0, t), lerp(-8.0, 8.0, t)
            jaw_p = lerp(46.0, 52.0, t)
            l_arm = (lerp(-76.0, -98.0, t), lerp(-34.0, -48.0, t), 0.0)
            r_arm = (lerp(-96.0, -42.0, t), lerp(18.0, 52.0, t), 0.0)
            l_fa, r_fa = lerp(-48.0, -26.0, t), lerp(-24.0, -52.0, t)
            l_hd, r_hd = lerp(-18.0, 18.0, t), 10.0
            l_cl = (lerp(18.0, 48.0, t), lerp(32.0, 58.0, t))
            r_cl = (44.0, 54.0)
            splay = 19.0
            ear_f = 30.0
            rib = 12.0
            bristle, scap = 32.0, 30.0
            l_foot = Vector(( 0.30, lerp(-0.04, -0.18, t), 0.045 + 0.08 * math.sin(t * math.pi)))
            r_foot = Vector((-0.31, -0.22, 0.045))
            lf_p, rf_p = 10.0 * math.sin(t * math.pi), 0.0
        elif u < 0.76:
            # Head snaps UP high, jaws unhinge 64° in terrifying breakout scream!
            t = smoothstep((u - 0.58) / 0.18)
            scream_env = math.sin(min(1.0, t * 1.15) * math.pi * 0.5)
            trem = math.sin(u * 100.0) * scream_env
            px, py, pz = lerp(0.08, 0.0, t), lerp(-0.18, -0.16, t), lerp(-0.10, 0.08, t) + 0.015 * trem
            sp_p = lerp(6.0, -10.0, t) + 2.0 * trem
            sp_yaw, sp_roll = lerp(18.0, 0.0, t), 2.0 * trem
            nk_p = lerp(-6.0, -12.0, t) + 2.0 * trem
            hd_p = lerp(-14.0, -28.0, t) + 3.5 * trem
            hd_yaw, hd_roll = lerp(-14.0, 0.0, t), 2.5 * trem
            jaw_p = lerp(52.0, 64.0, t) + 3.5 * trem
            # Symmetric roaring arms wide open & flared back like tearing containment doors!
            l_arm = (-46.0, -56.0, 0.0)
            r_arm = (-46.0,  56.0, 0.0)
            l_fa, r_fa = -52.0, -52.0
            l_hd, r_hd = -18.0, -18.0
            l_cl = (lerp(48.0, 6.0, t), lerp(58.0, 22.0, t))
            r_cl = (lerp(44.0, 6.0, t), lerp(54.0, 22.0, t))
            splay = 22.0
            ear_f = 36.0 + 6.0 * trem
            rib = 14.0 + 2.5 * trem
            bristle, scap = 36.0 + 4.0 * trem, 32.0 + 4.0 * trem
            l_foot = Vector(( 0.28, -0.18, 0.045))
            r_foot = Vector((-0.28, -0.22, 0.045))
            lf_p, rf_p = 0.0, 0.0
        else:
            # Heavy forward landing crouch settling low onto floor ready to hunt
            t = smoothstep((u - 0.76) / 0.24)
            bounce = math.sin(t * math.pi) * 0.07 * (1.0 - t)
            px, py, pz = 0.0, lerp(-0.16, -0.30, t), lerp(0.08, -0.26, t) - bounce
            sp_p = lerp(-10.0, 12.0, t)
            sp_yaw, sp_roll = 0.0, 0.0
            nk_p = lerp(-12.0, -2.0, t)
            hd_p = lerp(-28.0, -18.0, t)
            hd_yaw, hd_roll = 0.0, lerp(0.0, 7.0, t)
            jaw_p = lerp(64.0, 18.0, t)
            l_arm = (lerp(-40.0, -34.0, t), lerp(-60.0, -18.0, t), 0.0)
            r_arm = (lerp(-40.0, -44.0, t), lerp(60.0, 16.0, t), 0.0)
            l_fa, r_fa = lerp(-42.0, -34.0, t), lerp(-42.0, -26.0, t)
            l_hd, r_hd = lerp(-16.0, 10.0, t), lerp(-16.0, 12.0, t)
            l_cl = (lerp(4.0, 26.0, t), lerp(20.0, 36.0, t))
            r_cl = (lerp(4.0, 24.0, t), lerp(20.0, 34.0, t))
            splay = lerp(22.0, 11.0, t)
            ear_f = lerp(36.0, 12.0, t)
            rib = lerp(14.0, 5.0, t)
            bristle, scap = lerp(36.0, 18.0, t), lerp(32.0, 16.0, t)
            l_foot = Vector(( 0.27, lerp(-0.18, -0.06, t), 0.045))
            r_foot = Vector((-0.27, lerp(-0.22, -0.34, t), 0.045 + 0.09 * math.sin(min(1.0, t * 1.4) * math.pi) * (t < 0.7)))
            lf_p, rf_p = 0.0, 0.0

        set_pelvis_world(arm_data, pl, px, py, pz)
        set_arm_rot(arm_data, pl, pq, "Pelvis", sp_p * 0.40, sp_roll * 0.4, sp_yaw * 0.3)
        set_arm_rot(arm_data, pl, pq, "Spine1", sp_p * 0.55, sp_roll * 0.5, sp_yaw * 0.45)
        set_arm_rot(arm_data, pl, pq, "Spine2", sp_p * 0.65, sp_roll * 0.5, sp_yaw * 0.55)
        set_arm_rot(arm_data, pl, pq, "Spine3_Chest", sp_p * 0.60, sp_roll * 0.4, sp_yaw * 0.5)
        pq["L_RibCage"] = euler_q(-rib * 0.35, -rib, rib * 0.45)
        pq["R_RibCage"] = euler_q(-rib * 0.35,  rib, -rib * 0.45)
        set_arm_rot(arm_data, pl, pq, "Neck1", nk_p * 0.55, hd_roll * 0.3, hd_yaw * 0.35)
        set_arm_rot(arm_data, pl, pq, "Neck2", nk_p * 0.45, hd_roll * 0.4, hd_yaw * 0.45)
        set_arm_rot(arm_data, pl, pq, "Head", hd_p, hd_roll, hd_yaw)
        set_arm_rot(arm_data, pl, pq, "Jaw", jaw_p, 0.0, 0.0)
        pq["L_EarFrill_Base"] = euler_q(6.0, 10.0,  ear_f * 0.65)
        pq["L_EarFrill_Tip"] = euler_q(4.0,  8.0,  ear_f * 0.90)
        pq["R_EarFrill_Base"] = euler_q(6.0, -10.0, -ear_f * 0.65)
        pq["R_EarFrill_Tip"] = euler_q(4.0, -8.0, -ear_f * 0.90)
        set_arm_rot(arm_data, pl, pq, "L_UpperArm", *l_arm)
        set_arm_rot(arm_data, pl, pq, "L_Forearm", l_fa, 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "L_Hand", l_hd, 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "R_UpperArm", *r_arm)
        set_arm_rot(arm_data, pl, pq, "R_Forearm", r_fa, 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "R_Hand", r_hd, 0.0, 0.0)
        set_claw_pose(pq, "L", l_cl[0], l_cl[1], splay=splay, phase=w * 3.0, twitch=4.0)
        set_claw_pose(pq, "R", r_cl[0], r_cl[1], splay=splay, phase=w * 3.0 + 1.4, twitch=4.0)
        set_extra_horror_bones(pq, bristle=bristle, scap_flare=scap, jaw_t=max(0.0, jaw_p * 0.55), tail_sway=14.0 * math.sin(w * 2.0), tail_curl=-10.0)
        if 0.58 <= u < 0.76:
            # Force clean symmetric wide-open breakout roar pose via world-space arm IK
            t_r = smoothstep((u - 0.58) / 0.18)
            tr_r = math.sin(u * 100.0) * math.sin(min(1.0, t_r * 1.15) * math.pi * 0.5)
            apply_arm_ik(arm_data, pq, pl, +1, Vector(( 0.86, -0.58, 1.98 + 0.03 * tr_r)), Vector(( 0.9, 0.4, -0.35)), Vector(( 0.3, -0.9, 0.4)))
            apply_arm_ik(arm_data, pq, pl, -1, Vector((-0.86, -0.58, 1.98 + 0.03 * tr_r)), Vector((-0.9, 0.4, -0.35)), Vector((-0.3, -0.9, 0.4)))
        apply_digitigrade_leg_ik(arm_data, pq, pl, +1, l_foot, lf_p)
        apply_digitigrade_leg_ik(arm_data, pq, pl, -1, r_foot, rf_p)

    actions.append(bake_clip(arm_obj, "Cutscene_PodBreakout", 90, anim_pod_breakout, step=1, loop=False))

    # 9. Cutscene_CorridorStalk (72f, 2.4s @ 30fps, seamless loop)
    # Eerie slow horror reveal stalking down a corridor: hunched gliding stride,
    # left claws scraping/tapping corridor wall (+X), right claws grazing floor,
    # sensory head clicking/tilting side-to-side, serpentine spine undulation.
    def anim_corridor_stalk(arm_data, u, pl, pq):
        w = 2.0 * math.pi * u
        glide = math.sin(w)
        bob = -0.17 + 0.032 * math.cos(w * 2.0)
        # Sharp unnatural click-locks on head & jaw
        head_click = math.tanh(3.2 * math.sin(w))
        snap_tick = math.exp(-((u - 0.22) / 0.03) ** 2) - math.exp(-((u - 0.72) / 0.03) ** 2)
        jaw_click = math.sin(w * 8.0) ** 4

        set_pelvis_world(arm_data, pl, 0.068 * glide, -0.02, bob)
        # Traveling serpentine spine undulation with phase lag
        set_arm_rot(arm_data, pl, pq, "Pelvis",       8.0 + 1.5 * math.sin(w * 2.0),        -4.5 * glide, -9.0 * math.sin(w))
        set_arm_rot(arm_data, pl, pq, "Spine1",       9.0 + 2.0 * math.sin(w * 2.0 - 0.4),   3.5 * math.sin(w - 0.4), 7.5 * math.sin(w - 0.4))
        set_arm_rot(arm_data, pl, pq, "Spine2",       10.0 + 2.2 * math.sin(w * 2.0 - 0.8),  4.0 * math.sin(w - 0.8), 9.0 * math.sin(w - 0.8))
        set_arm_rot(arm_data, pl, pq, "Spine3_Chest", 9.0 + 2.0 * math.sin(w * 2.0 - 1.2),   3.0 * math.sin(w - 1.2), 7.5 * math.sin(w - 1.2))
        br = math.sin(w * 2.0)
        pq["L_RibCage"] = euler_q(-2.5 * br, -6.0 * br, 2.5 * br)
        pq["R_RibCage"] = euler_q(-2.5 * br,  6.0 * br, -2.5 * br)
        set_arm_rot(arm_data, pl, pq, "Neck1", 2.0,  6.0 * head_click, -8.0 * head_click)
        set_arm_rot(arm_data, pl, pq, "Neck2", -4.0, 10.0 * head_click, -12.0 * head_click)
        set_arm_rot(arm_data, pl, pq, "Head", -14.0 + 3.0 * snap_tick, 22.0 * head_click + 6.0 * snap_tick, -18.0 * head_click)
        set_arm_rot(arm_data, pl, pq, "Jaw", 15.0 + 11.0 * jaw_click, 0.0, 0.0)
        ear_l = 16.0 * math.sin(w * 3.0) + 18.0 * abs(snap_tick)
        ear_r = 16.0 * math.sin(w * 3.0 + 2.1) + 14.0 * abs(snap_tick)
        pq["L_EarFrill_Base"] = euler_q(8.0,  8.0,  10.0 + ear_l * 0.7)
        pq["L_EarFrill_Tip"] = euler_q(4.0,  6.0,   8.0 + ear_l * 1.0)
        pq["R_EarFrill_Base"] = euler_q(8.0, -8.0, -10.0 - ear_r * 0.7)
        pq["R_EarFrill_Tip"] = euler_q(4.0, -6.0,  -8.0 - ear_r * 1.0)

        # Left arm reaches outward & taps/drags corridor wall (+X side)
        wall_tap = math.sin(w * 2.0) * 0.5 + 0.5
        set_arm_rot(arm_data, pl, pq, "L_UpperArm", -34.0 - 18.0 * math.cos(w), -34.0 - 10.0 * wall_tap, 0.0)
        set_arm_rot(arm_data, pl, pq, "L_Forearm", -28.0 - 16.0 * math.sin(w), 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "L_Hand", -8.0 + 12.0 * wall_tap, 0.0, 12.0 * wall_tap)
        # Right arm hangs eerie and low dragging/scraping claws near floor
        floor_scrape = math.cos(w)
        set_arm_rot(arm_data, pl, pq, "R_UpperArm", -14.0 + 20.0 * floor_scrape, 10.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "R_Forearm", -12.0 - 10.0 * abs(floor_scrape), 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "R_Hand", 18.0 + 8.0 * math.sin(w), 0.0, 0.0)
        set_claw_pose(pq, "L", 14.0 + 10.0 * wall_tap, 26.0 + 10.0 * wall_tap, splay=14.0, phase=w * 3.0, twitch=10.0)
        set_claw_pose(pq, "R", 22.0 + 8.0 * math.sin(w), 32.0, splay=10.0, phase=w * 2.0 + 1.1, twitch=6.0)
        set_extra_horror_bones(pq, bristle=14.0 + 4.0 * br, scap_flare=14.0 + 5.0 * br, jaw_t=10.0 + 8.0 * jaw_click, tail_sway=24.0 * math.sin(w - 0.9), tail_curl=-8.0)

        ly, lz, lp = swing_foot_curve(u, stride_half=0.34, lift_height=0.14)
        ry, rz, rp = swing_foot_curve((u + 0.5) % 1.0, stride_half=0.34, lift_height=0.14)
        apply_digitigrade_leg_ik(arm_data, pq, pl, +1, Vector(( 0.22, ly, lz)), lp)
        apply_digitigrade_leg_ik(arm_data, pq, pl, -1, Vector((-0.22, ry, rz)), rp)

    actions.append(bake_clip(arm_obj, "Cutscene_CorridorStalk", 72, anim_corridor_stalk, step=2, loop=True))

    # 10. Cutscene_KillGrab (48f, 1.6s @ 30fps, one-shot)
    # Explosive wide forward reach -> clamp inward on player shoulders/neck ->
    # vicious wrench toward chest -> jaws gaping wide lunging straight into camera (-Y).
    def anim_kill_grab(arm_data, u, pl, pq):
        w = 2.0 * math.pi * u
        if u < 0.16:
            # Coiled ambush crouch
            t = smoothstep(u / 0.16)
            px, py, pz = 0.0, lerp(0.0, 0.18, t), lerp(0.0, -0.22, t)
            sp_p, nk_p, hd_p, hd_roll = lerp(0.0, 6.0, t), 0.0, lerp(0.0, -14.0, t), 0.0
            jaw_p = lerp(10.0, 22.0, t)
            l_arm = (lerp(-8.0, 18.0, t), lerp(0.0, -28.0, t), 0.0)
            r_arm = (lerp(-8.0, 18.0, t), lerp(0.0,  28.0, t), 0.0)
            l_fa, r_fa = lerp(-14.0, -48.0, t), lerp(-14.0, -48.0, t)
            l_hd, r_hd = 0.0, 0.0
            l_cl, r_cl = (10.0, 16.0), (10.0, 16.0)
            splay = lerp(6.0, 20.0, t)
            ear_f = lerp(8.0, 24.0, t)
            rib = 4.0
            bristle, scap = 20.0, 18.0
            l_foot = Vector(( 0.24, -0.09, 0.045))
            r_foot = Vector((-0.24, -0.14, 0.045))
        elif u < 0.36:
            # Explosive forward reach straight at camera (-Y), arms wide open!
            t = smoothstep((u - 0.16) / 0.20)
            px, py, pz = 0.0, lerp(0.18, -0.34, t), lerp(-0.22, 0.04, t)
            sp_p = lerp(6.0, 16.0, t)
            nk_p = lerp(0.0, -8.0, t)
            hd_p = lerp(-14.0, -20.0, t)
            hd_roll = 0.0
            jaw_p = lerp(22.0, 34.0, t)
            l_arm = (lerp(18.0, -90.0, t), lerp(-28.0, -26.0, t), 0.0)
            r_arm = (lerp(18.0, -90.0, t), lerp( 28.0,  26.0, t), 0.0)
            l_fa, r_fa = lerp(-48.0, -18.0, t), lerp(-48.0, -18.0, t)
            l_hd, r_hd = lerp(0.0, -14.0, t), lerp(0.0, -14.0, t)
            l_cl, r_cl = (lerp(10.0, -6.0, t), lerp(16.0, 14.0, t)), (lerp(10.0, -6.0, t), lerp(16.0, 14.0, t))
            splay = 22.0
            ear_f = lerp(24.0, 32.0, t)
            rib = 10.0
            bristle, scap = 30.0, 28.0
            l_foot = Vector(( 0.26, lerp(-0.09, -0.22, t), 0.045))
            r_foot = Vector((-0.26, lerp(-0.14, -0.38, t), 0.045 + 0.07 * math.sin(t * math.pi)))
        elif u < 0.54:
            # Clamp viciously inward on victim's shoulders/neck!
            t = smoothstep((u - 0.36) / 0.18)
            impact = math.sin(t * math.pi) * 0.025
            px, py, pz = 0.0, lerp(-0.34, -0.30, t), lerp(0.04, 0.01, t) - impact
            sp_p = lerp(16.0, 14.0, t)
            nk_p = -8.0
            hd_p = lerp(-20.0, -8.0, t)
            hd_roll = lerp(0.0, -8.0, t)
            jaw_p = lerp(34.0, 26.0, t)
            # Inward clamp (+ry left, -ry right)
            l_arm = (lerp(-90.0, -78.0, t), lerp(-26.0,  16.0, t), 0.0)
            r_arm = (lerp(-90.0, -78.0, t), lerp( 26.0, -16.0, t), 0.0)
            l_fa, r_fa = lerp(-18.0, -48.0, t), lerp(-18.0, -48.0, t)
            l_hd, r_hd = lerp(-14.0, 18.0, t), lerp(-14.0, 18.0, t)
            l_cl = (lerp(-6.0, 52.0, t), lerp(14.0, 68.0, t))
            r_cl = (lerp(-6.0, 52.0, t), lerp(14.0, 68.0, t))
            splay = lerp(22.0, 6.0, t)
            ear_f = 32.0
            rib = 11.0
            bristle, scap = 32.0, 26.0
            l_foot = Vector(( 0.26, -0.22, 0.045))
            r_foot = Vector((-0.26, -0.38, 0.045))
        elif u < 0.76:
            # Wrench prey violently inward toward gaping chest while jaw unhinges
            t = smoothstep((u - 0.54) / 0.22)
            px, py, pz = 0.0, lerp(-0.30, -0.18, t), lerp(0.01, 0.05, t)
            sp_p = lerp(14.0, 2.0, t)
            nk_p = lerp(-8.0, -10.0, t)
            hd_p = lerp(-8.0, -24.0, t)
            hd_roll = lerp(-8.0, 6.0, t)
            jaw_p = lerp(26.0, 56.0, t)
            # Pull elbows violently back & out toward chest
            l_arm = (lerp(-78.0, -40.0, t), lerp( 16.0, -24.0, t), 0.0)
            r_arm = (lerp(-78.0, -40.0, t), lerp(-16.0,  24.0, t), 0.0)
            l_fa, r_fa = lerp(-48.0, -88.0, t), lerp(-48.0, -88.0, t)
            l_hd, r_hd = 20.0, 20.0
            l_cl, r_cl = (56.0, 70.0), (56.0, 70.0)
            splay = 6.0
            ear_f = lerp(32.0, 38.0, t)
            rib = lerp(11.0, 16.0, t)
            bristle, scap = 34.0, 32.0
            l_foot = Vector(( 0.26, -0.22, 0.045))
            r_foot = Vector((-0.26, -0.38, 0.045))
        else:
            # Jaws gaping wide (68°) lunging STRAIGHT into camera (-Y)!
            t = smoothstep((u - 0.76) / 0.24)
            trem = math.sin(u * 110.0) * t
            px, py, pz = 0.012 * trem, lerp(-0.18, -0.46, t), lerp(0.05, -0.02, t) + 0.014 * trem
            sp_p = lerp(2.0, 20.0, t) + 2.0 * trem
            nk_p = lerp(-10.0, -14.0, t)
            hd_p = lerp(-24.0, -18.0, t) + 3.0 * trem
            hd_roll = lerp(6.0, 0.0, t) + 3.0 * trem
            jaw_p = lerp(56.0, 68.0, t) + 3.5 * trem
            # Hands grip victim right beside lens frame
            l_arm = (lerp(-40.0, -68.0, t), lerp(-24.0, -14.0, t), 0.0)
            r_arm = (lerp(-40.0, -68.0, t), lerp( 24.0,  14.0, t), 0.0)
            l_fa, r_fa = lerp(-88.0, -54.0, t), lerp(-88.0, -54.0, t)
            l_hd, r_hd = 16.0, 16.0
            l_cl, r_cl = (58.0, 72.0), (58.0, 72.0)
            splay = 8.0
            ear_f = 42.0 + 6.0 * trem
            rib = 16.0 + 3.0 * trem
            bristle, scap = 38.0, 34.0
            l_foot = Vector(( 0.26, -0.22, 0.045))
            r_foot = Vector((-0.26, -0.38, 0.045))

        set_pelvis_world(arm_data, pl, px, py, pz)
        set_arm_rot(arm_data, pl, pq, "Pelvis", sp_p * 0.35, 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "Spine1", sp_p * 0.55, 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "Spine2", sp_p * 0.65, 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "Spine3_Chest", sp_p * 0.60, 0.0, 0.0)
        pq["L_RibCage"] = euler_q(-rib * 0.35, -rib, rib * 0.45)
        pq["R_RibCage"] = euler_q(-rib * 0.35,  rib, -rib * 0.45)
        set_arm_rot(arm_data, pl, pq, "Neck1", nk_p * 0.55, hd_roll * 0.3, 0.0)
        set_arm_rot(arm_data, pl, pq, "Neck2", nk_p * 0.45, hd_roll * 0.4, 0.0)
        set_arm_rot(arm_data, pl, pq, "Head", hd_p, hd_roll, 0.0)
        set_arm_rot(arm_data, pl, pq, "Jaw", jaw_p, 0.0, 0.0)
        pq["L_EarFrill_Base"] = euler_q(10.0,  14.0,  ear_f * 0.65)
        pq["L_EarFrill_Tip"] = euler_q( 6.0,  10.0,  ear_f * 0.90)
        pq["R_EarFrill_Base"] = euler_q(10.0, -14.0, -ear_f * 0.65)
        pq["R_EarFrill_Tip"] = euler_q( 6.0, -10.0, -ear_f * 0.90)
        set_arm_rot(arm_data, pl, pq, "L_UpperArm", *l_arm)
        set_arm_rot(arm_data, pl, pq, "L_Forearm", l_fa, 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "L_Hand", l_hd, 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "R_UpperArm", *r_arm)
        set_arm_rot(arm_data, pl, pq, "R_Forearm", r_fa, 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "R_Hand", r_hd, 0.0, 0.0)
        set_claw_pose(pq, "L", l_cl[0], l_cl[1], splay=splay, phase=w * 4.0, twitch=4.0)
        set_claw_pose(pq, "R", r_cl[0], r_cl[1], splay=splay, phase=w * 4.0 + 1.2, twitch=4.0)
        set_extra_horror_bones(pq, bristle=bristle, scap_flare=scap, jaw_t=max(0.0, jaw_p * 0.58), tail_sway=0.0, tail_curl=-16.0)
        if 0.16 <= u < 0.36:
            tk = smoothstep((u - 0.16) / 0.20)
            lx, ly, lz = lerp(0.54, 0.56, tk), lerp(-0.30, -1.28, tk), lerp(1.25, 1.56, tk)
            apply_arm_ik(arm_data, pq, pl, +1, Vector(( lx, ly, lz)), Vector(( 0.9, 0.3, -0.5)), Vector((-0.15, -1.0, 0.05)))
            apply_arm_ik(arm_data, pq, pl, -1, Vector((-lx, ly, lz)), Vector((-0.9, 0.3, -0.5)), Vector(( 0.15, -1.0, 0.05)))
        elif 0.36 <= u < 0.54:
            tk = smoothstep((u - 0.36) / 0.18)
            lx, ly, lz = lerp(0.56, 0.28, tk), lerp(-1.28, -1.10, tk), lerp(1.56, 1.62, tk)
            apply_arm_ik(arm_data, pq, pl, +1, Vector(( lx, ly, lz)), Vector(( 1.0, 0.4, -0.3)), Vector((-0.6, -0.7, 0.1)))
            apply_arm_ik(arm_data, pq, pl, -1, Vector((-lx, ly, lz)), Vector((-1.0, 0.4, -0.3)), Vector(( 0.6, -0.7, 0.1)))
        elif 0.54 <= u < 0.76:
            tk = smoothstep((u - 0.54) / 0.22)
            lx, ly, lz = lerp(0.28, 0.34, tk), lerp(-1.10, -0.78, tk), lerp(1.62, 1.60, tk)
            apply_arm_ik(arm_data, pq, pl, +1, Vector(( lx, ly, lz)), Vector(( 1.0, 0.5, -0.2)), Vector((-0.4, -0.8, 0.1)))
            apply_arm_ik(arm_data, pq, pl, -1, Vector((-lx, ly, lz)), Vector((-1.0, 0.5, -0.2)), Vector(( 0.4, -0.8, 0.1)))
        elif u >= 0.76:
            tk = smoothstep((u - 0.76) / 0.24)
            tr_k = math.sin(u * 110.0) * tk
            lx, ly, lz = lerp(0.34, 0.40, tk), lerp(-0.78, -1.24, tk), lerp(1.60, 1.66, tk) + 0.02 * tr_k
            apply_arm_ik(arm_data, pq, pl, +1, Vector(( lx, ly, lz)), Vector(( 1.0, 0.5, -0.3)), Vector((-0.3, -0.95, 0.15)))
            apply_arm_ik(arm_data, pq, pl, -1, Vector((-lx, ly, lz)), Vector((-1.0, 0.5, -0.3)), Vector(( 0.3, -0.95, 0.15)))
        apply_digitigrade_leg_ik(arm_data, pq, pl, +1, l_foot, 0.0)
        apply_digitigrade_leg_ik(arm_data, pq, pl, -1, r_foot, 0.0)

    actions.append(bake_clip(arm_obj, "Cutscene_KillGrab", 48, anim_kill_grab, step=1, loop=False))

    # 11. Stun_SonarRecoil (42f, 1.4s @ 30fps, one-shot)
    # Point-blank sonar stun: violently jerk backward -> claws fly up clutching ears ->
    # knees buckling & trembling stagger -> shaky recovery with disoriented head tilt.
    def anim_sonar_recoil(arm_data, u, pl, pq):
        w = 2.0 * math.pi * u
        if u < 0.18:
            # Instant violent backward whiplash on sonar hit!
            t = smoothstep(u / 0.18)
            px, py, pz = lerp(0.0, -0.05, t), lerp(0.0, 0.28, t), lerp(0.0, -0.06, t)
            sp_p = lerp(0.0, -14.0, t)
            sp_yaw, sp_roll = lerp(0.0, -10.0, t), lerp(0.0, -8.0, t)
            nk_p = lerp(0.0, -10.0, t)
            hd_p = lerp(0.0, -24.0, t)
            hd_yaw, hd_roll = lerp(0.0, -20.0, t), lerp(0.0, 18.0, t)
            jaw_p = lerp(10.0, 48.0, t)
            # Arms fling upward & out in reflex shock
            l_arm = (lerp(-8.0, -76.0, t), lerp(0.0, -34.0, t), 0.0)
            r_arm = (lerp(-8.0, -76.0, t), lerp(0.0,  34.0, t), 0.0)
            l_fa, r_fa = lerp(-14.0, -68.0, t), lerp(-14.0, -68.0, t)
            l_hd, r_hd = 0.0, 0.0
            l_cl, r_cl = (10.0, 18.0), (10.0, 18.0)
            splay = lerp(6.0, 22.0, t)
            # Ears violently blown flat back!
            ear_f = lerp(8.0, -34.0, t)
            rib = 10.0
            bristle, scap = 32.0, 26.0
            l_foot = Vector(( 0.22, -0.09, 0.045))
            r_foot = Vector((-0.24, lerp(-0.09, 0.06, t), 0.045 + 0.07 * math.sin(t * math.pi)))
        elif u < 0.46:
            # Hands/claws fly straight UP clutching blind acoustic skull/ears!
            t = smoothstep((u - 0.18) / 0.28)
            trem = math.sin(u * 105.0) * (0.4 + 0.6 * t)
            px, py, pz = lerp(-0.05, 0.04, t) + 0.015 * trem, lerp(0.28, 0.24, t), lerp(-0.06, -0.24, t)
            sp_p = lerp(-14.0, 14.0, t) + 3.0 * trem
            sp_yaw, sp_roll = lerp(-10.0, 8.0, t) + 3.0 * trem, lerp(-8.0, 6.0, t)
            nk_p = lerp(-10.0, 10.0, t)
            hd_p = lerp(-24.0, 14.0, t) + 4.0 * trem
            hd_yaw, hd_roll = lerp(-20.0, 12.0, t) + 4.0 * trem, lerp(18.0, -14.0, t) + 4.0 * trem
            jaw_p = lerp(48.0, 32.0, t) + 5.0 * trem
            # Upper arms raised HIGH & tight over skull, forearms folded sharply over ears!
            l_arm = (lerp(-76.0, -112.0, t), lerp(-34.0,  18.0, t), 0.0)
            r_arm = (lerp(-76.0, -112.0, t), lerp( 34.0, -18.0, t), 0.0)
            l_fa, r_fa = lerp(-68.0, -116.0, t), lerp(-68.0, -116.0, t)
            l_hd, r_hd = 24.0, 24.0
            l_cl = (lerp(10.0, 36.0, t), lerp(18.0, 44.0, t))
            r_cl = (lerp(10.0, 36.0, t), lerp(18.0, 44.0, t))
            splay = 12.0
            ear_f = -36.0 + 8.0 * trem
            rib = 6.0 + 3.0 * trem
            bristle, scap = 26.0, 12.0
            l_foot = Vector(( 0.26, lerp(-0.09, 0.08, t), 0.045 + 0.06 * math.sin(t * math.pi)))
            r_foot = Vector((-0.25, 0.06, 0.045))
        elif u < 0.74:
            # Knees buckling deeply + violent trembling stagger!
            t = smoothstep((u - 0.46) / 0.28)
            trem = math.sin(u * 120.0)
            px, py, pz = lerp(0.04, -0.05, t) + 0.018 * trem, lerp(0.24, 0.20, t), lerp(-0.24, -0.35, t) + 0.012 * trem
            sp_p = lerp(14.0, 18.0, t) + 3.5 * trem
            sp_yaw, sp_roll = lerp(8.0, -6.0, t) + 3.5 * trem, lerp(6.0, -6.0, t) + 2.5 * trem
            nk_p = 10.0 + 2.5 * trem
            hd_p = 12.0 + 4.5 * trem
            hd_yaw, hd_roll = lerp(12.0, -10.0, t) + 5.0 * trem, lerp(-14.0, 10.0, t) + 4.0 * trem
            jaw_p = 26.0 + 8.0 * abs(trem)
            # Keep claws clamped painfully over ears while staggering
            l_arm = (-108.0 + 4.0 * trem,  20.0, 0.0)
            r_arm = (-108.0 - 4.0 * trem, -20.0, 0.0)
            l_fa, r_fa = -114.0 + 5.0 * trem, -114.0 - 5.0 * trem
            l_hd, r_hd = 24.0, 24.0
            l_cl, r_cl = (40.0, 48.0), (40.0, 48.0)
            splay = 10.0
            ear_f = -30.0 + 10.0 * trem
            rib = 8.0 + 4.0 * math.sin(u * 70.0)
            bristle, scap = 22.0 + 4.0 * trem, 10.0
            l_foot = Vector(( 0.26, 0.08, 0.045))
            r_foot = Vector((-0.26, lerp(0.06, 0.14, t), 0.045))
        else:
            # Shaky recovery: hands drop to guard, rises back up with disoriented head tilt
            t = smoothstep((u - 0.74) / 0.26)
            rem = 1.0 - t
            trem = math.sin(u * 85.0) * rem * 0.6
            px, py, pz = lerp(-0.05, 0.0, t), lerp(0.20, 0.04, t), lerp(-0.35, -0.08, t)
            sp_p = lerp(18.0, 6.0, t)
            sp_yaw, sp_roll = lerp(-6.0, 4.0, t), lerp(-6.0, 3.0, t)
            nk_p = lerp(10.0, -2.0, t)
            hd_p = lerp(12.0, -8.0, t)
            hd_yaw, hd_roll = lerp(-10.0, -14.0, t) + 3.0 * trem, lerp(10.0, 22.0, t)
            jaw_p = lerp(26.0, 14.0, t)
            l_arm = (lerp(-108.0, -32.0, t), lerp( 20.0, -12.0, t), 0.0)
            r_arm = (lerp(-108.0, -30.0, t), lerp(-20.0,  12.0, t), 0.0)
            l_fa, r_fa = lerp(-114.0, -36.0, t), lerp(-114.0, -34.0, t)
            l_hd, r_hd = lerp(24.0, 6.0, t), lerp(24.0, 6.0, t)
            l_cl = (lerp(40.0, 20.0, t), lerp(48.0, 28.0, t))
            r_cl = (lerp(40.0, 20.0, t), lerp(48.0, 28.0, t))
            splay = lerp(10.0, 9.0, t)
            ear_f = lerp(-30.0, 14.0, t)
            rib = 5.0
            bristle, scap = lerp(22.0, 14.0, t), lerp(10.0, 14.0, t)
            l_foot = Vector(( 0.25, lerp(0.08, -0.06, t), 0.045))
            r_foot = Vector((-0.25, lerp(0.14, -0.09, t), 0.045))

        set_pelvis_world(arm_data, pl, px, py, pz)
        set_arm_rot(arm_data, pl, pq, "Pelvis", sp_p * 0.35, sp_roll * 0.35, sp_yaw * 0.35)
        set_arm_rot(arm_data, pl, pq, "Spine1", sp_p * 0.50, sp_roll * 0.45, sp_yaw * 0.45)
        set_arm_rot(arm_data, pl, pq, "Spine2", sp_p * 0.60, sp_roll * 0.45, sp_yaw * 0.50)
        set_arm_rot(arm_data, pl, pq, "Spine3_Chest", sp_p * 0.55, sp_roll * 0.4, sp_yaw * 0.45)
        pq["L_RibCage"] = euler_q(-rib * 0.35, -rib, rib * 0.45)
        pq["R_RibCage"] = euler_q(-rib * 0.35,  rib, -rib * 0.45)
        set_arm_rot(arm_data, pl, pq, "Neck1", nk_p * 0.55, hd_roll * 0.3, hd_yaw * 0.35)
        set_arm_rot(arm_data, pl, pq, "Neck2", nk_p * 0.45, hd_roll * 0.4, hd_yaw * 0.40)
        set_arm_rot(arm_data, pl, pq, "Head", hd_p, hd_roll, hd_yaw)
        set_arm_rot(arm_data, pl, pq, "Jaw", jaw_p, 0.0, 0.0)
        pq["L_EarFrill_Base"] = euler_q(4.0,  6.0,  ear_f * 0.65)
        pq["L_EarFrill_Tip"] = euler_q(2.0,  4.0,  ear_f * 0.90)
        pq["R_EarFrill_Base"] = euler_q(4.0, -6.0, -ear_f * 0.65)
        pq["R_EarFrill_Tip"] = euler_q(2.0, -4.0, -ear_f * 0.90)
        set_arm_rot(arm_data, pl, pq, "L_UpperArm", *l_arm)
        set_arm_rot(arm_data, pl, pq, "L_Forearm", l_fa, 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "L_Hand", l_hd, 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "R_UpperArm", *r_arm)
        set_arm_rot(arm_data, pl, pq, "R_Forearm", r_fa, 0.0, 0.0)
        set_arm_rot(arm_data, pl, pq, "R_Hand", r_hd, 0.0, 0.0)
        set_claw_pose(pq, "L", l_cl[0], l_cl[1], splay=splay, phase=w * 5.0, twitch=7.0)
        set_claw_pose(pq, "R", r_cl[0], r_cl[1], splay=splay, phase=w * 5.0 + 1.5, twitch=7.0)
        set_extra_horror_bones(pq, bristle=bristle, scap_flare=scap, jaw_t=max(0.0, jaw_p * 0.50), tail_sway=14.0 * math.sin(w * 3.0), tail_curl=8.0)
        if 0.18 <= u < 0.74:
            # Cup hands cleanly outside the live blind acoustic ear dishes with elbows forward-down!
            trem_s = math.sin(u * 110.0)
            l_ear_tgt = head_anchor(arm_data, pq, pl, Vector(( 0.36, 0.14 + 0.015 * trem_s, 0.06 + 0.015 * trem_s)))
            r_ear_tgt = head_anchor(arm_data, pq, pl, Vector((-0.36, 0.14 - 0.015 * trem_s, 0.06 - 0.015 * trem_s)))
            apply_arm_ik(arm_data, pq, pl, +1, l_ear_tgt, Vector(( 0.5, -0.9, -0.6)), Vector((-0.3, 0.1, 0.9)))
            apply_arm_ik(arm_data, pq, pl, -1, r_ear_tgt, Vector((-0.5, -0.9, -0.6)), Vector(( 0.3, 0.1, 0.9)))
        apply_digitigrade_leg_ik(arm_data, pq, pl, +1, l_foot, 0.0)
        apply_digitigrade_leg_ik(arm_data, pq, pl, -1, r_foot, 0.0)

    actions.append(bake_clip(arm_obj, "Stun_SonarRecoil", 42, anim_sonar_recoil, step=1, loop=False))

    # 12. An asymmetric acoustic fix. The nearer dish spreads first. The neck
    # snaps across, the chest follows, then the wrist and tail settle last.
    def anim_fix(ad, u, pl, pq):
        w = math.tau * u

        def motion(t):
            return (smoothstep((t - 0.07) / 0.10) - 1.65 * smoothstep((t - 0.43) / 0.14)
                    + 0.65 * smoothstep((t - 0.72) / 0.21))

        turn, chest = motion(u), motion(u - 0.06)
        click = sum(math.exp(-((u - k) / 0.023) ** 2) for k in (0.10, 0.21, 0.48, 0.56))
        inhale = math.sin(w - 0.35)
        set_pelvis_world(ad, pl, 0.052 * chest, 0.022 * inhale, -0.10 - 0.065 * abs(chest))
        set_arm_rot(ad, pl, pq, "Pelvis", 3, -3 * chest, 4 * chest)
        for bone, reach in (("Spine1", 3), ("Spine2", 5), ("Spine3_Chest", 7)):
            set_arm_rot(ad, pl, pq, bone, 5 - 2 * inhale, 3 * chest, reach * chest)
        set_arm_rot(ad, pl, pq, "Neck1", -3, 8 * turn, 9 * turn)
        set_arm_rot(ad, pl, pq, "Neck2", -3 - 3 * click, 10 * turn, 11 * turn)
        set_arm_rot(ad, pl, pq, "Head", -9 + 4 * click, 16 * turn, 17 * turn)
        set_arm_rot(ad, pl, pq, "Jaw", 9 + 21 * click + 4 * inhale)
        for side, p in ((1, "L"), (-1, "R")):
            flare = max(0, side * motion(u + 0.05))
            guard = max(0, side * motion(u - 0.055))
            pq[p + "_EarFrill_Base"] = euler_q(6, side * 7, side * (10 + 26 * flare))
            pq[p + "_EarFrill_Tip"] = euler_q(4, side * 5, side * (8 + 19 * guard + 8 * click))
            pq[p + "_RibCage"] = euler_q(-2 * inhale, -side * 7 * inhale, 2 * side * inhale)
            set_arm_rot(ad, pl, pq, p + "_UpperArm", -16 - 29 * guard, side * (9 + 23 * guard))
            set_arm_rot(ad, pl, pq, p + "_Forearm", -23 - 49 * guard)
            set_arm_rot(ad, pl, pq, p + "_Hand", 9 + 16 * side * motion(u - 0.065))
            set_claw_pose(pq, p, 18 - 9 * guard, 24 - 11 * guard, splay=5 + 13 * guard,
                          phase=w * 3 + side, twitch=5 + 6 * click)
            apply_digitigrade_leg_ik(ad, pq, pl, side, Vector((0.23 * side, -0.09, 0.045)))
        set_extra_horror_bones(pq, 7 + 10 * abs(turn), 9 + 9 * abs(chest), 12 * click,
                               -14 * motion(u - 0.07), -5 * inhale)

    actions.append(bake_clip(arm_obj, "Listen_Triangulate", 66, anim_fix, step=1))

    # 13. Moving search. Low centre of mass, hands testing the air, one
    # deliberate sweep over two strides. Feet stay in contact on alternate beats.
    def anim_track(ad, u, pl, pq):
        phase = (2 * u) % 1
        w = math.tau * phase
        sway = math.sin(w)
        scan = math.sin(math.tau * u)
        set_pelvis_world(ad, pl, 0.057 * sway, 0, -0.19 + 0.043 * math.cos(2 * w))
        set_arm_rot(ad, pl, pq, "Pelvis", 7, -4 * sway, -9 * sway)
        set_arm_rot(ad, pl, pq, "Spine1", 8, 2 * sway, 6 * sway)
        set_arm_rot(ad, pl, pq, "Spine2", 9, 2 * sway, 7 * sway + 5 * scan)
        set_arm_rot(ad, pl, pq, "Spine3_Chest", 9, 3 * scan, 7 * scan)
        set_arm_rot(ad, pl, pq, "Neck1", -6, 4 * scan, 8 * scan)
        set_arm_rot(ad, pl, pq, "Neck2", -8, 6 * scan, 10 * scan)
        set_arm_rot(ad, pl, pq, "Head", -14 + 3 * math.cos(w * 2), 12 * scan, 16 * scan)
        set_arm_rot(ad, pl, pq, "Jaw", 18 + 5 * math.sin(w * 4))
        for side, p in ((1, "L"), (-1, "R")):
            swing = side * math.cos(w)
            pq[p + "_EarFrill_Base"] = euler_q(8, side * 8, 14 * side + 15 * scan)
            pq[p + "_EarFrill_Tip"] = euler_q(3, side * 6, 12 * side + 7 * math.sin(3 * w))
            set_arm_rot(ad, pl, pq, p + "_UpperArm", -23 - 27 * swing, 18 * side + 7 * scan)
            set_arm_rot(ad, pl, pq, p + "_Forearm", -34 - 12 * side * sway)
            set_arm_rot(ad, pl, pq, p + "_Hand", 16 * side * math.cos(w - 0.9))
            set_claw_pose(pq, p, 16 - 8 * swing, 24 - 10 * swing, splay=11, phase=w + side, twitch=7)
            y, z, pitch = swing_foot_curve((phase + (0 if side > 0 else 0.5)) % 1, 0.52, 0.205)
            apply_digitigrade_leg_ik(ad, pq, pl, side, Vector((0.23 * side, y, z)), pitch)
        set_extra_horror_bones(pq, 15 + 4 * sway, 16, 10, 19 * math.sin(w - 0.6), -6)

    actions.append(bake_clip(arm_obj, "Track_Low", 42, anim_track, step=1))
    return actions


def verify_deformations(arm_obj, mesh_obj, actions):
    deps = bpy.context.evaluated_depsgraph_get()
    arm_obj.animation_data.use_nla = False

    def sample(frame):
        bpy.context.scene.frame_set(frame)
        deps.update()
        eo = mesh_obj.evaluated_get(deps)
        me = eo.to_mesh()
        coords = [v.co.copy() for v in me.vertices]
        eo.to_mesh_clear()
        return coords

    for act in actions:
        arm_obj.animation_data.action = act
        f0 = int(act.frame_start)
        f1 = int(act.frame_end)
        c0 = sample(f0)
        max_disp = 0.0
        for frac in (0.16, 0.25, 0.36, 0.50, 0.65, 0.78, 0.90, 1.0):
            fp = max(f0 + 1, min(f1, int(round(f0 + (f1 - f0) * frac))))
            cp = sample(fp)
            max_disp = max(max_disp, max((a - b).length for a, b in zip(c0, cp)))
        if act.name in ("Listen_Triangulate", "Track_Low"):
            assert max((a - b).length for a, b in zip(c0, cp)) < 0.0001, act.name + " open loop"
            assert min(v.z for v in cp) > -0.06, act.name + " below floor"
        # Verify floor clearance (feet shouldn't sink far below Z = -0.06)
        min_z = min(min(v.z for v in c0), min(v.z for v in sample(int((f0 + f1) * 0.5))))
        print(f"[ANIM CHECK] {act.name:24s}: frames {f0:2d}..{f1:2d} ({f1-f0+1:2d}f) | max disp = {max_disp:.3f} m | min_z = {min_z:.3f} m")
        assert max_disp > 0.08, f"Action {act.name} barely deformed mesh ({max_disp:.4f}m)!"

    arm_obj.animation_data.action = None
    reset_pose(arm_obj)
    arm_obj.animation_data.use_nla = True
    bpy.context.scene.frame_set(1)


# =============================================================================
# RENDERING (Cycles CPU denoised, clean EEVEE fallback)
# =============================================================================
def configure_render_engine(res_x, res_y, samples=24):
    scene = bpy.context.scene
    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.view_settings.view_transform = 'AgX'
    try:
        scene.view_settings.look = 'AgX - High Contrast'
    except Exception:
        pass
    scene.view_settings.exposure = 0.22
    # Use fast hardware-accelerated BLENDER_EEVEE (renders all 8 panels in ~30s vs 10m CPU!)
    scene.render.engine = 'BLENDER_EEVEE'
    if hasattr(scene, "eevee"):
        try:
            scene.eevee.taa_render_samples = max(24, samples)
        except Exception:
            pass


def aim_object_at(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat('-Z', 'Y').to_euler()


def setup_world(col_rgb=(0.02, 0.026, 0.036), strength=0.6):
    w = bpy.data.worlds.new("RenderWorld")
    bpy.context.scene.world = w
    if w.node_tree is None:
        w.use_nodes = True
    bg = next(n for n in w.node_tree.nodes if n.type == 'BACKGROUND')
    bg.inputs["Color"].default_value = (col_rgb[0], col_rgb[1], col_rgb[2], 1.0)
    bg.inputs["Strength"].default_value = strength


def add_area_light(col, name, location, target, color, energy, size=1.5):
    ld = bpy.data.lights.new(name=name, type='AREA')
    ld.color = color
    ld.energy = energy
    ld.size = size
    lo = bpy.data.objects.new(name, ld)
    lo.location = location
    aim_object_at(lo, target)
    col.objects.link(lo)
    return lo


def add_camera(col, name, location, target, lens=44.0):
    cd = bpy.data.cameras.new(name=name)
    cd.lens = lens
    cd.clip_start = 0.05
    cd.clip_end = 100.0
    co = bpy.data.objects.new(name, cd)
    co.location = location
    aim_object_at(co, target)
    col.objects.link(co)
    return co


def make_bone_proxy_mesh(arm_obj, col):
    """Build glowing crisp 3D octahedral bone geometry matching the current live pose for Cycles proof render."""
    bm = bmesh.new()
    for pb in arm_obj.pose.bones:
        h = arm_obj.matrix_world @ pb.head
        t = arm_obj.matrix_world @ pb.tail
        vec = t - h
        length = vec.length
        if length < 0.008:
            continue
        u, v = stable_frame(vec)
        mid = h + vec * 0.24
        r = max(0.006, min(0.024, length * 0.085))
        vh = bm.verts.new(h)
        vt = bm.verts.new(t)
        ring = [
            bm.verts.new(mid + u * r),
            bm.verts.new(mid + v * r),
            bm.verts.new(mid - u * r),
            bm.verts.new(mid - v * r),
        ]
        for i in range(4):
            inext = (i + 1) % 4
            bm.faces.new((vh, ring[inext], ring[i]))
            bm.faces.new((ring[i], ring[inext], vt))

    me = bpy.data.meshes.new("_BoneProxyData")
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new("_BoneProxy", me)
    mat = bpy.data.materials.new("_BoneProxyMat")
    bsdf = get_principled(mat)
    bsdf.inputs["Base Color"].default_value = (0.15, 0.95, 1.0, 1.0)
    if "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = (0.12, 0.92, 1.0, 1.0)
    if "Emission Strength" in bsdf.inputs:
        bsdf.inputs["Emission Strength"].default_value = 3.2
    bsdf.inputs["Roughness"].default_value = 0.2
    obj.data.materials.append(mat)
    col.objects.link(obj)
    return obj


def render_all_proofs(arm_obj, mesh_obj, actions_by_name):
    scene = bpy.context.scene
    arm_obj.hide_render = True
    col = bpy.data.collections.new("_RenderTemp")
    scene.collection.children.link(col)

    # Dark studio floor
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=48, radius1=9.0, radius2=9.0, depth=0.02)
    bmesh.ops.translate(bm, verts=bm.verts, vec=Vector((0, 0, -0.01)))
    fmesh = bpy.data.meshes.new("_StudioFloor")
    bm.to_mesh(fmesh)
    bm.free()
    fobj = bpy.data.objects.new("_StudioFloor", fmesh)
    fmat = bpy.data.materials.new("_StudioFloorMat")
    fbsdf = get_principled(fmat)
    fbsdf.inputs["Base Color"].default_value = (0.045, 0.050, 0.062, 1.0)
    fbsdf.inputs["Roughness"].default_value = 0.42
    fobj.data.materials.append(fmat)
    col.objects.link(fobj)

    def clear_temp_except_floor():
        for o in list(col.objects):
            if o != fobj:
                bpy.data.objects.remove(o, do_unlink=True)

    # --- 1. TURNAROUND SHEET (FRONT, 3/4 VIEW, SIDE) ---
    setup_world((0.020, 0.026, 0.036), 0.52)
    add_area_light(col, "Key",   (-2.6, -3.4, 3.3), (0, -0.1, 1.25), (0.95, 0.96, 1.0), 260.0, size=2.4)
    add_area_light(col, "Fill",  ( 3.0, -2.5, 2.1), (0, -0.1, 1.15), (0.58, 0.78, 1.0), 130.0, size=2.8)
    add_area_light(col, "RimL",  ( 2.4,  2.8, 2.8), (0, -0.1, 1.45), (0.22, 0.88, 1.0), 290.0, size=1.8)
    add_area_light(col, "RimR",  (-2.5,  2.6, 2.4), (0, -0.1, 1.45), (1.00, 0.22, 0.24), 240.0, size=1.8)
    add_area_light(col, "HeadPt",( 0.0, -2.2, 2.4), (0, -0.4, 2.12), (1.00, 0.90, 0.86),  70.0, size=1.2)

    arm_obj.animation_data.use_nla = False
    arm_obj.animation_data.action = None
    reset_pose(arm_obj)
    # Subtle predatory turnaround stance (slight knee & shoulder flare, menacing head cock)
    pb_t = arm_obj.pose.bones
    pb_t["L_UpperArm"].rotation_quaternion = euler_q(6, 0, 8)
    pb_t["R_UpperArm"].rotation_quaternion = euler_q(6, 0, -8)
    pb_t["L_Forearm"].rotation_quaternion = euler_q(-12, 0, 0)
    pb_t["R_Forearm"].rotation_quaternion = euler_q(-12, 0, 0)
    pb_t["Jaw"].rotation_quaternion = euler_q(10, 0, 0)
    bpy.context.view_layer.update()
    scene.frame_set(1)

    configure_render_engine(426, 720, samples=16)
    views = [
        ("FRONT",    Vector(( 0.00, -4.55, 1.32)), Vector((0.0, -0.12, 1.18)), 42.0),
        ("3/4 VIEW", Vector((-3.00, -3.40, 1.42)), Vector((0.0, -0.10, 1.20)), 42.0),
        ("SIDE",     Vector(( 4.55, -0.12, 1.32)), Vector((0.0, -0.12, 1.18)), 42.0),
    ]
    tmp_turn = []
    for idx, (label, cpos, tgt, lens) in enumerate(views):
        scene.camera = add_camera(col, f"Cam_{idx}", cpos, tgt, lens)
        out_p = f"/tmp/stalker_turn_{idx}.png"
        scene.render.filepath = out_p
        bpy.ops.render.render(write_still=True)
        tmp_turn.append((label, out_p))

    if HAS_PIL:
        canvas = Image.new("RGB", (1280, 720), (8, 11, 16))
        draw = ImageDraw.Draw(canvas)
        for idx, (label, path) in enumerate(tmp_turn):
            img = Image.open(path).convert("RGB")
            x0 = idx * 427
            canvas.paste(img, (x0, 0))
            if idx > 0:
                draw.line([(x0, 0), (x0, 720)], fill=(38, 60, 78), width=2)
            draw.rectangle([(x0 + 16, 16), (x0 + 122, 42)], fill=(12, 18, 26))
            draw.text((x0 + 26, 23), label, fill=(135, 225, 245))
        draw.text((20, 692), "BLIND ACOUSTIC STALKER  //  2.35m  //  57 BONES (56 DEFORM)  //  13 CLIPS", fill=(135, 160, 175))
        canvas.save(TURNAROUND_PNG)
    print(f"[RENDER] Saved turnaround: {TURNAROUND_PNG}")

    # --- 2. DRAMATIC HORROR CLOSE-UP (head, acoustic dishes, jaw, claws & ribcage cleanly framed!) ---
    clear_temp_except_floor()
    reset_pose(arm_obj)
    pl_d, pq_d = {}, {}
    ad = arm_obj.data
    set_arm_rot(ad, pl_d, pq_d, "Spine1", 4, 0, -4)
    set_arm_rot(ad, pl_d, pq_d, "Spine2", 5, -3, -5)
    set_arm_rot(ad, pl_d, pq_d, "Spine3_Chest", 5, 0, -4)
    pq_d["L_RibCage"] = euler_q(-3, -7, 3)
    pq_d["R_RibCage"] = euler_q(-3,  7, -3)
    set_arm_rot(ad, pl_d, pq_d, "Neck1", -4, 3, 4)
    set_arm_rot(ad, pl_d, pq_d, "Neck2", -4, 5, 4)
    set_arm_rot(ad, pl_d, pq_d, "Head", -6, 10, 12)
    set_arm_rot(ad, pl_d, pq_d, "Jaw", 42, 0, 0)
    pq_d["L_EarFrill_Base"] = euler_q(8, 12, 16)
    pq_d["L_EarFrill_Tip"] = euler_q(6, 10, 14)
    pq_d["R_EarFrill_Base"] = euler_q(6, -12, -16)
    # Left spider-claw raised menacingly into foreground framing ribcage & head!
    set_arm_rot(ad, pl_d, pq_d, "L_UpperArm", -54, 16, 0)
    set_arm_rot(ad, pl_d, pq_d, "L_Forearm", -58, 0, 0)
    set_arm_rot(ad, pl_d, pq_d, "L_Hand", -16, 18, 6)
    set_claw_pose(pq_d, "L", 8, 28, splay=16)
    set_arm_rot(ad, pl_d, pq_d, "R_UpperArm", -28, -16, 0)
    set_arm_rot(ad, pl_d, pq_d, "R_Forearm", -38, 0, 0)
    for bn, q in pq_d.items():
        arm_obj.pose.bones[bn].rotation_quaternion = q
    bpy.context.view_layer.update()

    setup_world((0.005, 0.008, 0.014), 0.18)
    add_area_light(col, "CyanRim",    (-1.55,  0.45, 2.55), (0.0, -0.35, 2.02), (0.12, 0.90, 1.00), 220.0, size=1.2)
    add_area_light(col, "CrimsonRim", ( 1.45,  0.35, 2.25), (0.0, -0.35, 2.05), (1.00, 0.10, 0.14), 190.0, size=1.1)
    add_area_light(col, "MoodKey",    (-0.95, -2.25, 2.05), (0.05, -0.38, 2.02), (0.76, 0.88, 1.00),  56.0, size=1.1)
    add_area_light(col, "DishGlow",   ( 0.00, -1.75, 2.10), (0.0, -0.40, 2.14), (1.00, 0.12, 0.15),  36.0, size=0.7)
    scene.camera = add_camera(col, "Cam_Dramatic", Vector((-1.15, -2.62, 2.08)), Vector((0.08, -0.30, 2.02)), lens=38.0)
    configure_render_engine(1280, 720, samples=32)
    scene.render.filepath = DRAMATIC_PNG
    bpy.ops.render.render(write_still=True)
    print(f"[RENDER] Saved dramatic close-up: {DRAMATIC_PNG}")

    # --- 3. SKELETON & 8 ANIMATION KEYFRAMES PROOF (4x2 grid @ 1600x900: 4 existing + 4 new!) ---
    clear_temp_except_floor()
    orig_mats = list(mesh_obj.data.materials)
    xray_mat = bpy.data.materials.new("_XRayStalker")
    xbsdf = get_principled(xray_mat)
    xbsdf.inputs["Base Color"].default_value = (0.55, 0.58, 0.62, 1.0)
    xbsdf.inputs["Roughness"].default_value = 0.55
    xbsdf.inputs["Alpha"].default_value = 0.34
    mesh_obj.data.materials.clear()
    mesh_obj.data.materials.append(xray_mat)

    setup_world((0.015, 0.022, 0.032), 0.55)
    add_area_light(col, "SkKey",  (-2.8, -3.6, 3.4), (0, -0.1, 1.25), (0.95, 0.96, 1.0), 280.0, size=2.6)
    add_area_light(col, "SkRim",  ( 3.0,  2.6, 2.6), (0, -0.1, 1.25), (1.0, 0.25, 0.28), 210.0, size=2.0)
    configure_render_engine(400, 450, samples=20)

    anim_shots = [
        # Top row: 4 core existing clips
        ("Idle_Listen (f24)",          "Idle_Listen",            24, Vector((-3.6, -3.7, 1.72)), Vector((0.0, -0.15, 1.24)), 34.0),
        ("Walk_Stalk (f14)",           "Walk_Stalk",             14, Vector(( 4.2, -3.0, 1.58)), Vector((0.0, -0.12, 1.18)), 34.0),
        ("Scream_Alert (f24)",         "Scream_Alert",           24, Vector((-3.9, -3.8, 1.82)), Vector((0.0, -0.06, 1.38)), 32.0),
        ("Attack_Lunge (f18)",         "Attack_Lunge",           18, Vector(( 4.1, -3.2, 1.62)), Vector((0.0, -0.35, 1.20)), 32.0),
        # Bottom row: 4 NEW dramatic clips
        ("Cutscene_PodBreakout (f62)", "Cutscene_PodBreakout",   62, Vector((-4.1, -4.2, 1.82)), Vector((0.0, -0.18, 1.32)), 30.0),
        ("Cutscene_CorridorStalk (f22)", "Cutscene_CorridorStalk", 22, Vector(( 4.0, -3.4, 1.58)), Vector((0.0, -0.08, 1.18)), 33.0),
        ("Cutscene_KillGrab (f44)",    "Cutscene_KillGrab",      44, Vector((-3.3, -4.4, 1.66)), Vector((0.0, -0.48, 1.24)), 30.0),
        ("Stun_SonarRecoil (f18)",     "Stun_SonarRecoil",       18, Vector(( 3.9, -3.4, 1.62)), Vector((0.0,  0.18, 1.18)), 33.0),
    ]
    tmp_skel = []
    for idx, (label, aname, frame, cpos, tgt, lens) in enumerate(anim_shots):
        arm_obj.animation_data.action = actions_by_name[aname]
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        proxy = make_bone_proxy_mesh(arm_obj, col)
        cam = add_camera(col, f"SkCam_{idx}", cpos, tgt, lens)
        scene.camera = cam
        out_p = f"/tmp/stalker_skel_{idx}.png"
        scene.render.filepath = out_p
        bpy.ops.render.render(write_still=True)
        bpy.data.objects.remove(proxy, do_unlink=True)
        bpy.data.objects.remove(cam, do_unlink=True)
        tmp_skel.append((label, out_p))

    if HAS_PIL:
        grid = Image.new("RGB", (1600, 900), (8, 11, 16))
        draw = ImageDraw.Draw(grid)
        for idx, (label, path) in enumerate(tmp_skel):
            im = Image.open(path).convert("RGB")
            gx = (idx % 4) * 400
            gy = (idx // 4) * 450
            grid.paste(im, (gx, gy))
            is_new = idx >= 4
            draw.rectangle([(gx + 10, gy + 10), (gx + 235, gy + 34)], fill=(10, 18, 26))
            draw.text((gx + 18, gy + 16), label, fill=(255, 165, 90) if is_new else (110, 240, 255))
        for cx in (400, 800, 1200):
            draw.line([(cx, 0), (cx, 900)], fill=(38, 95, 115), width=2)
        draw.line([(0, 450), (1600, 450)], fill=(38, 95, 115), width=2)
        draw.rectangle([(520, 864), (1080, 892)], fill=(10, 18, 26))
        draw.text((542, 872), "57-BONE RIG (56 DEFORM)  //  13 CLIPS  //  IK GROUNDED FEET", fill=(160, 235, 255))
        grid.save(SKEL_ANIMS_PNG)
    print(f"[RENDER] Saved skeleton+anims sheet: {SKEL_ANIMS_PNG}")

    # --- 4. NEW CUTSCENE & STUN SHOWCASE (2x2 @ 1280x720, real materials + horror lighting!) ---
    mesh_obj.data.materials.clear()
    for m in orig_mats:
        mesh_obj.data.materials.append(m)
    clear_temp_except_floor()
    setup_world((0.010, 0.014, 0.022), 0.35)
    add_area_light(col, "CtKey",   (-2.4, -3.5, 3.0), (0, -0.15, 1.30), (0.88, 0.94, 1.00), 220.0, size=2.0)
    add_area_light(col, "CtCyan",  ( 2.8,  2.2, 2.7), (0, -0.10, 1.35), (0.16, 0.88, 1.00), 280.0, size=1.8)
    add_area_light(col, "CtCrim",  (-2.6,  2.0, 2.2), (0, -0.10, 1.25), (1.00, 0.16, 0.20), 240.0, size=1.6)
    configure_render_engine(640, 360, samples=24)

    cut_shots = [
        ("Cutscene_PodBreakout (f62 - Scream)",    "Cutscene_PodBreakout",   62, Vector((-2.9, -4.6, 1.58)), Vector((0.0, -0.18, 1.32)), 30.0),
        ("Cutscene_CorridorStalk (f22 - Glide)",   "Cutscene_CorridorStalk", 22, Vector(( 2.9, -3.6, 1.48)), Vector((0.0, -0.06, 1.18)), 34.0),
        ("Cutscene_KillGrab (f44 - Camera Lunge)", "Cutscene_KillGrab",      44, Vector((-1.7, -4.3, 1.62)), Vector((0.0, -0.55, 1.26)), 30.0),
        ("Stun_SonarRecoil (f18 - Ears Covered)",  "Stun_SonarRecoil",       18, Vector(( 2.7, -3.5, 1.54)), Vector((0.0,  0.16, 1.20)), 32.0),
    ]
    tmp_cut = []
    for idx, (label, aname, frame, cpos, tgt, lens) in enumerate(cut_shots):
        arm_obj.animation_data.action = actions_by_name[aname]
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        cam = add_camera(col, f"CutCam_{idx}", cpos, tgt, lens)
        scene.camera = cam
        out_p = f"/tmp/stalker_cut_{idx}.png"
        scene.render.filepath = out_p
        bpy.ops.render.render(write_still=True)
        bpy.data.objects.remove(cam, do_unlink=True)
        tmp_cut.append((label, out_p))

    if HAS_PIL:
        grid = Image.new("RGB", (1280, 720), (8, 11, 16))
        draw = ImageDraw.Draw(grid)
        for idx, (label, path) in enumerate(tmp_cut):
            im = Image.open(path).convert("RGB")
            gx = (idx % 2) * 640
            gy = (idx // 2) * 360
            grid.paste(im, (gx, gy))
            draw.rectangle([(gx + 12, gy + 12), (gx + 290, gy + 36)], fill=(12, 16, 22))
            draw.text((gx + 20, gy + 18), label, fill=(255, 175, 100))
        draw.line([(640, 0), (640, 720)], fill=(120, 50, 55), width=2)
        draw.line([(0, 360), (1280, 360)], fill=(120, 50, 55), width=2)
        draw.rectangle([(410, 686), (870, 712)], fill=(12, 16, 22))
        draw.text((430, 693), "NEW CUTSCENE & STUN CLIPS  //  30 FPS  //  BLIND STALKER", fill=(255, 195, 130))
        grid.save(CUTSCENE_ANIMS_PNG)
    print(f"[RENDER] Saved cutscene/stun showcase: {CUTSCENE_ANIMS_PNG}")

    # Restore original materials, clean temp render collection & restore NLA
    mesh_obj.data.materials.clear()
    for m in orig_mats:
        mesh_obj.data.materials.append(m)
    for o in list(col.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.collections.remove(col)
    arm_obj.hide_render = False
    arm_obj.animation_data.action = None
    reset_pose(arm_obj)
    arm_obj.animation_data.use_nla = True
    scene.frame_set(1)


# =============================================================================
# MAIN
# =============================================================================
def main():
    ensure_dirs()
    clear_scene()
    mats = make_materials()

    print("[BUILD] Sculpting «Слухач» (The Blind Acoustic Stalker)...")
    cb = CreatureBuilder()
    cb.build_torso()
    cb.build_neck_and_head()
    cb.build_arm(+1)
    cb.build_arm(-1)
    cb.build_leg(+1)
    cb.build_leg(-1)
    cb.build_horror_details()
    mesh_obj, vert_regions = cb.finalize_mesh(mats)

    print(f"[RIG] Building BlindStalker_Rig ({len(BONE_DEFS)} bones) & assigning region-isolated weights...")
    arm_obj = build_armature()
    unweighted, max_inf, max_sum_err = assign_anatomical_weights(mesh_obj, arm_obj, vert_regions)

    print("[ANIM] Building 13 animation clips with analytical digitigrade leg IK...")
    actions = build_all_animations(arm_obj)
    actions_by_name = {a.name: a for a in actions}
    verify_deformations(arm_obj, mesh_obj, actions)

    deps = bpy.context.evaluated_depsgraph_get()
    eval_m = mesh_obj.evaluated_get(deps).to_mesh()
    eval_m.calc_loop_triangles()
    v_count = len(eval_m.vertices)
    t_count = len(eval_m.loop_triangles)
    xs = [v.co.x for v in eval_m.vertices]
    ys = [v.co.y for v in eval_m.vertices]
    zs = [v.co.z for v in eval_m.vertices]
    mesh_obj.evaluated_get(deps).to_mesh_clear()

    deform_count = sum(1 for b in arm_obj.data.bones if b.use_deform)
    print("=" * 72)
    print("BLIND STALKER STATS (AAA UPGRADE)")
    print(f"  Vertices:           {v_count}")
    print(f"  Triangles:          {t_count}")
    print(f"  Unweighted verts:   {unweighted}")
    print(f"  Max influences/vtx: {max_inf} (Unity limit: 4)")
    print(f"  Max weight sum err: {max_sum_err:.6f}")
    print(f"  Total bones:        {len(arm_obj.data.bones)} ({deform_count} deform + 1 Root)")
    print(f"  Materials:          {len(mesh_obj.data.materials)} ({', '.join(m.name for m in mesh_obj.data.materials)})")
    print(f"  BBox X (width):     [{min(xs):.3f}, {max(xs):.3f}]  ({max(xs)-min(xs):.3f} m)")
    print(f"  BBox Y (depth):     [{min(ys):.3f}, {max(ys):.3f}]  ({max(ys)-min(ys):.3f} m)")
    print(f"  BBox Z (height):    [{min(zs):.3f}, {max(zs):.3f}]  ({max(zs)-min(zs):.3f} m)")
    print(f"  Actions ({len(actions)}):        {[a.name for a in actions]}")
    print("=" * 72)

    # Export rigged + 13-animation FBX
    bpy.ops.object.select_all(action='DESELECT')
    arm_obj.select_set(True)
    mesh_obj.select_set(True)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.export_scene.fbx(
        filepath=OUTPUT_FBX,
        use_selection=True,
        global_scale=1.0,
        apply_scale_options='FBX_SCALE_ALL',
        axis_forward='-Z',
        axis_up='Y',
        bake_space_transform=False,
        add_leaf_bones=False,
        bake_anim=True,
        bake_anim_use_all_actions=True,
        bake_anim_use_nla_strips=True,
        use_armature_deform_only=False,
        object_types={'MESH', 'ARMATURE'},
        mesh_smooth_type='FACE',
    )
    print(f"[EXPORT] Exported FBX: {OUTPUT_FBX} ({os.path.getsize(OUTPUT_FBX) / 1024:.1f} KB)")

    # Render all showcase PNGs
    if not os.environ.get("EOF_SKIP_PROOFS"):
        render_all_proofs(arm_obj, mesh_obj, actions_by_name)

    # Save master .blend
    bpy.ops.wm.save_as_mainfile(filepath=OUTPUT_BLEND)
    print(f"[SAVE] Saved blend file: {OUTPUT_BLEND}")

    # Verify exported FBX by re-importing into an empty scene
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=OUTPUT_FBX)
    imp_arms = [o for o in bpy.data.objects if o.type == 'ARMATURE']
    imp_meshes = [o for o in bpy.data.objects if o.type == 'MESH']
    imp_actions = sorted(bpy.data.actions, key=lambda a: a.name)
    print("=" * 72)
    print(f"[FBX VERIFY] Armatures: {len(imp_arms)}, Bones: {len(imp_arms[0].data.bones) if imp_arms else 0}, Meshes: {len(imp_meshes)}")
    print(f"[FBX VERIFY] Imported Actions ({len(imp_actions)}):")
    for a in imp_actions:
        f0, f1 = int(round(a.frame_range[0])), int(round(a.frame_range[1]))
        print(f"    - {a.name:36s} frames {f0:2d}..{f1:2d} ({f1-f0+1:2d}f)")
    print("=" * 72)
    assert len(imp_actions) >= 13, f"Expected >= 13 imported FBX actions, got {len(imp_actions)}"


if __name__ == "__main__":
    main()
