"""
Echo of Floor («Эхо Этажа») — Floor B4 Architectural Map Builder (Expanded 3x Scale)
Blender 5.3.1 headless generator for NIИ «Резонанс» Acoustics & Containment Wing.

Footprint: 78m x 62m (4,836 m²), X in [-39, +39], Y in [-31, +31], floor Z=0.0, ceiling Z=3.6m.
Rooms: 22 total (10 Sector A core rooms + 12 new rooms across Sectors B, C1, C2).

Outputs:
  - /home/honey/EchoOfFloor/Blender/EchoOfFloor_Map.blend
  - /home/honey/EchoOfFloor/Assets/Models/Map/FloorB4_Architecture.fbx
  - /home/honey/EchoOfFloor/Assets/Models/Map/FloorB4_Colliders.fbx
  - /home/honey/EchoOfFloor/Assets/Models/Map/FloorB4_WaterZones.fbx
  - /home/honey/EchoOfFloor/Assets/Data/MapLayoutSpec.json
  - 3 verification renders in /home/honey/EchoOfFloor/Renders/ and artifact dir.

Axis / Facing Convention:
  - Blender world: Right-handed Z-up (X: West->East, Y: South->North, Z: Up).
  - Floor footprint: X in [-39, +39], Y in [-31, +31], Z floor=0.0, ceiling=3.6, beams=3.2.
  - Anchor Empty local -Y points in the anchor's semantic `facing` direction.
    With Unity FBX export (axis_forward='-Z', axis_up='Y', bake_space_transform=True),
    Blender local -Y becomes Unity local +Z (forward).
"""

import os
import sys
import json
import math
import time
import shutil
from collections import deque, Counter
import bpy
import bmesh
from mathutils import Vector, Matrix, Euler

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
PROJECT_ROOT = "/home/honey/EchoOfFloor"
BLEND_OUT = os.path.join(PROJECT_ROOT, "Blender", "EchoOfFloor_Map.blend")
FBX_ARCH_OUT = os.path.join(PROJECT_ROOT, "Assets", "Models", "Map", "FloorB4_Architecture.fbx")
FBX_COLL_OUT = os.path.join(PROJECT_ROOT, "Assets", "Models", "Map", "FloorB4_Colliders.fbx")
FBX_WATER_OUT = os.path.join(PROJECT_ROOT, "Assets", "Models", "Map", "FloorB4_WaterZones.fbx")
SPEC_OUT = os.path.join(PROJECT_ROOT, "Assets", "Data", "MapLayoutSpec.json")
RENDER_DIR = os.path.join(PROJECT_ROOT, "Renders")
ARTIFACT_DIR = "/home/honey/.gemini/antigravity/brain/7d938e06-5af0-4d20-9e71-73348b908106"

for d in (os.path.dirname(BLEND_OUT), os.path.dirname(FBX_ARCH_OUT),
          os.path.dirname(SPEC_OUT), RENDER_DIR, ARTIFACT_DIR):
    os.makedirs(d, exist_ok=True)

# ---------------------------------------------------------------------------
# Global Architectural Constants
# ---------------------------------------------------------------------------
MAP_X_MIN, MAP_X_MAX = -39.0, +39.0   # 78m
MAP_Y_MIN, MAP_Y_MAX = -31.0, +31.0   # 62m
FLOOR_Z = 0.0
CEIL_Z = 3.6
BEAM_BOT_Z = 3.2
WALL_T = 0.35          # Standard thick concrete wall
HALF_T = WALL_T * 0.5  # 0.175m
DOOR_W = 1.80          # Minimum doorway width (player + monster clearance)
DOOR_H = 2.50          # Minimum doorway height
BASIN_FLOOR_Z = -0.18  # Flooded maintenance tunnel recessed concrete floor
SUMP_FLOOR_Z = -0.22   # Deep flooded pump sump recessed concrete floor
BASIN_WATER_Z = -0.04  # Standing flood water surface (shared depth plane)
SLAB_BOT_Z = -0.32
LOCKER_HALF_D = 0.375  # Prop_HidingLocker is 0.85W x 0.75D x 2.2H

# Allowed Prop_*.fbx base names (verified from Assets/Models/Props/)
ALLOWED_PROP_TYPES = {
    "AnechoicDish",
    "BoilerTank",
    "BreakerBox",
    "ContainmentPod",
    "ContainmentPod_Broken",
    "DieselGenerator",
    "ElevatorDoors",
    "EmergencyLight",
    "HandheldSonar",
    "HidingLocker",
    "LabBench",
    "SecurityDesk",
    "ServerRack",
    "SteelBarrel",
    "SupplyCrate",
    "ThrownNut",
}

# ---------------------------------------------------------------------------
# Scene & Collection Helpers
# ---------------------------------------------------------------------------
def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def get_collection(name, parent=None):
    if name in bpy.data.collections:
        return bpy.data.collections[name]
    col = bpy.data.collections.new(name)
    if parent is None:
        bpy.context.scene.collection.children.link(col)
    else:
        parent.children.link(col)
    return col


def apply_box_uv(bm, uv_scale=0.5):
    """Assign clean world-space triplanar box UVs in meters (uv_scale=0.5 => 2m tile)."""
    uv_layer = bm.loops.layers.uv.verify()
    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in f.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                u, v = co.x * uv_scale, co.y * uv_scale
            elif ax >= ay:
                u, v = co.y * uv_scale, co.z * uv_scale
            else:
                u, v = co.x * uv_scale, co.z * uv_scale
            loop[uv_layer].uv = (u, v)


def finalize_bmesh(bm, name, material, collection, uv_scale=0.5,
                   edge_split_angle=None, bevel_width=0.0, bevel_segs=1,
                   smooth=False, cast_shadow=True):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if bevel_width > 0.0 and len(bm.edges) > 0:
        sharp_edges = [e for e in bm.edges if len(e.link_faces) == 2 and e.calc_face_angle(0.0) > math.radians(35)]
        if sharp_edges:
            bmesh.ops.bevel(
                bm, geom=sharp_edges, offset=bevel_width, segments=bevel_segs,
                affect='EDGES', clamp_overlap=True, profile=0.5
            )
    apply_box_uv(bm, uv_scale=uv_scale)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()

    mesh.polygons.foreach_set('use_smooth', [bool(smooth)] * len(mesh.polygons))

    if material is not None:
        mesh.materials.append(material)

    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)

    if edge_split_angle is not None:
        mod = obj.modifiers.new("EdgeSplit", 'EDGE_SPLIT')
        mod.split_angle = math.radians(edge_split_angle)
        mod.use_edge_angle = True

    if hasattr(obj, "visible_shadow"):
        obj.visible_shadow = cast_shadow

    return obj


# ---------------------------------------------------------------------------
# Procedural BMesh Geometry Primitives
# ---------------------------------------------------------------------------
def add_box(bm, cx, cy, cz, sx, sy, sz):
    if sx <= 1e-5 or sy <= 1e-5 or sz <= 1e-5:
        return []
    mat = Matrix.Translation((cx, cy, cz)) @ Matrix.Diagonal((sx, sy, sz, 1.0))
    res = bmesh.ops.create_cube(bm, size=1.0, matrix=mat)
    return res['verts']


def add_box_bounds(bm, x0, x1, y0, y1, z0, z1):
    if x1 <= x0 + 1e-5 or y1 <= y0 + 1e-5 or z1 <= z0 + 1e-5:
        return []
    return add_box(bm, 0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1),
                   x1 - x0, y1 - y0, z1 - z0)


def add_cylinder_between(bm, p0, p1, radius, segments=10):
    v0 = Vector(p0)
    v1 = Vector(p1)
    d = v1 - v0
    length = d.length
    if length < 1e-5:
        return
    mid = 0.5 * (v0 + v1)
    quat = Vector((0.0, 0.0, 1.0)).rotation_difference(d.normalized())
    mat = Matrix.Translation(mid) @ quat.to_matrix().to_4x4()
    bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segments,
        radius1=radius, radius2=radius, depth=length, matrix=mat
    )


def add_pyramid_on_axis(bm, base_center, normal_axis, u_axis, v_axis, w, h, depth):
    c = Vector(base_center)
    n = Vector(normal_axis).normalized()
    u = Vector(u_axis).normalized()
    v = Vector(v_axis).normalized()
    hw, hh = w * 0.5, h * 0.5
    p0 = bm.verts.new(c - u * hw - v * hh)
    p1 = bm.verts.new(c + u * hw - v * hh)
    p2 = bm.verts.new(c + u * hw + v * hh)
    p3 = bm.verts.new(c - u * hw + v * hh)
    tip = bm.verts.new(c + n * depth)
    bm.faces.new((p0, p1, tip))
    bm.faces.new((p1, p2, tip))
    bm.faces.new((p2, p3, tip))
    bm.faces.new((p3, p0, tip))
    bm.faces.new((p3, p2, p1, p0))


def add_chamfered_column(bm, cx, cy, z0, z1, width=0.65, chamfer=0.09):
    hw = width * 0.5
    c = min(chamfer, hw * 0.45)
    pts = [
        (-hw + c, -hw), (hw - c, -hw),
        (hw, -hw + c), (hw, hw - c),
        (hw - c, hw), (-hw + c, hw),
        (-hw, hw - c), (-hw, -hw + c),
    ]
    bot = [bm.verts.new((cx + px, cy + py, z0)) for px, py in pts]
    top = [bm.verts.new((cx + px, cy + py, z1)) for px, py in pts]
    bm.faces.new(list(reversed(bot)))
    bm.faces.new(top)
    n = len(pts)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((bot[i], bot[j], top[j], top[i]))


def add_arch_rib(bm, axis, fixed_coord, span_a, span_b, z_bot, z_top, thickness=0.38, drop=0.40, haunch=0.65):
    ht = thickness * 0.5
    if axis == 'X':
        add_box_bounds(bm, fixed_coord - ht, fixed_coord + ht, span_a, span_b, z_top - drop, z_top)
        for y_edge, inward in ((span_a, 1.0), (span_b, -1.0)):
            p = [
                (y_edge, z_top - drop),
                (y_edge, z_top - drop - haunch * 0.72),
                (y_edge + inward * haunch, z_top - drop),
            ]
            v_l = [bm.verts.new((fixed_coord - ht, py, pz)) for py, pz in p]
            v_r = [bm.verts.new((fixed_coord + ht, py, pz)) for py, pz in p]
            bm.faces.new(v_l)
            bm.faces.new(list(reversed(v_r)))
            for i in range(3):
                j = (i + 1) % 3
                bm.faces.new((v_l[i], v_r[i], v_r[j], v_l[j]))
    else:
        add_box_bounds(bm, span_a, span_b, fixed_coord - ht, fixed_coord + ht, z_top - drop, z_top)
        for x_edge, inward in ((span_a, 1.0), (span_b, -1.0)):
            p = [
                (x_edge, z_top - drop),
                (x_edge, z_top - drop - haunch * 0.72),
                (x_edge + inward * haunch, z_top - drop),
            ]
            v_l = [bm.verts.new((px, fixed_coord - ht, pz)) for px, pz in p]
            v_r = [bm.verts.new((px, fixed_coord + ht, pz)) for px, pz in p]
            bm.faces.new(v_l)
            bm.faces.new(list(reversed(v_r)))
            for i in range(3):
                j = (i + 1) % 3
                bm.faces.new((v_l[i], v_r[i], v_r[j], v_l[j]))


# ---------------------------------------------------------------------------
# PBR Material Library (preserved exact material names)
# ---------------------------------------------------------------------------
def get_principled(mat):
    return next(n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')


def make_mat_base(name):
    mat = bpy.data.materials.new(name=name)
    if not mat.node_tree:
        mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'), None)
    if bsdf is None:
        nt.nodes.clear()
        out = nt.nodes.new('ShaderNodeOutputMaterial')
        bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
        nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    return mat, nt, bsdf


def set_bsdf_input(bsdf, names, value):
    for n in names:
        if n in bsdf.inputs:
            bsdf.inputs[n].default_value = value
            return


def build_materials():
    mats = {}

    m, nt, bsdf = make_mat_base("Mat_ConcreteWall")
    tex_coord = nt.nodes.new('ShaderNodeTexCoord')
    noise = nt.nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 3.2
    noise.inputs['Detail'].default_value = 8.0
    noise.inputs['Roughness'].default_value = 0.65
    ramp = nt.nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.28
    ramp.color_ramp.elements[0].color = (0.14, 0.15, 0.155, 1.0)
    ramp.color_ramp.elements[1].position = 0.78
    ramp.color_ramp.elements[1].color = (0.28, 0.29, 0.285, 1.0)
    bump = nt.nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.18
    bump.inputs['Distance'].default_value = 0.02
    nt.links.new(tex_coord.outputs['Object'], noise.inputs['Vector'])
    nt.links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
    nt.links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    nt.links.new(noise.outputs['Fac'], bump.inputs['Height'])
    nt.links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    bsdf.inputs['Roughness'].default_value = 0.86
    mats['wall'] = m

    m, nt, bsdf = make_mat_base("Mat_ConcreteFloor")
    tc = nt.nodes.new('ShaderNodeTexCoord')
    noise = nt.nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 2.4
    noise.inputs['Detail'].default_value = 9.0
    noise.inputs['Roughness'].default_value = 0.6
    ramp = nt.nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.25
    ramp.color_ramp.elements[0].color = (0.075, 0.082, 0.088, 1.0)
    ramp.color_ramp.elements[1].position = 0.80
    ramp.color_ramp.elements[1].color = (0.175, 0.185, 0.19, 1.0)
    r_ramp = nt.nodes.new('ShaderNodeValToRGB')
    r_ramp.color_ramp.elements[0].position = 0.30
    r_ramp.color_ramp.elements[0].color = (0.35, 0.35, 0.35, 1.0)
    r_ramp.color_ramp.elements[1].position = 0.72
    r_ramp.color_ramp.elements[1].color = (0.85, 0.85, 0.85, 1.0)
    bump = nt.nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.15
    bump.inputs['Distance'].default_value = 0.015
    nt.links.new(tc.outputs['Object'], noise.inputs['Vector'])
    nt.links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
    nt.links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    nt.links.new(noise.outputs['Fac'], r_ramp.inputs['Fac'])
    nt.links.new(r_ramp.outputs['Color'], bsdf.inputs['Roughness'])
    nt.links.new(noise.outputs['Fac'], bump.inputs['Height'])
    nt.links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    mats['floor'] = m

    m, nt, bsdf = make_mat_base("Mat_DarkMetal")
    bsdf.inputs['Base Color'].default_value = (0.10, 0.115, 0.13, 1.0)
    bsdf.inputs['Metallic'].default_value = 0.82
    bsdf.inputs['Roughness'].default_value = 0.42
    mats['metal'] = m

    m, nt, bsdf = make_mat_base("Mat_RustyPipe")
    tc = nt.nodes.new('ShaderNodeTexCoord')
    noise = nt.nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 6.0
    noise.inputs['Detail'].default_value = 7.0
    ramp = nt.nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.35
    ramp.color_ramp.elements[0].color = (0.13, 0.075, 0.048, 1.0)
    ramp.color_ramp.elements[1].position = 0.72
    ramp.color_ramp.elements[1].color = (0.29, 0.135, 0.068, 1.0)
    bump = nt.nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.22
    bump.inputs['Distance'].default_value = 0.01
    nt.links.new(tc.outputs['Object'], noise.inputs['Vector'])
    nt.links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
    nt.links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    nt.links.new(noise.outputs['Fac'], bump.inputs['Height'])
    nt.links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    bsdf.inputs['Metallic'].default_value = 0.62
    bsdf.inputs['Roughness'].default_value = 0.60
    mats['rust'] = m

    m, nt, bsdf = make_mat_base("Mat_AcousticFoam")
    bsdf.inputs['Base Color'].default_value = (0.048, 0.056, 0.072, 1.0)
    bsdf.inputs['Roughness'].default_value = 0.96
    set_bsdf_input(bsdf, ['Specular IOR Level', 'Specular'], 0.18)
    tc = nt.nodes.new('ShaderNodeTexCoord')
    noise = nt.nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 55.0
    noise.inputs['Detail'].default_value = 4.0
    bump = nt.nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.16
    bump.inputs['Distance'].default_value = 0.005
    nt.links.new(tc.outputs['Object'], noise.inputs['Vector'])
    nt.links.new(noise.outputs['Fac'], bump.inputs['Height'])
    nt.links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    mats['foam'] = m

    m, nt, bsdf = make_mat_base("Mat_Glass")
    bsdf.inputs['Base Color'].default_value = (0.58, 0.80, 0.84, 1.0)
    bsdf.inputs['Roughness'].default_value = 0.08
    set_bsdf_input(bsdf, ['Transmission Weight', 'Transmission'], 0.82)
    bsdf.inputs['Alpha'].default_value = 0.24
    bsdf.inputs['IOR'].default_value = 1.50
    if hasattr(m, "surface_render_method"):
        m.surface_render_method = 'BLENDED'
    elif hasattr(m, "blend_method"):
        m.blend_method = 'BLEND'
    mats['glass'] = m

    m, nt, bsdf = make_mat_base("Mat_GrateMetal")
    bsdf.inputs['Base Color'].default_value = (0.17, 0.185, 0.20, 1.0)
    bsdf.inputs['Metallic'].default_value = 0.88
    bsdf.inputs['Roughness'].default_value = 0.38
    mats['grate'] = m

    m, nt, bsdf = make_mat_base("Mat_WaterPuddle")
    bsdf.inputs['Base Color'].default_value = (0.018, 0.055, 0.078, 1.0)
    bsdf.inputs['Metallic'].default_value = 0.08
    bsdf.inputs['Roughness'].default_value = 0.095
    set_bsdf_input(bsdf, ['Coat Weight', 'Clearcoat'], 0.65)
    set_bsdf_input(bsdf, ['Coat Roughness', 'Clearcoat Roughness'], 0.08)
    tc = nt.nodes.new('ShaderNodeTexCoord')
    noise = nt.nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 8.5
    noise.inputs['Detail'].default_value = 5.0
    bump = nt.nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.08
    bump.inputs['Distance'].default_value = 0.01
    nt.links.new(tc.outputs['Object'], noise.inputs['Vector'])
    nt.links.new(noise.outputs['Fac'], bump.inputs['Height'])
    nt.links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    mats['water'] = m

    m, nt, bsdf = make_mat_base("Mat_WarningStripe")
    tc = nt.nodes.new('ShaderNodeTexCoord')
    mapping = nt.nodes.new('ShaderNodeMapping')
    mapping.inputs['Rotation'].default_value = (0.0, 0.0, math.radians(45.0))
    wave = nt.nodes.new('ShaderNodeTexWave')
    wave.wave_type = 'BANDS'
    wave.bands_direction = 'X'
    wave.inputs['Scale'].default_value = 2.6
    wave.inputs['Distortion'].default_value = 0.0
    ramp = nt.nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.interpolation = 'CONSTANT'
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.05, 0.05, 0.05, 1.0)
    ramp.color_ramp.elements[1].position = 0.50
    ramp.color_ramp.elements[1].color = (0.76, 0.56, 0.06, 1.0)
    nt.links.new(tc.outputs['UV'], mapping.inputs['Vector'])
    nt.links.new(mapping.outputs['Vector'], wave.inputs['Vector'])
    nt.links.new(wave.outputs['Fac'], ramp.inputs['Fac'])
    nt.links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = 0.62
    mats['stripe'] = m

    return mats


# ---------------------------------------------------------------------------
# Room Definitions (22 Rooms Total)
# ---------------------------------------------------------------------------
ROOMS = [
    # --- Sector A Core (10 rooms, preserved intact) ---
    {"id": "LiftLobby", "sector": "A", "name": "Lift Lobby (Start/Exit)", "bounds_xy": [-20, -12, -16, -8], "floor_z": 0.0},
    {"id": "WestAccessHall", "sector": "A", "name": "West Access Hall", "bounds_xy": [-20, -12, -8, +2], "floor_z": 0.0},
    {"id": "SecurityCheckpoint", "sector": "A", "name": "Security Checkpoint", "bounds_xy": [-12, -4, -16, -6], "floor_z": 0.0},
    {"id": "CentralAtrium", "sector": "A", "name": "Central Atrium / Triage", "bounds_xy": [-4, +8, -14, -4], "floor_z": 0.0,
     "note": "L-shaped: main [-4..4, -14..-4], NE bay [4..8, -9..-4]"},
    {"id": "MainSpine", "sector": "A", "name": "Main Spine Corridor", "bounds_xy": [-12, +12, -4, +2], "floor_z": 0.0},
    {"id": "GeneratorRoom", "sector": "A", "name": "Generator Room (Breaker #1)", "bounds_xy": [-20, -12, +2, +14], "floor_z": 0.0},
    {"id": "AnechoicLab", "sector": "A", "name": "Anechoic Acoustic Lab (Breaker #2)", "bounds_xy": [-10, +6, +4, +16], "floor_z": 0.0},
    {"id": "ContainmentBay", "sector": "A", "name": "Containment Cryo Bay (Monster Origin)", "bounds_xy": [+8, +20, +4, +16], "floor_z": 0.0},
    {"id": "ServerArchive", "sector": "A", "name": "Server & Telemetry Archive", "bounds_xy": [+12, +20, -8, +2], "floor_z": 0.0},
    {"id": "FloodedTunnel", "sector": "A", "name": "Flooded Maintenance Tunnel (Breaker #3)", "bounds_xy": [+4, +20, -16, -9],
     "floor_z": BASIN_FLOOR_Z, "water_z": BASIN_WATER_Z},
    # --- Sector B: North Wing (4 new rooms, Y: +18..+31) ---
    {"id": "NorthDeconCorridor", "sector": "B", "name": "North Decontamination Airlock Corridor", "bounds_xy": [-22, +22, +18, +22], "floor_z": 0.0},
    {"id": "CryoColdStorage", "sector": "B", "name": "Cryo Cold Storage & Morgue Bay", "bounds_xy": [-37, -10, +22, +29], "floor_z": 0.0},
    {"id": "AuxiliarySubstation", "sector": "B", "name": "Auxiliary Substation & Cooling Pumps (Breaker #4)", "bounds_xy": [+10, +37, +22, +29], "floor_z": 0.0},
    {"id": "NorthAcousticGallery", "sector": "B", "name": "North Acoustic Observation Gallery", "bounds_xy": [-10, +10, +22, +29], "floor_z": 0.0},
    # --- Sector C1: West Wing (4 new rooms, X: -39..-22) ---
    {"id": "WestTransitSpine", "sector": "C1", "name": "West Transit Spine", "bounds_xy": [-27, -22, -18, +22], "floor_z": 0.0},
    {"id": "MedicalInfirmary", "sector": "C1", "name": "Medical Infirmary & Autopsy Suite", "bounds_xy": [-37, -27, +4, +22], "floor_z": 0.0},
    {"id": "CrewBarracks", "sector": "C1", "name": "Crew Barracks & Locker Wing", "bounds_xy": [-37, -27, -18, +4], "floor_z": 0.0},
    {"id": "WestCargoDock", "sector": "C1", "name": "West Cargo Receiving Dock", "bounds_xy": [-37, -12, -29, -18], "floor_z": 0.0},
    # --- Sector C2: East & South Wing (4 new rooms, X: +22..+39 & Y: -31..-18) ---
    {"id": "EastPipeway", "sector": "C2", "name": "East High-Voltage Pipeway", "bounds_xy": [+22, +27, -18, +22], "floor_z": 0.0},
    {"id": "DeepFloodedSump", "sector": "C2", "name": "Deep Flooded Pump Sump (Breaker #5)", "bounds_xy": [+27, +37, -18, +22],
     "floor_z": SUMP_FLOOR_Z, "water_z": BASIN_WATER_Z},
    {"id": "SouthArchiveBunker", "sector": "C2", "name": "South Archive & Communications Bunker", "bounds_xy": [-12, +14, -29, -18], "floor_z": 0.0},
    {"id": "SouthEscapeConduit", "sector": "C2", "name": "South Emergency Escape Conduit", "bounds_xy": [+14, +37, -29, -18], "floor_z": 0.0},
]

# Explicit room connectivity pairs for verification
ROOM_LINKS = [
    # Sector A internal
    ("LiftLobby", "WestAccessHall"),
    ("LiftLobby", "SecurityCheckpoint"),
    ("WestAccessHall", "MainSpine"),
    ("WestAccessHall", "GeneratorRoom"),
    ("SecurityCheckpoint", "MainSpine"),
    ("SecurityCheckpoint", "CentralAtrium"),
    ("MainSpine", "CentralAtrium"),
    ("MainSpine", "AnechoicLab"),
    ("MainSpine", "ContainmentBay"),
    ("MainSpine", "ServerArchive"),
    ("CentralAtrium", "ServerArchive"),
    ("CentralAtrium", "FloodedTunnel"),
    ("ServerArchive", "FloodedTunnel"),
    ("GeneratorRoom", "AnechoicLab"),
    ("AnechoicLab", "ContainmentBay"),
    ("ContainmentBay", "ServerArchive"),
    # Sector A <-> Sector B
    ("GeneratorRoom", "NorthDeconCorridor"),
    ("AnechoicLab", "NorthDeconCorridor"),
    ("ContainmentBay", "NorthDeconCorridor"),
    # Sector B internal
    ("NorthDeconCorridor", "CryoColdStorage"),
    ("NorthDeconCorridor", "NorthAcousticGallery"),
    ("NorthDeconCorridor", "AuxiliarySubstation"),
    ("CryoColdStorage", "NorthAcousticGallery"),
    ("NorthAcousticGallery", "AuxiliarySubstation"),
    # Sector A / B <-> Sector C1
    ("WestAccessHall", "WestTransitSpine"),
    ("GeneratorRoom", "WestTransitSpine"),
    ("NorthDeconCorridor", "WestTransitSpine"),
    ("CryoColdStorage", "WestTransitSpine"),
    ("CryoColdStorage", "MedicalInfirmary"),
    ("WestTransitSpine", "MedicalInfirmary"),
    ("WestTransitSpine", "CrewBarracks"),
    ("MedicalInfirmary", "CrewBarracks"),
    ("CrewBarracks", "WestCargoDock"),
    ("WestTransitSpine", "WestCargoDock"),
    ("LiftLobby", "WestCargoDock"),
    # Sector A / B / C1 <-> Sector C2
    ("ContainmentBay", "EastPipeway"),
    ("ServerArchive", "EastPipeway"),
    ("NorthDeconCorridor", "EastPipeway"),
    ("AuxiliarySubstation", "EastPipeway"),
    ("AuxiliarySubstation", "DeepFloodedSump"),
    ("EastPipeway", "DeepFloodedSump"),
    ("WestCargoDock", "SouthArchiveBunker"),
    ("SecurityCheckpoint", "SouthArchiveBunker"),
    ("CentralAtrium", "SouthArchiveBunker"),
    ("SouthArchiveBunker", "SouthEscapeConduit"),
    ("FloodedTunnel", "SouthEscapeConduit"),
    ("EastPipeway", "SouthEscapeConduit"),
    ("DeepFloodedSump", "SouthEscapeConduit"),
]

# ---------------------------------------------------------------------------
# Parametric Wall / Opening Builder (watertight exact subtraction)
# ---------------------------------------------------------------------------
WALL_SPECS = []
DOORWAY_RECORDS = []


def add_wall(wall_id, axis, pos, start, end, openings=None, z0=FLOOR_Z, z1=CEIL_Z, thickness=WALL_T):
    WALL_SPECS.append({
        'id': wall_id,
        'axis': axis,
        'pos': pos,
        'start': min(start, end),
        'end': max(start, end),
        'z0': z0,
        'z1': z1,
        'thickness': thickness,
        'openings': sorted(openings or [], key=lambda o: o['center']),
    })


def door_op(name, center, width=DOOR_W, height=DOOR_H, z0=FLOOR_Z, note=""):
    return {'name': name, 'kind': 'door', 'center': center, 'width': width, 'z0': z0, 'z1': z0 + height, 'note': note}


def arch_op(name, center, width=2.4, height=2.7, z0=FLOOR_Z, note=""):
    return {'name': name, 'kind': 'arch', 'center': center, 'width': width, 'z0': z0, 'z1': z0 + height, 'note': note}


def window_op(name, center, width=3.2, z0=1.05, z1=2.45, broken=False, grate=False, note=""):
    kind = 'grate_window' if grate else 'window'
    return {'name': name, 'kind': kind, 'center': center, 'width': width, 'z0': z0, 'z1': z1, 'broken': broken, 'note': note}


def build_wall_specs():
    """Define every single structural wall of expanded Floor B4 (78m x 62m, 22 rooms)."""
    WALL_SPECS.clear()
    DOORWAY_RECORDS.clear()

    # =====================================================================
    # 1. SECTOR A CORE PERIMETER (X in [-20,+20], Y in [-16,+16])
    #    Now cleanly punctured with wide vestibules into Sectors B, C1, C2!
    # =====================================================================
    add_wall("Ext_South", 'X', -16.0, -20.175, +20.175, openings=[
        door_op("Door_Lobby_CargoDock_A", -16.5, width=2.0, height=2.55, note="Lift Lobby <-> West Cargo Dock (north)"),
        door_op("Door_Security_SouthBunker_A", -8.0, width=2.0, height=2.55, note="Security <-> South Archive Bunker (north)"),
        door_op("Door_Atrium_SouthBunker_A", +1.0, width=2.0, height=2.55, note="Central Atrium <-> South Archive Bunker (north)"),
        door_op("Door_Tunnel_Escape_A", +16.8, width=2.0, height=2.55, note="Flooded Tunnel <-> South Escape Conduit (north)"),
    ])
    add_wall("Ext_North", 'X', +16.0, -20.175, +20.175, openings=[
        door_op("Door_Gen_NorthDecon_A", -16.0, width=2.0, height=2.55, note="Generator <-> North Decon Corridor (south)"),
        door_op("Door_Anechoic_NorthDecon_A", -2.0, width=2.0, height=2.55, note="Anechoic <-> North Decon Corridor (south)"),
        door_op("Door_Contain_NorthDecon_A", +14.0, width=2.0, height=2.55, note="Containment <-> North Decon Corridor (south)"),
    ])
    add_wall("Ext_West", 'Y', -20.0, -16.175, +16.175, openings=[
        {'name': 'Elevator_Shaft_Recess', 'kind': 'shaft', 'center': -12.0, 'width': 2.8, 'z0': 0.0, 'z1': 2.85, 'note': 'Freight elevator shaft opening'},
        door_op("Door_WestHall_WestSpine_A", -2.0, width=2.2, height=2.60, note="West Access Hall <-> West Transit Spine (east)"),
        door_op("Door_Gen_WestSpine_A", +10.0, width=2.0, height=2.55, note="Generator <-> West Transit Spine (east)"),
    ])
    add_wall("Ext_East", 'Y', +20.0, -16.175, +16.175, openings=[
        door_op("Door_Server_EastPipe_A", -0.1, width=2.0, height=2.55, note="Server Archive <-> East Pipeway (west)"),
        door_op("Door_Contain_EastPipe_A", +10.0, width=2.2, height=2.60, note="Containment Bay <-> East Pipeway (west)"),
    ])

    # Elevator shaft alcove walls (recessed behind X=-20 to X=-21.5 inside the X:[-22,-20] buffer)
    add_wall("Shaft_Back", 'Y', -21.5, -13.575, -10.425)
    add_wall("Shaft_South", 'X', -13.4, -21.5, -20.0)
    add_wall("Shaft_North", 'X', -10.6, -21.5, -20.0)

    # =====================================================================
    # 2. SECTOR A INTERNAL WALLS (10 core rooms preserved intact)
    # =====================================================================
    # Room 1: Lift Lobby (X:[-20,-12], Y:[-16,-8])
    add_wall("Lobby_N_WestHall_S", 'X', -8.0, -20.0, -12.0, openings=[
        door_op("Door_Lobby_WestHall", -15.5, width=1.9, height=2.55, note="Lobby <-> West Hall")
    ])
    add_wall("Lobby_E_Security_W", 'Y', -12.0, -16.0, -8.0, openings=[
        door_op("Door_Lobby_Security", -12.0, width=1.8, height=2.50, note="Lobby <-> Security")
    ])

    # West Access Hall (X:[-20,-12], Y:[-8,+2])
    add_wall("WestHall_E_Spine_W", 'Y', -12.0, -8.0, +2.0, openings=[
        door_op("Door_WestHall_Spine", -1.0, width=2.2, height=2.60, note="West Hall <-> Main Spine")
    ])
    add_wall("WestHall_N_Gen_S", 'X', +2.0, -20.0, -12.0, openings=[
        door_op("Door_WestHall_Generator", -15.5, width=1.9, height=2.55, note="West Hall <-> Generator")
    ])

    # Room 2: Security Checkpoint (X:[-12,-4], Y:[-16,-6])
    add_wall("Security_N_Window", 'X', -6.0, -12.0, -4.0, openings=[
        window_op("Win_Security_Observation", -8.8, width=3.8, z0=1.02, z1=2.45, broken=True,
                  note="Broken armored observation window overlooking Main Spine"),
        door_op("Door_Security_SpineAlcove", -5.3, width=1.8, height=2.50, note="Security <-> Spine Alcove")
    ])
    add_wall("Security_E_Atrium_W", 'Y', -4.0, -16.0, -4.0, openings=[
        door_op("Door_Security_Atrium", -11.0, width=1.8, height=2.50, note="Security <-> Central Atrium")
    ])

    # Main Spine Corridor (X:[-12,+12], Y:[-4,+2])
    add_wall("Spine_S_Wall", 'X', -4.0, -12.0, +12.0, openings=[
        arch_op("Arch_Spine_SecurityAlcove", -8.2, width=2.8, height=2.70, note="Spine <-> Security Overlook Alcove"),
        window_op("Win_Spine_Atrium", -1.8, width=2.4, z0=1.05, z1=2.35, broken=False,
                  note="Atrium viewing window into Spine"),
        door_op("Door_Spine_Atrium", +1.5, width=2.6, height=2.60, note="Spine <-> Central Atrium double door"),
        window_op("Win_Spine_AtriumEast", +5.6, width=2.2, z0=1.05, z1=2.35, broken=False,
                  note="Atrium NE bay window into Spine"),
    ])
    add_wall("Spine_N_Wall", 'X', +2.0, -12.0, +12.0, openings=[
        door_op("Door_Spine_AnechoicAirlock", -7.0, width=1.8, height=2.50, note="Spine <-> Anechoic Airlock"),
        door_op("Door_Spine_ContainmentAirlock", +10.0, width=1.8, height=2.50, note="Spine <-> Containment Airlock"),
    ])
    add_wall("Spine_E_Server_W", 'Y', +12.0, -8.0, +2.0, openings=[
        door_op("Door_EastPass_Server", -6.0, width=1.8, height=2.50, note="East Transition <-> Server Archive"),
        door_op("Door_Spine_Server", -1.0, width=2.2, height=2.60, note="Spine <-> Server Archive"),
    ])

    # Room 3: Central Atrium (L-shaped, south wall now opens to South Archive Bunker!)
    add_wall("Atrium_S_Wall", 'X', -14.0, -4.0, +4.0, openings=[
        door_op("Door_Atrium_SouthVestibule", +1.0, width=2.0, height=2.55, note="Atrium <-> South Archive vestibule")
    ])
    add_wall("Atrium_E_Tunnel_W", 'Y', +4.0, -16.0, -9.0, openings=[
        window_op("Grate_Atrium_Tunnel", -11.5, width=2.2, z0=0.85, z1=2.25, grate=True,
                  note="Barred steel grate window into Flooded Tunnel")
    ])
    add_wall("AtriumNE_E_EastPass", 'Y', +8.0, -9.0, -4.0, openings=[
        door_op("Door_Atrium_EastPass", -6.0, width=1.8, height=2.50, note="Atrium NE <-> East Transition Passage")
    ])
    add_wall("Tunnel_N_Wall", 'X', -9.0, +4.0, +20.0, openings=[
        door_op("Door_Atrium_TunnelShortcut", +6.0, width=1.9, height=2.55, note="Atrium <-> Flooded Tunnel shortcut"),
        door_op("Door_Server_Tunnel", +16.0, width=1.9, height=2.55, note="Server Archive <-> Flooded Tunnel"),
    ])
    add_wall("Server_S_Wall", 'X', -8.0, +12.0, +20.0, openings=[
        door_op("Door_Server_SouthLock", +16.0, width=1.9, height=2.55, note="Server south airlock door")
    ])
    add_wall("SrvTun_Conn_W", 'Y', +14.6, -9.0, -8.0)
    add_wall("SrvTun_Conn_E", 'Y', +17.4, -9.0, -8.0)

    # Room 5: Generator Room (north wall now opens into North Decon Corridor!)
    add_wall("Gen_N_Wall", 'X', +14.0, -20.0, -12.0, openings=[
        door_op("Door_Gen_NorthVestibule", -16.0, width=2.0, height=2.55, note="Generator <-> North Decon vestibule")
    ])
    add_wall("Gen_E_Wall", 'Y', -12.0, +2.0, +16.0, openings=[
        door_op("Door_Gen_Connector", +10.0, width=1.8, height=2.50, note="Generator <-> Anechoic Connector")
    ])
    add_wall("GenAne_Conn_S", 'X', +8.0, -12.0, -10.0)
    add_wall("GenAne_Conn_N", 'X', +12.0, -12.0, -10.0)

    # Room 6: Anechoic Acoustic Lab (X:[-10,+6], Y:[+4,+16])
    add_wall("Anechoic_W_Wall", 'Y', -10.0, +2.0, +16.0, openings=[
        door_op("Door_Anechoic_Connector", +10.0, width=1.8, height=2.50, note="Anechoic <-> Generator Connector")
    ])
    add_wall("Anechoic_S_Wall", 'X', +4.0, -10.0, +6.0, openings=[
        door_op("Door_Anechoic_Airlock", -7.0, width=1.8, height=2.50, note="Anechoic <-> Spine Airlock")
    ])
    add_wall("AneAirlock_W", 'Y', -8.6, +2.0, +4.0)
    add_wall("AneAirlock_E", 'Y', -5.4, +2.0, +4.0)
    add_wall("Anechoic_E_Wall", 'Y', +6.0, +4.0, +16.0, openings=[
        window_op("Win_Anechoic_Containment", +9.6, width=4.2, z0=0.85, z1=2.65, broken=False,
                  note="Armored double glass window Anechoic -> Containment"),
        door_op("Door_Anechoic_Bypass", +14.4, width=1.8, height=2.50, note="Anechoic <-> Containment bypass")
    ])
    add_wall("Bypass_S_Wall", 'X', +12.8, +6.0, +8.0)

    # Room 7: Containment Cryo Bay (X:[+8,+20], Y:[+4,+16])
    add_wall("Contain_W_Wall", 'Y', +8.0, +4.0, +16.0, openings=[
        window_op("Win_Containment_Anechoic", +9.6, width=4.2, z0=0.85, z1=2.65, broken=False,
                  note="Armored double glass window Containment -> Anechoic"),
        door_op("Door_Containment_Bypass", +14.4, width=1.8, height=2.50, note="Containment <-> Anechoic bypass")
    ])
    add_wall("Contain_S_Wall", 'X', +4.0, +8.0, +20.0, openings=[
        door_op("Door_Containment_SpineAirlock", +10.0, width=1.8, height=2.50, note="Containment <-> Spine Airlock"),
        door_op("Door_Containment_ServerAirlock", +16.0, width=1.8, height=2.50, note="Containment <-> Server Airlock"),
    ])
    add_wall("ConAirlock_W", 'Y', +8.4, +2.0, +4.0)
    add_wall("ConAirlock_E", 'Y', +11.6, +2.0, +4.0)

    # Room 8: Server Archive (X:[+12,+20], Y:[-8,+2])
    add_wall("Server_N_Wall", 'X', +2.0, +12.0, +20.0, openings=[
        door_op("Door_Server_ContainAirlock", +16.0, width=1.8, height=2.50, note="Server <-> Containment Airlock")
    ])
    add_wall("SrvConAirlock_W", 'Y', +14.4, +2.0, +4.0)
    add_wall("SrvConAirlock_E", 'Y', +17.6, +2.0, +4.0)

    # =====================================================================
    # 3. SECTOR A <-> EXPANSION VESTIBULE SIDE WALLS (2m acoustic locks)
    # =====================================================================
    # North strip vestibules (Y: +16..+18, Generator runs Y: +14..+18)
    add_wall("Vest_Gen_N_W", 'Y', -17.175, +14.0, +18.0)
    add_wall("Vest_Gen_N_E", 'Y', -14.825, +14.0, +18.0)
    add_wall("Vest_Ane_N_W", 'Y', -3.175, +16.0, +18.0)
    add_wall("Vest_Ane_N_E", 'Y', -0.825, +16.0, +18.0)
    add_wall("Vest_Con_N_W", 'Y', +12.825, +16.0, +18.0)
    add_wall("Vest_Con_N_E", 'Y', +15.175, +16.0, +18.0)
    # South strip vestibules (Y: -18..-16, Atrium runs Y: -18..-14)
    add_wall("Vest_Lob_S_W", 'Y', -17.675, -18.0, -16.0)
    add_wall("Vest_Lob_S_E", 'Y', -15.325, -18.0, -16.0)
    add_wall("Vest_Sec_S_W", 'Y', -9.175, -18.0, -16.0)
    add_wall("Vest_Sec_S_E", 'Y', -6.825, -18.0, -16.0)
    add_wall("Vest_Atr_S_W", 'Y', -0.175, -18.0, -14.0)
    add_wall("Vest_Atr_S_E", 'Y', +2.175, -18.0, -14.0)
    add_wall("Vest_Tun_S_W", 'Y', +15.625, -18.0, -16.0)
    add_wall("Vest_Tun_S_E", 'Y', +17.975, -18.0, -16.0)
    # West strip vestibules (X: -22..-20)
    add_wall("Vest_WH_W_S", 'X', -3.275, -22.0, -20.0)
    add_wall("Vest_WH_W_N", 'X', -0.725, -22.0, -20.0)
    add_wall("Vest_Gen_W_S", 'X', +8.825, -22.0, -20.0)
    add_wall("Vest_Gen_W_N", 'X', +11.175, -22.0, -20.0)
    # East strip vestibules (X: +20..+22)
    add_wall("Vest_Srv_E_S", 'X', -1.275, +20.0, +22.0)
    add_wall("Vest_Srv_E_N", 'X', +1.075, +20.0, +22.0)
    add_wall("Vest_Con_E_S", 'X', +8.725, +20.0, +22.0)
    add_wall("Vest_Con_E_N", 'X', +11.275, +20.0, +22.0)

    # =====================================================================
    # 4. OUTER BUNKER ENVELOPE (inner faces at X=±37, Y=±29)
    # =====================================================================
    add_wall("Outer_North", 'X', +29.0, -37.175, +37.175)
    add_wall("Outer_South", 'X', -29.0, -37.175, +37.175)
    add_wall("Outer_West", 'Y', -37.0, -29.175, +29.175)
    add_wall("Outer_East", 'Y', +37.0, -29.175, +29.175)

    # =====================================================================
    # 5. NORTH WING — SECTOR B (Rooms 11-14, Y: +18..+29)
    # =====================================================================
    # South wall of North Decon Corridor (Y=+18, X:-22..+22)
    add_wall("NorthDecon_S_Wall", 'X', +18.0, -22.175, +22.175, openings=[
        door_op("Door_Gen_NorthDecon_B", -16.0, width=2.0, height=2.55, note="North Decon <-> Generator"),
        door_op("Door_Anechoic_NorthDecon_B", -2.0, width=2.0, height=2.55, note="North Decon <-> Anechoic Lab"),
        door_op("Door_Contain_NorthDecon_B", +14.0, width=2.0, height=2.55, note="North Decon <-> Containment Bay"),
    ])

    # Continuous Y=+22 dividing wall (X:-37..+37) between North Wing rooms & corridors
    add_wall("NorthWing_Y22_Wall", 'X', +22.0, -37.0, +37.0, openings=[
        door_op("Door_Medical_Cryo", -32.0, width=2.2, height=2.60, note="Medical Infirmary <-> Cryo Cold Storage"),
        door_op("Door_WestSpine_Cryo", -24.5, width=2.2, height=2.60, note="West Transit Spine <-> Cryo Cold Storage"),
        door_op("Door_NorthDecon_Cryo", -16.0, width=2.2, height=2.60, note="North Decon <-> Cryo Cold Storage"),
        window_op("Win_Gallery_Decon_W", -4.8, width=4.0, z0=1.00, z1=2.45, broken=False,
                  note="Armored observation window Acoustic Gallery -> North Decon west"),
        door_op("Door_NorthDecon_Gallery", 0.0, width=2.2, height=2.60, note="North Decon <-> North Acoustic Gallery"),
        window_op("Win_Gallery_Decon_E", +4.8, width=4.0, z0=1.00, z1=2.45, broken=False,
                  note="Armored observation window Acoustic Gallery -> North Decon east"),
        door_op("Door_NorthDecon_Substation", +16.0, width=2.2, height=2.60, note="North Decon <-> Auxiliary Substation"),
        door_op("Door_EastPipe_Substation", +24.5, width=2.2, height=2.60, note="East Pipeway <-> Auxiliary Substation"),
        door_op("Door_Sump_Substation", +32.0, width=2.2, height=2.60, note="Deep Flooded Sump <-> Auxiliary Substation"),
    ])

    # Vertical dividers inside North Wing (Y:+22..+29)
    add_wall("North_Cryo_Gallery_Div", 'Y', -10.0, +22.0, +29.0, openings=[
        door_op("Door_Cryo_Gallery", +25.5, width=2.2, height=2.60, note="Cryo Cold Storage <-> North Acoustic Gallery")
    ])
    add_wall("North_Gallery_Sub_Div", 'Y', +10.0, +22.0, +29.0, openings=[
        door_op("Door_Gallery_Substation", +25.5, width=2.2, height=2.60, note="North Acoustic Gallery <-> Auxiliary Substation")
    ])

    # =====================================================================
    # 6. WEST WING — SECTOR C1 (Rooms 15-17, X:-37..-22, Y:-18..+22)
    # =====================================================================
    # East wall of West Transit Spine (X=-22, Y:-18..+22)
    add_wall("WestSpine_E_Wall", 'Y', -22.0, -18.0, +22.0, openings=[
        door_op("Door_WestHall_WestSpine_B", -2.0, width=2.2, height=2.60, note="West Transit Spine <-> West Access Hall"),
        door_op("Door_Gen_WestSpine_B", +10.0, width=2.0, height=2.55, note="West Transit Spine <-> Generator Room"),
        arch_op("Arch_WestSpine_NorthDecon", +20.0, width=2.8, height=2.70, note="West Transit Spine <-> North Decon Corridor"),
    ])
    # West wall of West Transit Spine (X=-27, Y:-18..+22)
    add_wall("WestSpine_W_Wall", 'Y', -27.0, -18.0, +22.0, openings=[
        door_op("Door_WestSpine_Barracks_S", -13.5, width=2.2, height=2.60, note="West Transit Spine <-> Crew Barracks south"),
        door_op("Door_WestSpine_Barracks_N", -2.0, width=2.2, height=2.60, note="West Transit Spine <-> Crew Barracks north"),
        door_op("Door_WestSpine_Medical_S", +8.5, width=2.2, height=2.60, note="West Transit Spine <-> Medical Infirmary south"),
        window_op("Win_WestSpine_Medical", +13.5, width=3.8, z0=1.00, z1=2.45, broken=False,
                  note="Armored viewing window West Transit Spine -> Medical Infirmary"),
        door_op("Door_WestSpine_Medical_N", +18.0, width=2.2, height=2.60, note="West Transit Spine <-> Medical Infirmary north"),
    ])
    # Divider between Crew Barracks & Medical Infirmary (Y=+4, X:-37..-27)
    add_wall("West_Barracks_Medical_Div", 'X', +4.0, -37.0, -27.0, openings=[
        door_op("Door_Barracks_Medical", -32.0, width=2.2, height=2.60, note="Crew Barracks <-> Medical Infirmary")
    ])

    # =====================================================================
    # 7. EAST WING — SECTOR C2 (Rooms 19-20, X:+22..+37, Y:-18..+22)
    # =====================================================================
    # West wall of East Pipeway (X=+22, Y:-18..+22)
    add_wall("EastPipe_W_Wall", 'Y', +22.0, -18.0, +22.0, openings=[
        door_op("Door_Server_EastPipe_B", -0.1, width=2.0, height=2.55, note="East Pipeway <-> Server Archive"),
        door_op("Door_Contain_EastPipe_B", +10.0, width=2.2, height=2.60, note="East Pipeway <-> Containment Bay"),
        arch_op("Arch_EastPipe_NorthDecon", +20.0, width=2.8, height=2.70, note="East Pipeway <-> North Decon Corridor"),
    ])
    # East wall of East Pipeway / West wall of Deep Flooded Pump Sump (X=+27, Y:-18..+22)
    add_wall("EastPipe_E_Sump_W", 'Y', +27.0, -18.0, +22.0, openings=[
        door_op("Door_EastPipe_Sump_S", -12.0, width=2.2, height=2.60, note="East Pipeway <-> Deep Flooded Sump south catwalk"),
        window_op("Grate_EastPipe_Sump_S", -6.0, width=3.2, z0=0.85, z1=2.30, grate=True,
                  note="Barred steel grate window into Deep Flooded Pump Sump south"),
        door_op("Door_EastPipe_Sump_C", 0.0, width=2.2, height=2.60, note="East Pipeway <-> Deep Flooded Sump center catwalk"),
        window_op("Grate_EastPipe_Sump_N", +7.0, width=3.2, z0=0.85, z1=2.30, grate=True,
                  note="Barred steel grate window into Deep Flooded Pump Sump north"),
        door_op("Door_EastPipe_Sump_N", +14.0, width=2.2, height=2.60, note="East Pipeway <-> Deep Flooded Sump north catwalk"),
    ])

    # =====================================================================
    # 8. SOUTH WING — SECTORS C1 & C2 (Rooms 18, 21, 22, Y:-29..-18)
    # =====================================================================
    # Continuous Y=-18 dividing wall (X:-37..+37)
    add_wall("SouthWing_Ym18_Wall", 'X', -18.0, -37.0, +37.0, openings=[
        door_op("Door_Barracks_CargoDock", -32.0, width=2.4, height=2.65, note="Crew Barracks <-> West Cargo Dock"),
        door_op("Door_WestSpine_CargoDock", -24.5, width=2.4, height=2.65, note="West Transit Spine <-> West Cargo Dock"),
        door_op("Door_Lobby_CargoDock_B", -16.5, width=2.0, height=2.55, note="Lift Lobby <-> West Cargo Dock"),
        door_op("Door_Security_SouthBunker_B", -8.0, width=2.0, height=2.55, note="Security <-> South Archive Bunker"),
        door_op("Door_Atrium_SouthBunker_B", +1.0, width=2.0, height=2.55, note="Central Atrium <-> South Archive Bunker"),
        door_op("Door_Tunnel_Escape_B", +16.8, width=2.0, height=2.55, note="Flooded Tunnel <-> South Escape Conduit"),
        door_op("Door_EastPipe_Escape", +24.5, width=2.4, height=2.65, note="East Pipeway <-> South Escape Conduit"),
        door_op("Door_Sump_Escape", +32.0, width=2.2, height=2.60, note="Deep Flooded Sump <-> South Escape Conduit"),
    ])
    # Vertical dividers inside South Wing (Y:-29..-18)
    add_wall("South_Cargo_Archive_Div", 'Y', -12.0, -29.0, -18.0, openings=[
        door_op("Door_Cargo_Archive", -23.5, width=2.4, height=2.65, note="West Cargo Dock <-> South Archive Bunker")
    ])
    add_wall("South_Archive_Escape_Div", 'Y', +14.0, -29.0, -18.0, openings=[
        door_op("Door_Archive_Escape", -23.5, width=2.4, height=2.65, note="South Archive Bunker <-> South Escape Conduit")
    ])


def build_walls_and_openings(mats, col_arch, col_coll):
    bm_wall = bmesh.new()
    bm_trim = bmesh.new()
    bm_glass = bmesh.new()
    bm_grate = bmesh.new()
    bm_coll = bmesh.new()
    bm_stripe = bmesh.new()

    for w in WALL_SPECS:
        axis = w['axis']
        pos = w['pos']
        s0, s1 = w['start'], w['end']
        z0, z1 = w['z0'], w['z1']
        t = w['thickness']
        ht = t * 0.5
        ops = w['openings']

        def emit_wall_box(a, b, za, zb, target_bm):
            if b <= a + 1e-4 or zb <= za + 1e-4:
                return
            if axis == 'X':
                add_box_bounds(target_bm, a, b, pos - ht, pos + ht, za, zb)
            else:
                add_box_bounds(target_bm, pos - ht, pos + ht, a, b, za, zb)

        def emit_offset_box(a, b, n_off, n_thick, za, zb, target_bm):
            if b <= a + 1e-4 or zb <= za + 1e-4:
                return
            hn = n_thick * 0.5
            if axis == 'X':
                add_box_bounds(target_bm, a, b, pos + n_off - hn, pos + n_off + hn, za, zb)
            else:
                add_box_bounds(target_bm, pos + n_off - hn, pos + n_off + hn, a, b, za, zb)

        def emit_baseboard_and_dado(a, b):
            if b - a < 0.25:
                return
            for side in (-1.0, 1.0):
                emit_offset_box(a, b, side * (ht + 0.018), 0.036, 0.0, 0.17, bm_trim)
                emit_offset_box(a, b, side * (ht + 0.014), 0.028, 1.02, 1.08, bm_trim)
                seg_len = b - a
                if seg_len >= 2.2:
                    n_pil = max(1, int(seg_len // 2.8))
                    for k in range(1, n_pil):
                        p = a + seg_len * (k / n_pil)
                        emit_offset_box(p - 0.045, p + 0.045, side * (ht + 0.016), 0.032, 0.17, CEIL_Z - 0.12, bm_wall)
                emit_offset_box(a, b, side * (ht + 0.014), 0.028, CEIL_Z - 0.14, CEIL_Z - 0.08, bm_trim)

        cur = s0
        for op in ops:
            oc = op['center']
            ow = op['width']
            oa = max(s0, oc - ow * 0.5)
            ob = min(s1, oc + ow * 0.5)
            oz0, oz1 = op['z0'], op['z1']

            if oa > cur + 1e-3:
                emit_wall_box(cur, oa, z0, z1, bm_wall)
                emit_wall_box(cur, oa, z0, z1, bm_coll)
                emit_baseboard_and_dado(cur, oa)

            if oz0 > z0 + 1e-3:
                emit_wall_box(oa, ob, z0, oz0, bm_wall)
                emit_wall_box(oa, ob, z0, oz0, bm_coll)
                for side in (-1.0, 1.0):
                    emit_offset_box(oa, ob, side * (ht + 0.018), 0.036, 0.0, min(0.17, oz0), bm_trim)
            if z1 > oz1 + 1e-3:
                emit_wall_box(oa, ob, oz1, z1, bm_wall)
                emit_wall_box(oa, ob, oz1, z1, bm_coll)

            if axis == 'X':
                center_pt = [round(oc, 3), round(pos, 3), round(0.5 * (oz0 + oz1), 3)]
            else:
                center_pt = [round(pos, 3), round(oc, 3), round(0.5 * (oz0 + oz1), 3)]
            DOORWAY_RECORDS.append({
                'name': op['name'],
                'kind': op['kind'],
                'wall_id': w['id'],
                'axis': axis,
                'center': center_pt,
                'width': round(ow, 3),
                'z0': round(oz0, 3),
                'z1': round(oz1, 3),
                'note': op.get('note', ''),
            })

            frame_t = 0.08
            frame_d = t + 0.08
            if op['kind'] in ('door', 'arch'):
                emit_offset_box(oa, oa + frame_t, 0.0, frame_d, oz0, oz1, bm_trim)
                emit_offset_box(ob - frame_t, ob, 0.0, frame_d, oz0, oz1, bm_trim)
                emit_offset_box(oa - 0.04, ob + 0.04, 0.0, frame_d + 0.03, oz1 - frame_t, oz1 + 0.06, bm_trim)
                emit_offset_box(oa + 0.15, ob - 0.15, 0.0, frame_d + 0.06, oz1 + 0.08, oz1 + 0.22, bm_trim)
                if op['kind'] == 'door':
                    for side in (-1.0, 1.0):
                        emit_offset_box(oa - 0.01, oa + frame_t + 0.01, side * (frame_d * 0.5 + 0.01), 0.02, oz0, oz0 + 0.35, bm_trim)
                        emit_offset_box(ob - frame_t - 0.01, ob + 0.01, side * (frame_d * 0.5 + 0.01), 0.02, oz0, oz0 + 0.35, bm_trim)
                        emit_offset_box(oa + frame_t, oa + frame_t + 0.16, side * (ht + 0.02), 0.03, oz1 - frame_t - 0.16, oz1 - frame_t, bm_trim)
                        emit_offset_box(ob - frame_t - 0.16, ob - frame_t, side * (ht + 0.02), 0.03, oz1 - frame_t - 0.16, oz1 - frame_t, bm_trim)

            elif op['kind'] in ('window', 'grate_window'):
                emit_offset_box(oa - 0.06, ob + 0.06, 0.0, t + 0.16, oz0 - 0.05, oz0 + 0.04, bm_trim)
                emit_offset_box(oa - 0.04, ob + 0.04, 0.0, t + 0.08, oz1 - 0.05, oz1 + 0.04, bm_trim)
                emit_offset_box(oa, oa + 0.07, 0.0, t + 0.08, oz0, oz1, bm_trim)
                emit_offset_box(ob - 0.07, ob, 0.0, t + 0.08, oz0, oz1, bm_trim)
                n_mul = max(1, int(round(ow / 1.25)) - 1)
                for m_i in range(1, n_mul + 1):
                    mp = oa + ow * (m_i / (n_mul + 1))
                    emit_offset_box(mp - 0.025, mp + 0.025, 0.0, t * 0.72, oz0 + 0.04, oz1 - 0.05, bm_trim)

                if op['kind'] == 'grate_window':
                    bar_count = max(4, int(ow / 0.22))
                    for bi in range(1, bar_count):
                        bp = oa + ow * (bi / bar_count)
                        emit_offset_box(bp - 0.014, bp + 0.014, 0.0, 0.028, oz0 + 0.04, oz1 - 0.05, bm_grate)
                    emit_offset_box(oa + 0.07, ob - 0.07, 0.0, 0.04, 0.5 * (oz0 + oz1) - 0.02, 0.5 * (oz0 + oz1) + 0.02, bm_grate)
                    emit_wall_box(oa, ob, oz0, oz1, bm_coll)
                else:
                    emit_wall_box(oa, ob, oz0, oz1, bm_coll)
                    if op.get('broken', False):
                        shard_seed = 0
                        for sx in [oa + 0.14, oa + 0.42, oa + 0.78, ob - 0.22, ob - 0.56, ob - 0.92]:
                            sh = 0.22 + (shard_seed % 3) * 0.16
                            sw = 0.18 + (shard_seed % 2) * 0.10
                            if axis == 'X':
                                v1 = bm_glass.verts.new((sx - sw, pos, oz0 + 0.04))
                                v2 = bm_glass.verts.new((sx + sw, pos, oz0 + 0.04))
                                v3 = bm_glass.verts.new((sx + sw * 0.25, pos, oz0 + 0.04 + sh))
                                bm_glass.faces.new((v1, v2, v3))
                            else:
                                v1 = bm_glass.verts.new((pos, sx - sw, oz0 + 0.04))
                                v2 = bm_glass.verts.new((pos, sx + sw, oz0 + 0.04))
                                v3 = bm_glass.verts.new((pos, sx + sw * 0.25, oz0 + 0.04 + sh))
                                bm_glass.faces.new((v1, v2, v3))
                            shard_seed += 1
                        for sx in [oa + 0.26, oa + 0.95, oc + 0.35, ob - 0.30]:
                            sh = 0.28 + (shard_seed % 3) * 0.14
                            sw = 0.16
                            if axis == 'X':
                                v1 = bm_glass.verts.new((sx - sw, pos, oz1 - 0.05))
                                v2 = bm_glass.verts.new((sx + sw, pos, oz1 - 0.05))
                                v3 = bm_glass.verts.new((sx - sw * 0.2, pos, oz1 - 0.05 - sh))
                                bm_glass.faces.new((v2, v1, v3))
                            else:
                                v1 = bm_glass.verts.new((pos, sx - sw, oz1 - 0.05))
                                v2 = bm_glass.verts.new((pos, sx + sw, oz1 - 0.05))
                                v3 = bm_glass.verts.new((pos, sx - sw * 0.2, oz1 - 0.05 - sh))
                                bm_glass.faces.new((v2, v1, v3))
                            shard_seed += 1
                        for i in range(14):
                            ang = i * 1.17
                            fx = oc - 1.1 + (i * 0.19) % 2.4
                            fy = pos - 0.35 - (i * 0.13) % 0.95
                            sz = 0.07 + (i % 4) * 0.035
                            pts = [
                                (fx + math.cos(ang) * sz, fy + math.sin(ang) * sz, 0.006),
                                (fx + math.cos(ang + 2.1) * sz * 0.7, fy + math.sin(ang + 2.1) * sz * 0.7, 0.006),
                                (fx + math.cos(ang + 4.3) * sz * 1.1, fy + math.sin(ang + 4.3) * sz * 1.1, 0.008),
                            ]
                            bm_glass.faces.new([bm_glass.verts.new(p) for p in pts])
                    else:
                        emit_offset_box(oa + 0.07, ob - 0.07, 0.0, 0.024, oz0 + 0.04, oz1 - 0.05, bm_glass)

            elif op['kind'] == 'shaft':
                emit_offset_box(oa, oa + 0.12, 0.0, t + 0.16, oz0, oz1, bm_trim)
                emit_offset_box(ob - 0.12, ob, 0.0, t + 0.16, oz0, oz1, bm_trim)
                emit_offset_box(oa - 0.08, ob + 0.08, 0.0, t + 0.18, oz1 - 0.12, oz1 + 0.10, bm_trim)
                for r_y in (oa + 0.12, ob - 0.12):
                    add_box_bounds(bm_trim, -21.25, -21.12, r_y - 0.06, r_y + 0.06, 0.0, CEIL_Z)

            cur = ob

        if cur < s1 - 1e-3:
            emit_wall_box(cur, s1, z0, z1, bm_wall)
            emit_wall_box(cur, s1, z0, z1, bm_coll)
            emit_baseboard_and_dado(cur, s1)

    # Outer 2m thick reinforced bunker concrete backing ring (X:±37.175..±39, Y:±29.175..±31)
    add_box_bounds(bm_wall, MAP_X_MIN, MAP_X_MAX, MAP_Y_MIN, -29.175, SLAB_BOT_Z, CEIL_Z + 0.25)
    add_box_bounds(bm_wall, MAP_X_MIN, MAP_X_MAX, +29.175, MAP_Y_MAX, SLAB_BOT_Z, CEIL_Z + 0.25)
    add_box_bounds(bm_wall, MAP_X_MIN, -37.175, -29.175, +29.175, SLAB_BOT_Z, CEIL_Z + 0.25)
    add_box_bounds(bm_wall, +37.175, MAP_X_MAX, -29.175, +29.175, SLAB_BOT_Z, CEIL_Z + 0.25)
    # Matching outer bunker colliders
    add_box_bounds(bm_coll, MAP_X_MIN, MAP_X_MAX, MAP_Y_MIN, -29.175, FLOOR_Z, CEIL_Z)
    add_box_bounds(bm_coll, MAP_X_MIN, MAP_X_MAX, +29.175, MAP_Y_MAX, FLOOR_Z, CEIL_Z)
    add_box_bounds(bm_coll, MAP_X_MIN, -37.175, -29.175, +29.175, FLOOR_Z, CEIL_Z)
    add_box_bounds(bm_coll, +37.175, MAP_X_MAX, -29.175, +29.175, FLOOR_Z, CEIL_Z)

    # -----------------------------------------------------------------
    # Structural dead-zone solid pockets (matching Sector A + buffer rings)
    # Every doorway vestibule is mathematically excluded!
    # -----------------------------------------------------------------
    pockets = [
        # Atrium south pocket [-4,+4] x [-16,-14.175] minus vestibule [0,2]
        (-4.0, -0.35, -16.0, -14.175),
        (+2.35, +4.0, -16.0, -14.175),
        # Generator north pocket [-20,-12] x [14.175,16] minus vestibule [-17,-15]
        (-20.0, -17.35, +14.175, +16.0),
        (-14.65, -12.0, +14.175, +16.0),
        # Generator/Anechoic NW & SW pockets
        (-12.0, -10.0, +12.175, +16.0),
        (-12.0, -10.0, +2.175, +7.825),
        # Spine <-> Lab/Containment buffer strips
        (-10.0, -8.775, +2.175, +3.825),
        (-5.225, +8.225, +2.175, +3.825),
        (+11.775, +14.225, +2.175, +3.825),
        (+17.775, +20.0, +2.175, +3.825),
        # Server <-> Tunnel buffer strips
        (+12.0, +14.425, -8.825, -8.175),
        (+17.575, +20.0, -8.825, -8.175),
        # Anechoic/Containment buffer strip
        (+6.175, +7.825, +4.0, +7.35),
        (+6.175, +7.825, +11.85, +12.625),
        # North ring buffer Y:[+16.175,+17.825], X:[-22,+22] (leaves Gen -16, Ane -2, Con +14 open)
        (-21.825, -17.35, +16.175, +17.825),
        (-14.65, -3.35, +16.175, +17.825),
        (-0.65, +12.65, +16.175, +17.825),
        (+15.35, +21.825, +16.175, +17.825),
        # South ring buffer Y:[-17.825,-16.175], X:[-22,+22] (leaves Lob -16.5, Sec -8, Atr +1, Tun +16.8 open)
        (-21.825, -17.85, -17.825, -16.175),
        (-15.15, -9.35, -17.825, -16.175),
        (-6.65, -0.35, -17.825, -16.175),
        (+2.35, +15.45, -17.825, -16.175),
        (+18.15, +21.825, -17.825, -16.175),
        # West ring buffer X:[-21.825,-20.175], Y:[-16.175,+16.175] (leaves elevator shaft, WH -2, Gen +10 open)
        (-21.825, -20.175, -16.175, -13.575),
        (-21.825, -20.175, -10.425, -3.45),
        (-21.825, -20.175, -0.55, +8.65),
        (-21.825, -20.175, +11.35, +16.175),
        # Solid wall backing directly behind recessed elevator shaft
        (-21.825, -21.675, -13.575, -10.425),
        # East ring buffer X:[+20.175,+21.825], Y:[-16.175,+16.175] (leaves Srv -0.1, Con +10 open)
        (+20.175, +21.825, -16.175, -1.45),
        (+20.175, +21.825, +1.25, +8.55),
        (+20.175, +21.825, +11.45, +16.175),
    ]
    for x0, x1, y0, y1 in pockets:
        add_box_bounds(bm_wall, x0, x1, y0, y1, FLOOR_Z, CEIL_Z)
        add_box_bounds(bm_coll, x0, x1, y0, y1, FLOOR_Z, CEIL_Z)

    # Low sound-chamber sill between Anechoic & Containment
    add_box_bounds(bm_wall, +6.175, +7.825, +4.0, +12.625, FLOOR_Z, 0.85)
    add_box_bounds(bm_coll, +6.175, +7.825, +4.0, +12.625, FLOOR_Z, 0.85)

    # Chamfered structural columns with steel collars & hazard stripe bands
    columns = [
        # Sector A Central Atrium (existing 4)
        (-1.5, -11.0), (-1.5, -6.5), (+2.5, -11.0), (+2.5, -6.5),
        # Sector C1 Medical Infirmary
        (-32.0, +10.0), (-32.0, +16.5),
        # Sector C1 Crew Barracks
        (-32.0, -11.0), (-32.0, -3.5),
        # Sector C1 West Cargo Receiving Dock
        (-31.0, -23.5), (-24.5, -23.5), (-18.0, -23.5),
        # Sector C2 South Archive & Comms Bunker
        (-6.0, -23.5), (+1.0, -23.5), (+8.0, -23.5),
        # Sector C2 South Emergency Escape Conduit
        (+20.0, -23.5), (+27.0, -23.5), (+32.5, -23.5),
    ]
    for cx, cy in columns:
        add_chamfered_column(bm_wall, cx, cy, FLOOR_Z, CEIL_Z, width=0.68, chamfer=0.10)
        add_box(bm_coll, cx, cy, CEIL_Z * 0.5, 0.68, 0.68, CEIL_Z)
        add_chamfered_column(bm_trim, cx, cy, 0.0, 0.14, width=0.76, chamfer=0.11)
        add_chamfered_column(bm_trim, cx, cy, 0.92, 1.00, width=0.72, chamfer=0.105)
        add_chamfered_column(bm_trim, cx, cy, 2.85, 2.95, width=0.72, chamfer=0.105)
        add_chamfered_column(bm_stripe, cx, cy, 0.22, 0.78, width=0.695, chamfer=0.102)

    # Industrial pipe-rack pilasters in West Access Hall (preserved)
    for py in (-5.5, -3.5, +0.5):
        add_box_bounds(bm_wall, -19.825, -19.25, py - 0.22, py + 0.22, 0.0, CEIL_Z)
        add_box_bounds(bm_coll, -19.825, -19.25, py - 0.22, py + 0.22, 0.0, CEIL_Z)

    finalize_bmesh(bm_wall, "Arch_Walls", mats['wall'], col_arch, uv_scale=0.35, bevel_width=0.012, bevel_segs=1)
    finalize_bmesh(bm_trim, "Arch_WallTrim_Frames", mats['metal'], col_arch, uv_scale=0.8, bevel_width=0.008, bevel_segs=1)
    finalize_bmesh(bm_glass, "Arch_Glass", mats['glass'], col_arch, uv_scale=0.5, cast_shadow=False)
    finalize_bmesh(bm_grate, "Arch_WindowGrates", mats['grate'], col_arch, uv_scale=1.0)
    finalize_bmesh(bm_stripe, "Arch_ColumnWarningStripes", mats['stripe'], col_arch, uv_scale=0.85)
    return bm_coll


def build_floors_and_water(mats, col_arch, col_coll, col_water, bm_coll):
    bm_floor = bmesh.new()
    bm_grate = bmesh.new()
    bm_stripe = bmesh.new()
    bm_trim = bmesh.new()
    bm_water = bmesh.new()

    # Exact non-overlapping floor slab partitioning around the TWO recessed flooded basins:
    #   Basin 1 (FloodedTunnel):   X:[+4.18, +19.82], Y:[-15.82, -9.18], Z=-0.18
    #   Basin 2 (DeepFloodedSump): X:[+27.18, +36.82], Y:[-17.82, +21.82], Z=-0.22
    slab_rects = [
        # Full west side up to Basin 1 west edge
        (-39.0, +4.18, -31.0, +31.0),
        # Between Basin 1 west edge and Basin 1 east edge: south & north of Basin 1
        (+4.18, +19.82, -31.0, -15.82),
        (+4.18, +19.82, -9.18, +31.0),
        # Strip between Basin 1 east edge and Basin 2 west edge (full height)
        (+19.82, +27.18, -31.0, +31.0),
        # Between Basin 2 west edge and Basin 2 east edge: south & north of Basin 2
        (+27.18, +36.82, -31.0, -17.82),
        (+27.18, +36.82, +21.82, +31.0),
        # Far east outer backing slab
        (+36.82, +39.0, -31.0, +31.0),
    ]
    for x0, x1, y0, y1 in slab_rects:
        add_box_bounds(bm_floor, x0, x1, y0, y1, SLAB_BOT_Z, FLOOR_Z)
        add_box_bounds(bm_coll, x0, x1, y0, y1, SLAB_BOT_Z, FLOOR_Z)

    # Lowered basin floors
    add_box_bounds(bm_floor, +4.18, +19.82, -15.82, -9.18, SLAB_BOT_Z - 0.14, BASIN_FLOOR_Z)
    add_box_bounds(bm_coll, +4.18, +19.82, -15.82, -9.18, SLAB_BOT_Z - 0.14, BASIN_FLOOR_Z)
    add_box_bounds(bm_floor, +27.18, +36.82, -17.82, +21.82, SLAB_BOT_Z - 0.18, SUMP_FLOOR_Z)
    add_box_bounds(bm_coll, +27.18, +36.82, -17.82, +21.82, SLAB_BOT_Z - 0.18, SUMP_FLOOR_Z)

    def add_stripe_rect_border(x0, x1, y0, y1, w=0.22, z=0.008):
        add_box_bounds(bm_stripe, x0, x1, y0, y0 + w, 0.0, z)
        add_box_bounds(bm_stripe, x0, x1, y1 - w, y1, 0.0, z)
        add_box_bounds(bm_stripe, x0, x0 + w, y0 + w, y1 - w, 0.0, z)
        add_box_bounds(bm_stripe, x1 - w, x1, y0 + w, y1 - w, 0.0, z)

    def add_boiler_pier(bx, by, hx=1.55, hy=0.72, floor_z=BASIN_FLOOR_Z):
        add_box_bounds(bm_floor, bx - hx, bx + hx, by - hy, by + hy, floor_z, FLOOR_Z)
        add_box_bounds(bm_coll, bx - hx, bx + hx, by - hy, by + hy, floor_z, FLOOR_Z)
        bw = 0.14
        add_box_bounds(bm_stripe, bx - hx - 0.03, bx + hx + 0.03, by - hy - 0.03, by - hy - 0.03 + bw, -0.015, 0.006)
        add_box_bounds(bm_stripe, bx - hx - 0.03, bx + hx + 0.03, by + hy + 0.03 - bw, by + hy + 0.03, -0.015, 0.006)
        add_box_bounds(bm_stripe, bx - hx - 0.03, bx - hx - 0.03 + bw, by - hy - 0.03 + bw, by + hy + 0.03 - bw, -0.015, 0.006)
        add_box_bounds(bm_stripe, bx + hx + 0.03 - bw, bx + hx + 0.03, by - hy - 0.03 + bw, by + hy + 0.03 - bw, -0.015, 0.006)

    # Flooded Tunnel boiler piers (Sector A)
    add_boiler_pier(9.2, -13.7, 1.55, 0.72, BASIN_FLOOR_Z)
    add_boiler_pier(13.8, -13.7, 1.55, 0.72, BASIN_FLOOR_Z)
    # Deep Flooded Pump Sump boiler piers (Sector C2)
    for by in (-8.0, -4.0, +5.0, +9.0):
        add_boiler_pier(29.8, by, 1.25, 0.85, SUMP_FLOOR_Z)

    def add_catwalk_section(x0, x1, y0, y1, along='X', base_z=BASIN_FLOOR_Z):
        z_top = 0.025
        if along == 'X':
            add_box_bounds(bm_trim, x0, x1, y0, y0 + 0.06, -0.03, z_top + 0.02)
            add_box_bounds(bm_trim, x0, x1, y1 - 0.06, y1, -0.03, z_top + 0.02)
            x = x0 + 0.05
            while x < x1 - 0.05:
                add_box_bounds(bm_grate, x, min(x + 0.16, x1 - 0.04), y0 + 0.06, y1 - 0.06, -0.01, z_top)
                x += 0.24
            x = x0 + 0.45
            while x < x1 - 0.25:
                add_box_bounds(bm_trim, x - 0.035, x + 0.035, y0 + 0.02, y0 + 0.09, base_z, -0.01)
                add_box_bounds(bm_trim, x - 0.035, x + 0.035, y1 - 0.09, y1 - 0.02, base_z, -0.01)
                x += 2.4
        else:
            add_box_bounds(bm_trim, x0, x0 + 0.06, y0, y1, -0.03, z_top + 0.02)
            add_box_bounds(bm_trim, x1 - 0.06, x1, y0, y1, -0.03, z_top + 0.02)
            y = y0 + 0.05
            while y < y1 - 0.05:
                add_box_bounds(bm_grate, x0 + 0.06, x1 - 0.06, y, min(y + 0.16, y1 - 0.04), -0.01, z_top)
                y += 0.24
            y = y0 + 0.45
            while y < y1 - 0.25:
                add_box_bounds(bm_trim, x0 + 0.02, x0 + 0.09, y - 0.035, y + 0.035, base_z, -0.01)
                add_box_bounds(bm_trim, x1 - 0.09, x1 - 0.02, y - 0.035, y + 0.035, base_z, -0.01)
                y += 2.4
        add_box_bounds(bm_coll, x0, x1, y0, y1, -0.04, z_top)

    # --- Flooded Tunnel catwalk (Sector A, plus south bridge to Escape Conduit!) ---
    add_catwalk_section(+5.2, +18.3, -11.9, -10.5, along='X', base_z=BASIN_FLOOR_Z)
    add_catwalk_section(+5.2, +6.85, -10.5, -9.18, along='Y', base_z=BASIN_FLOOR_Z)
    add_catwalk_section(+15.15, +16.85, -10.5, -9.18, along='Y', base_z=BASIN_FLOOR_Z)
    add_catwalk_section(+18.3, +19.82, -13.7, -11.3, along='X', base_z=BASIN_FLOOR_Z)
    # South escape bridge connecting Flooded Tunnel doorway (X=16.8, Y=-16) to main catwalk
    add_catwalk_section(+15.85, +17.75, -15.82, -11.9, along='Y', base_z=BASIN_FLOOR_Z)
    for rx in (5.6, 8.2, 10.8, 13.4, 15.6):
        add_box_bounds(bm_trim, rx - 0.025, rx + 0.025, -11.90, -11.85, 0.02, 0.92)
    add_box_bounds(bm_trim, 5.58, 15.70, -11.90, -11.85, 0.88, 0.93)
    add_box_bounds(bm_trim, 5.58, 15.70, -11.90, -11.85, 0.45, 0.49)

    # --- Deep Flooded Pump Sump catwalk network (Sector C2) ---
    # Longitudinal main spine (X: 33.4..35.0, Y: -16.0..+20.0)
    add_catwalk_section(+33.4, +35.0, -16.0, +20.0, along='Y', base_z=SUMP_FLOOR_Z)
    # South entry landing to South Escape Conduit (X=32.0, Y=-18.0)
    add_catwalk_section(+30.8, +35.0, -17.82, -16.0, along='X', base_z=SUMP_FLOOR_Z)
    # North entry landing to Auxiliary Substation (X=32.0, Y=+22.0)
    add_catwalk_section(+30.8, +35.0, +20.0, +21.82, along='X', base_z=SUMP_FLOOR_Z)
    # 3 West branch walkways to East Pipeway doorways (Y=-12, 0, +14)
    for cy in (-12.0, 0.0, +14.0):
        add_catwalk_section(+27.18, +33.4, cy - 1.1, cy + 1.1, along='X', base_z=SUMP_FLOOR_Z)
    # Breaker #5 dry steel landing platform on east wall (Y=+7.0)
    add_catwalk_section(+35.0, +36.82, +5.6, +8.4, along='X', base_z=SUMP_FLOOR_Z)
    # Handrails along outer west drop-off of main longitudinal Sump catwalk (skip branch openings)
    for y0, y1 in ((-10.8, -1.2), (+1.2, +12.8)):
        add_box_bounds(bm_trim, 33.40, 33.45, y0, y1, 0.88, 0.93)
        add_box_bounds(bm_trim, 33.40, 33.45, y0, y1, 0.45, 0.49)
        py = y0
        while py <= y1 + 0.01:
            add_box_bounds(bm_trim, 33.40, 33.45, py - 0.025, py + 0.025, 0.02, 0.92)
            py += 2.4

    # Slotted drainage channels in Main Spine Corridor (existing) & North Decon Corridor (new)
    def add_drain_run_x(x0, x1, gy):
        add_box_bounds(bm_trim, x0, x1, gy - 0.34, gy - 0.28, -0.02, 0.012)
        add_box_bounds(bm_trim, x0, x1, gy + 0.28, gy + 0.34, -0.02, 0.012)
        gx = x0 + 0.2
        while gx < x1 - 0.2:
            add_box_bounds(bm_grate, gx, gx + 0.045, gy - 0.28, gy + 0.28, -0.008, 0.011)
            gx += 0.16
        add_box_bounds(bm_grate, x0 + 0.1, x1 - 0.1, gy - 0.02, gy + 0.02, -0.008, 0.012)

    for gy in (-3.1, +1.1):
        add_drain_run_x(-11.6, +11.6, gy)
    for gy in (+18.75, +21.25):
        add_drain_run_x(-21.6, +21.6, gy)

    # Full-length steel grating walkway strip inside East Pipeway (X: 23.6..25.4, Y: -17.6..+21.6)
    add_box_bounds(bm_trim, 23.56, 23.62, -17.6, +21.6, 0.0, 0.018)
    add_box_bounds(bm_trim, 25.38, 25.44, -17.6, +21.6, 0.0, 0.018)
    gy = -17.4
    while gy < 21.4:
        add_box_bounds(bm_grate, 23.62, 25.38, gy, gy + 0.14, 0.0, 0.014)
        gy += 0.28

    # Security Checkpoint stepped observation curb apron
    add_box_bounds(bm_floor, -11.8, -6.4, -6.68, -6.0, 0.0, 0.085)
    add_box_bounds(bm_trim, -11.8, -6.4, -6.71, -6.66, 0.0, 0.095)
    add_box_bounds(bm_coll, -11.8, -6.4, -6.68, -6.0, 0.0, 0.085)

    # Raised floor tile grids (Server Archive, South Archive Bunker, Cryo Cold Storage, Medical Infirmary)
    def add_tile_grid(x0, x1, y0, y1, step=0.90):
        tx = x0
        while tx < x1:
            ty = y0
            while ty < y1:
                add_box_bounds(bm_grate, tx + 0.02, min(tx + step - 0.02, x1),
                               ty + 0.02, min(ty + step - 0.02, y1), 0.0, 0.009)
                ty += step
            tx += step

    add_tile_grid(12.35, 19.65, -7.65, +1.65, step=0.70)        # Server Archive (Sector A)
    add_tile_grid(-11.4, +13.4, -28.4, -18.6, step=1.20)       # South Archive & Comms Bunker
    add_tile_grid(-36.4, -10.6, +22.6, +28.4, step=1.10)       # Cryo Cold Storage
    add_tile_grid(-36.4, -27.6, +4.6, +21.4, step=1.05)        # Medical Infirmary

    # Anechoic Lab & North Acoustic Gallery dish mounting floor rings
    for cx, cy in ((-2.0, 10.0), (0.0, 25.5)):
        add_chamfered_column(bm_trim, cx, cy, 0.0, 0.025, width=2.85, chamfer=0.82)
        add_chamfered_column(bm_stripe, cx, cy, 0.0, 0.018, width=3.15, chamfer=0.92)

    # Hazard stripe borders across facility
    add_stripe_rect_border(-19.8, -17.9, -13.6, -10.4, w=0.22)  # Elevator threshold
    add_stripe_rect_border(-18.2, -13.8, +6.6, +9.4, w=0.20)    # Generator #1 skid
    add_stripe_rect_border(+9.0, +19.0, +10.4, +14.7, w=0.24)   # Containment pod deck
    add_stripe_rect_border(+18.5, +23.5, +23.6, +26.8, w=0.22)  # Auxiliary Substation Generator #2 skid
    add_stripe_rect_border(-35.6, -24.8, -27.8, -20.2, w=0.24)  # West Cargo Dock pallet bay
    add_stripe_rect_border(-21.2, -11.4, +24.8, +28.2, w=0.20)  # Cryo Cold Storage morgue row
    # Main Spine & North Decon doorway threshold hazard strips
    add_box_bounds(bm_stripe, -11.95, -11.55, -2.2, +0.2, 0.0, 0.008)
    add_box_bounds(bm_stripe, +11.55, +11.95, -2.2, +0.2, 0.0, 0.008)
    add_box_bounds(bm_stripe, +0.2, +2.8, -3.95, -3.58, 0.0, 0.008)
    add_box_bounds(bm_stripe, -21.95, -21.45, +18.7, +21.3, 0.0, 0.008)
    add_box_bounds(bm_stripe, +21.45, +21.95, +18.7, +21.3, 0.0, 0.008)
    add_box_bounds(bm_stripe, -25.8, -23.2, -18.4, -18.02, 0.0, 0.008)
    add_box_bounds(bm_stripe, +23.2, +25.8, -18.4, -18.02, 0.0, 0.008)

    # Decorative glossy water surfaces in architecture FBX
    def add_organic_puddle(bm, cx, cy, rx, ry, z, segs=22):
        center = bm.verts.new((cx, cy, z))
        ring = []
        for i in range(segs):
            a = 2.0 * math.pi * i / segs
            wob = 1.0 + 0.14 * math.sin(a * 3.0 + cx) + 0.08 * math.cos(a * 5.0 - cy)
            ring.append(bm.verts.new((cx + math.cos(a) * rx * wob, cy + math.sin(a) * ry * wob, z)))
        for i in range(segs):
            bm.faces.new((center, ring[i], ring[(i + 1) % segs]))

    add_organic_puddle(bm_water, -3.0, -1.0, 2.85, 1.45, 0.010, segs=24)     # WaterZone_Spine_01
    add_organic_puddle(bm_water, +6.5, -0.8, 2.40, 1.35, 0.010, segs=24)     # WaterZone_Spine_02
    add_organic_puddle(bm_water, +14.0, +10.8, 1.70, 1.35, 0.011, segs=22)   # WaterZone_ContainmentLeak
    add_organic_puddle(bm_water, -8.5, +20.0, 2.35, 1.05, 0.010, segs=22)    # WaterZone_NorthDeconLeak
    add_organic_puddle(bm_water, -30.5, -24.5, 2.75, 1.85, 0.010, segs=24)   # WaterZone_WestCargoPuddle
    add_organic_puddle(bm_water, +24.5, +4.75, 1.55, 2.45, 0.017, segs=22)   # WaterZone_EastPipewayLeak (above grate)
    # Recessed flooded basins
    add_box_bounds(bm_water, +4.18, +19.82, -15.82, -9.18, BASIN_WATER_Z - 0.004, BASIN_WATER_Z)
    add_box_bounds(bm_water, +27.18, +36.82, -17.82, +21.82, BASIN_WATER_Z - 0.004, BASIN_WATER_Z)

    finalize_bmesh(bm_floor, "Arch_Floor", mats['floor'], col_arch, uv_scale=0.35)
    finalize_bmesh(bm_grate, "Arch_FloorGrates_Tiles", mats['grate'], col_arch, uv_scale=1.2)
    finalize_bmesh(bm_stripe, "Arch_WarningStripes", mats['stripe'], col_arch, uv_scale=1.0)
    finalize_bmesh(bm_trim, "Arch_FloorTrim_Catwalk", mats['metal'], col_arch, uv_scale=0.8, bevel_width=0.006, bevel_segs=1)
    finalize_bmesh(bm_water, "Arch_WaterSurfaces", mats['water'], col_arch, uv_scale=0.5, smooth=True, cast_shadow=False)

    # 8 trigger meshes for FloorB4_WaterZones.fbx
    water_defs = [
        ("WaterZone_Spine_01", -6.0, 0.0, -2.55, +0.55, 0.015),
        ("WaterZone_Spine_02", +4.0, +9.0, -2.25, +0.65, 0.015),
        ("WaterZone_FloodedTunnel", +4.18, +19.82, -15.82, -9.18, BASIN_WATER_Z + 0.02),
        ("WaterZone_ContainmentLeak", +12.3, +15.7, +9.45, +12.15, 0.015),
        ("WaterZone_DeepFloodedSump", +27.18, +36.82, -17.82, +21.82, BASIN_WATER_Z + 0.02),
        ("WaterZone_NorthDeconLeak", -11.0, -6.0, +18.9, +21.1, 0.015),
        ("WaterZone_WestCargoPuddle", -33.5, -27.5, -26.5, -22.5, 0.015),
        ("WaterZone_EastPipewayLeak", +22.8, +26.2, +2.0, +7.5, 0.022),
    ]
    for wz_name, x0, x1, y0, y1, z in water_defs:
        bm_wz = bmesh.new()
        v0 = bm_wz.verts.new((x0, y0, z))
        v1 = bm_wz.verts.new((x1, y0, z))
        v2 = bm_wz.verts.new((x1, y1, z))
        v3 = bm_wz.verts.new((x0, y1, z))
        bm_wz.faces.new((v0, v1, v2, v3))
        finalize_bmesh(bm_wz, wz_name, mats['water'], col_water, uv_scale=0.5, cast_shadow=False)

    return water_defs


def build_ceiling_and_mep(mats, col_ceil, col_coll, bm_coll):
    bm_ceil = bmesh.new()
    bm_hvac = bmesh.new()
    bm_pipe = bmesh.new()
    bm_trim = bmesh.new()
    bm_grate = bmesh.new()

    # Main 78m x 62m roof slab
    add_box_bounds(bm_ceil, MAP_X_MIN, MAP_X_MAX, MAP_Y_MIN, MAP_Y_MAX, CEIL_Z, CEIL_Z + 0.28)
    add_box_bounds(bm_coll, MAP_X_MIN, MAP_X_MAX, MAP_Y_MIN, MAP_Y_MAX, CEIL_Z, CEIL_Z + 0.28)

    # Structural concrete rib arches across Sector A + all 12 new rooms
    for rx in (-10.0, -6.0, -2.0, +2.0, +6.0, +10.0):
        add_arch_rib(bm_ceil, 'X', rx, -3.825, +1.825, BEAM_BOT_Z, CEIL_Z, thickness=0.42, drop=0.42, haunch=0.72)  # Main Spine
    for rx in range(-20, 22, 4):
        add_arch_rib(bm_ceil, 'X', rx, +18.175, +21.825, BEAM_BOT_Z, CEIL_Z, thickness=0.40, drop=0.42, haunch=0.68)  # North Decon
    for ry in range(-14, 22, 4):
        add_arch_rib(bm_ceil, 'Y', ry, -26.825, -22.175, BEAM_BOT_Z, CEIL_Z, thickness=0.38, drop=0.40, haunch=0.58)  # West Spine
        add_arch_rib(bm_ceil, 'Y', ry, +22.175, +26.825, BEAM_BOT_Z, CEIL_Z, thickness=0.38, drop=0.40, haunch=0.58)  # East Pipeway
    for ry in range(-14, 20, 6):
        add_arch_rib(bm_ceil, 'Y', ry, +27.175, +36.825, BEAM_BOT_Z, CEIL_Z, thickness=0.42, drop=0.44, haunch=0.66)  # Deep Sump
    for rx in (-32.0, -26.0, -20.0, -14.0):
        add_arch_rib(bm_ceil, 'X', rx, +22.175, +28.825, BEAM_BOT_Z, CEIL_Z, thickness=0.36, drop=0.36, haunch=0.48)  # Cryo Storage
    for rx in (-6.0, 0.0, +6.0):
        add_arch_rib(bm_ceil, 'X', rx, +22.175, +28.825, BEAM_BOT_Z, CEIL_Z, thickness=0.36, drop=0.36, haunch=0.48)  # Acoustic Gallery
    for rx in (+14.0, +20.0, +26.0, +32.0):
        add_arch_rib(bm_ceil, 'X', rx, +22.175, +28.825, BEAM_BOT_Z, CEIL_Z, thickness=0.38, drop=0.38, haunch=0.50)  # Aux Substation
    for ry in (+8.0, +14.0, +18.0):
        add_arch_rib(bm_ceil, 'Y', ry, -36.825, -27.175, BEAM_BOT_Z, CEIL_Z, thickness=0.36, drop=0.36, haunch=0.46)  # Medical
    for ry in (-14.0, -8.0, -2.0):
        add_arch_rib(bm_ceil, 'Y', ry, -36.825, -27.175, BEAM_BOT_Z, CEIL_Z, thickness=0.36, drop=0.36, haunch=0.46)  # Barracks
    for rx in (-32.0, -26.0, -20.0, -14.0):
        add_arch_rib(bm_ceil, 'X', rx, -28.825, -18.175, BEAM_BOT_Z, CEIL_Z, thickness=0.38, drop=0.38, haunch=0.52)  # Cargo Dock
    for rx in (-8.0, -2.0, +4.0, +10.0):
        add_arch_rib(bm_ceil, 'X', rx, -28.825, -18.175, BEAM_BOT_Z, CEIL_Z, thickness=0.36, drop=0.36, haunch=0.48)  # South Archive
    for rx in (+18.0, +24.0, +30.0):
        add_arch_rib(bm_ceil, 'X', rx, -28.825, -18.175, BEAM_BOT_Z, CEIL_Z, thickness=0.36, drop=0.36, haunch=0.48)  # Escape Conduit
    # Sector A room beams
    for rx in (-18.0, -14.0):
        add_arch_rib(bm_ceil, 'X', rx, -15.825, -8.175, BEAM_BOT_Z, CEIL_Z, thickness=0.34, drop=0.34, haunch=0.45)
        add_arch_rib(bm_ceil, 'X', rx, +2.175, +13.825, BEAM_BOT_Z, CEIL_Z, thickness=0.36, drop=0.38, haunch=0.50)
    for rx in (-8.0, -4.0, 0.0, +4.0):
        add_arch_rib(bm_ceil, 'X', rx, +4.175, +15.825, BEAM_BOT_Z, CEIL_Z, thickness=0.34, drop=0.35, haunch=0.42)
    for rx in (+10.0, +14.0, +18.0):
        add_arch_rib(bm_ceil, 'X', rx, +4.175, +15.825, BEAM_BOT_Z, CEIL_Z, thickness=0.38, drop=0.38, haunch=0.52)
    for rx in (-2.0, +2.0):
        add_arch_rib(bm_ceil, 'X', rx, -13.825, -4.175, BEAM_BOT_Z, CEIL_Z, thickness=0.36, drop=0.36, haunch=0.45)
    for rx in (+8.0, +12.0, +16.0):
        add_arch_rib(bm_ceil, 'X', rx, -15.825, -9.175, BEAM_BOT_Z, CEIL_Z, thickness=0.34, drop=0.36, haunch=0.42)
    for ry in (-6.0, -2.0):
        add_arch_rib(bm_ceil, 'Y', ry, +12.175, +19.825, BEAM_BOT_Z, CEIL_Z, thickness=0.32, drop=0.32, haunch=0.38)

    # Overhead HVAC ducts
    def add_hvac_run(x0, x1, y0, y1, z_center=3.02, along='X'):
        h = 0.28
        add_box_bounds(bm_hvac, x0, x1, y0, y1, z_center - h * 0.5, z_center + h * 0.5)
        if along == 'X':
            pos = x0 + 1.4
            while pos < x1 - 0.9:
                add_box_bounds(bm_trim, pos - 0.03, pos + 0.03, y0 - 0.035, y1 + 0.035, z_center - h * 0.5 - 0.03, z_center + h * 0.5 + 0.03)
                add_box_bounds(bm_trim, pos - 0.015, pos + 0.015, y0 - 0.01, y0 + 0.02, z_center + h * 0.5, CEIL_Z)
                add_box_bounds(bm_trim, pos - 0.015, pos + 0.015, y1 - 0.02, y1 + 0.01, z_center + h * 0.5, CEIL_Z)
                pos += 3.2
        else:
            pos = y0 + 1.4
            while pos < y1 - 0.9:
                add_box_bounds(bm_trim, x0 - 0.035, x1 + 0.035, pos - 0.03, pos + 0.03, z_center - h * 0.5 - 0.03, z_center + h * 0.5 + 0.03)
                add_box_bounds(bm_trim, x0 - 0.01, x0 + 0.02, pos - 0.015, pos + 0.015, z_center + h * 0.5, CEIL_Z)
                add_box_bounds(bm_trim, x1 - 0.02, x1 + 0.01, pos - 0.015, pos + 0.015, z_center + h * 0.5, CEIL_Z)
                pos += 3.2

    add_hvac_run(-12.2, +19.2, -0.32, +0.32, z_center=3.02, along='X')        # Main Spine
    add_hvac_run(-26.2, +26.2, +19.68, +20.32, z_center=3.02, along='X')      # North Decon full span!
    add_hvac_run(-24.8, -24.2, -26.5, +21.5, z_center=3.04, along='Y')        # West Transit Spine
    add_hvac_run(+24.2, +24.8, -26.5, +21.5, z_center=3.04, along='Y')        # East Pipeway
    add_hvac_run(-35.5, +35.5, -21.2, -20.6, z_center=3.04, along='X')        # South Wing full span
    add_hvac_run(-35.5, +35.5, +25.2, +25.8, z_center=3.04, along='X')        # North Wing outer span
    add_hvac_run(-14.6, -14.0, -7.8, +13.2, z_center=3.02, along='Y')
    add_hvac_run(+11.2, +11.8, +2.0, +15.0, z_center=3.04, along='Y')
    add_hvac_run(+4.6, +19.2, -11.4, -10.8, z_center=3.05, along='X')
    add_hvac_run(-1.2, -0.6, -13.5, -3.5, z_center=3.05, along='Y')

    # Pipe bundles
    def add_pipe_bundle(p0, p1, offsets, radii, z_hanger=CEIL_Z):
        v0 = Vector(p0)
        v1 = Vector(p1)
        length = (v1 - v0).length
        n_hangers = max(2, int(length // 3.5))
        for off, r in zip(offsets, radii):
            o = Vector(off)
            add_cylinder_between(bm_pipe, v0 + o, v1 + o, r, segments=10)
        for k in range(1, n_hangers):
            t = k / n_hangers
            p = v0.lerp(v1, t)
            add_box(bm_trim, p.x, p.y, 0.5 * (p.z + z_hanger), 0.04, 0.04, max(0.05, z_hanger - p.z))

    add_pipe_bundle((-11.8, -2.55, 2.98), (+11.8, -2.55, 2.98),
                    [(0, 0.0, 0.0), (0, -0.22, 0.04), (0, -0.42, -0.04)], [0.065, 0.052, 0.042])
    add_pipe_bundle((-11.8, +0.95, 2.96), (+11.8, +0.95, 2.96),
                    [(0, 0.0, 0.0), (0, 0.22, 0.03)], [0.072, 0.048])
    # North Decon Corridor pipe runs
    add_pipe_bundle((-21.6, +18.6, 2.94), (+21.6, +18.6, 2.94),
                    [(0, 0.0, 0.0), (0, 0.22, 0.05)], [0.070, 0.050])
    add_pipe_bundle((-21.6, +21.3, 2.92), (+21.6, +21.3, 2.92),
                    [(0, 0.0, 0.0), (0, -0.20, -0.04)], [0.065, 0.048])
    # East High-Voltage Pipeway heavy steam stacks
    add_pipe_bundle((+22.65, -17.5, 2.65), (+22.65, +21.5, 2.65),
                    [(0, 0, 0), (0.28, 0, 0.14), (0.54, 0, -0.10), (0.26, 0, -0.28)], [0.11, 0.088, 0.072, 0.055])
    add_pipe_bundle((+26.25, -17.5, 2.55), (+26.25, +21.5, 2.55),
                    [(0, 0, 0), (-0.28, 0, 0.12), (-0.52, 0, -0.12)], [0.098, 0.075, 0.058])
    # Deep Flooded Pump Sump overhead cooling mains & vertical drop pipes
    add_pipe_bundle((+29.8, -17.5, 2.75), (+29.8, +21.5, 2.75),
                    [(0, 0, 0), (0.45, 0, 0.10), (-0.45, 0, -0.05)], [0.12, 0.095, 0.082])
    for py in (-8.0, -4.0, +5.0, +9.0):
        add_cylinder_between(bm_pipe, (29.8, py, 0.0), (29.8, py, 2.75), 0.10, segments=10)
    # West Hall + Flooded Tunnel + Containment cryo pipes
    add_pipe_bundle((-18.2, -7.8, 2.88), (-18.2, +13.5, 2.88),
                    [(0.0, 0, 0.0), (0.24, 0, 0.06), (0.44, 0, -0.06)], [0.078, 0.058, 0.045])
    add_pipe_bundle((+4.4, -15.25, 2.65), (+19.5, -15.25, 2.65),
                    [(0, 0.0, 0.0), (0, 0.28, 0.14), (0, 0.52, -0.10)], [0.11, 0.085, 0.065])
    for px in (7.4, 11.8, 16.4):
        add_cylinder_between(bm_pipe, (px, -15.25, 0.0), (px, -15.25, 2.65), 0.09, segments=10)
    for px in (10.5, 14.0, 17.5):
        add_cylinder_between(bm_pipe, (px, +14.8, 2.45), (px, +14.8, CEIL_Z), 0.07, segments=10)
        add_cylinder_between(bm_pipe, (px, +14.8, 2.65), (px, +13.2, 2.65), 0.065, segments=10)

    # Overhead cable trays
    add_box_bounds(bm_grate, -11.5, +19.0, -1.65, -1.25, 2.94, 2.98)
    add_box_bounds(bm_grate, -21.5, +21.5, +19.2, +19.55, 2.94, 2.98)
    add_box_bounds(bm_grate, -26.4, -26.0, -17.5, +21.5, 2.94, 2.98)

    # Containment & West Cargo Dock heavy overhead I-beam hoist rails
    def add_hoist_rail(x0, x1, y, z=3.02):
        add_box_bounds(bm_trim, x0, x1, y - 0.14, y + 0.14, z - 0.035, z + 0.035)
        add_box_bounds(bm_trim, x0, x1, y - 0.04, y + 0.04, z + 0.035, z + 0.28)
        add_box_bounds(bm_trim, x0, x1, y - 0.14, y + 0.14, z + 0.28, z + 0.35)
        step = max(3.5, (x1 - x0) / 3.0)
        sx = x0 + 0.7
        while sx < x1 - 0.3:
            add_box_bounds(bm_trim, sx - 0.06, sx + 0.06, y - 0.06, y + 0.06, z + 0.35, CEIL_Z)
            sx += step

    add_hoist_rail(+8.5, +19.5, +12.0, z=3.02)
    add_hoist_rail(-35.5, -14.0, -24.5, z=3.00)
    add_hoist_rail(-35.0, -12.0, +26.0, z=3.02)
    add_box_bounds(bm_hvac, 13.55, 14.45, 11.74, 12.26, 2.78, 3.00)
    add_cylinder_between(bm_trim, (14.0, 12.0, 2.78), (14.0, 12.0, 2.40), 0.035, segments=8)

    # Dangling conduits
    conduit_spans = [
        (-8.8, -1.6, 3.12, -5.2, -1.2, 3.12, 0.42),
        (-3.4, +0.2, 3.10, -0.6, +0.8, 3.08, 0.48),
        (+1.8, -1.5, 3.12, +5.4, -0.9, 3.12, 0.45),
        (-16.0, +19.5, 3.12, -10.5, +20.4, 3.12, 0.46),
        (-4.5, +20.6, 3.10, +2.0, +19.4, 3.10, 0.48),
        (+8.0, +19.5, 3.12, +14.5, +20.5, 3.12, 0.42),
        (+23.6, -9.0, 3.06, +25.4, -4.0, 3.06, 0.46),
        (+33.6, -4.0, 3.08, +34.8, +2.5, 3.08, 0.48),
    ]
    for x0, y0, z0, x1, y1, z1, sag in conduit_spans:
        steps = 10
        pts = [(x0 + (x1 - x0) * (i / steps),
                y0 + (y1 - y0) * (i / steps),
                z0 + (z1 - z0) * (i / steps) - sag * math.sin(math.pi * (i / steps)))
               for i in range(steps + 1)]
        for i in range(steps):
            add_cylinder_between(bm_trim, pts[i], pts[i + 1], 0.022, segments=7)

    # Ceiling fluorescent fixture housings across all 22 rooms
    fixture_coords = [
        (-16.0, -12.0, 'X'), (-15.5, -3.0, 'Y'), (-8.0, -11.0, 'X'),
        (-0.5, -8.8, 'X'), (+1.5, -8.8, 'X'), (-8.0, -1.0, 'X'), (-2.0, -1.0, 'X'),
        (+4.0, -1.0, 'X'), (+9.0, -1.0, 'X'), (-16.0, +10.5, 'X'), (-2.0, +10.0, 'X'),
        (+14.0, +8.8, 'X'), (+16.0, -3.5, 'Y'), (+12.0, -11.2, 'X'),
        # North Wing
        (-18.0, +20.0, 'X'), (-8.0, +20.0, 'X'), (+2.0, +20.0, 'X'), (+12.0, +20.0, 'X'), (+20.0, +20.0, 'X'),
        (-30.0, +25.5, 'X'), (-18.0, +25.5, 'X'), (0.0, +25.5, 'X'), (+18.0, +25.5, 'X'), (+30.0, +25.5, 'X'),
        # West Wing
        (-24.5, -10.0, 'Y'), (-24.5, +4.0, 'Y'), (-24.5, +16.0, 'Y'),
        (-32.0, +13.0, 'Y'), (-32.0, -7.0, 'Y'),
        # East Wing
        (+24.5, -10.0, 'Y'), (+24.5, +4.0, 'Y'), (+24.5, +16.0, 'Y'),
        (+34.2, -10.0, 'Y'), (+34.2, +2.0, 'Y'), (+34.2, +14.0, 'Y'),
        # South Wing
        (-28.0, -23.5, 'X'), (-18.0, -23.5, 'X'), (-4.0, -23.5, 'X'), (+6.0, -23.5, 'X'),
        (+20.0, -23.5, 'X'), (+30.0, -23.5, 'X'),
    ]
    for fx, fy, orient in fixture_coords:
        if orient == 'X':
            add_box(bm_hvac, fx, fy, CEIL_Z - 0.07, 1.35, 0.24, 0.14)
        else:
            add_box(bm_hvac, fx, fy, CEIL_Z - 0.07, 0.24, 1.35, 0.14)

    finalize_bmesh(bm_ceil, "Arch_Ceiling_Beams", mats['wall'], col_ceil, uv_scale=0.35, bevel_width=0.01, bevel_segs=1)
    finalize_bmesh(bm_hvac, "Arch_HVAC_Ducts", mats['metal'], col_ceil, uv_scale=0.7)
    finalize_bmesh(bm_pipe, "Arch_PipeBundles", mats['rust'], col_ceil, uv_scale=1.0, smooth=True)
    finalize_bmesh(bm_trim, "Arch_CeilingTrim_Hoist", mats['metal'], col_ceil, uv_scale=0.9)
    finalize_bmesh(bm_grate, "Arch_CableTrays_Vents", mats['grate'], col_ceil, uv_scale=1.2)


def build_anechoic_foam(mats, col_arch):
    bm_foam = bmesh.new()
    bm_frame = bmesh.new()

    def fill_panel(origin, n_axis, u_axis, v_axis, length, height, pitch=0.28, depth=0.18):
        o = Vector(origin)
        n = Vector(n_axis).normalized()
        u = Vector(u_axis).normalized()
        v = Vector(v_axis).normalized()
        nu = max(1, int(length // pitch))
        nv = max(1, int(height // pitch))
        du = length / nu
        dv = height / nv
        p_center = o + u * (length * 0.5) + v * (height * 0.5) + n * 0.025
        sx = abs(u.x) * length + abs(v.x) * height + abs(n.x) * 0.05
        sy = abs(u.y) * length + abs(v.y) * height + abs(n.y) * 0.05
        sz = abs(u.z) * length + abs(v.z) * height + abs(n.z) * 0.05
        add_box(bm_frame, p_center.x, p_center.y, p_center.z, sx, sy, sz)
        for iu in range(nu):
            for iv in range(nv):
                bc = o + u * ((iu + 0.5) * du) + v * ((iv + 0.5) * dv) + n * 0.045
                add_pyramid_on_axis(bm_foam, bc, n, u, v, du * 0.96, dv * 0.96, depth)

    # Anechoic Lab (Sector A) — split north wall cleanly around new doorway at X=-2.0 (w=2.0) and Breaker #2 at X=+4.0
    fill_panel((-9.5, 15.82, 0.25), (0, -1, 0), (1, 0, 0), (0, 0, 1), 6.2, 2.75)
    fill_panel((-0.7, 15.82, 0.25), (0, -1, 0), (1, 0, 0), (0, 0, 1), 3.6, 2.75)
    fill_panel((+5.0, 15.82, 0.25), (0, -1, 0), (1, 0, 0), (0, 0, 1), 0.75, 2.75)
    fill_panel((-9.82, 4.4, 0.25), (1, 0, 0), (0, 1, 0), (0, 0, 1), 4.3, 2.75)
    fill_panel((-9.82, 11.3, 0.25), (1, 0, 0), (0, 1, 0), (0, 0, 1), 4.2, 2.75)
    fill_panel((-9.5, 4.18, 0.25), (0, 1, 0), (1, 0, 0), (0, 0, 1), 1.3, 2.75)
    fill_panel((-5.6, 4.18, 0.25), (0, 1, 0), (1, 0, 0), (0, 0, 1), 11.1, 2.75)
    fill_panel((5.82, 4.4, 0.25), (-1, 0, 0), (0, 1, 0), (0, 0, 1), 2.8, 2.75)
    fill_panel((5.82, 12.0, 0.25), (-1, 0, 0), (0, 1, 0), (0, 0, 1), 1.15, 2.75)

    # North Acoustic Observation Gallery (Room 14) — acoustic treatment bands on north wall
    fill_panel((-9.4, 28.82, 0.30), (0, -1, 0), (1, 0, 0), (0, 0, 1), 7.6, 2.60, pitch=0.34)
    fill_panel((+1.8, 28.82, 0.30), (0, -1, 0), (1, 0, 0), (0, 0, 1), 7.6, 2.60, pitch=0.34)

    finalize_bmesh(bm_foam, "Arch_AnechoicFoamWedges", mats['foam'], col_arch, uv_scale=1.5)
    finalize_bmesh(bm_frame, "Arch_AnechoicFoamFrames", mats['metal'], col_arch, uv_scale=0.8)


# ---------------------------------------------------------------------------
# Anchor Placement System (150+ Named Empties, Exact Prop_*.fbx Names Only)
# ---------------------------------------------------------------------------
ANCHOR_RECORDS = []


def facing_to_rot_z(facing_vec):
    fx, fy = facing_vec[0], facing_vec[1]
    return math.atan2(fx, -fy)


def add_anchor(name, pos, facing=(0.0, -1.0, 0.0), category="misc", col=None, note=""):
    # Validate prop anchor names strictly against the 16 existing Prop_*.fbx names
    if category == "prop" and name.startswith("Anchor_Prop_"):
        stem = name[len("Anchor_Prop_"):]
        parts = stem.rsplit("_", 1)
        base = parts[0] if len(parts) == 2 and parts[1].isdigit() else stem
        if base not in ALLOWED_PROP_TYPES:
            raise ValueError(f"Invalid prop anchor '{name}' -> base '{base}' not in ALLOWED_PROP_TYPES")

    rot_z = facing_to_rot_z(facing)
    emp = bpy.data.objects.new(name, None)
    emp.empty_display_type = 'SINGLE_ARROW' if category in ('spawn', 'breaker', 'locker', 'elevator', 'cutscene', 'story_log') else 'PLAIN_AXES'
    emp.empty_display_size = 0.45
    emp.location = Vector(pos)
    emp.rotation_euler = Euler((0.0, 0.0, rot_z), 'XYZ')
    col.objects.link(emp)

    check = Matrix.Rotation(rot_z, 3, 'Z') @ Vector((0.0, -1.0, 0.0))
    ANCHOR_RECORDS.append({
        'name': name,
        'category': category,
        'blender_pos': [round(pos[0], 3), round(pos[1], 3), round(pos[2], 3)],
        'rot_z_deg': round(math.degrees(rot_z), 1),
        'facing_blender': [round(check.x, 3), round(check.y, 3), 0.0],
        'note': note,
    })
    return emp


def build_anchors(col_anchors):
    ANCHOR_RECORDS.clear()
    w_off = HALF_T + LOCKER_HALF_D  # 0.55m

    # 1. Core gameplay spawns & elevator (3)
    add_anchor("Anchor_PlayerSpawn", (-16.0, -12.0, 0.0), (+1, 0, 0), "spawn", col_anchors, "Lift Lobby start facing east")
    add_anchor("Anchor_MonsterSpawn", (+14.0, +10.0, 0.0), (0, -1, 0), "spawn", col_anchors, "Containment Bay shattered pod exit")
    add_anchor("Anchor_Elevator", (-20.0, -12.0, 0.0), (+1, 0, 0), "elevator", col_anchors, "Freight elevator doors recessed alcove")

    # 2. Power Breakers #1..#5 (5)
    breakers = [
        ("Anchor_Breaker_01", (-18.0, +13.825, 1.35), (0, -1, 0), "Generator Room north wall"),
        ("Anchor_Breaker_02", (+4.0, +15.825, 1.35), (0, -1, 0), "Anechoic Lab north wall"),
        ("Anchor_Breaker_03", (+19.825, -12.5, 1.35), (-1, 0, 0), "Flooded Tunnel east wall"),
        ("Anchor_Breaker_04", (+26.5, +28.825, 1.35), (0, -1, 0), "Auxiliary Substation north wall (Sector B)"),
        ("Anchor_Breaker_05", (+36.825, +7.0, 1.35), (-1, 0, 0), "Deep Flooded Pump Sump east wall dry landing (Sector C2)"),
    ]
    for name, pos, face, note in breakers:
        add_anchor(name, pos, face, "breaker", col_anchors, note)

    # 3. Hiding Lockers #01..#16 (16 — 8 Sector A + 8 Sectors B/C1/C2)
    lockers = [
        # Sector A
        ("Anchor_Locker_01", (-14.0, -16.0 + w_off, 0.0), (0, +1, 0), "Lift Lobby south wall"),
        ("Anchor_Locker_02", (-20.0 + w_off, -6.6, 0.0), (+1, 0, 0), "West Access Hall west wall"),
        ("Anchor_Locker_03", (-12.0 + w_off, -14.2, 0.0), (+1, 0, 0), "Security Checkpoint west wall"),
        ("Anchor_Locker_04", (-1.0, -14.0 + w_off, 0.0), (0, +1, 0), "Central Atrium south wall"),
        ("Anchor_Locker_05", (-2.5, +2.0 - w_off, 0.0), (0, -1, 0), "Main Spine north wall"),
        ("Anchor_Locker_06", (-12.0 - w_off, +5.4, 0.0), (-1, 0, 0), "Generator Room east wall"),
        ("Anchor_Locker_07", (-1.5, +4.0 + w_off, 0.0), (0, +1, 0), "Anechoic Lab south wall"),
        ("Anchor_Locker_08", (+13.4, -8.0 + w_off, 0.0), (0, +1, 0), "Server Archive south wall"),
        # Sector B
        ("Anchor_Locker_09", (-12.0, +22.0 - w_off, 0.0), (0, -1, 0), "North Decon Corridor north wall"),
        ("Anchor_Locker_10", (-37.0 + w_off, +25.5, 0.0), (+1, 0, 0), "Cryo Cold Storage west wall"),
        ("Anchor_Locker_11", (+12.5, +28.825 - LOCKER_HALF_D, 0.0), (0, -1, 0), "Auxiliary Substation north wall"),
        # Sector C1
        ("Anchor_Locker_12", (-37.0 + w_off, +12.5, 0.0), (+1, 0, 0), "Medical Infirmary west wall"),
        ("Anchor_Locker_13", (-37.0 + w_off, -6.5, 0.0), (+1, 0, 0), "Crew Barracks locker row"),
        ("Anchor_Locker_14", (-37.0 + w_off, -21.5, 0.0), (+1, 0, 0), "West Cargo Dock west wall"),
        # Sector C2
        ("Anchor_Locker_15", (-3.5, -29.0 + w_off, 0.0), (0, +1, 0), "South Archive Bunker south wall"),
        ("Anchor_Locker_16", (+22.5, -29.0 + w_off, 0.0), (0, +1, 0), "South Escape Conduit south wall"),
    ]
    for name, pos, face, note in lockers:
        add_anchor(name, pos, face, "locker", col_anchors, note)

    # 4. Patrol Waypoints #01..#28 (distributed across ALL 22 rooms & corridors!)
    waypoints = [
        ("Anchor_Waypoint_01", (-16.0, -10.0, 0.0), (0, +1, 0), "Room 1: Lift Lobby"),
        ("Anchor_Waypoint_02", (-15.5, -2.0, 0.0), (+1, 0, 0), "Room 2: West Access Hall"),
        ("Anchor_Waypoint_03", (-8.0, -8.5, 0.0), (0, -1, 0), "Room 3: Security Checkpoint"),
        ("Anchor_Waypoint_04", (+0.5, -9.0, 0.0), (0, +1, 0), "Room 4: Central Atrium"),
        ("Anchor_Waypoint_05", (-8.0, -1.0, 0.0), (+1, 0, 0), "Room 5: Main Spine west"),
        ("Anchor_Waypoint_06", (+0.0, -1.0, 0.0), (+1, 0, 0), "Room 5: Main Spine center"),
        ("Anchor_Waypoint_07", (+8.5, -1.0, 0.0), (+1, 0, 0), "Room 5: Main Spine east"),
        ("Anchor_Waypoint_08", (-15.5, +11.5, 0.0), (0, -1, 0), "Room 6: Generator Room"),
        ("Anchor_Waypoint_09", (-2.0, +6.8, 0.0), (+1, 0, 0), "Room 7: Anechoic Lab"),
        ("Anchor_Waypoint_10", (+13.5, +8.0, 0.0), (0, -1, 0), "Room 8: Containment Bay"),
        ("Anchor_Waypoint_11", (+14.5, -3.5, 0.0), (0, +1, 0), "Room 9: Server Archive"),
        ("Anchor_Waypoint_12", (+11.0, -11.2, 0.025), (+1, 0, 0), "Room 10: Flooded Tunnel catwalk"),
        ("Anchor_Waypoint_13", (-16.0, +20.0, 0.0), (+1, 0, 0), "Room 11: North Decon Corridor west"),
        ("Anchor_Waypoint_14", (0.0, +20.0, 0.0), (+1, 0, 0), "Room 11: North Decon Corridor center"),
        ("Anchor_Waypoint_15", (+15.5, +20.0, 0.0), (+1, 0, 0), "Room 11: North Decon Corridor east"),
        ("Anchor_Waypoint_16", (-24.0, +24.5, 0.0), (+1, 0, 0), "Room 12: Cryo Cold Storage"),
        ("Anchor_Waypoint_17", (+22.0, +25.0, 0.0), (+1, 0, 0), "Room 13: Auxiliary Substation"),
        ("Anchor_Waypoint_18", (0.0, +23.8, 0.0), (0, +1, 0), "Room 14: North Acoustic Gallery"),
        ("Anchor_Waypoint_19", (-24.5, -10.0, 0.0), (0, +1, 0), "Room 15: West Transit Spine south"),
        ("Anchor_Waypoint_20", (-24.5, +10.0, 0.0), (0, +1, 0), "Room 15: West Transit Spine north"),
        ("Anchor_Waypoint_21", (-31.0, +13.5, 0.0), (+1, 0, 0), "Room 16: Medical Infirmary"),
        ("Anchor_Waypoint_22", (-30.5, -7.5, 0.0), (+1, 0, 0), "Room 17: Crew Barracks"),
        ("Anchor_Waypoint_23", (-24.5, -26.2, 0.0), (+1, 0, 0), "Room 18: West Cargo Receiving Dock"),
        ("Anchor_Waypoint_24", (+24.5, -6.0, 0.0), (0, +1, 0), "Room 19: East High-Voltage Pipeway south"),
        ("Anchor_Waypoint_25", (+24.5, +12.0, 0.0), (0, +1, 0), "Room 19: East High-Voltage Pipeway north"),
        ("Anchor_Waypoint_26", (+34.2, +1.5, 0.025), (0, +1, 0), "Room 20: Deep Flooded Pump Sump catwalk"),
        ("Anchor_Waypoint_27", (+1.0, -21.0, 0.0), (+1, 0, 0), "Room 21: South Archive & Comms Bunker"),
        ("Anchor_Waypoint_28", (+24.5, -26.2, 0.0), (+1, 0, 0), "Room 22: South Emergency Escape Conduit"),
    ]
    for name, pos, face, note in waypoints:
        add_anchor(name, pos, face, "waypoint", col_anchors, note)

    # 5. WaterZone Anchors #01..#08 (matching FloorB4_WaterZones.fbx)
    water_anchors = [
        ("Anchor_WaterZone_01", (-3.0, -1.0, 0.0), (0, -1, 0), "Main Spine puddle west"),
        ("Anchor_WaterZone_02", (+6.5, -0.8, 0.0), (0, -1, 0), "Main Spine puddle east"),
        ("Anchor_WaterZone_03", (+12.0, -12.5, BASIN_WATER_Z), (0, -1, 0), "Flooded Maintenance Tunnel"),
        ("Anchor_WaterZone_04", (+14.0, +10.8, 0.0), (0, -1, 0), "Containment cryo leak"),
        ("Anchor_WaterZone_05", (+32.0, +2.0, BASIN_WATER_Z), (0, -1, 0), "Deep Flooded Pump Sump"),
        ("Anchor_WaterZone_06", (-8.5, +20.0, 0.0), (0, -1, 0), "North Decon Corridor coolant leak"),
        ("Anchor_WaterZone_07", (-30.5, -24.5, 0.0), (0, -1, 0), "West Cargo Dock rainwater puddle"),
        ("Anchor_WaterZone_08", (+24.5, +4.75, 0.0), (0, -1, 0), "East Pipeway steam leak"),
    ]
    for name, pos, face, note in water_anchors:
        add_anchor(name, pos, face, "water_zone", col_anchors, note)

    # 6. Cutscene Anchors (2)
    add_anchor("Anchor_Cutscene_PodBreach", (+14.0, +7.2, 0.0), (0, +1, 0), "cutscene", col_anchors,
               "Containment Bay dramatic shot facing broken containment pod")
    add_anchor("Anchor_Cutscene_CorridorSighting", (-20.0, +20.0, 0.0), (+1, 0, 0), "cutscene", col_anchors,
               "Long 44m North Decontamination Airlock Corridor sightline east")

    # 7. Story Log Anchors #01..#05 (5)
    story_logs = [
        ("Anchor_StoryLog_01", (-7.2, -10.8, 0.85), (0, +1, 0), "Security Checkpoint log on security desk"),
        ("Anchor_StoryLog_02", (-6.2, +14.6, 0.85), (0, -1, 0), "Anechoic Lab log on NW lab bench"),
        ("Anchor_StoryLog_03", (+10.5, +9.2, 0.0), (+1, 0, 0), "Containment Bay breach report near shattered pod"),
        ("Anchor_StoryLog_04", (-28.5, +27.5, 0.85), (0, -1, 0), "Cryo Cold Storage autopsy log on cold bench"),
        ("Anchor_StoryLog_05", (-34.8, +14.5, 0.85), (+1, 0, 0), "Medical Infirmary patient note on bench"),
    ]
    for name, pos, face, note in story_logs:
        add_anchor(name, pos, face, "story_log", col_anchors, note)

    # 8. Prop Anchors (~138 props, ONLY the 16 existing Prop_*.fbx names!)
    props = [
        # --- Diesel Generators (2) ---
        ("Anchor_Prop_DieselGenerator_01", (-16.0, +8.0, 0.0), (0, -1, 0), "Generator Room"),
        ("Anchor_Prop_DieselGenerator_02", (+21.0, +25.2, 0.0), (0, -1, 0), "Auxiliary Substation backup diesel"),
        # --- Security Desks (4) ---
        ("Anchor_Prop_SecurityDesk_01", (-8.0, -11.0, 0.0), (0, +1, 0), "Security Checkpoint"),
        ("Anchor_Prop_SecurityDesk_02", (-5.5, +24.8, 0.0), (0, -1, 0), "North Acoustic Gallery observation desk"),
        ("Anchor_Prop_SecurityDesk_03", (-31.0, +19.5, 0.0), (0, -1, 0), "Medical Infirmary reception desk"),
        ("Anchor_Prop_SecurityDesk_04", (+5.5, -24.5, 0.0), (0, +1, 0), "South Archive comms terminal desk"),
        # --- Anechoic Dishes (2) ---
        ("Anchor_Prop_AnechoicDish_01", (-2.0, +10.0, 0.025), (+1, 0, 0), "Anechoic Lab aimed at Containment"),
        ("Anchor_Prop_AnechoicDish_02", (0.0, +25.5, 0.025), (0, -1, 0), "North Acoustic Gallery central array"),
        # --- Handheld Sonar pickup (1) ---
        ("Anchor_Prop_HandheldSonar_01", (-8.4, -10.8, 0.85), (0, +1, 0), "Security Desk sonar pickup"),
        # --- Containment Pods (7 intact + 2 broken) ---
        ("Anchor_Prop_ContainmentPod_01", (+10.5, +13.0, 0.0), (0, -1, 0), "Containment Bay intact pod 1"),
        ("Anchor_Prop_ContainmentPod_02", (+17.5, +13.0, 0.0), (0, -1, 0), "Containment Bay intact pod 2"),
        ("Anchor_Prop_ContainmentPod_03", (+17.5, +7.2, 0.0), (-1, 0, 0), "Containment Bay intact pod 3"),
        ("Anchor_Prop_ContainmentPod_04", (-19.6, +26.8, 0.0), (0, -1, 0), "Cryo Cold Storage pod 1"),
        ("Anchor_Prop_ContainmentPod_05", (-16.8, +26.8, 0.0), (0, -1, 0), "Cryo Cold Storage pod 2"),
        ("Anchor_Prop_ContainmentPod_06", (-14.0, +26.8, 0.0), (0, -1, 0), "Cryo Cold Storage pod 3"),
        ("Anchor_Prop_ContainmentPod_07", (-11.6, +26.8, 0.0), (0, -1, 0), "Cryo Cold Storage pod 4"),
        ("Anchor_Prop_ContainmentPod_Broken_01", (+14.0, +12.0, 0.0), (0, -1, 0), "Containment Bay shattered monster pod"),
        ("Anchor_Prop_ContainmentPod_Broken_02", (-23.2, +26.8, 0.0), (0, -1, 0), "Cryo Cold Storage breached morgue pod"),
        # --- Server Racks (16: 6 Server Archive + 10 South Archive & Comms Bunker) ---
        ("Anchor_Prop_ServerRack_01", (+15.9, -5.6, 0.0), (-1, 0, 0), "Server Archive row A"),
        ("Anchor_Prop_ServerRack_02", (+15.9, -4.0, 0.0), (-1, 0, 0), "Server Archive row A"),
        ("Anchor_Prop_ServerRack_03", (+15.9, -2.4, 0.0), (-1, 0, 0), "Server Archive row A"),
        ("Anchor_Prop_ServerRack_04", (+19.0, -5.6, 0.0), (-1, 0, 0), "Server Archive row B"),
        ("Anchor_Prop_ServerRack_05", (+19.0, -4.0, 0.0), (-1, 0, 0), "Server Archive row B"),
        ("Anchor_Prop_ServerRack_06", (+19.0, -2.4, 0.0), (-1, 0, 0), "Server Archive row B"),
        ("Anchor_Prop_ServerRack_07", (-9.5, -26.5, 0.0), (0, +1, 0), "South Archive row A1"),
        ("Anchor_Prop_ServerRack_08", (-7.9, -26.5, 0.0), (0, +1, 0), "South Archive row A2"),
        ("Anchor_Prop_ServerRack_09", (-4.2, -26.5, 0.0), (0, +1, 0), "South Archive row B1"),
        ("Anchor_Prop_ServerRack_10", (-2.6, -26.5, 0.0), (0, +1, 0), "South Archive row B2"),
        ("Anchor_Prop_ServerRack_11", (-1.0, -26.5, 0.0), (0, +1, 0), "South Archive row B3"),
        ("Anchor_Prop_ServerRack_12", (+3.2, -26.5, 0.0), (0, +1, 0), "South Archive row C1"),
        ("Anchor_Prop_ServerRack_13", (+4.8, -26.5, 0.0), (0, +1, 0), "South Archive row C2"),
        ("Anchor_Prop_ServerRack_14", (+6.4, -26.5, 0.0), (0, +1, 0), "South Archive row C3"),
        ("Anchor_Prop_ServerRack_15", (+10.8, -26.5, 0.0), (0, +1, 0), "South Archive row D1"),
        ("Anchor_Prop_ServerRack_16", (+12.4, -26.5, 0.0), (0, +1, 0), "South Archive row D2"),
        # --- Lab Benches (10: 3 Anechoic + 3 Cryo + 4 Medical Infirmary) ---
        ("Anchor_Prop_LabBench_01", (-6.8, +14.9, 0.0), (0, -1, 0), "Anechoic Lab NW"),
        ("Anchor_Prop_LabBench_02", (-0.8, +14.9, 0.0), (0, -1, 0), "Anechoic Lab N-center"),
        ("Anchor_Prop_LabBench_03", (+1.8, +5.1, 0.0), (0, +1, 0), "Anechoic Lab SE"),
        ("Anchor_Prop_LabBench_04", (-28.5, +27.5, 0.0), (0, -1, 0), "Cryo Cold Storage autopsy bench 1"),
        ("Anchor_Prop_LabBench_05", (-32.2, +27.5, 0.0), (0, -1, 0), "Cryo Cold Storage autopsy bench 2"),
        ("Anchor_Prop_LabBench_06", (-34.8, +23.2, 0.0), (0, +1, 0), "Cryo Cold Storage prep bench"),
        ("Anchor_Prop_LabBench_07", (-35.2, +14.5, 0.0), (+1, 0, 0), "Medical Infirmary exam table 1"),
        ("Anchor_Prop_LabBench_08", (-35.2, +10.0, 0.0), (+1, 0, 0), "Medical Infirmary exam table 2"),
        ("Anchor_Prop_LabBench_09", (-35.2, +6.2, 0.0), (+1, 0, 0), "Medical Infirmary autopsy bench"),
        ("Anchor_Prop_LabBench_10", (-29.2, +11.2, 0.0), (-1, 0, 0), "Medical Infirmary instrument bench"),
        # --- Boiler Tanks (6: 2 Flooded Tunnel + 4 Deep Flooded Pump Sump) ---
        ("Anchor_Prop_BoilerTank_01", (+9.2, -13.7, 0.0), (0, +1, 0), "Flooded Tunnel boiler 1"),
        ("Anchor_Prop_BoilerTank_02", (+13.8, -13.7, 0.0), (0, +1, 0), "Flooded Tunnel boiler 2"),
        ("Anchor_Prop_BoilerTank_03", (+29.8, -8.0, 0.0), (+1, 0, 0), "Deep Flooded Sump pump boiler 1"),
        ("Anchor_Prop_BoilerTank_04", (+29.8, -4.0, 0.0), (+1, 0, 0), "Deep Flooded Sump pump boiler 2"),
        ("Anchor_Prop_BoilerTank_05", (+29.8, +5.0, 0.0), (+1, 0, 0), "Deep Flooded Sump pump boiler 3"),
        ("Anchor_Prop_BoilerTank_06", (+29.8, +9.0, 0.0), (+1, 0, 0), "Deep Flooded Sump pump boiler 4"),
        # --- Supply Crates (26) ---
        ("Anchor_Prop_SupplyCrate_01", (-18.6, -14.8, 0.0), (0, +1, 0), "Lift Lobby SW corner"),
        ("Anchor_Prop_SupplyCrate_02", (-10.6, -9.2, 0.0), (+1, 0, 0), "Security Checkpoint cover"),
        ("Anchor_Prop_SupplyCrate_03", (-2.6, -8.8, 0.0), (+1, 0, 0), "Central Atrium west cover"),
        ("Anchor_Prop_SupplyCrate_04", (+2.6, -8.8, 0.0), (-1, 0, 0), "Central Atrium east cover"),
        ("Anchor_Prop_SupplyCrate_05", (-18.6, +3.3, 0.0), (+1, 0, 0), "Generator Room SW"),
        ("Anchor_Prop_SupplyCrate_06", (-7.6, +6.6, 0.0), (+1, 0, 0), "Anechoic Lab SW cover"),
        ("Anchor_Prop_SupplyCrate_07", (+9.6, +6.2, 0.0), (+1, 0, 0), "Containment Bay SW"),
        ("Anchor_Prop_SupplyCrate_08", (+13.2, +0.9, 0.0), (0, -1, 0), "Server Archive NW"),
        ("Anchor_Prop_SupplyCrate_09", (-34.8, -26.8, 0.0), (+1, 0, 0), "West Cargo Dock SW stack 1"),
        ("Anchor_Prop_SupplyCrate_10", (-33.5, -26.8, 0.0), (+1, 0, 0), "West Cargo Dock SW stack 2"),
        ("Anchor_Prop_SupplyCrate_11", (-29.2, -21.2, 0.0), (0, -1, 0), "West Cargo Dock N stack 1"),
        ("Anchor_Prop_SupplyCrate_12", (-27.8, -21.2, 0.0), (0, -1, 0), "West Cargo Dock N stack 2"),
        ("Anchor_Prop_SupplyCrate_13", (-21.0, -26.8, 0.0), (0, +1, 0), "West Cargo Dock SE stack"),
        ("Anchor_Prop_SupplyCrate_14", (-14.2, -26.8, 0.0), (0, +1, 0), "West Cargo Dock east stack"),
        ("Anchor_Prop_SupplyCrate_15", (-35.4, -15.6, 0.0), (+1, 0, 0), "Crew Barracks SW"),
        ("Anchor_Prop_SupplyCrate_16", (-35.4, -14.2, 0.0), (+1, 0, 0), "Crew Barracks SW"),
        ("Anchor_Prop_SupplyCrate_17", (-35.4, +1.8, 0.0), (+1, 0, 0), "Crew Barracks NW"),
        ("Anchor_Prop_SupplyCrate_18", (-28.8, -9.8, 0.0), (-1, 0, 0), "Crew Barracks footlocker crate"),
        ("Anchor_Prop_SupplyCrate_19", (-28.8, -4.5, 0.0), (-1, 0, 0), "Crew Barracks footlocker crate"),
        ("Anchor_Prop_SupplyCrate_20", (-17.5, +23.2, 0.0), (0, +1, 0), "Cryo Cold Storage supply"),
        ("Anchor_Prop_SupplyCrate_21", (+13.2, +23.2, 0.0), (0, +1, 0), "Auxiliary Substation SW"),
        ("Anchor_Prop_SupplyCrate_22", (+34.8, +26.8, 0.0), (-1, 0, 0), "Auxiliary Substation NE"),
        ("Anchor_Prop_SupplyCrate_23", (+16.8, -26.8, 0.0), (0, +1, 0), "South Escape Conduit SW"),
        ("Anchor_Prop_SupplyCrate_24", (+29.5, -26.8, 0.0), (0, +1, 0), "South Escape Conduit SE"),
        ("Anchor_Prop_SupplyCrate_25", (+35.2, -21.2, 0.0), (-1, 0, 0), "South Escape Conduit NE"),
        ("Anchor_Prop_SupplyCrate_26", (+7.2, +27.5, 0.0), (0, -1, 0), "North Acoustic Gallery NE"),
        # --- Steel Barrels (28) ---
        ("Anchor_Prop_SteelBarrel_01", (-18.8, +11.6, 0.0), (+1, 0, 0), "Generator NW"),
        ("Anchor_Prop_SteelBarrel_02", (-18.8, +12.3, 0.0), (+1, 0, 0), "Generator NW"),
        ("Anchor_Prop_SteelBarrel_03", (-13.2, -5.8, 0.0), (-1, 0, 0), "West Hall east wall"),
        ("Anchor_Prop_SteelBarrel_04", (-13.2, -5.0, 0.0), (-1, 0, 0), "West Hall east wall"),
        ("Anchor_Prop_SteelBarrel_05", (+6.8, -5.4, 0.0), (-1, 0, 0), "Atrium NE bay"),
        ("Anchor_Prop_SteelBarrel_06", (+18.9, -14.6, BASIN_FLOOR_Z), (-1, 0, 0), "Flooded Tunnel SE submerged"),
        ("Anchor_Prop_SteelBarrel_07", (+18.9, -10.0, BASIN_FLOOR_Z), (-1, 0, 0), "Flooded Tunnel NE submerged"),
        ("Anchor_Prop_SteelBarrel_08", (+18.9, +14.8, 0.0), (-1, 0, 0), "Containment NE corner"),
        ("Anchor_Prop_SteelBarrel_09", (-35.8, -24.2, 0.0), (+1, 0, 0), "West Cargo Dock barrels"),
        ("Anchor_Prop_SteelBarrel_10", (-35.8, -23.4, 0.0), (+1, 0, 0), "West Cargo Dock barrels"),
        ("Anchor_Prop_SteelBarrel_11", (-22.6, -21.0, 0.0), (0, -1, 0), "West Cargo Dock NE"),
        ("Anchor_Prop_SteelBarrel_12", (-21.8, -21.0, 0.0), (0, -1, 0), "West Cargo Dock NE"),
        ("Anchor_Prop_SteelBarrel_13", (+22.9, -15.5, 0.0), (+1, 0, 0), "East Pipeway S"),
        ("Anchor_Prop_SteelBarrel_14", (+22.9, -14.7, 0.0), (+1, 0, 0), "East Pipeway S"),
        ("Anchor_Prop_SteelBarrel_15", (+26.1, -3.2, 0.0), (-1, 0, 0), "East Pipeway mid"),
        ("Anchor_Prop_SteelBarrel_16", (+26.1, -2.4, 0.0), (-1, 0, 0), "East Pipeway mid"),
        ("Anchor_Prop_SteelBarrel_17", (+22.9, +14.5, 0.0), (+1, 0, 0), "East Pipeway N"),
        ("Anchor_Prop_SteelBarrel_18", (+22.9, +15.3, 0.0), (+1, 0, 0), "East Pipeway N"),
        ("Anchor_Prop_SteelBarrel_19", (+28.4, -15.6, SUMP_FLOOR_Z), (+1, 0, 0), "Deep Sump SW submerged"),
        ("Anchor_Prop_SteelBarrel_20", (+28.4, -14.8, SUMP_FLOOR_Z), (+1, 0, 0), "Deep Sump SW submerged"),
        ("Anchor_Prop_SteelBarrel_21", (+35.8, -14.5, SUMP_FLOOR_Z), (-1, 0, 0), "Deep Sump SE submerged"),
        ("Anchor_Prop_SteelBarrel_22", (+35.8, +18.2, SUMP_FLOOR_Z), (-1, 0, 0), "Deep Sump NE submerged"),
        ("Anchor_Prop_SteelBarrel_23", (+29.2, +27.4, 0.0), (0, -1, 0), "Auxiliary Substation N"),
        ("Anchor_Prop_SteelBarrel_24", (+30.0, +27.4, 0.0), (0, -1, 0), "Auxiliary Substation N"),
        ("Anchor_Prop_SteelBarrel_25", (+35.4, +23.4, 0.0), (-1, 0, 0), "Auxiliary Substation SE"),
        ("Anchor_Prop_SteelBarrel_26", (+18.8, -20.0, 0.0), (0, -1, 0), "South Escape Conduit N"),
        ("Anchor_Prop_SteelBarrel_27", (+35.2, -26.8, 0.0), (-1, 0, 0), "South Escape Conduit SE"),
        ("Anchor_Prop_SteelBarrel_28", (-13.5, +19.0, 0.0), (0, +1, 0), "North Decon west maintenance"),
        # --- Emergency Lights (34: 14 Sector A + 20 Sectors B/C1/C2) ---
        ("Anchor_Prop_EmergencyLight_01", (-19.825, -10.0, 2.82), (+1, 0, 0), "Lift Lobby elevator header"),
        ("Anchor_Prop_EmergencyLight_02", (-15.5, -8.175, 2.82), (0, -1, 0), "Lobby -> West Hall door"),
        ("Anchor_Prop_EmergencyLight_03", (-11.825, -12.0, 2.82), (+1, 0, 0), "Security door"),
        ("Anchor_Prop_EmergencyLight_04", (-8.8, -6.175, 2.82), (0, -1, 0), "Security observation window"),
        ("Anchor_Prop_EmergencyLight_05", (+1.5, -4.175, 2.82), (0, -1, 0), "Atrium north doorway"),
        ("Anchor_Prop_EmergencyLight_06", (-11.825, -1.0, 2.82), (+1, 0, 0), "Main Spine west"),
        ("Anchor_Prop_EmergencyLight_07", (-4.0, +1.825, 2.82), (0, -1, 0), "Main Spine center-west"),
        ("Anchor_Prop_EmergencyLight_08", (+4.0, +1.825, 2.82), (0, -1, 0), "Main Spine center-east"),
        ("Anchor_Prop_EmergencyLight_09", (-18.0, +13.825, 2.75), (0, -1, 0), "Above Breaker #1"),
        ("Anchor_Prop_EmergencyLight_10", (+4.0, +15.825, 2.75), (0, -1, 0), "Above Breaker #2"),
        ("Anchor_Prop_EmergencyLight_11", (+14.0, +15.825, 2.82), (0, -1, 0), "Containment Bay north"),
        ("Anchor_Prop_EmergencyLight_12", (+19.825, -3.5, 2.82), (-1, 0, 0), "Server Archive east"),
        ("Anchor_Prop_EmergencyLight_13", (+19.825, -12.5, 2.75), (-1, 0, 0), "Above Breaker #3"),
        ("Anchor_Prop_EmergencyLight_14", (+6.0, -9.175, 2.82), (0, -1, 0), "Flooded Tunnel shortcut"),
        ("Anchor_Prop_EmergencyLight_15", (-16.0, +18.175, 2.82), (0, +1, 0), "North Decon Gen doorway"),
        ("Anchor_Prop_EmergencyLight_16", (-2.0, +18.175, 2.82), (0, +1, 0), "North Decon Anechoic doorway"),
        ("Anchor_Prop_EmergencyLight_17", (+14.0, +18.175, 2.82), (0, +1, 0), "North Decon Containment doorway"),
        ("Anchor_Prop_EmergencyLight_18", (0.0, +21.825, 2.82), (0, -1, 0), "North Decon Gallery doorway"),
        ("Anchor_Prop_EmergencyLight_19", (-24.5, +28.825, 2.82), (0, -1, 0), "Cryo Cold Storage north"),
        ("Anchor_Prop_EmergencyLight_20", (+26.5, +28.825, 2.75), (0, -1, 0), "Above Breaker #4"),
        ("Anchor_Prop_EmergencyLight_21", (+10.175, +25.5, 2.82), (+1, 0, 0), "Substation west entry"),
        ("Anchor_Prop_EmergencyLight_22", (-26.825, -2.0, 2.82), (+1, 0, 0), "West Transit Spine mid"),
        ("Anchor_Prop_EmergencyLight_23", (-26.825, +13.5, 2.82), (+1, 0, 0), "West Transit Spine medical window"),
        ("Anchor_Prop_EmergencyLight_24", (-36.825, +13.5, 2.82), (+1, 0, 0), "Medical Infirmary west"),
        ("Anchor_Prop_EmergencyLight_25", (-36.825, -8.0, 2.82), (+1, 0, 0), "Crew Barracks west"),
        ("Anchor_Prop_EmergencyLight_26", (-24.5, -28.825, 2.82), (0, +1, 0), "West Cargo Dock south"),
        ("Anchor_Prop_EmergencyLight_27", (+22.175, -0.1, 2.82), (+1, 0, 0), "East Pipeway Server entry"),
        ("Anchor_Prop_EmergencyLight_28", (+22.175, +10.0, 2.82), (+1, 0, 0), "East Pipeway Containment entry"),
        ("Anchor_Prop_EmergencyLight_29", (+26.825, 0.0, 2.82), (-1, 0, 0), "East Pipeway Sump center door"),
        ("Anchor_Prop_EmergencyLight_30", (+36.825, +7.0, 2.75), (-1, 0, 0), "Above Breaker #5"),
        ("Anchor_Prop_EmergencyLight_31", (+36.825, -12.0, 2.82), (-1, 0, 0), "Deep Sump SE wall"),
        ("Anchor_Prop_EmergencyLight_32", (+1.0, -18.175, 2.82), (0, -1, 0), "South Archive Atrium entry"),
        ("Anchor_Prop_EmergencyLight_33", (+16.8, -18.175, 2.82), (0, -1, 0), "South Escape Tunnel entry"),
        ("Anchor_Prop_EmergencyLight_34", (+32.0, -18.175, 2.82), (0, -1, 0), "South Escape Sump entry"),
    ]
    for name, pos, face, note in props:
        add_anchor(name, pos, face, "prop", col_anchors, note)


# ---------------------------------------------------------------------------
# Programmatic Connectivity & Doorway Clearance Validation
# ---------------------------------------------------------------------------
def validate_layout():
    room_ids = {r["id"] for r in ROOMS}
    adj = {rid: set() for rid in room_ids}
    for a, b in ROOM_LINKS:
        assert a in room_ids and b in room_ids, f"Unknown room in link {(a, b)}"
        adj[a].add(b)
        adj[b].add(a)

    # BFS from LiftLobby
    visited = set()
    q = deque(["LiftLobby"])
    while q:
        cur = q.popleft()
        if cur in visited:
            continue
        visited.add(cur)
        for nxt in adj[cur]:
            if nxt not in visited:
                q.append(nxt)

    unreachable = sorted(room_ids - visited)
    if unreachable:
        raise RuntimeError(f"Unreachable rooms detected: {unreachable}")

    # Check every doorway / arch meets >= 1.8m wide x >= 2.5m tall
    doors = [d for d in DOORWAY_RECORDS if d['kind'] in ('door', 'arch')]
    narrow = [d for d in doors if d['width'] < 1.8 - 1e-4 or (d['z1'] - d['z0']) < 2.5 - 1e-4]
    if narrow:
        raise RuntimeError(f"Doorways below 1.8x2.5m minimum: {narrow}")

    # Check anchor counts and uniqueness
    names = [a['name'] for a in ANCHOR_RECORDS]
    dups = [k for k, v in Counter(names).items() if v > 1]
    if dups:
        raise RuntimeError(f"Duplicate anchor names: {dups}")

    cats = Counter(a['category'] for a in ANCHOR_RECORDS)
    print(f"[Validate] PASS: {len(ROOMS)}/{len(ROOMS)} rooms reachable from LiftLobby.")
    print(f"[Validate] PASS: {len(doors)} doors/arches all >= 1.8m wide x 2.5m tall (min width={min(d['width'] for d in doors):.2f}m, min height={min(d['z1']-d['z0'] for d in doors):.2f}m).")
    print(f"[Validate] PASS: {len(ANCHOR_RECORDS)} unique anchors -> {dict(sorted(cats.items()))}")

    # Double-check collider clearance inside EVERY door/arch opening center!
    col_coll = bpy.data.collections["FloorB4_Colliders"]
    coll_obj = list(col_coll.objects)[0]
    deps = bpy.context.evaluated_depsgraph_get()
    coll_ev = coll_obj.evaluated_get(deps)
    # Cast short rays through each doorway at player chest height (Z=1.25) and monster head (Z=2.25)
    blocked = []
    for d in doors:
        cx, cy, _ = d['center']
        axis = d['axis']
        for z_test in (1.1, 2.2):
            if axis == 'X':
                origin = Vector((cx, cy - 0.60, z_test))
                direction = Vector((0.0, 1.0, 0.0))
            else:
                origin = Vector((cx - 0.60, cy, z_test))
                direction = Vector((1.0, 0.0, 0.0))
            hit, loc, norm, idx = coll_ev.ray_cast(origin, direction, distance=1.20)
            if hit:
                blocked.append((d['name'], z_test, [round(loc.x, 2), round(loc.y, 2), round(loc.z, 2)]))
    if blocked:
        raise RuntimeError(f"BLOCKED doorways detected in colliders: {blocked}")
    print(f"[Validate] PASS: All {len(doors)} doorway centers unobstructed in FloorB4_Colliders raycast at Z=1.1m & Z=2.2m!")


# ---------------------------------------------------------------------------
# MapLayoutSpec.json Export
# ---------------------------------------------------------------------------
def export_layout_spec(water_defs):
    acoustic_zones = []
    for wz_name, x0, x1, y0, y1, z in water_defs:
        acoustic_zones.append({
            "name": wz_name,
            "surface": "Water",
            "bounds_xy": [x0, x1, y0, y1],
            "z": z,
        })
    acoustic_zones.extend([
        {"name": "GrateZone_Spine_S", "surface": "Grate", "bounds_xy": [-11.5, 11.5, -3.4, -2.8], "z": 0.0},
        {"name": "GrateZone_Spine_N", "surface": "Grate", "bounds_xy": [-11.5, 11.5, 0.8, 1.4], "z": 0.0},
        {"name": "GrateZone_NorthDecon_S", "surface": "Grate", "bounds_xy": [-21.5, 21.5, 18.45, 19.05], "z": 0.0},
        {"name": "GrateZone_NorthDecon_N", "surface": "Grate", "bounds_xy": [-21.5, 21.5, 20.95, 21.55], "z": 0.0},
        {"name": "GrateZone_TunnelCatwalk", "surface": "Grate", "bounds_xy": [5.2, 19.82, -11.9, -10.5], "z": 0.025},
        {"name": "GrateZone_SumpCatwalk", "surface": "Grate", "bounds_xy": [33.4, 35.0, -16.0, 20.0], "z": 0.025},
        {"name": "GrateZone_EastPipewayWalk", "surface": "Grate", "bounds_xy": [23.6, 25.4, -17.6, 21.6], "z": 0.014},
        {"name": "AnechoicChamber", "surface": "AcousticDamp", "bounds_xy": [-10.0, 6.0, 4.0, 16.0], "z": 0.0},
        {"name": "NorthAcousticGallery", "surface": "AcousticDamp", "bounds_xy": [-10.0, 10.0, 22.0, 29.0], "z": 0.0},
    ])

    cats = dict(sorted(Counter(a['category'] for a in ANCHOR_RECORDS).items()))
    spec = {
        "project": "EchoOfFloor",
        "floor": "B4",
        "footprint_blender": {
            "x": [MAP_X_MIN, MAP_X_MAX],
            "y": [MAP_Y_MIN, MAP_Y_MAX],
            "z": [SLAB_BOT_Z, CEIL_Z],
            "width_m": MAP_X_MAX - MAP_X_MIN,
            "depth_m": MAP_Y_MAX - MAP_Y_MIN,
            "area_m2": (MAP_X_MAX - MAP_X_MIN) * (MAP_Y_MAX - MAP_Y_MIN),
        },
        "room_count": len(ROOMS),
        "anchor_count": len(ANCHOR_RECORDS),
        "anchor_counts_by_category": cats,
        "wall_thickness": WALL_T,
        "doorway_default": {"width": DOOR_W, "height": DOOR_H},
        "axis_convention": {
            "blender": "Right-handed Z-up; anchor local -Y is semantic forward/facing.",
            "fbx_export": "axis_forward='-Z', axis_up='Y', bake_space_transform=True",
            "unity_note": "Embedded Empty anchors preserve exact facing directly upon Unity FBX import."
        },
        "rooms": ROOMS,
        "room_links": ROOM_LINKS,
        "openings": DOORWAY_RECORDS,
        "acoustic_zones": acoustic_zones,
        "anchors": ANCHOR_RECORDS,
        "prop_anchor_summary": sorted([a['name'] for a in ANCHOR_RECORDS if a['category'] in ('prop', 'breaker', 'locker', 'elevator')]),
    }
    with open(SPEC_OUT, 'w', encoding='utf-8') as f:
        json.dump(spec, f, indent=2, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Export Utilities
# ---------------------------------------------------------------------------
def select_collection_objects(cols):
    bpy.ops.object.select_all(action='DESELECT')
    count = 0
    for c in cols:
        for obj in c.objects:
            if obj.type in ('MESH', 'EMPTY'):
                obj.hide_viewport = False
                obj.select_set(True)
                count += 1
    return count


def export_fbx_selection(filepath, obj_types={'MESH', 'EMPTY'}):
    bpy.ops.export_scene.fbx(
        filepath=filepath,
        use_selection=True,
        global_scale=1.0,
        apply_scale_options='FBX_SCALE_ALL',
        axis_forward='-Z',
        axis_up='Y',
        bake_space_transform=True,
        object_types=obj_types,
        mesh_smooth_type='FACE',
        use_mesh_modifiers=True,
    )


def calc_stats(cols):
    total_tris = 0
    total_verts = 0
    empty_count = 0
    min_v = Vector((1e9, 1e9, 1e9))
    max_v = Vector((-1e9, -1e9, -1e9))
    for c in cols:
        for obj in c.objects:
            if obj.type == 'EMPTY':
                empty_count += 1
            elif obj.type == 'MESH':
                deps = bpy.context.evaluated_depsgraph_get()
                ev = obj.evaluated_get(deps)
                me = ev.to_mesh()
                me.calc_loop_triangles()
                total_tris += len(me.loop_triangles)
                total_verts += len(me.vertices)
                for corner in obj.bound_box:
                    wc = obj.matrix_world @ Vector(corner)
                    min_v.x = min(min_v.x, wc.x)
                    min_v.y = min(min_v.y, wc.y)
                    min_v.z = min(min_v.z, wc.z)
                    max_v.x = max(max_v.x, wc.x)
                    max_v.y = max(max_v.y, wc.y)
                    max_v.z = max(max_v.z, wc.z)
                ev.to_mesh_clear()
    return total_tris, total_verts, empty_count, min_v, max_v


# ---------------------------------------------------------------------------
# Dramatic Verification Rendering
# ---------------------------------------------------------------------------
def configure_render_engine(scene):
    use_cycles = ('--cycles' in sys.argv)
    if not use_cycles:
        try:
            scene.render.engine = 'BLENDER_EEVEE'
            if hasattr(scene.eevee, "taa_render_samples"):
                scene.eevee.taa_render_samples = 24
            if hasattr(scene.eevee, "use_raytracing"):
                scene.eevee.use_raytracing = False
            print("[Render] Using BLENDER_EEVEE (24 samples)", flush=True)
        except Exception as e:
            print(f"[Render] BLENDER_EEVEE unavailable ({e}), falling back to CYCLES CPU", flush=True)
            use_cycles = True
    if use_cycles:
        scene.render.engine = 'CYCLES'
        scene.cycles.device = 'CPU'
        scene.cycles.samples = 16
        scene.cycles.use_adaptive_sampling = True
        scene.cycles.adaptive_threshold = 0.06
        scene.cycles.use_denoising = True
        if hasattr(scene.cycles, "denoiser"):
            try:
                scene.cycles.denoiser = 'OPENIMAGEDENOISE'
            except Exception:
                pass
        if hasattr(scene.cycles, "denoising_input_passes"):
            scene.cycles.denoising_input_passes = 'RGB_ALBEDO_NORMAL'
        scene.cycles.max_bounces = 4
        scene.cycles.diffuse_bounces = 2
        scene.cycles.glossy_bounces = 2
        scene.cycles.transmission_bounces = 2
        scene.cycles.transparent_max_bounces = 2
        scene.cycles.sample_clamp_indirect = 6.0
        scene.cycles.use_auto_tile = False
        scene.render.use_persistent_data = True
        print("[Render] Using CYCLES CPU (16 adaptive samples, OIDN denoised)", flush=True)

    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.view_settings.view_transform = 'AgX' if 'AgX' in [i.identifier for i in scene.view_settings.bl_rna.properties['view_transform'].enum_items] else 'Filmic'
    scene.view_settings.exposure = 0.35


def add_light(name, ltype, loc, rot_deg, energy, color, size=2.0, spot_deg=65, spec=0.22, col=None):
    ld = bpy.data.lights.new(name=name, type=ltype)
    ld.energy = energy
    ld.color = color
    if hasattr(ld, "specular_factor"):
        ld.specular_factor = spec
    if ltype == 'AREA':
        ld.size = size
    elif ltype == 'POINT':
        ld.shadow_soft_size = size
    elif ltype == 'SPOT':
        ld.spot_size = math.radians(spot_deg)
        ld.spot_blend = 0.45
        ld.shadow_soft_size = size
    obj = bpy.data.objects.new(name, ld)
    obj.location = Vector(loc)
    obj.rotation_euler = Euler([math.radians(a) for a in rot_deg], 'XYZ')
    col.objects.link(obj)
    return obj


def make_camera(name, loc, target, lens=24.0, ortho_scale=None, col=None):
    cd = bpy.data.cameras.new(name)
    if ortho_scale is not None:
        cd.type = 'ORTHO'
        cd.ortho_scale = ortho_scale
    else:
        cd.type = 'PERSP'
        cd.lens = lens
    cd.clip_start = 0.05
    cd.clip_end = 250.0
    obj = bpy.data.objects.new(name, cd)
    obj.location = Vector(loc)
    direction = Vector(target) - Vector(loc)
    obj.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
    col.objects.link(obj)
    return obj


def save_render(scene, cam, filename):
    t0 = time.time()
    scene.camera = cam
    path_proj = os.path.join(RENDER_DIR, filename)
    path_art = os.path.join(ARTIFACT_DIR, filename)
    scene.render.filepath = path_proj
    print(f"[Render] Rendering {filename} ...", flush=True)
    bpy.ops.render.render(write_still=True)
    shutil.copy2(path_proj, path_art)
    print(f"[Render] Saved {path_proj} ({time.time() - t0:.1f}s)", flush=True)


def render_verification_shots(col_ceil, col_anchors):
    scene = bpy.context.scene
    configure_render_engine(scene)

    world = bpy.data.worlds.new("B4_World")
    scene.world = world
    if not world.node_tree:
        world.use_nodes = True
    bg = next(n for n in world.node_tree.nodes if n.type == 'BACKGROUND')
    bg.inputs['Color'].default_value = (0.012, 0.016, 0.024, 1.0)
    bg.inputs['Strength'].default_value = 0.45

    col_render = get_collection("Render_Rig")
    col_anchors.hide_render = True

    # ---- Shot 1: Top-down Full 78m x 62m Layout Overview (ceiling hidden) ----
    col_ceil.hide_render = True
    lights_cut = [
        add_light("Cut_Sun", 'SUN', (0, 0, 35), (32, -18, 28), 2.8, (0.80, 0.88, 1.0), spec=0.10, col=col_render),
        # Sector A core accents
        add_light("Cut_Spine", 'AREA', (0, -1, 7.5), (0, 0, 0), 1800, (0.72, 0.86, 1.0), size=14.0, spec=0.03, col=col_render),
        add_light("Cut_Anechoic", 'AREA', (-2, 10, 6.5), (0, 0, 0), 1500, (0.35, 0.88, 1.0), size=8.0, spec=0.03, col=col_render),
        add_light("Cut_Contain", 'AREA', (14, 10.5, 6.5), (0, 0, 0), 1600, (1.0, 0.28, 0.22), size=7.5, spec=0.03, col=col_render),
        add_light("Cut_Gen", 'AREA', (-16, 8, 6.5), (0, 0, 0), 1300, (1.0, 0.65, 0.30), size=6.0, spec=0.03, col=col_render),
        add_light("Cut_Server", 'AREA', (16, -3, 6.5), (0, 0, 0), 1100, (0.32, 0.65, 1.0), size=6.0, spec=0.03, col=col_render),
        add_light("Cut_Tunnel", 'AREA', (12, -12.5, 6.0), (0, 0, 0), 1400, (0.95, 0.62, 0.28), size=7.0, spec=0.03, col=col_render),
        # Sector B North Wing accents
        add_light("Cut_NorthDecon", 'AREA', (0, 20, 7.0), (0, 0, 0), 2200, (0.76, 0.90, 1.0), size=20.0, spec=0.03, col=col_render),
        add_light("Cut_Cryo", 'AREA', (-23, 25.5, 7.0), (0, 0, 0), 1800, (0.45, 0.85, 1.0), size=14.0, spec=0.03, col=col_render),
        add_light("Cut_Gallery", 'AREA', (0, 25.5, 7.0), (0, 0, 0), 1600, (0.42, 0.82, 1.0), size=12.0, spec=0.03, col=col_render),
        add_light("Cut_Substation", 'AREA', (23, 25.5, 7.0), (0, 0, 0), 1900, (1.0, 0.68, 0.28), size=14.0, spec=0.03, col=col_render),
        # Sector C1 West Wing accents
        add_light("Cut_WestSpine", 'AREA', (-24.5, 2, 7.5), (0, 0, 0), 1800, (0.78, 0.88, 1.0), size=16.0, spec=0.03, col=col_render),
        add_light("Cut_Medical", 'AREA', (-32, 13, 7.0), (0, 0, 0), 1700, (0.85, 0.96, 0.92), size=10.0, spec=0.03, col=col_render),
        add_light("Cut_Barracks", 'AREA', (-32, -7, 7.0), (0, 0, 0), 1500, (0.95, 0.82, 0.62), size=11.0, spec=0.03, col=col_render),
        add_light("Cut_CargoDock", 'AREA', (-25, -23.5, 7.5), (0, 0, 0), 2200, (0.95, 0.72, 0.42), size=14.0, spec=0.03, col=col_render),
        # Sector C2 East & South accents
        add_light("Cut_EastPipe", 'AREA', (24.5, 2, 7.5), (0, 0, 0), 1800, (1.0, 0.56, 0.26), size=16.0, spec=0.03, col=col_render),
        add_light("Cut_DeepSump", 'AREA', (32, 2, 7.5), (0, 0, 0), 2400, (0.28, 0.78, 0.92), size=20.0, spec=0.03, col=col_render),
        add_light("Cut_SouthArchive", 'AREA', (1, -23.5, 7.5), (0, 0, 0), 2100, (0.35, 0.68, 1.0), size=14.0, spec=0.03, col=col_render),
        add_light("Cut_Escape", 'AREA', (25, -23.5, 7.5), (0, 0, 0), 2000, (1.0, 0.36, 0.24), size=14.0, spec=0.03, col=col_render),
    ]
    cam_cut = make_camera("Cam_Cutaway", (0.0, 0.0, 72.0), (0.0, 0.0, 0.0), ortho_scale=118.0, col=col_render)
    save_render(scene, cam_cut, "map_floorplan_cutaway.png")
    for l in lights_cut:
        bpy.data.objects.remove(l, do_unlink=True)

    # ---- Shot 2: Sector B Expansion Corridor (44m North Decontamination Airlock Corridor) ----
    col_ceil.hide_render = False
    lights_corr = [
        add_light("NC_Cyan1", 'POINT', (-16.0, +20.0, 2.85), (0, 0, 0), 210, (0.32, 0.88, 1.0), size=0.45, spec=0.09, col=col_render),
        add_light("NC_Warm1", 'POINT', (-7.5, +20.0, 2.85), (0, 0, 0), 220, (1.0, 0.64, 0.28), size=0.50, spec=0.10, col=col_render),
        add_light("NC_Cyan2", 'POINT', (+1.5, +20.0, 2.85), (0, 0, 0), 240, (0.30, 0.86, 1.0), size=0.50, spec=0.09, col=col_render),
        add_light("NC_Red1", 'POINT', (+11.5, +20.0, 2.85), (0, 0, 0), 260, (1.0, 0.26, 0.20), size=0.55, spec=0.10, col=col_render),
        add_light("NC_EndGlow", 'POINT', (+20.5, +20.0, 2.30), (0, 0, 0), 340, (1.0, 0.42, 0.18), size=0.65, spec=0.12, col=col_render),
        add_light("NC_GalleryBleed", 'POINT', (0.0, +24.2, 2.2), (0, 0, 0), 220, (0.35, 0.82, 1.0), size=0.6, spec=0.06, col=col_render),
        add_light("NC_LowWet", 'POINT', (-9.0, +19.5, 0.65), (0, 0, 0), 55, (0.32, 0.82, 1.0), size=0.35, spec=0.28, col=col_render),
    ]
    cam_corr = make_camera("Cam_NorthDeconCorridor", (-21.0, +19.85, 1.62), (+14.0, +20.1, 1.48), lens=20.0, col=col_render)
    save_render(scene, cam_corr, "map_expansion_corridor.png")
    for l in lights_corr:
        bpy.data.objects.remove(l, do_unlink=True)

    # ---- Shot 3: Architectural Detail — Deep Flooded Pump Sump & Catwalk Network (Sector C2) ----
    lights_sump = [
        add_light("Sm_KeyCyan", 'POINT', (+33.6, -4.0, 2.85), (0, 0, 0), 280, (0.28, 0.85, 1.0), size=0.55, spec=0.14, col=col_render),
        add_light("Sm_Amber1", 'POINT', (+30.0, +1.5, 2.65), (0, 0, 0), 260, (1.0, 0.60, 0.24), size=0.55, spec=0.12, col=col_render),
        add_light("Sm_BreakerRed", 'POINT', (+35.8, +7.0, 2.45), (0, 0, 0), 310, (1.0, 0.24, 0.18), size=0.45, spec=0.16, col=col_render),
        add_light("Sm_FarCyan", 'POINT', (+33.6, +15.0, 2.85), (0, 0, 0), 280, (0.30, 0.80, 1.0), size=0.60, spec=0.12, col=col_render),
        add_light("Sm_PipeGlow", 'POINT', (+26.0, +4.0, 2.10), (0, 0, 0), 190, (1.0, 0.46, 0.20), size=0.50, spec=0.10, col=col_render),
        add_light("Sm_WaterRim", 'POINT', (+31.5, -1.5, 0.55), (0, 0, 0), 80, (0.25, 0.88, 1.0), size=0.40, spec=0.35, col=col_render),
    ]
    cam_sump = make_camera("Cam_DeepFloodedSump", (+34.4, -14.2, 1.72), (+31.2, +9.0, 1.15), lens=20.0, col=col_render)
    save_render(scene, cam_sump, "map_detail_sump.png")
    for l in lights_sump:
        bpy.data.objects.remove(l, do_unlink=True)

    col_ceil.hide_render = False
    col_anchors.hide_render = False


# ---------------------------------------------------------------------------
# Main Build Pipeline
# ---------------------------------------------------------------------------
def main():
    if '--render-only' in sys.argv:
        print("=== Echo of Floor — Render Only from saved .blend ===", flush=True)
        bpy.ops.wm.open_mainfile(filepath=BLEND_OUT)
        col_ceil = bpy.data.collections["Ceiling_System"]
        col_anchors = bpy.data.collections["FloorB4_Anchors"]
        col_coll = bpy.data.collections["FloorB4_Colliders"]
        col_water = bpy.data.collections["FloorB4_WaterZones"]
        col_coll.hide_render = True
        col_water.hide_render = True
        col_coll.hide_viewport = True
        col_water.hide_viewport = True
        render_verification_shots(col_ceil, col_anchors)
        print("=== Render Only Complete ===", flush=True)
        return

    print("=== Echo of Floor — Building Expanded Floor B4 Map (78m x 62m, 22 rooms) ===", flush=True)
    clear_scene()

    col_arch = get_collection("FloorB4_Architecture")
    col_ceil = get_collection("Ceiling_System")
    col_anchors = get_collection("FloorB4_Anchors")
    col_coll = get_collection("FloorB4_Colliders")
    col_water = get_collection("FloorB4_WaterZones")

    mats = build_materials()
    build_wall_specs()

    bm_coll = build_walls_and_openings(mats, col_arch, col_coll)
    water_defs = build_floors_and_water(mats, col_arch, col_coll, col_water, bm_coll)
    build_ceiling_and_mep(mats, col_ceil, col_coll, bm_coll)
    build_anechoic_foam(mats, col_arch)

    finalize_bmesh(bm_coll, "FloorB4_Colliders_Mesh", mats['metal'], col_coll, uv_scale=0.5)
    build_anchors(col_anchors)

    # Validate connectivity, doorway clearance, anchor uniqueness & collider raycasts!
    validate_layout()

    # Stats check before export
    arch_tris, arch_verts, n_anchors, min_v, max_v = calc_stats([col_arch, col_ceil, col_anchors])
    coll_tris, coll_verts, _, _, _ = calc_stats([col_coll])
    wz_tris, wz_verts, _, _, _ = calc_stats([col_water])
    print(f"[Stats] Architecture+Ceiling: {arch_tris:,} tris, {arch_verts:,} verts, {n_anchors} anchors")
    print(f"[Stats] Footprint: {max_v.x - min_v.x:.2f}m x {max_v.y - min_v.y:.2f}m ({(max_v.x - min_v.x)*(max_v.y - min_v.y):.0f} m²)")
    print(f"[Stats] Bounding Box: min=({min_v.x:.2f}, {min_v.y:.2f}, {min_v.z:.2f}) max=({max_v.x:.2f}, {max_v.y:.2f}, {max_v.z:.2f})")
    print(f"[Stats] Colliders: {coll_tris:,} tris, {coll_verts:,} verts")
    print(f"[Stats] WaterZones: {wz_tris:,} tris, {wz_verts:,} verts ({len(water_defs)} zones)")

    # Export FBX files BEFORE creating temporary render rig
    n_sel = select_collection_objects([col_arch, col_ceil, col_anchors])
    export_fbx_selection(FBX_ARCH_OUT, obj_types={'MESH', 'EMPTY'})
    print(f"[Export] {FBX_ARCH_OUT} ({n_sel} objects, {os.path.getsize(FBX_ARCH_OUT):,} bytes)")

    n_sel = select_collection_objects([col_coll])
    export_fbx_selection(FBX_COLL_OUT, obj_types={'MESH'})
    print(f"[Export] {FBX_COLL_OUT} ({n_sel} objects, {os.path.getsize(FBX_COLL_OUT):,} bytes)")

    n_sel = select_collection_objects([col_water])
    export_fbx_selection(FBX_WATER_OUT, obj_types={'MESH'})
    print(f"[Export] {FBX_WATER_OUT} ({n_sel} objects, {os.path.getsize(FBX_WATER_OUT):,} bytes)")

    export_layout_spec(water_defs)
    print(f"[Export] {SPEC_OUT} ({os.path.getsize(SPEC_OUT):,} bytes)")

    bpy.ops.wm.save_as_mainfile(filepath=BLEND_OUT)
    print(f"[Save] {BLEND_OUT} ({os.path.getsize(BLEND_OUT):,} bytes)", flush=True)

    col_coll.hide_render = True
    col_water.hide_render = True
    col_coll.hide_viewport = True
    col_water.hide_viewport = True

    render_verification_shots(col_ceil, col_anchors)
    print("=== Floor B4 Map Build Complete ===", flush=True)


if __name__ == "__main__":
    main()
