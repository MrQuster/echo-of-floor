"""
Echo of Floor («Эхо Этажа») — Floor B4 Architectural Map Builder
Blender 5.3.1 headless generator for NIИ «Резонанс» Acoustics & Containment Wing.

Outputs:
  - /home/honey/EchoOfFloor/Blender/EchoOfFloor_Map.blend
  - /home/honey/EchoOfFloor/Assets/Models/Map/FloorB4_Architecture.fbx
  - /home/honey/EchoOfFloor/Assets/Models/Map/FloorB4_Colliders.fbx
  - /home/honey/EchoOfFloor/Assets/Models/Map/FloorB4_WaterZones.fbx
  - /home/honey/EchoOfFloor/Assets/Data/MapLayoutSpec.json
  - 3 renders in /home/honey/EchoOfFloor/Renders/ and worker artifact dir.

Axis / Facing Convention:
  - Blender world: Right-handed Z-up (X: West->East, Y: South->North, Z: Up).
  - Floor footprint: X in [-22, +22], Y in [-18, +18], Z floor=0.0, ceiling=3.6, beams=3.2.
  - Anchor Empty local -Y points in the anchor's semantic `facing` direction.
    With Unity FBX export (axis_forward='-Z', axis_up='Y', bake_space_transform=True),
    Blender local -Y becomes Unity local +Z (forward).
"""

import os
import sys
import json
import math
import shutil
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
ARTIFACT_DIR = "/home/honey/.gemini/antigravity/brain/a46d4e91-d3df-48d5-976c-29f896cba6f9"

for d in (os.path.dirname(BLEND_OUT), os.path.dirname(FBX_ARCH_OUT),
          os.path.dirname(SPEC_OUT), RENDER_DIR, ARTIFACT_DIR):
    os.makedirs(d, exist_ok=True)

# ---------------------------------------------------------------------------
# Global Architectural Constants
# ---------------------------------------------------------------------------
FLOOR_Z = 0.0
CEIL_Z = 3.6
BEAM_BOT_Z = 3.2
WALL_T = 0.35          # Standard thick concrete wall
HALF_T = WALL_T * 0.5  # 0.175m
DOOR_W = 1.80          # Standard doorway width (player + 2.35m monster clearance)
DOOR_H = 2.50          # Standard doorway height
BASIN_FLOOR_Z = -0.18  # Flooded maintenance tunnel recessed concrete floor
BASIN_WATER_Z = -0.04  # Flooded maintenance tunnel water surface
SLAB_BOT_Z = -0.32
LOCKER_HALF_D = 0.375  # Prop_HidingLocker is 0.85W x 0.75D x 2.2H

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

    if smooth:
        mesh.polygons.foreach_set('use_smooth', [True] * len(mesh.polygons))
    else:
        mesh.polygons.foreach_set('use_smooth', [False] * len(mesh.polygons))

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
    """Add an axis-aligned box centered at (cx, cy, cz) with full dimensions (sx, sy, sz)."""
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
    """Create a 4-sided acoustic foam pyramid wedge pointing along normal_axis."""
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
    """Octagonal chamfered concrete column."""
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
    """Add an overhead concrete rib beam with angled corner haunches for dramatic silhouette."""
    ht = thickness * 0.5
    if axis == 'X':
        # Runs along Y from span_a to span_b at X=fixed_coord
        add_box_bounds(bm, fixed_coord - ht, fixed_coord + ht, span_a, span_b, z_top - drop, z_top)
        # Haunches at both ends
        for side, y_edge, inward in ((0, span_a, 1.0), (1, span_b, -1.0)):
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
        for side, x_edge, inward in ((0, span_a, 1.0), (1, span_b, -1.0)):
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
# PBR Material Library
# ---------------------------------------------------------------------------
def get_principled(mat):
    return next(n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')


def make_mat_base(name):
    mat = bpy.data.materials.new(name=name)
    # Blender 5.x compatibility: ensure node tree exists without deprecation noise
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

    # 1. Mat_ConcreteWall — weathered Soviet poured concrete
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

    # 2. Mat_ConcreteFloor — darker damp industrial slab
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

    # 3. Mat_DarkMetal — gunmetal structural trim, doorframes, HVAC
    m, nt, bsdf = make_mat_base("Mat_DarkMetal")
    bsdf.inputs['Base Color'].default_value = (0.10, 0.115, 0.13, 1.0)
    bsdf.inputs['Metallic'].default_value = 0.82
    bsdf.inputs['Roughness'].default_value = 0.42
    mats['metal'] = m

    # 4. Mat_RustyPipe — oxidized industrial pipes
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

    # 5. Mat_AcousticFoam — matte dark slate open-cell wedges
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

    # 6. Mat_Glass — armored security & observation window glass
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

    # 7. Mat_GrateMetal — slotted drainage grates & catwalks
    m, nt, bsdf = make_mat_base("Mat_GrateMetal")
    bsdf.inputs['Base Color'].default_value = (0.17, 0.185, 0.20, 1.0)
    bsdf.inputs['Metallic'].default_value = 0.88
    bsdf.inputs['Roughness'].default_value = 0.38
    mats['grate'] = m

    # 8. Mat_WaterPuddle — dark glossy standing water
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

    # 9. Mat_WarningStripe — industrial hazard chevron stripes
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
# Parametric Wall / Opening Builder (watertight exact subtraction)
# ---------------------------------------------------------------------------
# Each wall definition:
#   axis: 'X' (runs along X at constant Y=pos) or 'Y' (runs along Y at constant X=pos)
#   pos: coordinate along perpendicular axis
#   start, end: interval along wall axis
#   openings: list of dicts:
#       kind: 'door' | 'window' | 'arch' | 'shaft' | 'grate_window'
#       center: coordinate along wall axis
#       width: opening width
#       z0, z1: opening vertical bounds
#       broken: optional bool (adds jagged glass shards for Security window!)
#       trim_sides: optional bool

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
    """Define every single structural wall of Floor B4 (44m x 36m)."""
    WALL_SPECS.clear()
    DOORWAY_RECORDS.clear()

    # ----- Outer Perimeter Envelope (X in [-22,22], Y in [-18,18]) -----
    # Inner rooms fit cleanly inside [-20, +20] x [-16, +16] with perimeter buffer shell
    add_wall("Ext_South", 'X', -16.0, -20.175, +20.175)
    add_wall("Ext_North", 'X', +16.0, -20.175, +20.175)
    add_wall("Ext_West", 'Y', -20.0, -16.175, +16.175, openings=[
        {'name': 'Elevator_Shaft_Recess', 'kind': 'shaft', 'center': -12.0, 'width': 2.8, 'z0': 0.0, 'z1': 2.85, 'note': 'Freight elevator shaft opening'}
    ])
    add_wall("Ext_East", 'Y', +20.0, -16.175, +16.175)

    # Elevator shaft alcove walls (behind X=-20, recessed to X=-21.5)
    add_wall("Shaft_Back", 'Y', -21.5, -13.575, -10.425)
    add_wall("Shaft_South", 'X', -13.4, -21.5, -20.0)
    add_wall("Shaft_North", 'X', -10.6, -21.5, -20.0)

    # Outer structural perimeter framing wall (visual bunker depth X=±22, Y=±18)
    # Kept clean as solid thick exterior backing slabs in floor/perimeter builders.

    # ----- Room 1: Lift Lobby (X: [-20,-12], Y: [-16,-8]) -----
    # North wall separates Lobby from West Access Hall (X: [-20,-12], Y: [-8,+2])
    add_wall("Lobby_N_WestHall_S", 'X', -8.0, -20.0, -12.0, openings=[
        door_op("Door_Lobby_WestHall", -15.5, width=1.9, height=2.55, note="Lobby <-> West Hall")
    ])
    # East wall separates Lobby from Security Checkpoint (X: [-12,-4], Y: [-16,-6])
    add_wall("Lobby_E_Security_W", 'Y', -12.0, -16.0, -8.0, openings=[
        door_op("Door_Lobby_Security", -12.0, width=1.8, height=2.50, note="Lobby <-> Security")
    ])

    # ----- West Access Hall (X: [-20,-12], Y: [-8,+2]) -----
    # East wall separates West Hall from Spine Overlook Alcove (Y: [-8,-4]) & Main Spine (Y: [-4,+2])
    add_wall("WestHall_E_Spine_W", 'Y', -12.0, -8.0, +2.0, openings=[
        door_op("Door_WestHall_Spine", -1.0, width=2.2, height=2.60, note="West Hall <-> Main Spine")
    ])
    # North wall separates West Hall from Generator Room (X: [-20,-12], Y: [+2,+14])
    add_wall("WestHall_N_Gen_S", 'X', +2.0, -20.0, -12.0, openings=[
        door_op("Door_WestHall_Generator", -15.5, width=1.9, height=2.55, note="West Hall <-> Generator")
    ])

    # ----- Room 2: Security Checkpoint (X: [-12,-4], Y: [-16,-6]) -----
    # North wall has Observation Window overlooking Spine Overlook Alcove -> Main Spine!
    add_wall("Security_N_Window", 'X', -6.0, -12.0, -4.0, openings=[
        window_op("Win_Security_Observation", -8.8, width=3.8, z0=1.02, z1=2.45, broken=True,
                  note="Broken armored observation window overlooking Main Spine"),
        door_op("Door_Security_SpineAlcove", -5.3, width=1.8, height=2.50, note="Security <-> Spine Alcove")
    ])
    # East wall separates Security from Central Atrium (X: [-4,+4], Y: [-14,-4])
    add_wall("Security_E_Atrium_W", 'Y', -4.0, -16.0, -4.0, openings=[
        door_op("Door_Security_Atrium", -11.0, width=1.8, height=2.50, note="Security <-> Central Atrium")
    ])

    # ----- Main Spine Corridor (X: [-12,+12], Y: [-4,+2]) -----
    # South wall of Spine (separates Spine from Alcove [-12,-4] and Atrium [-4,+8])
    add_wall("Spine_S_Wall", 'X', -4.0, -12.0, +12.0, openings=[
        arch_op("Arch_Spine_SecurityAlcove", -8.2, width=2.8, height=2.70, note="Spine <-> Security Overlook Alcove"),
        door_op("Door_Spine_Atrium", +1.5, width=2.6, height=2.60, note="Spine <-> Central Atrium double door"),
        window_op("Win_Spine_Atrium", -1.8, width=2.4, z0=1.05, z1=2.35, broken=False,
                  note="Atrium viewing window into Spine"),
        window_op("Win_Spine_AtriumEast", +5.6, width=2.2, z0=1.05, z1=2.35, broken=False,
                  note="Atrium NE bay window into Spine"),
    ])
    # North wall of Spine (leads via airlocks to Anechoic Lab & Containment Bay)
    add_wall("Spine_N_Wall", 'X', +2.0, -12.0, +12.0, openings=[
        door_op("Door_Spine_AnechoicAirlock", -7.0, width=1.8, height=2.50, note="Spine <-> Anechoic Airlock"),
        door_op("Door_Spine_ContainmentAirlock", +10.0, width=1.8, height=2.50, note="Spine <-> Containment Airlock"),
    ])
    # East wall of Spine (separates Spine from Server Archive X:[+12,+20], Y:[-8,+2])
    add_wall("Spine_E_Server_W", 'Y', +12.0, -8.0, +2.0, openings=[
        door_op("Door_Spine_Server", -1.0, width=2.2, height=2.60, note="Spine <-> Server Archive"),
        door_op("Door_EastPass_Server", -6.0, width=1.8, height=2.50, note="East Transition <-> Server Archive"),
    ])

    # ----- Room 3: Central Atrium / Triage (X:[-4,+4], Y:[-14,-4] + NE Bay X:[+4,+8], Y:[-9,-4]) -----
    # Atrium south wall closes Y=-14 from X=-4 to +4 (keeping service pocket south of it)
    add_wall("Atrium_S_Wall", 'X', -14.0, -4.0, +4.0)
    # Wall separating Atrium SE from Flooded Maintenance Tunnel West (X=+4, Y=[-16,-9])
    add_wall("Atrium_E_Tunnel_W", 'Y', +4.0, -16.0, -9.0, openings=[
        window_op("Grate_Atrium_Tunnel", -11.5, width=2.2, z0=0.85, z1=2.25, grate=True,
                  note="Barred steel grate window into Flooded Tunnel")
    ])
    # East wall of Atrium NE Bay separating from East Transition Passage (X:[+8,+12], Y:[-8,-4])
    add_wall("AtriumNE_E_EastPass", 'Y', +8.0, -9.0, -4.0, openings=[
        door_op("Door_Atrium_EastPass", -6.0, width=1.8, height=2.50, note="Atrium NE <-> East Transition Passage")
    ])
    # North wall of Flooded Maintenance Tunnel (separates Tunnel Y:[-16,-9] from Atrium NE bay & Server!)
    add_wall("Tunnel_N_Wall", 'X', -9.0, +4.0, +20.0, openings=[
        door_op("Door_Atrium_TunnelShortcut", +6.0, width=1.9, height=2.55, note="Atrium <-> Flooded Tunnel shortcut"),
        door_op("Door_Server_Tunnel", +16.0, width=1.9, height=2.55, note="Server Archive <-> Flooded Tunnel"),
    ])
    # Server South wall (Y=-8, X:[+12,+20]) — forms 1m acoustic lock with Tunnel_N_Wall
    add_wall("Server_S_Wall", 'X', -8.0, +12.0, +20.0, openings=[
        door_op("Door_Server_SouthLock", +16.0, width=1.9, height=2.55, note="Server south airlock door")
    ])
    # Side walls of the 1m Server<->Tunnel Connector (X=14.6, 17.4)
    add_wall("SrvTun_Conn_W", 'Y', +14.6, -9.0, -8.0)
    add_wall("SrvTun_Conn_E", 'Y', +17.4, -9.0, -8.0)

    # ----- Room 5: Generator Room (X: [-20,-12], Y: [+2,+14]) -----
    add_wall("Gen_N_Wall", 'X', +14.0, -20.0, -12.0)
    add_wall("Gen_E_Wall", 'Y', -12.0, +2.0, +16.0, openings=[
        door_op("Door_Gen_Connector", +10.0, width=1.8, height=2.50, note="Generator <-> Anechoic Connector")
    ])
    # Generator<->Anechoic Connector corridor bounds (X:[-12,-10], Y:[+8,+12])
    add_wall("GenAne_Conn_S", 'X', +8.0, -12.0, -10.0)
    add_wall("GenAne_Conn_N", 'X', +12.0, -12.0, -10.0)

    # ----- Room 6: Anechoic Acoustic Lab (X: [-10,+6], Y: [+4,+16]) -----
    add_wall("Anechoic_W_Wall", 'Y', -10.0, +2.0, +16.0, openings=[
        door_op("Door_Anechoic_Connector", +10.0, width=1.8, height=2.50, note="Anechoic <-> Generator Connector")
    ])
    add_wall("Anechoic_S_Wall", 'X', +4.0, -10.0, +6.0, openings=[
        door_op("Door_Anechoic_Airlock", -7.0, width=1.8, height=2.50, note="Anechoic <-> Spine Airlock")
    ])
    # Anechoic<->Spine Airlock side walls (X=-8.6, -5.4, Y:[+2,+4])
    add_wall("AneAirlock_W", 'Y', -8.6, +2.0, +4.0)
    add_wall("AneAirlock_E", 'Y', -5.4, +2.0, +4.0)
    # East wall of Anechoic Lab — dramatic viewing window + bypass door!
    add_wall("Anechoic_E_Wall", 'Y', +6.0, +4.0, +16.0, openings=[
        window_op("Win_Anechoic_Containment", +9.6, width=4.2, z0=0.85, z1=2.65, broken=False,
                  note="Armored double glass window Anechoic -> Containment"),
        door_op("Door_Anechoic_Bypass", +14.4, width=1.8, height=2.50, note="Anechoic <-> Containment bypass")
    ])
    # Maintenance bypass corridor between Anechoic & Containment (X:[+6,+8], Y:[+12.8,+16.0])
    add_wall("Bypass_S_Wall", 'X', +12.8, +6.0, +8.0)

    # ----- Room 7: Containment Cryo Bay (X: [+8,+20], Y: [+4,+16]) -----
    # West wall matches Anechoic observation window + bypass door!
    add_wall("Contain_W_Wall", 'Y', +8.0, +4.0, +16.0, openings=[
        window_op("Win_Containment_Anechoic", +9.6, width=4.2, z0=0.85, z1=2.65, broken=False,
                  note="Armored double glass window Containment -> Anechoic"),
        door_op("Door_Containment_Bypass", +14.4, width=1.8, height=2.50, note="Containment <-> Anechoic bypass")
    ])
    # South wall of Containment Bay (connects to Spine & Server Airlocks)
    add_wall("Contain_S_Wall", 'X', +4.0, +8.0, +20.0, openings=[
        door_op("Door_Containment_SpineAirlock", +10.0, width=1.8, height=2.50, note="Containment <-> Spine Airlock"),
        door_op("Door_Containment_ServerAirlock", +16.0, width=1.8, height=2.50, note="Containment <-> Server Airlock"),
    ])
    # Spine<->Containment Airlock side walls (X=8.4, 11.6, Y:[+2,+4])
    add_wall("ConAirlock_W", 'Y', +8.4, +2.0, +4.0)
    add_wall("ConAirlock_E", 'Y', +11.6, +2.0, +4.0)

    # ----- Room 8: Server & Telemetry Archive (X: [+12,+20], Y: [-8,+2]) -----
    add_wall("Server_N_Wall", 'X', +2.0, +12.0, +20.0, openings=[
        door_op("Door_Server_ContainAirlock", +16.0, width=1.8, height=2.50, note="Server <-> Containment Airlock")
    ])
    # Server<->Containment Airlock side walls (X=14.4, 17.6, Y:[+2,+4])
    add_wall("SrvConAirlock_W", 'Y', +14.4, +2.0, +4.0)
    add_wall("SrvConAirlock_E", 'Y', +17.6, +2.0, +4.0)

    # Small recessed structural divider in Flooded Tunnel Basin? Keep clear!


def build_walls_and_openings(mats, col_arch, col_coll):
    bm_wall = bmesh.new()
    bm_trim = bmesh.new()
    bm_glass = bmesh.new()
    bm_grate = bmesh.new()
    bm_coll = bmesh.new()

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
                # Concrete baseboard
                emit_offset_box(a, b, side * (ht + 0.018), 0.036, 0.0, 0.17, bm_trim)
                # Metal dado rail trim
                emit_offset_box(a, b, side * (ht + 0.014), 0.028, 1.02, 1.08, bm_trim)
                # Upper recessed wall panel vertical pilasters every ~2.5m
                seg_len = b - a
                if seg_len >= 2.2:
                    n_pil = max(1, int(seg_len // 2.8))
                    for k in range(1, n_pil):
                        p = a + seg_len * (k / n_pil)
                        emit_offset_box(p - 0.045, p + 0.045, side * (ht + 0.016), 0.032, 0.17, CEIL_Z - 0.12, bm_wall)
                # Upper crown strip
                emit_offset_box(a, b, side * (ht + 0.014), 0.028, CEIL_Z - 0.14, CEIL_Z - 0.08, bm_trim)

        cur = s0
        for op in ops:
            oc = op['center']
            ow = op['width']
            oa = max(s0, oc - ow * 0.5)
            ob = min(s1, oc + ow * 0.5)
            oz0, oz1 = op['z0'], op['z1']

            # Solid wall left of opening
            if oa > cur + 1e-3:
                emit_wall_box(cur, oa, z0, z1, bm_wall)
                emit_wall_box(cur, oa, z0, z1, bm_coll)
                emit_baseboard_and_dado(cur, oa)

            # Sill (below opening) and Header (above opening)
            if oz0 > z0 + 1e-3:
                emit_wall_box(oa, ob, z0, oz0, bm_wall)
                emit_wall_box(oa, ob, z0, oz0, bm_coll)
                for side in (-1.0, 1.0):
                    emit_offset_box(oa, ob, side * (ht + 0.018), 0.036, 0.0, min(0.17, oz0), bm_trim)
            if z1 > oz1 + 1e-3:
                emit_wall_box(oa, ob, oz1, z1, bm_wall)
                emit_wall_box(oa, ob, oz1, z1, bm_coll)

            # Record doorway/window metadata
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

            # Detailed metal frame trim for each opening kind
            frame_t = 0.08
            frame_d = t + 0.08
            if op['kind'] in ('door', 'arch'):
                # Steel jambs & lintel
                emit_offset_box(oa, oa + frame_t, 0.0, frame_d, oz0, oz1, bm_trim)
                emit_offset_box(ob - frame_t, ob, 0.0, frame_d, oz0, oz1, bm_trim)
                emit_offset_box(oa - 0.04, ob + 0.04, 0.0, frame_d + 0.03, oz1 - frame_t, oz1 + 0.06, bm_trim)
                # Overhead status beacon bar & gusset brackets
                emit_offset_box(oa + 0.15, ob - 0.15, 0.0, frame_d + 0.06, oz1 + 0.08, oz1 + 0.22, bm_trim)
                if op['kind'] == 'door':
                    for side in (-1.0, 1.0):
                        # Kick plates on jamb bottoms
                        emit_offset_box(oa - 0.01, oa + frame_t + 0.01, side * (frame_d * 0.5 + 0.01), 0.02, oz0, oz0 + 0.35, bm_trim)
                        emit_offset_box(ob - frame_t - 0.01, ob + 0.01, side * (frame_d * 0.5 + 0.01), 0.02, oz0, oz0 + 0.35, bm_trim)
                        # Corner reinforcement gusset tabs
                        emit_offset_box(oa + frame_t, oa + frame_t + 0.16, side * (ht + 0.02), 0.03, oz1 - frame_t - 0.16, oz1 - frame_t, bm_trim)
                        emit_offset_box(ob - frame_t - 0.16, ob - frame_t, side * (ht + 0.02), 0.03, oz1 - frame_t - 0.16, oz1 - frame_t, bm_trim)

            elif op['kind'] in ('window', 'grate_window'):
                # Beveled armored window sill & frame
                emit_offset_box(oa - 0.06, ob + 0.06, 0.0, t + 0.16, oz0 - 0.05, oz0 + 0.04, bm_trim)
                emit_offset_box(oa - 0.04, ob + 0.04, 0.0, t + 0.08, oz1 - 0.05, oz1 + 0.04, bm_trim)
                emit_offset_box(oa, oa + 0.07, 0.0, t + 0.08, oz0, oz1, bm_trim)
                emit_offset_box(ob - 0.07, ob, 0.0, t + 0.08, oz0, oz1, bm_trim)
                # Vertical mullions
                n_mul = max(1, int(round(ow / 1.25)) - 1)
                for m_i in range(1, n_mul + 1):
                    mp = oa + ow * (m_i / (n_mul + 1))
                    emit_offset_box(mp - 0.025, mp + 0.025, 0.0, t * 0.72, oz0 + 0.04, oz1 - 0.05, bm_trim)

                if op['kind'] == 'grate_window':
                    # Heavy vertical industrial security bars + horizontal crossbar (no glass)
                    bar_count = max(4, int(ow / 0.22))
                    for bi in range(1, bar_count):
                        bp = oa + ow * (bi / bar_count)
                        emit_offset_box(bp - 0.014, bp + 0.014, 0.0, 0.028, oz0 + 0.04, oz1 - 0.05, bm_grate)
                    emit_offset_box(oa + 0.07, ob - 0.07, 0.0, 0.04, 0.5 * (oz0 + oz1) - 0.02, 0.5 * (oz0 + oz1) + 0.02, bm_grate)
                    emit_wall_box(oa, ob, oz0, oz1, bm_coll)  # Solid to movement
                else:
                    # Glass pane collider
                    emit_wall_box(oa, ob, oz0, oz1, bm_coll)
                    if op.get('broken', False):
                        # Broken glass shards remaining around left, right, top, bottom edges + floor shards!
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
                        # Upper hanging shards
                        for sx in [oa + 0.26, oa + 0.95, oc + 0.35, ob - 0.30]:
                            sh = 0.28 + (shard_seed % 3) * 0.14
                            sw = 0.16
                            if axis == 'X':
                                v1 = bm_glass.verts.new((sx - sw, pos, oz1 - 0.05))
                                v2 = bm_glass.verts.new((sx + sw, pos, oz1 - 0.05))
                                v3 = bm_glass.verts.new((sx - sw * 0.2, pos, oz1 - 0.05 - sh))
                                bm_glass.faces.new((v2, v1, v3))
                            shard_seed += 1
                        # Scattered glass shards on floor inside Security Checkpoint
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
                        # Intact thick armored glass pane
                        emit_offset_box(oa + 0.07, ob - 0.07, 0.0, 0.024, oz0 + 0.04, oz1 - 0.05, bm_glass)

            elif op['kind'] == 'shaft':
                # Freight elevator shaft thick frame collar & guide channels
                emit_offset_box(oa, oa + 0.12, 0.0, t + 0.16, oz0, oz1, bm_trim)
                emit_offset_box(ob - 0.12, ob, 0.0, t + 0.16, oz0, oz1, bm_trim)
                emit_offset_box(oa - 0.08, ob + 0.08, 0.0, t + 0.18, oz1 - 0.12, oz1 + 0.10, bm_trim)
                # Elevator guide rails inside shaft
                for r_y in (oa + 0.12, ob - 0.12):
                    add_box_bounds(bm_trim, -21.25, -21.12, r_y - 0.06, r_y + 0.06, 0.0, CEIL_Z)

            cur = ob

        # Remaining wall segment after last opening
        if cur < s1 - 1e-3:
            emit_wall_box(cur, s1, z0, z1, bm_wall)
            emit_wall_box(cur, s1, z0, z1, bm_coll)
            emit_baseboard_and_dado(cur, s1)

    # Thick exterior perimeter concrete backing ring (X in ±[20.175,22.0], Y in ±[16.175,18.0])
    # Leaves elevator shaft alcove cleanly hollow at X:[-21.5,-20.0], Y:[-13.4,-10.6]
    add_box_bounds(bm_wall, -22.0, +22.0, -18.0, -16.175, SLAB_BOT_Z, CEIL_Z + 0.25)
    add_box_bounds(bm_wall, -22.0, +22.0, +16.175, +18.0, SLAB_BOT_Z, CEIL_Z + 0.25)
    add_box_bounds(bm_wall, +20.175, +22.0, -16.175, +16.175, SLAB_BOT_Z, CEIL_Z + 0.25)
    add_box_bounds(bm_wall, -22.0, -20.175, -16.175, -13.575, SLAB_BOT_Z, CEIL_Z + 0.25)
    add_box_bounds(bm_wall, -22.0, -20.175, -10.425, +16.175, SLAB_BOT_Z, CEIL_Z + 0.25)
    add_box_bounds(bm_wall, -22.0, -21.675, -13.575, -10.425, SLAB_BOT_Z, CEIL_Z + 0.25)

    # Structural dead-zone solid pockets (outside rooms so cutaway reads cleanly as solid bunker)
    # 1. South of Central Atrium SE? Wait: X:[-4,+4], Y:[-16,-14]
    add_box_bounds(bm_wall, -4.0, +4.0, -16.0, -14.175, FLOOR_Z, CEIL_Z)
    # 2. Generator/Anechoic NW pocket X:[-12,-10], Y:[+12,+16] and SW pocket X:[-12,-10], Y:[+2,+8]
    add_box_bounds(bm_wall, -12.0, -10.0, +12.175, +16.0, FLOOR_Z, CEIL_Z)
    add_box_bounds(bm_wall, -12.0, -10.0, +2.175, +7.825, FLOOR_Z, CEIL_Z)
    # 3. North of Generator Room X:[-20,-12], Y:[+14.175,+16]
    add_box_bounds(bm_wall, -20.0, -12.0, +14.175, +16.0, FLOOR_Z, CEIL_Z)
    # 4. Buffer strips between Spine (Y=+2) and Lab/Containment (Y=+4), keeping airlocks open
    add_box_bounds(bm_wall, -10.0, -8.775, +2.175, +3.825, FLOOR_Z, CEIL_Z)
    add_box_bounds(bm_wall, -5.225, +8.225, +2.175, +3.825, FLOOR_Z, CEIL_Z)
    add_box_bounds(bm_wall, +11.775, +14.225, +2.175, +3.825, FLOOR_Z, CEIL_Z)
    add_box_bounds(bm_wall, +17.775, +20.0, +2.175, +3.825, FLOOR_Z, CEIL_Z)
    # 5. Server<->Tunnel buffer strips (X:[+12,+14.425] and [+17.575,+20], Y:[-8.825,-8.175])
    add_box_bounds(bm_wall, +12.0, +14.425, -8.825, -8.175, FLOOR_Z, CEIL_Z)
    add_box_bounds(bm_wall, +17.575, +20.0, -8.825, -8.175, FLOOR_Z, CEIL_Z)
    # 6. Anechoic/Containment buffer strip north of bypass? Bypass runs to Y=16; solid strip south of window Y:[+4,+6.8]
    add_box_bounds(bm_wall, +6.175, +7.825, +4.0, +12.625, FLOOR_Z, 0.85)   # low sound-chamber sill
    add_box_bounds(bm_wall, +6.175, +7.825, +4.0, +7.35, 0.85, CEIL_Z)
    add_box_bounds(bm_wall, +6.175, +7.825, +11.85, +12.625, 0.85, CEIL_Z)

    # Matching simplified exterior colliders for solid pockets
    add_box_bounds(bm_coll, -4.0, +4.0, -16.0, -14.175, FLOOR_Z, CEIL_Z)
    add_box_bounds(bm_coll, -20.0, -12.0, +14.175, +16.0, FLOOR_Z, CEIL_Z)
    add_box_bounds(bm_coll, -21.5, -21.35, -13.575, -10.425, FLOOR_Z, CEIL_Z)

    # Central Atrium 4 beveled concrete columns + steel bumper rings
    atrium_cols = [(-1.5, -11.0), (-1.5, -6.5), (+2.5, -11.0), (+2.5, -6.5)]
    bm_stripe = bmesh.new()
    for cx, cy in atrium_cols:
        add_chamfered_column(bm_wall, cx, cy, FLOOR_Z, CEIL_Z, width=0.68, chamfer=0.10)
        add_box(bm_coll, cx, cy, CEIL_Z * 0.5, 0.68, 0.68, CEIL_Z)
        # Base steel collar
        add_chamfered_column(bm_trim, cx, cy, 0.0, 0.14, width=0.76, chamfer=0.11)
        # Mid bumper guard rings
        add_chamfered_column(bm_trim, cx, cy, 0.92, 1.00, width=0.72, chamfer=0.105)
        add_chamfered_column(bm_trim, cx, cy, 2.85, 2.95, width=0.72, chamfer=0.105)
        # Hazard warning stripe band around column
        add_chamfered_column(bm_stripe, cx, cy, 0.22, 0.78, width=0.695, chamfer=0.102)

    # Subtle industrial pipe-rack pilasters in West Access Hall (framing lobby->generator walk)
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

    # Main floor slab covering 44x36 minus Flooded Maintenance Tunnel basin (X:[+4.18,+19.82], Y:[-15.82,-9.18])
    # Region A: West full strip X:[-22, +4.18], Y:[-18, +18]
    add_box_bounds(bm_floor, -22.0, +4.18, -18.0, +18.0, SLAB_BOT_Z, FLOOR_Z)
    add_box_bounds(bm_coll, -22.0, +4.18, -18.0, +18.0, SLAB_BOT_Z, FLOOR_Z)
    # Region B: East north of tunnel X:[+4.18, +22], Y:[-9.18, +18]
    add_box_bounds(bm_floor, +4.18, +22.0, -9.18, +18.0, SLAB_BOT_Z, FLOOR_Z)
    add_box_bounds(bm_coll, +4.18, +22.0, -9.18, +18.0, SLAB_BOT_Z, FLOOR_Z)
    # Region C: Outer perimeter strips around tunnel basin
    add_box_bounds(bm_floor, +4.18, +22.0, -18.0, -15.82, SLAB_BOT_Z, FLOOR_Z)
    add_box_bounds(bm_floor, +19.82, +22.0, -15.82, -9.18, SLAB_BOT_Z, FLOOR_Z)
    add_box_bounds(bm_coll, +4.18, +22.0, -18.0, -15.82, SLAB_BOT_Z, FLOOR_Z)
    add_box_bounds(bm_coll, +19.82, +22.0, -15.82, -9.18, SLAB_BOT_Z, FLOOR_Z)

    # Flooded Maintenance Tunnel lowered concrete basin floor (Z=-0.18)
    add_box_bounds(bm_floor, +4.18, +19.82, -15.82, -9.18, SLAB_BOT_Z - 0.14, BASIN_FLOOR_Z)
    add_box_bounds(bm_coll, +4.18, +19.82, -15.82, -9.18, SLAB_BOT_Z - 0.14, BASIN_FLOOR_Z)

    # Concrete boiler mounting piers rising out of the flooded water to Z=0.0
    for bx, by in ((9.2, -13.7), (13.8, -13.7)):
        add_box_bounds(bm_floor, bx - 1.55, bx + 1.55, by - 0.72, by + 0.72, BASIN_FLOOR_Z, FLOOR_Z)
        add_box_bounds(bm_coll, bx - 1.55, bx + 1.55, by - 0.72, by + 0.72, BASIN_FLOOR_Z, FLOOR_Z)
        # Perimeter caution stripe border around pier top (leaves concrete deck clear!)
        bw = 0.14
        add_box_bounds(bm_stripe, bx - 1.58, bx + 1.58, by - 0.75, by - 0.75 + bw, -0.015, 0.006)
        add_box_bounds(bm_stripe, bx - 1.58, bx + 1.58, by + 0.75 - bw, by + 0.75, -0.015, 0.006)
        add_box_bounds(bm_stripe, bx - 1.58, bx - 1.58 + bw, by - 0.75 + bw, by + 0.75 - bw, -0.015, 0.006)
        add_box_bounds(bm_stripe, bx + 1.58 - bw, bx + 1.58, by - 0.75 + bw, by + 0.75 - bw, -0.015, 0.006)

    # Elevated steel/plank catwalk inside Flooded Maintenance Tunnel (Z=+0.02)
    def add_catwalk_section(x0, x1, y0, y1, along='X'):
        z_top = 0.025
        # Steel C-channel side stringers
        if along == 'X':
            add_box_bounds(bm_trim, x0, x1, y0, y0 + 0.06, -0.03, z_top + 0.02)
            add_box_bounds(bm_trim, x0, x1, y1 - 0.06, y1, -0.03, z_top + 0.02)
            # Transverse slatted deck planks / grate bars
            x = x0 + 0.05
            while x < x1 - 0.05:
                add_box_bounds(bm_grate, x, min(x + 0.16, x1 - 0.04), y0 + 0.06, y1 - 0.06, -0.01, z_top)
                x += 0.22
            # Support legs down to basin floor
            x = x0 + 0.35
            while x < x1 - 0.2:
                add_box_bounds(bm_trim, x - 0.035, x + 0.035, y0 + 0.02, y0 + 0.09, BASIN_FLOOR_Z, -0.01)
                add_box_bounds(bm_trim, x - 0.035, x + 0.035, y1 - 0.09, y1 - 0.02, BASIN_FLOOR_Z, -0.01)
                x += 2.2
        else:
            add_box_bounds(bm_trim, x0, x0 + 0.06, y0, y1, -0.03, z_top + 0.02)
            add_box_bounds(bm_trim, x1 - 0.06, x1, y0, y1, -0.03, z_top + 0.02)
            y = y0 + 0.05
            while y < y1 - 0.05:
                add_box_bounds(bm_grate, x0 + 0.06, x1 - 0.06, y, min(y + 0.16, y1 - 0.04), -0.01, z_top)
                y += 0.22
            y = y0 + 0.35
            while y < y1 - 0.2:
                add_box_bounds(bm_trim, x0 + 0.02, x0 + 0.09, y - 0.035, y + 0.035, BASIN_FLOOR_Z, -0.01)
                add_box_bounds(bm_trim, x1 - 0.09, x1 - 0.02, y - 0.035, y + 0.035, BASIN_FLOOR_Z, -0.01)
                y += 1.6
        add_box_bounds(bm_coll, x0, x1, y0, y1, -0.04, z_top)

    # Main horizontal catwalk spanning Atrium shortcut -> Server connector -> Breaker #3 platform
    add_catwalk_section(+5.2, +18.3, -11.9, -10.5, along='X')
    # Branch to Atrium shortcut doorway (X=+6, Y=-9)
    add_catwalk_section(+5.2, +6.85, -10.5, -9.18, along='Y')
    # Branch to Server connector doorway (X=+16, Y=-9)
    add_catwalk_section(+15.15, +16.85, -10.5, -9.18, along='Y')
    # Dry steel landing platform directly beneath Breaker #3 (+19.825, -12.5)
    add_catwalk_section(+18.3, +19.82, -13.7, -11.3, along='X')
    # Low curb lip & handrail posts along wet south edge of main catwalk
    for rx in (5.6, 8.2, 10.8, 13.4, 16.0, 18.2):
        add_box_bounds(bm_trim, rx - 0.025, rx + 0.025, -11.90, -11.85, 0.02, 0.92)
    add_box_bounds(bm_trim, 5.58, 18.22, -11.90, -11.85, 0.88, 0.93)
    add_box_bounds(bm_trim, 5.58, 18.22, -11.90, -11.85, 0.45, 0.49)

    # Main Spine Corridor recessed drainage channels & slotted metal grates (Y=-3.1 and Y=+1.1)
    for gy in (-3.1, +1.1):
        # Dark recessed trough border rails
        add_box_bounds(bm_trim, -11.6, +11.6, gy - 0.34, gy - 0.28, -0.02, 0.012)
        add_box_bounds(bm_trim, -11.6, +11.6, gy + 0.28, gy + 0.34, -0.02, 0.012)
        # Repeating slotted metal grate bars
        gx = -11.4
        while gx < 11.4:
            add_box_bounds(bm_grate, gx, gx + 0.045, gy - 0.28, gy + 0.28, -0.008, 0.011)
            gx += 0.14
        # Center stiffening spine
        add_box_bounds(bm_grate, -11.5, +11.5, gy - 0.02, gy + 0.02, -0.008, 0.012)

    # Security Checkpoint stepped observation curb apron (Y in [-6.65, -6.0])
    add_box_bounds(bm_floor, -11.8, -6.4, -6.68, -6.0, 0.0, 0.085)
    add_box_bounds(bm_trim, -11.8, -6.4, -6.71, -6.66, 0.0, 0.095)
    add_box_bounds(bm_coll, -11.8, -6.4, -6.68, -6.0, 0.0, 0.085)

    # Server & Telemetry Archive raised floor tile grid (0.7m x 0.7m beveled plates at Z=+0.008)
    tx = 12.35
    while tx < 19.65:
        ty = -7.65
        while ty < 1.65:
            add_box_bounds(bm_grate, tx + 0.018, min(tx + 0.682, 19.65),
                           ty + 0.018, min(ty + 0.682, 1.65), 0.0, 0.009)
            ty += 0.70
        tx += 0.70

    # Anechoic Lab central dish mounting floor ring (flush octagonal steel ring + warning ring)
    add_chamfered_column(bm_trim, -2.0, 10.0, 0.0, 0.025, width=2.85, chamfer=0.82)
    add_chamfered_column(bm_stripe, -2.0, 10.0, 0.0, 0.018, width=3.15, chamfer=0.92)

    # Warning floor stripes around Lift Lobby elevator, Generator skid, Containment deck & Spine doorways
    def add_stripe_rect_border(x0, x1, y0, y1, w=0.22, z=0.008):
        add_box_bounds(bm_stripe, x0, x1, y0, y0 + w, 0.0, z)
        add_box_bounds(bm_stripe, x0, x1, y1 - w, y1, 0.0, z)
        add_box_bounds(bm_stripe, x0, x0 + w, y0 + w, y1 - w, 0.0, z)
        add_box_bounds(bm_stripe, x1 - w, x1, y0 + w, y1 - w, 0.0, z)

    # Elevator threshold hazard frame
    add_stripe_rect_border(-19.8, -17.9, -13.6, -10.4, w=0.22)
    # Diesel generator containment perimeter
    add_stripe_rect_border(-18.2, -13.8, +6.6, +9.4, w=0.20)
    # Containment Cryo Bay pod deck hazard boundary
    add_stripe_rect_border(+9.0, +19.0, +10.4, +14.7, w=0.24)
    # Main Spine doorway threshold hazard strips
    add_box_bounds(bm_stripe, -11.95, -11.55, -2.2, +0.2, 0.0, 0.008)
    add_box_bounds(bm_stripe, +11.55, +11.95, -2.2, +0.2, 0.0, 0.008)
    add_box_bounds(bm_stripe, +0.2, +2.8, -3.95, -3.58, 0.0, 0.008)

    # Decorative glossy water surfaces in architecture FBX (visual only)
    def add_organic_puddle(bm, cx, cy, rx, ry, z, segs=18):
        center = bm.verts.new((cx, cy, z))
        ring = []
        for i in range(segs):
            a = 2.0 * math.pi * i / segs
            wob = 1.0 + 0.14 * math.sin(a * 3.0 + cx) + 0.08 * math.cos(a * 5.0 - cy)
            ring.append(bm.verts.new((cx + math.cos(a) * rx * wob, cy + math.sin(a) * ry * wob, z)))
        for i in range(segs):
            bm.faces.new((center, ring[i], ring[(i + 1) % segs]))

    # Spine puddle 1 (X: -6..0)
    add_organic_puddle(bm_water, -3.0, -1.0, 2.85, 1.45, 0.010, segs=24)
    # Spine puddle 2 (X: +4..+9)
    add_organic_puddle(bm_water, +6.5, -0.8, 2.40, 1.35, 0.010, segs=24)
    # Containment cryo coolant leak around shattered pod (sits cleanly over Z=0.008 warning stripe)
    add_organic_puddle(bm_water, +14.0, +10.8, 1.70, 1.35, 0.011, segs=22)
    # Flooded Maintenance Tunnel water plane (Z=-0.04)
    add_box_bounds(bm_water, +4.18, +19.82, -15.82, -9.18, BASIN_WATER_Z - 0.004, BASIN_WATER_Z)

    finalize_bmesh(bm_floor, "Arch_Floor", mats['floor'], col_arch, uv_scale=0.35)
    finalize_bmesh(bm_grate, "Arch_FloorGrates_Tiles", mats['grate'], col_arch, uv_scale=1.2)
    finalize_bmesh(bm_stripe, "Arch_WarningStripes", mats['stripe'], col_arch, uv_scale=1.0)
    finalize_bmesh(bm_trim, "Arch_FloorTrim_Catwalk", mats['metal'], col_arch, uv_scale=0.8, bevel_width=0.006, bevel_segs=1)
    finalize_bmesh(bm_water, "Arch_WaterSurfaces", mats['water'], col_arch, uv_scale=0.5, smooth=True, cast_shadow=False)

    # Separate trigger meshes for FloorB4_WaterZones.fbx
    water_defs = [
        ("WaterZone_Spine_01", -6.0, 0.0, -2.55, +0.55, 0.015),
        ("WaterZone_Spine_02", +4.0, +9.0, -2.25, +0.65, 0.015),
        ("WaterZone_FloodedTunnel", +4.18, +19.82, -15.82, -9.18, BASIN_WATER_Z + 0.02),
        ("WaterZone_ContainmentLeak", +12.3, +15.7, +9.45, +12.15, 0.015),
    ]
    for wz_name, x0, x1, y0, y1, z in water_defs:
        bm_wz = bmesh.new()
        v0 = bm_wz.verts.new((x0, y0, z))
        v1 = bm_wz.verts.new((x1, y0, z))
        v2 = bm_wz.verts.new((x1, y1, z))
        v3 = bm_wz.verts.new((x0, y1, z))
        bm_wz.faces.new((v0, v1, v2, v3))
        finalize_bmesh(bm_wz, wz_name, mats['water'], col_water, uv_scale=0.5, cast_shadow=False)


def build_ceiling_and_mep(mats, col_ceil, col_coll, bm_coll):
    """Ceiling slab, structural ribs, HVAC ducts, pipe bundles, cable trays, hoist rail, dangling conduits."""
    bm_ceil = bmesh.new()
    bm_hvac = bmesh.new()
    bm_pipe = bmesh.new()
    bm_trim = bmesh.new()
    bm_grate = bmesh.new()

    # Main roof slab (Z=3.6..3.88)
    add_box_bounds(bm_ceil, -22.0, +22.0, -18.0, +18.0, CEIL_Z, CEIL_Z + 0.28)
    add_box_bounds(bm_coll, -22.0, +22.0, -18.0, +18.0, CEIL_Z, CEIL_Z + 0.28)

    # Structural concrete rib arches every 4m along Main Spine Corridor!
    for rx in (-10.0, -6.0, -2.0, +2.0, +6.0, +10.0):
        add_arch_rib(bm_ceil, 'X', rx, -3.825, +1.825, BEAM_BOT_Z, CEIL_Z, thickness=0.42, drop=0.42, haunch=0.72)

    # Drop beams in other key rooms
    for rx in (-18.0, -14.0):
        add_arch_rib(bm_ceil, 'X', rx, -15.825, -8.175, BEAM_BOT_Z, CEIL_Z, thickness=0.34, drop=0.34, haunch=0.45)  # Lobby
        add_arch_rib(bm_ceil, 'X', rx, +2.175, +13.825, BEAM_BOT_Z, CEIL_Z, thickness=0.36, drop=0.38, haunch=0.50)   # Generator
    for rx in (-8.0, -4.0, 0.0, +4.0):
        add_arch_rib(bm_ceil, 'X', rx, +4.175, +15.825, BEAM_BOT_Z, CEIL_Z, thickness=0.34, drop=0.35, haunch=0.42)   # Anechoic
    for rx in (+10.0, +14.0, +18.0):
        add_arch_rib(bm_ceil, 'X', rx, +4.175, +15.825, BEAM_BOT_Z, CEIL_Z, thickness=0.38, drop=0.38, haunch=0.52)   # Containment
    for rx in (-2.0, +2.0):
        add_arch_rib(bm_ceil, 'X', rx, -13.825, -4.175, BEAM_BOT_Z, CEIL_Z, thickness=0.36, drop=0.36, haunch=0.45)   # Atrium
    for rx in (+8.0, +12.0, +16.0):
        add_arch_rib(bm_ceil, 'X', rx, -15.825, -9.175, BEAM_BOT_Z, CEIL_Z, thickness=0.34, drop=0.36, haunch=0.42)   # Tunnel
    for ry in (-6.0, -2.0):
        add_arch_rib(bm_ceil, 'Y', ry, +12.175, +19.825, BEAM_BOT_Z, CEIL_Z, thickness=0.32, drop=0.32, haunch=0.38)  # Server

    # Overhead HVAC square galvanized ducts with flanged collars & vent louvers
    def add_hvac_run(x0, x1, y0, y1, z_center=3.02, along='X'):
        h = 0.28
        add_box_bounds(bm_hvac, x0, x1, y0, y1, z_center - h * 0.5, z_center + h * 0.5)
        if along == 'X':
            pos = x0 + 1.2
            while pos < x1 - 0.8:
                add_box_bounds(bm_trim, pos - 0.03, pos + 0.03, y0 - 0.035, y1 + 0.035, z_center - h * 0.5 - 0.03, z_center + h * 0.5 + 0.03)
                # Hanger rods up to ceiling
                add_box_bounds(bm_trim, pos - 0.015, pos + 0.015, y0 - 0.01, y0 + 0.02, z_center + h * 0.5, CEIL_Z)
                add_box_bounds(bm_trim, pos - 0.015, pos + 0.015, y1 - 0.02, y1 + 0.01, z_center + h * 0.5, CEIL_Z)
                # Bottom vent grille every other bay
                if int(pos) % 2 == 0:
                    add_box_bounds(bm_grate, pos + 0.35, pos + 0.95, y0 + 0.06, y1 - 0.06, z_center - h * 0.5 - 0.02, z_center - h * 0.5)
                pos += 2.6
        else:
            pos = y0 + 1.2
            while pos < y1 - 0.8:
                add_box_bounds(bm_trim, x0 - 0.035, x1 + 0.035, pos - 0.03, pos + 0.03, z_center - h * 0.5 - 0.03, z_center + h * 0.5 + 0.03)
                add_box_bounds(bm_trim, x0 - 0.01, x0 + 0.02, pos - 0.015, pos + 0.015, z_center + h * 0.5, CEIL_Z)
                add_box_bounds(bm_trim, x1 - 0.02, x1 + 0.01, pos - 0.015, pos + 0.015, z_center + h * 0.5, CEIL_Z)
                pos += 2.6

    # Main Spine HVAC duct
    add_hvac_run(-12.2, +19.2, -0.32, +0.32, z_center=3.02, along='X')
    # West Hall -> Generator duct
    add_hvac_run(-14.6, -14.0, -7.8, +13.2, z_center=3.02, along='Y')
    # Containment duct branch
    add_hvac_run(+11.2, +11.8, +2.0, +15.0, z_center=3.04, along='Y')
    # Flooded Tunnel duct
    add_hvac_run(+4.6, +19.2, -11.4, -10.8, z_center=3.05, along='X')
    # Atrium cross duct
    add_hvac_run(-1.2, -0.6, -13.5, -3.5, z_center=3.05, along='Y')

    # Parallel industrial rusty pipe bundles with hanger brackets
    def add_pipe_bundle(p0, p1, offsets, radii, z_hanger=CEIL_Z):
        v0 = Vector(p0)
        v1 = Vector(p1)
        length = (v1 - v0).length
        n_hangers = max(2, int(length // 3.0))
        for off, r in zip(offsets, radii):
            o = Vector(off)
            add_cylinder_between(bm_pipe, v0 + o, v1 + o, r, segments=10)
        # Hanger brackets
        for k in range(1, n_hangers):
            t = k / n_hangers
            p = v0.lerp(v1, t)
            add_box(bm_trim, p.x, p.y, 0.5 * (p.z + z_hanger), 0.04, 0.04, max(0.05, z_hanger - p.z))

    # Main Spine north & south pipe runs
    add_pipe_bundle((-11.8, -2.55, 2.98), (+11.8, -2.55, 2.98),
                    [(0, 0.0, 0.0), (0, -0.22, 0.04), (0, -0.42, -0.04)], [0.065, 0.052, 0.042])
    add_pipe_bundle((-11.8, +0.95, 2.96), (+11.8, +0.95, 2.96),
                    [(0, 0.0, 0.0), (0, 0.22, 0.03)], [0.072, 0.048])
    # West Hall pipes
    add_pipe_bundle((-18.2, -7.8, 2.88), (-18.2, +13.5, 2.88),
                    [(0.0, 0, 0.0), (0.24, 0, 0.06), (0.44, 0, -0.06)], [0.078, 0.058, 0.045])
    # Flooded Maintenance Tunnel heavy steam pipes along south wall
    add_pipe_bundle((+4.4, -15.25, 2.65), (+19.5, -15.25, 2.65),
                    [(0, 0.0, 0.0), (0, 0.28, 0.14), (0, 0.52, -0.10)], [0.11, 0.085, 0.065])
    # Vertical down-pipes feeding boiler bay in Flooded Tunnel
    for px in (7.4, 11.8, 16.4):
        add_cylinder_between(bm_pipe, (px, -15.25, 0.0), (px, -15.25, 2.65), 0.09, segments=10)
    # Containment cryo feed pipes descending near pods
    for px in (10.5, 14.0, 17.5):
        add_cylinder_between(bm_pipe, (px, +14.8, 2.45), (px, +14.8, CEIL_Z), 0.07, segments=10)
        add_cylinder_between(bm_pipe, (px, +14.8, 2.65), (px, +13.2, 2.65), 0.065, segments=10)

    # Overhead cable tray ladder down Main Spine
    add_box_bounds(bm_grate, -11.5, +19.0, -1.65, -1.25, 2.94, 2.98)
    for lx in range(-11, 19, 1):
        add_box_bounds(bm_trim, lx, lx + 0.04, -1.68, -1.22, 2.92, 3.00)

    # Containment Cryo Bay heavy overhead I-beam hoist rail (Y=+12.0, Z=3.02)
    hx0, hx1, hy, hz = +8.5, +19.5, +12.0, 3.02
    add_box_bounds(bm_trim, hx0, hx1, hy - 0.14, hy + 0.14, hz - 0.035, hz + 0.035)   # lower flange
    add_box_bounds(bm_trim, hx0, hx1, hy - 0.04, hy + 0.04, hz + 0.035, hz + 0.28)     # web
    add_box_bounds(bm_trim, hx0, hx1, hy - 0.14, hy + 0.14, hz + 0.28, hz + 0.35)      # upper flange
    for sx in (9.2, 14.0, 18.8):
        add_box_bounds(bm_trim, sx - 0.06, sx + 0.06, hy - 0.06, hy + 0.06, hz + 0.35, CEIL_Z)
    # Trolley carriage directly above shattered pod (+14, +12)
    add_box_bounds(bm_hvac, 13.55, 14.45, hy - 0.26, hy + 0.26, hz - 0.24, hz - 0.02)
    add_cylinder_between(bm_trim, (14.0, hy, hz - 0.24), (14.0, hy, hz - 0.62), 0.035, segments=8)

    # Dangling rubber/steel conduits in Main Spine Corridor (above 2.55m clearance!)
    conduit_spans = [
        (-8.8, -1.6, 3.12, -5.2, -1.2, 3.12, 0.42),
        (-3.4, +0.2, 3.10, -0.6, +0.8, 3.08, 0.48),
        (+1.8, -1.5, 3.12, +5.4, -0.9, 3.12, 0.45),
        (+6.4, +0.4, 3.10, +9.6, -0.2, 3.10, 0.38),
        (-16.2, -4.5, 3.05, -13.0, -3.5, 3.05, 0.42),
    ]
    for x0, y0, z0, x1, y1, z1, sag in conduit_spans:
        pts = []
        steps = 10
        for i in range(steps + 1):
            t = i / steps
            px = x0 + (x1 - x0) * t
            py = y0 + (y1 - y0) * t
            pz = z0 + (z1 - z0) * t - sag * math.sin(math.pi * t)
            pts.append((px, py, pz))
        for i in range(steps):
            add_cylinder_between(bm_trim, pts[i], pts[i + 1], 0.022, segments=7)

    # Dead/recessed fluorescent ceiling fixture housings across rooms
    fixture_coords = [
        (-16.0, -12.0, 'X'), (-15.5, -3.0, 'Y'), (-8.0, -11.0, 'X'),
        (-0.5, -8.8, 'X'), (+1.5, -8.8, 'X'),
        (-8.0, -1.0, 'X'), (-2.0, -1.0, 'X'), (+4.0, -1.0, 'X'), (+9.0, -1.0, 'X'),
        (-16.0, +10.5, 'X'), (-2.0, +10.0, 'X'), (+14.0, +8.8, 'X'),
        (+16.0, -3.5, 'Y'), (+12.0, -11.2, 'X'),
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
    """Iconic 3D pyramid acoustic foam wedge arrays lining the Anechoic Acoustic Lab walls."""
    bm_foam = bmesh.new()
    bm_frame = bmesh.new()

    def fill_panel(origin, n_axis, u_axis, v_axis, length, height, pitch=0.22, depth=0.19):
        o = Vector(origin)
        n = Vector(n_axis).normalized()
        u = Vector(u_axis).normalized()
        v = Vector(v_axis).normalized()
        nu = max(1, int(length // pitch))
        nv = max(1, int(height // pitch))
        du = length / nu
        dv = height / nv
        # Backing foam plate
        p_center = o + u * (length * 0.5) + v * (height * 0.5) + n * 0.025
        sx = abs(u.x) * length + abs(v.x) * height + abs(n.x) * 0.05
        sy = abs(u.y) * length + abs(v.y) * height + abs(n.y) * 0.05
        sz = abs(u.z) * length + abs(v.z) * height + abs(n.z) * 0.05
        add_box(bm_frame, p_center.x, p_center.y, p_center.z, sx, sy, sz)
        for iu in range(nu):
            for iv in range(nv):
                bc = o + u * ((iu + 0.5) * du) + v * ((iv + 0.5) * dv) + n * 0.045
                add_pyramid_on_axis(bm_foam, bc, n, u, v, du * 0.96, dv * 0.96, depth)

    # North wall (Y = 15.825, inward = -Y): skip Breaker #2 zone X in [3.2, 4.9]
    fill_panel((-9.5, 15.82, 0.25), (0, -1, 0), (1, 0, 0), (0, 0, 1), 12.2, 2.75)
    fill_panel((+5.0, 15.82, 0.25), (0, -1, 0), (1, 0, 0), (0, 0, 1), 0.75, 2.75)
    # West wall (X = -9.825, inward = +X): skip doorway Y in [8.9, 11.1]
    fill_panel((-9.82, 4.4, 0.25), (1, 0, 0), (0, 1, 0), (0, 0, 1), 4.3, 2.75)
    fill_panel((-9.82, 11.3, 0.25), (1, 0, 0), (0, 1, 0), (0, 0, 1), 4.2, 2.75)
    # South wall (Y = 4.175, inward = +Y): skip doorway X in [-8.1, -5.9]
    fill_panel((-9.5, 4.18, 0.25), (0, 1, 0), (1, 0, 0), (0, 0, 1), 1.3, 2.75)
    fill_panel((-5.6, 4.18, 0.25), (0, 1, 0), (1, 0, 0), (0, 0, 1), 11.1, 2.75)
    # East wall (X = 5.825, inward = -X): frame around viewing window Y in [7.4, 11.8] and bypass door [13.3, 15.5]
    fill_panel((5.82, 4.4, 0.25), (-1, 0, 0), (0, 1, 0), (0, 0, 1), 2.8, 2.75)
    fill_panel((5.82, 12.0, 0.25), (-1, 0, 0), (0, 1, 0), (0, 0, 1), 1.15, 2.75)

    finalize_bmesh(bm_foam, "Arch_AnechoicFoamWedges", mats['foam'], col_arch, uv_scale=1.5)
    finalize_bmesh(bm_frame, "Arch_AnechoicFoamFrames", mats['metal'], col_arch, uv_scale=0.8)


# ---------------------------------------------------------------------------
# Anchor Placement System (Exact Naming & Facing Contract)
# ---------------------------------------------------------------------------
ANCHOR_RECORDS = []


def facing_to_rot_z(facing_vec):
    """Return Z rotation (radians) so local -Y points along facing_vec."""
    fx, fy = facing_vec[0], facing_vec[1]
    # Local -Y rotated by theta around Z = (sin(theta), -cos(theta))
    theta = math.atan2(fx, -fy)
    return theta


def add_anchor(name, pos, facing=(0.0, -1.0, 0.0), category="misc", col=None, note=""):
    rot_z = facing_to_rot_z(facing)
    emp = bpy.data.objects.new(name, None)
    emp.empty_display_type = 'SINGLE_ARROW' if category in ('spawn', 'breaker', 'locker', 'elevator') else 'PLAIN_AXES'
    emp.empty_display_size = 0.45
    emp.location = Vector(pos)
    emp.rotation_euler = Euler((0.0, 0.0, rot_z), 'XYZ')
    col.objects.link(emp)

    # Verify rotated local -Y matches desired facing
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

    # Core gameplay anchors
    add_anchor("Anchor_PlayerSpawn", (-16.0, -12.0, 0.0), (+1, 0, 0), "spawn", col_anchors, "Lift Lobby start facing east")
    add_anchor("Anchor_MonsterSpawn", (+14.0, +10.0, 0.0), (0, -1, 0), "spawn", col_anchors, "Containment Bay shattered pod exit")
    add_anchor("Anchor_Elevator", (-20.0, -12.0, 0.0), (+1, 0, 0), "elevator", col_anchors, "Freight elevator doors recessed alcove")

    # 3 Power Breakers (mounted flush on inner wall faces!)
    add_anchor("Anchor_Breaker_01", (-18.0, +13.825, 1.35), (0, -1, 0), "breaker", col_anchors, "Generator Room north wall")
    add_anchor("Anchor_Breaker_02", (+4.0, +15.825, 1.35), (0, -1, 0), "breaker", col_anchors, "Anechoic Lab north wall")
    add_anchor("Anchor_Breaker_03", (+19.825, -12.5, 1.35), (-1, 0, 0), "breaker", col_anchors, "Flooded Tunnel east wall")

    # 8 Hiding Lockers (0.85W x 0.75D x 2.2H, centered LOCKER_HALF_D=0.375 from inner wall face)
    w_off = HALF_T + LOCKER_HALF_D
    lockers = [
        ("Anchor_Locker_01", (-14.0, -16.0 + w_off, 0.0), (0, +1, 0), "Lift Lobby south wall"),
        ("Anchor_Locker_02", (-20.0 + w_off, -6.6, 0.0), (+1, 0, 0), "West Access Hall west wall"),
        ("Anchor_Locker_03", (-12.0 + w_off, -14.2, 0.0), (+1, 0, 0), "Security Checkpoint west wall"),
        ("Anchor_Locker_04", (-1.0, -14.0 + w_off, 0.0), (0, +1, 0), "Central Atrium south wall"),
        ("Anchor_Locker_05", (-2.5, +2.0 - w_off, 0.0), (0, -1, 0), "Main Spine north wall"),
        ("Anchor_Locker_06", (-12.0 - w_off, +5.4, 0.0), (-1, 0, 0), "Generator Room east wall"),
        ("Anchor_Locker_07", (-1.5, +4.0 + w_off, 0.0), (0, +1, 0), "Anechoic Lab south wall"),
        ("Anchor_Locker_08", (+13.4, -8.0 + w_off, 0.0), (0, +1, 0), "Server Archive south wall"),
    ]
    for name, pos, face, note in lockers:
        add_anchor(name, pos, face, "locker", col_anchors, note)

    # 12 Patrol Waypoints (open walkable floor across all 9 rooms & corridors)
    waypoints = [
        ("Anchor_Waypoint_01", (-16.0, -10.0, 0.0), (0, +1, 0), "Lift Lobby north"),
        ("Anchor_Waypoint_02", (-15.5, -2.5, 0.0), (+1, 0, 0), "West Access Hall"),
        ("Anchor_Waypoint_03", (-8.0, -8.0, 0.0), (0, -1, 0), "Security Checkpoint north"),
        ("Anchor_Waypoint_04", (+0.5, -9.0, 0.0), (0, +1, 0), "Central Atrium center"),
        ("Anchor_Waypoint_05", (-8.0, -1.0, 0.0), (+1, 0, 0), "Main Spine west"),
        ("Anchor_Waypoint_06", (+0.0, -1.0, 0.0), (+1, 0, 0), "Main Spine center"),
        ("Anchor_Waypoint_07", (+8.5, -1.0, 0.0), (+1, 0, 0), "Main Spine east"),
        ("Anchor_Waypoint_08", (-15.5, +11.5, 0.0), (0, -1, 0), "Generator Room north"),
        ("Anchor_Waypoint_09", (-2.0, +6.8, 0.0), (+1, 0, 0), "Anechoic Lab south-center"),
        ("Anchor_Waypoint_10", (+13.5, +8.0, 0.0), (0, -1, 0), "Containment Bay center"),
        ("Anchor_Waypoint_11", (+14.5, -3.5, 0.0), (0, +1, 0), "Server Archive west aisle"),
        ("Anchor_Waypoint_12", (+11.0, -11.2, 0.025), (+1, 0, 0), "Flooded Tunnel catwalk"),
    ]
    for name, pos, face, note in waypoints:
        add_anchor(name, pos, face, "waypoint", col_anchors, note)

    # 4 WaterZone anchors
    water_anchors = [
        ("Anchor_WaterZone_01", (-3.0, -1.0, 0.0), (0, -1, 0), "Main Spine puddle west"),
        ("Anchor_WaterZone_02", (+6.5, -0.8, 0.0), (0, -1, 0), "Main Spine puddle east"),
        ("Anchor_WaterZone_03", (+12.0, -12.5, BASIN_WATER_Z), (0, -1, 0), "Flooded Maintenance Tunnel"),
        ("Anchor_WaterZone_04", (+14.0, +10.8, 0.0), (0, -1, 0), "Containment cryo leak"),
    ]
    for name, pos, face, note in water_anchors:
        add_anchor(name, pos, face, "water_zone", col_anchors, note)

    # Hero & Room Prop Anchors (matching prop-artist exact FBX names!)
    props = [
        ("Anchor_Prop_DieselGenerator_01", (-16.0, +8.0, 0.0), (0, -1, 0), "Generator Room"),
        ("Anchor_Prop_SecurityDesk_01", (-8.0, -11.0, 0.0), (0, +1, 0), "Security Checkpoint facing Spine window"),
        ("Anchor_Prop_AnechoicDish_01", (-2.0, +10.0, 0.025), (+1, 0, 0), "Anechoic Lab aimed at Containment"),
        ("Anchor_Prop_ContainmentPod_01", (+10.5, +13.0, 0.0), (0, -1, 0), "Containment Bay intact pod 1"),
        ("Anchor_Prop_ContainmentPod_02", (+17.5, +13.0, 0.0), (0, -1, 0), "Containment Bay intact pod 2"),
        ("Anchor_Prop_ContainmentPod_03", (+17.5, +7.2, 0.0), (-1, 0, 0), "Containment Bay intact pod 3"),
        ("Anchor_Prop_ContainmentPod_Broken_01", (+14.0, +12.0, 0.0), (0, -1, 0), "Containment Bay shattered monster pod"),
        # Server Racks: 2 rows creating stealth aisles at X=14.5 & X=17.5
        ("Anchor_Prop_ServerRack_01", (+15.9, -5.6, 0.0), (-1, 0, 0), "Server Archive row A"),
        ("Anchor_Prop_ServerRack_02", (+15.9, -4.0, 0.0), (-1, 0, 0), "Server Archive row A"),
        ("Anchor_Prop_ServerRack_03", (+15.9, -2.4, 0.0), (-1, 0, 0), "Server Archive row A"),
        ("Anchor_Prop_ServerRack_04", (+19.0, -5.6, 0.0), (-1, 0, 0), "Server Archive row B"),
        ("Anchor_Prop_ServerRack_05", (+19.0, -4.0, 0.0), (-1, 0, 0), "Server Archive row B"),
        ("Anchor_Prop_ServerRack_06", (+19.0, -2.4, 0.0), (-1, 0, 0), "Server Archive row B"),
        # Lab Benches in Anechoic Lab
        ("Anchor_Prop_LabBench_01", (-6.8, +14.9, 0.0), (0, -1, 0), "Anechoic Lab north-west bench"),
        ("Anchor_Prop_LabBench_02", (-0.8, +14.9, 0.0), (0, -1, 0), "Anechoic Lab north-center bench"),
        ("Anchor_Prop_LabBench_03", (+1.8, +5.1, 0.0), (0, +1, 0), "Anechoic Lab south-east bench"),
        # Boiler Tanks on concrete piers rising from flooded tunnel basin
        ("Anchor_Prop_BoilerTank_01", (+9.2, -13.7, 0.0), (0, +1, 0), "Flooded Tunnel boiler 1"),
        ("Anchor_Prop_BoilerTank_02", (+13.8, -13.7, 0.0), (0, +1, 0), "Flooded Tunnel boiler 2"),
        # 8 Supply Crates (stealth cover)
        ("Anchor_Prop_SupplyCrate_01", (-17.5, -14.8, 0.0), (0, +1, 0), "Lift Lobby corner"),
        ("Anchor_Prop_SupplyCrate_02", (-10.6, -9.2, 0.0), (+1, 0, 0), "Security Checkpoint cover"),
        ("Anchor_Prop_SupplyCrate_03", (-2.6, -8.8, 0.0), (+1, 0, 0), "Central Atrium west cover"),
        ("Anchor_Prop_SupplyCrate_04", (+2.6, -8.8, 0.0), (-1, 0, 0), "Central Atrium east cover"),
        ("Anchor_Prop_SupplyCrate_05", (-18.4, +4.2, 0.0), (+1, 0, 0), "Generator Room SW"),
        ("Anchor_Prop_SupplyCrate_06", (-7.6, +6.6, 0.0), (+1, 0, 0), "Anechoic Lab SW cover"),
        ("Anchor_Prop_SupplyCrate_07", (+9.6, +6.2, 0.0), (+1, 0, 0), "Containment Bay SW"),
        ("Anchor_Prop_SupplyCrate_08", (+13.2, +0.9, 0.0), (0, -1, 0), "Server Archive NW"),
        # 8 Steel Barrels
        ("Anchor_Prop_SteelBarrel_01", (-18.8, +11.6, 0.0), (+1, 0, 0), "Generator NW"),
        ("Anchor_Prop_SteelBarrel_02", (-18.8, +12.3, 0.0), (+1, 0, 0), "Generator NW"),
        ("Anchor_Prop_SteelBarrel_03", (-13.2, -5.8, 0.0), (-1, 0, 0), "West Hall east wall"),
        ("Anchor_Prop_SteelBarrel_04", (-13.2, -5.0, 0.0), (-1, 0, 0), "West Hall east wall"),
        ("Anchor_Prop_SteelBarrel_05", (+6.8, -5.4, 0.0), (-1, 0, 0), "Atrium NE bay"),
        ("Anchor_Prop_SteelBarrel_06", (+18.9, -14.6, BASIN_FLOOR_Z), (-1, 0, 0), "Flooded Tunnel SE submerged"),
        ("Anchor_Prop_SteelBarrel_07", (+18.9, -10.0, BASIN_FLOOR_Z), (-1, 0, 0), "Flooded Tunnel NE submerged"),
        ("Anchor_Prop_SteelBarrel_08", (+18.9, +10.2, 0.0), (-1, 0, 0), "Containment east wall"),
        # 14 Wall-mounted Emergency Lights (Z=2.85m, flush against inner wall faces)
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
    ]
    for name, pos, face, note in props:
        add_anchor(name, pos, face, "prop", col_anchors, note)


# ---------------------------------------------------------------------------
# MapLayoutSpec.json Export
# ---------------------------------------------------------------------------
def export_layout_spec():
    rooms = [
        {"id": "LiftLobby", "name": "Lift Lobby (Start/Exit)", "bounds_xy": [-20, -12, -16, -8], "floor_z": 0.0},
        {"id": "WestAccessHall", "name": "West Access Hall", "bounds_xy": [-20, -12, -8, +2], "floor_z": 0.0},
        {"id": "SecurityCheckpoint", "name": "Security Checkpoint", "bounds_xy": [-12, -4, -16, -6], "floor_z": 0.0},
        {"id": "CentralAtrium", "name": "Central Atrium / Triage", "bounds_xy": [-4, +8, -14, -4], "floor_z": 0.0,
         "note": "L-shaped: main [-4..4, -14..-4], NE bay [4..8, -9..-4]"},
        {"id": "MainSpine", "name": "Main Spine Corridor", "bounds_xy": [-12, +12, -4, +2], "floor_z": 0.0},
        {"id": "GeneratorRoom", "name": "Generator Room (Breaker #1)", "bounds_xy": [-20, -12, +2, +14], "floor_z": 0.0},
        {"id": "AnechoicLab", "name": "Anechoic Acoustic Lab (Breaker #2)", "bounds_xy": [-10, +6, +4, +16], "floor_z": 0.0},
        {"id": "ContainmentBay", "name": "Containment Cryo Bay (Monster Origin)", "bounds_xy": [+8, +20, +4, +16], "floor_z": 0.0},
        {"id": "ServerArchive", "name": "Server & Telemetry Archive", "bounds_xy": [+12, +20, -8, +2], "floor_z": 0.0},
        {"id": "FloodedTunnel", "name": "Flooded Maintenance Tunnel (Breaker #3)", "bounds_xy": [+4, +20, -16, -9],
         "floor_z": BASIN_FLOOR_Z, "water_z": BASIN_WATER_Z},
    ]
    spec = {
        "project": "EchoOfFloor",
        "floor": "B4",
        "footprint_blender": {"x": [-22.0, 22.0], "y": [-18.0, 18.0], "z": [SLAB_BOT_Z, CEIL_Z]},
        "wall_thickness": WALL_T,
        "doorway_default": {"width": DOOR_W, "height": DOOR_H},
        "axis_convention": {
            "blender": "Right-handed Z-up; anchor local -Y is semantic forward/facing.",
            "fbx_export": "axis_forward='-Z', axis_up='Y', bake_space_transform=True",
            "unity_note": "Embedded Empty anchors preserve exact facing directly upon Unity FBX import."
        },
        "rooms": rooms,
        "openings": DOORWAY_RECORDS,
        "acoustic_zones": [
            {"name": "WaterZone_Spine_01", "surface": "Water", "bounds_xy": [-6.0, 0.0, -2.55, 0.55], "z": 0.015},
            {"name": "WaterZone_Spine_02", "surface": "Water", "bounds_xy": [4.0, 9.0, -2.25, 0.65], "z": 0.015},
            {"name": "WaterZone_FloodedTunnel", "surface": "Water", "bounds_xy": [4.18, 19.82, -15.82, -9.18], "z": BASIN_WATER_Z},
            {"name": "WaterZone_ContainmentLeak", "surface": "Water", "bounds_xy": [12.3, 15.7, 9.45, 12.15], "z": 0.015},
            {"name": "GrateZone_Spine_S", "surface": "Grate", "bounds_xy": [-11.5, 11.5, -3.4, -2.8], "z": 0.0},
            {"name": "GrateZone_Spine_N", "surface": "Grate", "bounds_xy": [-11.5, 11.5, 0.8, 1.4], "z": 0.0},
            {"name": "GrateZone_TunnelCatwalk", "surface": "Grate", "bounds_xy": [5.2, 19.82, -11.9, -10.5], "z": 0.025},
            {"name": "AnechoicChamber", "surface": "AcousticDamp", "bounds_xy": [-10.0, 6.0, 4.0, 16.0], "z": 0.0},
        ],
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
    # Prefer BLENDER_EEVEE on headless Linux with hardware GL (AMD R9 M360) for crisp 10x faster renders,
    # falling back to Cycles CPU if EEVEE is unavailable.
    use_cycles = ('--cycles' in sys.argv)
    if not use_cycles:
        try:
            scene.render.engine = 'BLENDER_EEVEE'
            if hasattr(scene.eevee, "taa_render_samples"):
                scene.eevee.taa_render_samples = 32
            if hasattr(scene.eevee, "use_raytracing"):
                scene.eevee.use_raytracing = False
            print("[Render] Using BLENDER_EEVEE (32 samples)", flush=True)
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
    cd.clip_end = 200.0
    obj = bpy.data.objects.new(name, cd)
    obj.location = Vector(loc)
    direction = Vector(target) - Vector(loc)
    obj.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
    col.objects.link(obj)
    return obj


def save_render(scene, cam, filename):
    import time
    t0 = time.time()
    scene.camera = cam
    path_proj = os.path.join(RENDER_DIR, filename)
    path_art = os.path.join(ARTIFACT_DIR, filename)
    scene.render.filepath = path_proj
    print(f"[Render] Rendering {filename} ...", flush=True)
    bpy.ops.render.render(write_still=True)
    shutil.copy2(path_proj, path_art)
    print(f"[Render] Saved {path_proj} & {path_art} ({time.time() - t0:.1f}s)", flush=True)


def render_verification_shots(col_ceil, col_anchors):
    scene = bpy.context.scene
    configure_render_engine(scene)

    # Dark horror ambient world
    world = bpy.data.worlds.new("B4_World")
    scene.world = world
    if not world.node_tree:
        world.use_nodes = True
    bg = next(n for n in world.node_tree.nodes if n.type == 'BACKGROUND')
    bg.inputs['Color'].default_value = (0.012, 0.016, 0.024, 1.0)
    bg.inputs['Strength'].default_value = 0.45

    col_render = get_collection("Render_Rig")

    # Hide anchor empties visually
    col_anchors.hide_render = True

    # ---- Shot 1: Top-down Isometric Cutaway (ceiling hidden) ----
    col_ceil.hide_render = True
    lights_cut = []
    lights_cut.append(add_light("Cut_Sun", 'SUN', (0, 0, 25), (38, -22, 35), 2.5, (0.76, 0.86, 1.0), spec=0.12, col=col_render))
    lights_cut.append(add_light("Cut_FillLobby", 'AREA', (-16, -12, 6.5), (0, 0, 0), 900, (0.78, 0.88, 1.0), size=5.5, spec=0.03, col=col_render))
    lights_cut.append(add_light("Cut_FillSpine", 'AREA', (0, -1, 6.5), (0, 0, 0), 1400, (0.72, 0.86, 1.0), size=10.0, spec=0.03, col=col_render))
    lights_cut.append(add_light("Cut_FillAtrium", 'AREA', (0, -9, 6.5), (0, 0, 0), 1100, (0.85, 0.90, 0.98), size=6.5, spec=0.03, col=col_render))
    lights_cut.append(add_light("Cut_GenAmber", 'AREA', (-16, 8, 5.5), (0, 0, 0), 1000, (1.0, 0.65, 0.30), size=5.0, spec=0.03, col=col_render))
    lights_cut.append(add_light("Cut_AnechoicCyan", 'AREA', (-2, 10, 5.5), (0, 0, 0), 1200, (0.35, 0.85, 1.0), size=6.5, spec=0.03, col=col_render))
    lights_cut.append(add_light("Cut_ContainRed", 'AREA', (14, 10.5, 5.5), (0, 0, 0), 1250, (1.0, 0.28, 0.24), size=5.5, spec=0.03, col=col_render))
    lights_cut.append(add_light("Cut_ServerBlue", 'AREA', (16, -3, 5.5), (0, 0, 0), 950, (0.32, 0.65, 1.0), size=5.0, spec=0.03, col=col_render))
    lights_cut.append(add_light("Cut_TunnelAmber", 'AREA', (12, -12.5, 5.2), (0, 0, 0), 1100, (0.95, 0.62, 0.28), size=6.0, spec=0.03, col=col_render))

    cam_cut = make_camera("Cam_Cutaway", (0.0, -16.5, 44.0), (0.0, 0.0, 0.0), ortho_scale=51.5, col=col_render)
    save_render(scene, cam_cut, "map_floorplan_cutaway.png")

    for l in lights_cut:
        bpy.data.objects.remove(l, do_unlink=True)

    # ---- Shot 2: Eye-level Horror Perspective down Main Spine Corridor ----
    col_ceil.hide_render = False
    lights_spine = []
    lights_spine.append(add_light("Sp_Cyan1", 'POINT', (-7.5, -1.0, 2.85), (0, 0, 0), 175, (0.35, 0.88, 1.0), size=0.45, spec=0.07, col=col_render))
    lights_spine.append(add_light("Sp_Warm1", 'POINT', (-1.5, -1.0, 2.85), (0, 0, 0), 220, (1.0, 0.62, 0.28), size=0.55, spec=0.08, col=col_render))
    lights_spine.append(add_light("Sp_Cyan2", 'POINT', (+4.8, -1.0, 2.85), (0, 0, 0), 190, (0.32, 0.84, 1.0), size=0.45, spec=0.07, col=col_render))
    lights_spine.append(add_light("Sp_RedEnd", 'POINT', (+12.2, -1.0, 2.35), (0, 0, 0), 255, (1.0, 0.24, 0.20), size=0.60, spec=0.10, col=col_render))
    lights_spine.append(add_light("Sp_RimAtrium", 'POINT', (+1.5, -5.8, 2.2), (0, 0, 0), 140, (0.85, 0.62, 0.35), size=0.5, spec=0.08, col=col_render))
    lights_spine.append(add_light("Sp_LowRim", 'POINT', (-4.2, -1.8, 0.65), (0, 0, 0), 48, (0.30, 0.78, 1.0), size=0.35, spec=0.22, col=col_render))

    cam_spine = make_camera("Cam_Spine", (-11.1, -1.15, 1.62), (+6.5, -0.75, 1.48), lens=21.0, col=col_render)
    save_render(scene, cam_spine, "map_spine_corridor.png")

    for l in lights_spine:
        bpy.data.objects.remove(l, do_unlink=True)

    # ---- Shot 3: Interior View — Anechoic Foam Lab looking into Containment Cryo Bay ----
    lights_lab = []
    # Foreground cool cyan sculpting pyramid foam wedges
    lights_lab.append(add_light("Lab_CyanKey", 'AREA', (-4.5, +8.5, 2.8), (15, -35, -35), 260, (0.30, 0.88, 1.0), size=2.4, col=col_render))
    lights_lab.append(add_light("Lab_CyanRim", 'POINT', (-0.5, +13.5, 2.2), (0, 0, 0), 140, (0.42, 0.85, 1.0), size=0.5, col=col_render))
    lights_lab.append(add_light("Lab_Plinth", 'SPOT', (-2.0, +10.0, 3.15), (0, 0, 0), 220, (0.75, 0.92, 1.0), size=0.35, spot_deg=55, col=col_render))
    # Dramatic crimson alarm glow inside Containment Bay visible straight through the armored glass!
    lights_lab.append(add_light("Con_RedKey", 'AREA', (+14.0, +11.8, 2.75), (25, 0, 0), 540, (1.0, 0.22, 0.18), size=3.2, spec=0.06, col=col_render))
    lights_lab.append(add_light("Con_RedBack", 'POINT', (+17.5, +12.5, 2.0), (0, 0, 0), 280, (1.0, 0.20, 0.16), size=0.5, spec=0.04, col=col_render))
    lights_lab.append(add_light("Con_CyanFill", 'POINT', (+10.5, +7.2, 2.4), (0, 0, 0), 150, (0.35, 0.78, 1.0), size=0.6, spec=0.08, col=col_render))

    cam_lab = make_camera("Cam_AnechoicContain", (-6.2, +6.6, 1.76), (+12.5, +11.4, 1.62), lens=20.0, col=col_render)
    save_render(scene, cam_lab, "map_anechoic_containment.png")

    # Restore ceiling visibility for clean .blend state
    col_ceil.hide_render = False
    col_anchors.hide_render = False


# ---------------------------------------------------------------------------
# Main Build Pipeline
# ---------------------------------------------------------------------------
def main():
    if '--render-only' in sys.argv:
        print("=== Echo of Floor — Render Only from saved .blend ===", flush=True)
        bpy.ops.wm.open_mainfile(filepath=BLEND_OUT)
        mat_g = bpy.data.materials.get("Mat_Glass")
        if mat_g:
            bsdf = get_principled(mat_g)
            bsdf.inputs['Alpha'].default_value = 0.24
            if hasattr(mat_g, "surface_render_method"):
                mat_g.surface_render_method = 'BLENDED'
            elif hasattr(mat_g, "blend_method"):
                mat_g.blend_method = 'BLEND'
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

    print("=== Echo of Floor — Building Floor B4 Map ===", flush=True)
    clear_scene()

    col_arch = get_collection("FloorB4_Architecture")
    col_ceil = get_collection("Ceiling_System")
    col_anchors = get_collection("FloorB4_Anchors")
    col_coll = get_collection("FloorB4_Colliders")
    col_water = get_collection("FloorB4_WaterZones")

    mats = build_materials()
    build_wall_specs()

    bm_coll = build_walls_and_openings(mats, col_arch, col_coll)
    build_floors_and_water(mats, col_arch, col_coll, col_water, bm_coll)
    build_ceiling_and_mep(mats, col_ceil, col_coll, bm_coll)
    build_anechoic_foam(mats, col_arch)

    finalize_bmesh(bm_coll, "FloorB4_Colliders_Mesh", mats['metal'], col_coll, uv_scale=0.5)
    build_anchors(col_anchors)

    # Stats check before export
    arch_tris, arch_verts, n_anchors, min_v, max_v = calc_stats([col_arch, col_ceil, col_anchors])
    coll_tris, coll_verts, _, _, _ = calc_stats([col_coll])
    wz_tris, wz_verts, _, _, _ = calc_stats([col_water])
    print(f"[Stats] Architecture+Ceiling: {arch_tris:,} tris, {arch_verts:,} verts, {n_anchors} anchors")
    print(f"[Stats] Bounding Box: min=({min_v.x:.2f}, {min_v.y:.2f}, {min_v.z:.2f}) max=({max_v.x:.2f}, {max_v.y:.2f}, {max_v.z:.2f})")
    print(f"[Stats] Colliders: {coll_tris:,} tris, {coll_verts:,} verts")
    print(f"[Stats] WaterZones: {wz_tris:,} tris, {wz_verts:,} verts")

    # Export FBX files BEFORE creating temporary render lighting rig
    n_sel = select_collection_objects([col_arch, col_ceil, col_anchors])
    export_fbx_selection(FBX_ARCH_OUT, obj_types={'MESH', 'EMPTY'})
    print(f"[Export] {FBX_ARCH_OUT} ({n_sel} objects, {os.path.getsize(FBX_ARCH_OUT):,} bytes)")

    n_sel = select_collection_objects([col_coll])
    export_fbx_selection(FBX_COLL_OUT, obj_types={'MESH'})
    print(f"[Export] {FBX_COLL_OUT} ({n_sel} objects, {os.path.getsize(FBX_COLL_OUT):,} bytes)")

    n_sel = select_collection_objects([col_water])
    export_fbx_selection(FBX_WATER_OUT, obj_types={'MESH'})
    print(f"[Export] {FBX_WATER_OUT} ({n_sel} objects, {os.path.getsize(FBX_WATER_OUT):,} bytes)")

    # Export Layout Spec JSON
    export_layout_spec()
    print(f"[Export] {SPEC_OUT} ({os.path.getsize(SPEC_OUT):,} bytes)")

    # Save master .blend cleanly before adding temporary render lighting
    bpy.ops.wm.save_as_mainfile(filepath=BLEND_OUT)
    print(f"[Save] {BLEND_OUT} ({os.path.getsize(BLEND_OUT):,} bytes)", flush=True)

    # Hide colliders & water triggers during verification renders so they don't block the camera!
    col_coll.hide_render = True
    col_water.hide_render = True
    col_coll.hide_viewport = True
    col_water.hide_viewport = True

    # Render 3 verification shots
    render_verification_shots(col_ceil, col_anchors)

    print("=== Floor B4 Map Build Complete ===", flush=True)


if __name__ == "__main__":
    main()
