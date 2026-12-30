#!/usr/bin/env python3
"""
build_props.py — Procedural builder for 17 industrial horror props
for «Эхо Этажа» (Echo of Floor) — Unity URP + Blender 5.3.1 headless.

Run:
    /usr/bin/blender --background --python /home/honey/EchoOfFloor/Blender/build_props.py

Coordinate & Pivot Convention (Blender -> Unity FBX axis_forward='-Z', axis_up='Y'):
    - Every prop's FRONT faces Blender -Y (maps to Unity +Z / transform.forward).
    - Up is Blender +Z (maps to Unity +Y).
    - Floor props: pivoted at center-bottom (Z = 0 resting cleanly on floor).
    - Wall-mounted props (Prop_BreakerBox, Prop_EmergencyLight): pivoted at center
      of back mounting plate (Y = 0), extending toward -Y (faces -Y in Blender / +Z in Unity).
    - Prop_ThrownNut: centered at (0, 0, 0).
    - Prop_HandheldSonar: first-person viewmodel, right-hand grip centered at (0, 0, 0),
      parabolic emitter pointing -Y (Unity +Z away from player), dial facing +Y (toward camera).
"""

import math
import os
import random
import sys

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

# ---------------------------------------------------------------------------
# Output paths
# ---------------------------------------------------------------------------
ROOT_DIR = "/home/honey/EchoOfFloor"
BLEND_OUT = os.path.join(ROOT_DIR, "Blender", "EchoOfFloor_Props.blend")
FBX_DIR = os.path.join(ROOT_DIR, "Assets", "Models", "Props")
RENDERS_DIR = os.path.join(ROOT_DIR, "Renders")
ARTIFACT_DIR = os.path.join(ROOT_DIR, "Build", "BlenderProofs")

os.makedirs(FBX_DIR, exist_ok=True)
os.makedirs(RENDERS_DIR, exist_ok=True)
os.makedirs(ARTIFACT_DIR, exist_ok=True)


# ---------------------------------------------------------------------------
# Scene reset & utility helpers
# ---------------------------------------------------------------------------
def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def get_or_create_collection(name, parent=None):
    if name in bpy.data.collections:
        return bpy.data.collections[name]
    col = bpy.data.collections.new(name)
    if parent is None:
        bpy.context.scene.collection.children.link(col)
    else:
        parent.children.link(col)
    return col


def link_to_collection(obj, col):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)


# ---------------------------------------------------------------------------
# PBR Material library (Blender 5.3.1 safe — lookup BSDF by node.type)
# ---------------------------------------------------------------------------
MATS = {}


def _get_bsdf(mat):
    return next(n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')


def _set_input(node, names, value):
    for n in names:
        if n in node.inputs:
            node.inputs[n].default_value = value
            return True
    return False


def _make_mat(
    name,
    base_color=(0.5, 0.5, 0.5, 1.0),
    metallic=0.0,
    roughness=0.5,
    emission=None,
    emission_strength=0.0,
    transmission=0.0,
    alpha=1.0,
    ior=1.45,
    noise_scale=18.0,
    noise_color_var=0.0,
    noise_rough_var=0.0,
    bump_strength=0.0,
    bump_scale=40.0,
    blend_mode=None,
):
    if name in bpy.data.materials:
        mat = bpy.data.materials[name]
    else:
        mat = bpy.data.materials.new(name=name)
        if not getattr(mat, "use_nodes", True):
            mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new('ShaderNodeOutputMaterial')
    out.location = (500, 0)
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.location = (180, 0)
    nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])

    _set_input(bsdf, ['Base Color'], base_color)
    _set_input(bsdf, ['Metallic'], metallic)
    _set_input(bsdf, ['Roughness'], roughness)
    _set_input(bsdf, ['IOR'], ior)
    _set_input(bsdf, ['Alpha'], alpha)

    if transmission > 0.0:
        _set_input(bsdf, ['Transmission Weight', 'Transmission'], transmission)

    if emission is not None and emission_strength > 0.0:
        _set_input(bsdf, ['Emission Color', 'Emission'], emission)
        _set_input(bsdf, ['Emission Strength'], emission_strength)

    # Subtle procedural detail for rich renders without breaking Unity FBX export
    if noise_color_var > 0.0 or noise_rough_var > 0.0 or bump_strength > 0.0:
        tex_coord = nt.nodes.new('ShaderNodeTexCoord')
        tex_coord.location = (-780, 0)
        noise = nt.nodes.new('ShaderNodeTexNoise')
        noise.location = (-520, 80)
        noise.inputs['Scale'].default_value = noise_scale
        noise.inputs['Detail'].default_value = 3.0
        noise.inputs['Roughness'].default_value = 0.58
        nt.links.new(tex_coord.outputs['Object'], noise.inputs['Vector'])

        if noise_color_var > 0.0:
            mix = nt.nodes.new('ShaderNodeMix')
            mix.data_type = 'RGBA'
            mix.location = (-160, 180)
            c1 = tuple(max(0.0, c * (1.0 - noise_color_var)) for c in base_color[:3]) + (1.0,)
            c2 = tuple(min(1.0, c * (1.0 + noise_color_var)) for c in base_color[:3]) + (1.0,)
            mix.inputs['A'].default_value = c1
            mix.inputs['B'].default_value = c2
            nt.links.new(noise.outputs['Fac'], mix.inputs['Factor'])
            nt.links.new(mix.outputs['Result'], bsdf.inputs['Base Color'])

        if noise_rough_var > 0.0:
            mr = nt.nodes.new('ShaderNodeMapRange')
            mr.location = (-160, -20)
            mr.inputs['To Min'].default_value = max(0.04, roughness - noise_rough_var)
            mr.inputs['To Max'].default_value = min(0.98, roughness + noise_rough_var)
            nt.links.new(noise.outputs['Fac'], mr.inputs['Value'])
            nt.links.new(mr.outputs['Result'], bsdf.inputs['Roughness'])

        if bump_strength > 0.0:
            bnoise = nt.nodes.new('ShaderNodeTexNoise')
            bnoise.location = (-520, -220)
            bnoise.inputs['Scale'].default_value = bump_scale
            bnoise.inputs['Detail'].default_value = 4.0
            bnoise.inputs['Roughness'].default_value = 0.60
            nt.links.new(tex_coord.outputs['Object'], bnoise.inputs['Vector'])
            bump = nt.nodes.new('ShaderNodeBump')
            bump.location = (-140, -260)
            bump.inputs['Strength'].default_value = bump_strength
            bump.inputs['Distance'].default_value = 0.008
            nt.links.new(bnoise.outputs['Fac'], bump.inputs['Height'])
            nt.links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])

    if blend_mode is not None and hasattr(mat, 'surface_render_method'):
        try:
            mat.surface_render_method = blend_mode
        except Exception:
            pass

    MATS[name] = mat
    return mat


def build_materials():
    # 12 Required Named PBR Materials
    _make_mat(
        'Mat_PaintedSteel',
        base_color=(0.17, 0.22, 0.25, 1.0),
        metallic=0.58,
        roughness=0.40,
        noise_scale=9.0,
        noise_color_var=0.22,
        noise_rough_var=0.14,
        bump_strength=0.10,
        bump_scale=35.0,
    )
    _make_mat(
        'Mat_RustyMetal',
        base_color=(0.24, 0.115, 0.072, 1.0),
        metallic=0.42,
        roughness=0.78,
        noise_scale=12.0,
        noise_color_var=0.42,
        noise_rough_var=0.16,
        bump_strength=0.26,
        bump_scale=48.0,
    )
    _make_mat(
        'Mat_RubberDark',
        base_color=(0.048, 0.052, 0.056, 1.0),
        metallic=0.02,
        roughness=0.86,
        noise_scale=32.0,
        noise_color_var=0.10,
        noise_rough_var=0.08,
        bump_strength=0.09,
        bump_scale=90.0,
    )
    _make_mat(
        'Mat_HazardYellow',
        base_color=(0.82, 0.56, 0.05, 1.0),
        metallic=0.12,
        roughness=0.46,
        noise_scale=14.0,
        noise_color_var=0.20,
        noise_rough_var=0.14,
        bump_strength=0.10,
        bump_scale=42.0,
    )
    _make_mat(
        'Mat_GlassClear',
        base_color=(0.68, 0.89, 0.94, 1.0),
        metallic=0.0,
        roughness=0.07,
        transmission=0.88,
        alpha=0.34,
        ior=1.51,
        blend_mode='BLENDED',
    )
    _make_mat(
        'Mat_LED_Cyan',
        base_color=(0.06, 0.88, 1.0, 1.0),
        metallic=0.0,
        roughness=0.12,
        emission=(0.05, 0.92, 1.0, 1.0),
        emission_strength=14.0,
    )
    _make_mat(
        'Mat_LED_Red',
        base_color=(1.0, 0.08, 0.05, 1.0),
        metallic=0.0,
        roughness=0.12,
        emission=(1.0, 0.09, 0.05, 1.0),
        emission_strength=13.0,
    )
    _make_mat(
        'Mat_LED_Green',
        base_color=(0.10, 0.95, 0.28, 1.0),
        metallic=0.0,
        roughness=0.12,
        emission=(0.12, 1.0, 0.30, 1.0),
        emission_strength=11.0,
    )
    _make_mat(
        'Mat_CopperBrass',
        base_color=(0.74, 0.49, 0.19, 1.0),
        metallic=0.95,
        roughness=0.30,
        noise_scale=18.0,
        noise_color_var=0.16,
        noise_rough_var=0.10,
        bump_strength=0.06,
        bump_scale=60.0,
    )
    _make_mat(
        'Mat_ConcreteBase',
        base_color=(0.28, 0.28, 0.27, 1.0),
        metallic=0.0,
        roughness=0.92,
        noise_scale=16.0,
        noise_color_var=0.22,
        noise_rough_var=0.07,
        bump_strength=0.24,
        bump_scale=55.0,
    )
    _make_mat(
        'Mat_BrushedSteel',
        base_color=(0.58, 0.61, 0.64, 1.0),
        metallic=0.94,
        roughness=0.27,
        noise_scale=24.0,
        noise_color_var=0.12,
        noise_rough_var=0.10,
        bump_strength=0.05,
        bump_scale=110.0,
    )
    _make_mat(
        'Mat_ScreenGlow',
        base_color=(0.08, 0.32, 0.28, 1.0),
        metallic=0.0,
        roughness=0.10,
        emission=(0.10, 0.85, 0.68, 1.0),
        emission_strength=5.5,
    )
    # Auxiliary industrial accent materials for stronger visual separation
    _make_mat(
        'Mat_DarkIron',
        base_color=(0.09, 0.098, 0.108, 1.0),
        metallic=0.78,
        roughness=0.46,
        noise_scale=15.0,
        noise_color_var=0.18,
        noise_rough_var=0.12,
        bump_strength=0.12,
        bump_scale=44.0,
    )
    _make_mat(
        'Mat_PaintedRed',
        base_color=(0.58, 0.08, 0.06, 1.0),
        metallic=0.22,
        roughness=0.38,
        noise_scale=16.0,
        noise_color_var=0.18,
        noise_rough_var=0.12,
        bump_strength=0.07,
        bump_scale=48.0,
    )
    _make_mat(
        'Mat_PaperOffwhite',
        base_color=(0.76, 0.72, 0.62, 1.0),
        metallic=0.0,
        roughness=0.88,
        noise_scale=22.0,
        noise_color_var=0.08,
    )
    _make_mat(
        'Mat_WarmBulb',
        base_color=(1.0, 0.82, 0.45, 1.0),
        metallic=0.0,
        roughness=0.15,
        emission=(1.0, 0.78, 0.38, 1.0),
        emission_strength=10.0,
    )


# ---------------------------------------------------------------------------
# BMesh geometry builder (fast, clean, bevel-aware, auto box-UV)
# ---------------------------------------------------------------------------
def apply_box_uv(bm, scale=1.0):
    uv_layer = bm.loops.layers.uv.verify()
    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in f.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                loop[uv_layer].uv = (co.x * scale, co.y * scale)
            elif ax >= ay and ax >= az:
                loop[uv_layer].uv = (co.y * scale, co.z * scale)
            else:
                loop[uv_layer].uv = (co.x * scale, co.z * scale)


class MeshBuilder:
    """Collects sub-meshes with distinct materials, then builds one clean Blender object."""

    def __init__(self, name):
        self.name = name
        self.bm = bmesh.new()
        self.mat_list = []
        self.mat_map = {}

    def _mat_idx(self, mat_name):
        if mat_name not in self.mat_map:
            self.mat_map[mat_name] = len(self.mat_list)
            self.mat_list.append(MATS[mat_name])
        return self.mat_map[mat_name]

    def _finalize_geom(self, verts, mat_name, smooth=False, bevel=0.0, bevel_segs=2, transform=None):
        vset = set(verts)
        faces = [f for f in self.bm.faces if all(v in vset for v in f.verts)]
        edges = [e for e in self.bm.edges if e.verts[0] in vset and e.verts[1] in vset]
        if bevel > 0.0 and edges:
            sharp_edges = [e for e in edges if e.is_valid and not e.is_boundary and e.calc_face_angle(0.0) > math.radians(32.0)]
            if sharp_edges:
                res = bmesh.ops.bevel(
                    self.bm,
                    geom=sharp_edges,
                    offset=bevel,
                    segments=bevel_segs,
                    profile=0.5,
                    affect='EDGES',
                    clamp_overlap=True,
                )
                new_verts = set(v for v in res.get('verts', []))
                vset = {v for v in (vset | new_verts) if v.is_valid}
                faces = [f for f in self.bm.faces if f.is_valid and all(v in vset for v in f.verts)]
        if transform is not None:
            valid_verts = [v for v in vset if v.is_valid]
            bmesh.ops.transform(self.bm, matrix=transform, verts=valid_verts)
        mi = self._mat_idx(mat_name)
        for f in faces:
            if f.is_valid:
                f.material_index = mi
                f.smooth = smooth
        return faces

    def add_box(self, size, loc=(0, 0, 0), rot=(0, 0, 0), mat='Mat_PaintedSteel', bevel=0.006, segs=2, smooth=False):
        sx, sy, sz = size
        m_scale = Matrix.Diagonal((sx, sy, sz, 1.0))
        res = bmesh.ops.create_cube(self.bm, size=1.0, matrix=m_scale)
        verts = res['verts']
        xf = Matrix.Translation(loc) @ Euler(rot, 'XYZ').to_matrix().to_4x4()
        return self._finalize_geom(verts, mat, smooth=smooth, bevel=bevel, bevel_segs=segs, transform=xf)

    def add_cyl(
        self,
        radius,
        depth,
        loc=(0, 0, 0),
        rot=(0, 0, 0),
        segs=20,
        r2=None,
        mat='Mat_BrushedSteel',
        smooth=True,
        bevel=0.0,
        bevel_segs=1,
        cap_ends=True,
    ):
        if r2 is None:
            r2 = radius
        res = bmesh.ops.create_cone(
            self.bm,
            cap_ends=cap_ends,
            cap_tris=False,
            segments=segs,
            radius1=radius,
            radius2=r2,
            depth=depth,
        )
        verts = res['verts']
        xf = Matrix.Translation(loc) @ Euler(rot, 'XYZ').to_matrix().to_4x4()
        return self._finalize_geom(verts, mat, smooth=smooth, bevel=bevel, bevel_segs=bevel_segs, transform=xf)

    def add_sphere(self, radius, loc=(0, 0, 0), scale=(1, 1, 1), rot=(0, 0, 0), u_segs=16, v_segs=10, mat='Mat_LED_Cyan', smooth=True):
        res = bmesh.ops.create_uvsphere(self.bm, u_segments=u_segs, v_segments=v_segs, radius=radius)
        verts = res['verts']
        xf = Matrix.Translation(loc) @ Euler(rot, 'XYZ').to_matrix().to_4x4() @ Matrix.Diagonal((*scale, 1.0))
        return self._finalize_geom(verts, mat, smooth=smooth, transform=xf)

    def add_torus(self, major_r, minor_r, major_segs=28, minor_segs=10, loc=(0, 0, 0), rot=(0, 0, 0), mat='Mat_DarkIron', smooth=True, arc=math.tau):
        closed = abs(arc - math.tau) < 1e-4
        steps = major_segs if closed else major_segs + 1
        rings = []
        for i in range(steps):
            theta = (i / major_segs) * arc
            ct, st = math.cos(theta), math.sin(theta)
            ring = []
            for j in range(minor_segs):
                phi = (j / minor_segs) * math.tau
                cp, sp = math.cos(phi), math.sin(phi)
                x = (major_r + minor_r * cp) * ct
                y = (major_r + minor_r * cp) * st
                z = minor_r * sp
                ring.append(self.bm.verts.new((x, y, z)))
            rings.append(ring)

        new_faces = []
        ring_count = major_segs if closed else major_segs
        for i in range(ring_count):
            r0 = rings[i]
            r1 = rings[(i + 1) % len(rings)]
            for j in range(minor_segs):
                jn = (j + 1) % minor_segs
                new_faces.append(self.bm.faces.new((r0[j], r1[j], r1[jn], r0[jn])))
        if not closed:
            new_faces.append(self.bm.faces.new(list(reversed(rings[0]))))
            new_faces.append(self.bm.faces.new(rings[-1]))

        xf = Matrix.Translation(loc) @ Euler(rot, 'XYZ').to_matrix().to_4x4()
        all_v = [v for r in rings for v in r]
        bmesh.ops.transform(self.bm, matrix=xf, verts=all_v)
        mi = self._mat_idx(mat)
        for f in new_faces:
            f.material_index = mi
            f.smooth = smooth
        return new_faces

    def add_hollow_cyl(self, r_out, r_in, depth, segs=32, loc=(0, 0, 0), rot=(0, 0, 0), mat='Mat_GlassClear', smooth=True, arc=math.tau):
        closed = abs(arc - math.tau) < 1e-4
        steps = segs if closed else segs + 1
        hz = depth * 0.5
        ob, ot, ib, it = [], [], [], []
        for i in range(steps):
            a = (i / segs) * arc
            ca, sa = math.cos(a), math.sin(a)
            ob.append(self.bm.verts.new((r_out * ca, r_out * sa, -hz)))
            ot.append(self.bm.verts.new((r_out * ca, r_out * sa, hz)))
            ib.append(self.bm.verts.new((r_in * ca, r_in * sa, -hz)))
            it.append(self.bm.verts.new((r_in * ca, r_in * sa, hz)))

        faces = []
        for i in range(segs):
            ni = (i + 1) % steps
            faces.append(self.bm.faces.new((ob[i], ob[ni], ot[ni], ot[i])))
            faces.append(self.bm.faces.new((ib[ni], ib[i], it[i], it[ni])))
            faces.append(self.bm.faces.new((ot[i], ot[ni], it[ni], it[i])))
            faces.append(self.bm.faces.new((ib[i], ib[ni], ob[ni], ob[i])))
        if not closed:
            faces.append(self.bm.faces.new((ib[0], ob[0], ot[0], it[0])))
            faces.append(self.bm.faces.new((ob[-1], ib[-1], it[-1], ot[-1])))

        xf = Matrix.Translation(loc) @ Euler(rot, 'XYZ').to_matrix().to_4x4()
        all_v = ob + ot + ib + it
        bmesh.ops.transform(self.bm, matrix=xf, verts=all_v)
        mi = self._mat_idx(mat)
        for f in faces:
            f.material_index = mi
            f.smooth = smooth
        return faces

    def add_tube_path(self, points, radius=0.02, segs=10, mat='Mat_RubberDark', smooth=True):
        """Sweeps a smooth circular tube along a 3D polyline."""
        if len(points) < 2:
            return []
        pts = [Vector(p) for p in points]
        rings = []
        prev_n = Vector((0, 0, 1))
        for i, p in enumerate(pts):
            if i == 0:
                t = (pts[1] - pts[0]).normalized()
            elif i == len(pts) - 1:
                t = (pts[-1] - pts[-2]).normalized()
            else:
                t = (pts[i + 1] - pts[i - 1]).normalized()
            if t.length < 1e-6:
                t = Vector((0, 0, 1))
            # Parallel-transport style frame
            ref = prev_n if abs(prev_n.dot(t)) < 0.94 else (Vector((1, 0, 0)) if abs(t.x) < 0.9 else Vector((0, 1, 0)))
            n = (ref - t * ref.dot(t)).normalized()
            b = t.cross(n).normalized()
            prev_n = n
            ring = []
            for j in range(segs):
                a = (j / segs) * math.tau
                off = (n * math.cos(a) + b * math.sin(a)) * radius
                ring.append(self.bm.verts.new(p + off))
            rings.append(ring)

        faces = []
        for i in range(len(rings) - 1):
            r0, r1 = rings[i], rings[i + 1]
            for j in range(segs):
                jn = (j + 1) % segs
                faces.append(self.bm.faces.new((r0[j], r1[j], r1[jn], r0[jn])))
        faces.append(self.bm.faces.new(list(reversed(rings[0]))))
        faces.append(self.bm.faces.new(rings[-1]))

        mi = self._mat_idx(mat)
        for f in faces:
            f.material_index = mi
            f.smooth = smooth
        return faces

    def add_pipe_between(self, p0, p1, radius=0.02, segs=12, mat='Mat_DarkIron', smooth=True):
        v0, v1 = Vector(p0), Vector(p1)
        d = v1 - v0
        length = d.length
        if length < 1e-5:
            return []
        mid = (v0 + v1) * 0.5
        quat = Vector((0, 0, 1)).rotation_difference(d.normalized())
        res = bmesh.ops.create_cone(
            self.bm,
            cap_ends=True,
            cap_tris=False,
            segments=segs,
            radius1=radius,
            radius2=radius,
            depth=length,
        )
        verts = res['verts']
        xf = Matrix.Translation(mid) @ quat.to_matrix().to_4x4()
        return self._finalize_geom(verts, mat, smooth=smooth, transform=xf)

    def add_parabolic_dish(
        self,
        radius=1.0,
        depth=0.38,
        thickness=0.032,
        radial_segs=36,
        ring_segs=10,
        loc=(0, 0, 0),
        rot=(0, 0, 0),
        mat_front='Mat_BrushedSteel',
        mat_back='Mat_PaintedSteel',
    ):
        """Creates a double-walled parabolic dish opening toward +Z before rotation."""
        front_rings = []
        back_rings = []
        for ri in range(1, ring_segs + 1):
            frac = ri / ring_segs
            r = radius * frac
            z_f = depth * (frac ** 2)
            fr, br = [], []
            for si in range(radial_segs):
                a = (si / radial_segs) * math.tau
                ca, sa = math.cos(a), math.sin(a)
                fr.append(self.bm.verts.new((r * ca, r * sa, z_f)))
                br.append(self.bm.verts.new((r * ca, r * sa, z_f - thickness)))
            front_rings.append(fr)
            back_rings.append(br)
        vf_center = self.bm.verts.new((0, 0, 0))
        vb_center = self.bm.verts.new((0, 0, -thickness))

        mi_f = self._mat_idx(mat_front)
        mi_b = self._mat_idx(mat_back)
        faces_f = []
        faces_b = []

        for si in range(radial_segs):
            sn = (si + 1) % radial_segs
            faces_f.append(self.bm.faces.new((vf_center, front_rings[0][si], front_rings[0][sn])))
            faces_b.append(self.bm.faces.new((vb_center, back_rings[0][sn], back_rings[0][si])))
        for ri in range(len(front_rings) - 1):
            for si in range(radial_segs):
                sn = (si + 1) % radial_segs
                faces_f.append(self.bm.faces.new((
                    front_rings[ri][si],
                    front_rings[ri + 1][si],
                    front_rings[ri + 1][sn],
                    front_rings[ri][sn],
                )))
                faces_b.append(self.bm.faces.new((
                    back_rings[ri][sn],
                    back_rings[ri + 1][sn],
                    back_rings[ri + 1][si],
                    back_rings[ri][si],
                )))
        # Rim cap
        for si in range(radial_segs):
            sn = (si + 1) % radial_segs
            faces_b.append(self.bm.faces.new((
                front_rings[-1][si],
                back_rings[-1][si],
                back_rings[-1][sn],
                front_rings[-1][sn],
            )))

        all_v = [vf_center, vb_center]
        for r in front_rings + back_rings:
            all_v.extend(r)
        xf = Matrix.Translation(loc) @ Euler(rot, 'XYZ').to_matrix().to_4x4()
        bmesh.ops.transform(self.bm, matrix=xf, verts=all_v)

        for f in faces_f:
            f.material_index = mi_f
            f.smooth = True
        for f in faces_b:
            f.material_index = mi_b
            f.smooth = True

    def add_bolt_ring(self, radius, count, z, axis='Z', bolt_r=0.012, bolt_h=0.014, center=(0, 0, 0), mat='Mat_BrushedSteel'):
        cx, cy, cz = center
        for i in range(count):
            a = (i / count) * math.tau
            if axis == 'Z':
                loc = (cx + radius * math.cos(a), cy + radius * math.sin(a), z)
                rot = (0, 0, a)
            elif axis == 'X':
                loc = (z, cy + radius * math.cos(a), cz + radius * math.sin(a))
                rot = (0, math.pi * 0.5, 0)
            else:
                loc = (cx + radius * math.cos(a), z, cz + radius * math.sin(a))
                rot = (math.pi * 0.5, 0, 0)
            self.add_cyl(bolt_r, bolt_h, loc=loc, rot=rot, segs=6, mat=mat, smooth=False)

    def add_handwheel(self, loc, rot=(math.pi * 0.5, 0, 0), radius=0.14, mat_rim='Mat_PaintedRed', mat_hub='Mat_CopperBrass'):
        # Rim
        self.add_torus(radius, 0.016, major_segs=20, minor_segs=8, loc=loc, rot=rot, mat=mat_rim)
        # Hub & 4 spokes transformed by rot
        xf = Matrix.Translation(loc) @ Euler(rot, 'XYZ').to_matrix().to_4x4()
        self.add_cyl(0.028, 0.04, loc=loc, rot=rot, segs=12, mat=mat_hub)
        for i in range(4):
            a = i * math.pi * 0.5
            p0 = xf @ Vector((0, 0, 0))
            p1 = xf @ Vector((radius * math.cos(a), radius * math.sin(a), 0))
            self.add_pipe_between(p0, p1, radius=0.011, segs=8, mat=mat_rim)

    def add_shard(self, pts, thickness=0.014, mat='Mat_GlassClear'):
        """Extrudes a polygonal jagged glass shard from 3D coplanar/near-coplanar pts."""
        if len(pts) < 3:
            return
        vecs = [Vector(p) for p in pts]
        n = (vecs[1] - vecs[0]).cross(vecs[2] - vecs[0])
        if n.length < 1e-6:
            n = Vector((0, 0, 1))
        else:
            n.normalize()
        off = n * thickness
        v_bot = [self.bm.verts.new(p) for p in vecs]
        v_top = [self.bm.verts.new(p + off) for p in vecs]
        faces = [
            self.bm.faces.new(list(reversed(v_bot))),
            self.bm.faces.new(v_top),
        ]
        k = len(vecs)
        for i in range(k):
            ni = (i + 1) % k
            faces.append(self.bm.faces.new((v_bot[i], v_bot[ni], v_top[ni], v_top[i])))
        mi = self._mat_idx(mat)
        for f in faces:
            f.material_index = mi
            f.smooth = False

    def build(self, col, uv_scale=1.5, edge_split_angle=None):
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces)
        apply_box_uv(self.bm, scale=uv_scale)
        mesh = bpy.data.meshes.new(self.name)
        self.bm.to_mesh(mesh)
        self.bm.free()
        for m in self.mat_list:
            mesh.materials.append(m)
        obj = bpy.data.objects.new(self.name, mesh)
        col.objects.link(obj)
        if edge_split_angle is not None:
            mod = obj.modifiers.new(name='EdgeSplit', type='EDGE_SPLIT')
            mod.split_angle = math.radians(edge_split_angle)
            mod.use_edge_angle = True
        return obj


def make_empty(name, loc=(0, 0, 0), rot=(0, 0, 0), col=None, parent=None, size=0.12):
    emp = bpy.data.objects.new(name, None)
    emp.empty_display_type = 'ARROWS'
    emp.empty_display_size = size
    emp.location = loc
    emp.rotation_euler = rot
    if col is not None:
        col.objects.link(emp)
    if parent is not None:
        emp.parent = parent
    return emp


def parent_keep_local(child, parent, local_loc=(0, 0, 0), local_rot=(0, 0, 0)):
    child.parent = parent
    child.location = local_loc
    child.rotation_euler = local_rot


# ---------------------------------------------------------------------------
# 16 Industrial Horror Props
# ---------------------------------------------------------------------------

def build_breaker_box(col):
    """#1 Prop_BreakerBox — wall-mounted (back plate at Y = 0, faces -Y).
    Children: LeverPivot (Empty at hinge axis, holding LeverHandle) & IndicatorLED (Mesh).
    """
    mb = MeshBuilder('Prop_BreakerBox')
    # Back mounting flange plate (strictly Y = -0.018..0.0)
    mb.add_box((0.60, 0.018, 0.84), loc=(0, -0.009, 0), mat='Mat_DarkIron', bevel=0.004)
    # 4 corner mounting bolts on flange
    for sx in (-0.265, 0.265):
        for sz in (-0.385, 0.385):
            mb.add_cyl(0.012, 0.016, loc=(sx, -0.022, sz), rot=(math.pi * 0.5, 0, 0), segs=6, mat='Mat_BrushedSteel', smooth=False)

    # Main heavy steel enclosure (0.54 W x 0.22 D x 0.76 H, front at Y = -0.238)
    mb.add_box((0.54, 0.22, 0.76), loc=(0, -0.128, 0), mat='Mat_PaintedSteel', bevel=0.010, segs=2)
    # Recessed front door panel frame + raised bevel plate
    mb.add_box((0.48, 0.022, 0.68), loc=(-0.005, -0.242, 0), mat='Mat_PaintedSteel', bevel=0.006)
    mb.add_box((0.42, 0.012, 0.60), loc=(-0.005, -0.250, 0), mat='Mat_RustyMetal', bevel=0.004)

    # Warning stencil plaque + hazard bars
    mb.add_box((0.30, 0.010, 0.14), loc=(-0.02, -0.259, 0.16), mat='Mat_HazardYellow', bevel=0.002)
    for i in range(-3, 4):
        mb.add_box((0.022, 0.012, 0.032), loc=(-0.02 + i * 0.042, -0.262, 0.212), rot=(0, 0.45, 0), mat='Mat_DarkIron', bevel=0.0)
        mb.add_box((0.022, 0.012, 0.032), loc=(-0.02 + i * 0.042, -0.262, 0.108), rot=(0, 0.45, 0), mat='Mat_DarkIron', bevel=0.0)
    # Central lightning emblem bars
    mb.add_box((0.018, 0.012, 0.055), loc=(-0.028, -0.263, 0.172), rot=(0, -0.42, 0), mat='Mat_DarkIron', bevel=0.0)
    mb.add_box((0.018, 0.012, 0.055), loc=(-0.012, -0.263, 0.148), rot=(0, -0.42, 0), mat='Mat_DarkIron', bevel=0.0)

    # Piano hinges on left edge
    for hz in (-0.22, 0.0, 0.22):
        mb.add_cyl(0.014, 0.085, loc=(-0.252, -0.246, hz), segs=12, mat='Mat_BrushedSteel')
    # Right side latch clasps
    for lz in (-0.18, 0.18):
        mb.add_box((0.038, 0.028, 0.065), loc=(0.242, -0.248, lz), mat='Mat_BrushedSteel', bevel=0.003)

    # Side hex bolts
    for sx in (-0.273, 0.273):
        for sz in (-0.30, -0.10, 0.10, 0.30):
            mb.add_cyl(0.009, 0.012, loc=(sx, -0.13, sz), rot=(0, math.pi * 0.5, 0), segs=6, mat='Mat_BrushedSteel', smooth=False)

    # Lower brass nameplate + switch slot recess
    mb.add_box((0.26, 0.010, 0.12), loc=(-0.02, -0.259, -0.12), mat='Mat_DarkIron', bevel=0.002)
    mb.add_box((0.04, 0.014, 0.08), loc=(0.14, -0.258, -0.02), mat='Mat_CopperBrass', bevel=0.002)

    # Top & bottom steel conduit stubs with locknuts
    for cx in (-0.15, 0.0, 0.14):
        mb.add_cyl(0.024, 0.14, loc=(cx, -0.12, 0.45), segs=14, mat='Mat_BrushedSteel')
        mb.add_cyl(0.034, 0.024, loc=(cx, -0.12, 0.39), segs=6, mat='Mat_CopperBrass', smooth=False)
    for cx in (-0.12, 0.12):
        mb.add_cyl(0.026, 0.16, loc=(cx, -0.12, -0.46), segs=14, mat='Mat_RustyMetal')
        mb.add_cyl(0.036, 0.024, loc=(cx, -0.12, -0.39), segs=6, mat='Mat_CopperBrass', smooth=False)

    # Lever pivot housing boss on right side
    mb.add_cyl(0.052, 0.055, loc=(0.285, -0.145, 0.02), rot=(0, math.pi * 0.5, 0), segs=16, mat='Mat_DarkIron')

    # LED brass bezel collar (fixed on box front upper-right)
    mb.add_cyl(0.034, 0.026, loc=(0.175, -0.256, 0.27), rot=(math.pi * 0.5, 0, 0), segs=16, mat='Mat_CopperBrass')

    root = mb.build(col, uv_scale=2.2)

    # Child 1: LeverPivot at exact hinge axis; rotating around local X throws handle down!
    lever_pivot = make_empty('LeverPivot', loc=(0.30, -0.145, 0.02), col=col, parent=root, size=0.14)
    lm = MeshBuilder('LeverHandle')
    # Pivot hub
    lm.add_cyl(0.032, 0.048, loc=(0.012, 0, 0), rot=(0, math.pi * 0.5, 0), segs=14, mat='Mat_BrushedSteel')
    # Heavy lever arm angled UP and slightly forward (-Y) so X-rotation swings it cleanly down!
    lm.add_pipe_between((0.028, 0, 0), (0.042, -0.055, 0.14), radius=0.014, segs=10, mat='Mat_BrushedSteel')
    lm.add_pipe_between((0.042, -0.055, 0.14), (0.042, -0.145, 0.22), radius=0.015, segs=10, mat='Mat_BrushedSteel')
    # Chunky insulated red handle grip perpendicular along X
    lm.add_cyl(0.024, 0.11, loc=(0.075, -0.155, 0.228), rot=(0, math.pi * 0.5, 0), segs=16, mat='Mat_PaintedRed')
    lm.add_sphere(0.026, loc=(0.130, -0.155, 0.228), mat='Mat_RubberDark')
    lm.add_cyl(0.029, 0.018, loc=(0.024, -0.155, 0.228), rot=(0, math.pi * 0.5, 0), segs=14, mat='Mat_HazardYellow')
    lever_obj = lm.build(col, uv_scale=2.5)
    parent_keep_local(lever_obj, lever_pivot)

    # Child 2: IndicatorLED mesh (separate mesh so C# swaps color/emission!)
    led_m = MeshBuilder('IndicatorLED')
    led_m.add_sphere(0.024, loc=(0, 0, 0), scale=(1.0, 0.85, 1.0), u_segs=16, v_segs=10, mat='Mat_LED_Red')
    led_obj = led_m.build(col, uv_scale=4.0)
    parent_keep_local(led_obj, root, local_loc=(0.175, -0.268, 0.27))

    return root


def build_hiding_locker(col):
    """#2 Prop_HidingLocker — 0.85 x 0.75 x 2.20m hollow metal locker, floor pivot Z = 0.
    Child: DoorPivot at left-front hinge edge (-0.405, -0.355, 1.10).
    """
    W, D, H = 0.85, 0.75, 2.20
    t = 0.026
    mb = MeshBuilder('Prop_HidingLocker')

    # Recessed toe-kick plinth base (0.08m tall)
    mb.add_box((W - 0.04, D - 0.05, 0.08), loc=(0, 0.015, 0.04), mat='Mat_DarkIron', bevel=0.004)
    # Hollow box walls (open front at -Y so player fits cleanly inside!)
    # Floor pan
    mb.add_box((W, D, t), loc=(0, 0, 0.093), mat='Mat_PaintedSteel', bevel=0.004)
    # Top cap (slight overhang)
    mb.add_box((W + 0.02, D + 0.02, 0.036), loc=(0, -0.005, H - 0.018), mat='Mat_PaintedSteel', bevel=0.006)
    # Back wall
    mb.add_box((W, t, H - 0.10), loc=(0, D * 0.5 - t * 0.5, 0.08 + (H - 0.10) * 0.5), mat='Mat_PaintedSteel', bevel=0.003)
    # Left & Right walls
    mb.add_box((t, D, H - 0.10), loc=(-W * 0.5 + t * 0.5, 0, 0.08 + (H - 0.10) * 0.5), mat='Mat_PaintedSteel', bevel=0.003)
    mb.add_box((t, D, H - 0.10), loc=(W * 0.5 - t * 0.5, 0, 0.08 + (H - 0.10) * 0.5), mat='Mat_PaintedSteel', bevel=0.003)

    # Front door frame trim lips (vertical jambs + top header + bottom sill)
    mb.add_box((0.038, 0.038, H - 0.10), loc=(-W * 0.5 + 0.019, -D * 0.5 + 0.019, 1.13), mat='Mat_DarkIron', bevel=0.004)
    mb.add_box((0.038, 0.038, H - 0.10), loc=(W * 0.5 - 0.019, -D * 0.5 + 0.019, 1.13), mat='Mat_DarkIron', bevel=0.004)
    mb.add_box((W, 0.042, 0.045), loc=(0, -D * 0.5 + 0.019, H - 0.045), mat='Mat_DarkIron', bevel=0.004)

    # External corner rivets & stiffening ribs
    for sx in (-W * 0.5 - 0.003, W * 0.5 + 0.003):
        for sz in (0.35, 1.10, 1.85):
            mb.add_box((0.012, D - 0.06, 0.03), loc=(sx, 0, sz), mat='Mat_RustyMetal', bevel=0.003)
        # Side louvered vents (top & bottom)
        for vz in (1.92, 1.86, 1.80, 0.34, 0.28, 0.22):
            mb.add_box((0.018, 0.36, 0.022), loc=(sx, 0, vz), rot=(0, 0.45 if sx > 0 else -0.45, 0), mat='Mat_DarkIron', bevel=0.002)

    # Interior shelf (Z = 1.72m) with side gusset brackets
    mb.add_box((W - 2 * t - 0.004, D - 0.10, 0.022), loc=(0, 0.03, 1.72), mat='Mat_RustyMetal', bevel=0.003)
    for sx in (-0.34, 0.34):
        mb.add_box((0.024, 0.42, 0.06), loc=(sx, 0.10, 1.685), rot=(-0.18, 0, 0), mat='Mat_DarkIron', bevel=0.002)

    # Interior brass coat hook rail + 3 curved hooks
    mb.add_box((0.52, 0.024, 0.04), loc=(0, D * 0.5 - 0.04, 1.56), mat='Mat_DarkIron', bevel=0.003)
    for hx in (-0.18, 0.0, 0.18):
        mb.add_tube_path(
            [(hx, D * 0.5 - 0.045, 1.56), (hx, D * 0.5 - 0.11, 1.54), (hx, D * 0.5 - 0.13, 1.49), (hx, D * 0.5 - 0.10, 1.47)],
            radius=0.008, segs=8, mat='Mat_CopperBrass'
        )

    # Hazard stripe accent along top header
    mb.add_box((W - 0.04, 0.010, 0.038), loc=(0, -D * 0.5 - 0.002, H - 0.045), mat='Mat_HazardYellow', bevel=0.002)

    root = mb.build(col, uv_scale=1.2)

    # DoorPivot at exact left front hinge axis (rotate Z to open outward!)
    door_pivot = make_empty('DoorPivot', loc=(-W * 0.5 + 0.025, -D * 0.5, 1.10), col=col, parent=root, size=0.18)
    dw = W - 0.055
    dh = H - 0.18
    dm = MeshBuilder('LockerDoor')
    # Door body centered relative to DoorPivot so left edge sits at X = 0
    cx = dw * 0.5
    dm.add_box((dw, 0.032, dh), loc=(cx, -0.014, 0), mat='Mat_PaintedSteel', bevel=0.006)
    # Recessed inner stiffener frame + worn paint patch
    dm.add_box((dw - 0.10, 0.012, dh - 0.14), loc=(cx, -0.030, 0), mat='Mat_PaintedSteel', bevel=0.004)
    # Louvered slit vents (upper & lower rows) — player peek slots!
    for vz in (0.68, 0.61, 0.54, 0.47, -0.47, -0.54, -0.61, -0.68):
        dm.add_box((dw - 0.24, 0.022, 0.030), loc=(cx, -0.038, vz), rot=(0.48, 0, 0), mat='Mat_DarkIron', bevel=0.002)
        dm.add_box((dw - 0.26, 0.010, 0.016), loc=(cx, -0.036, vz - 0.014), mat='Mat_RubberDark', bevel=0.0)
    # Lower hazard caution band
    dm.add_box((dw - 0.12, 0.010, 0.065), loc=(cx, -0.036, -0.84), mat='Mat_HazardYellow', bevel=0.002)
    # Top ID number plaque
    dm.add_box((0.18, 0.010, 0.085), loc=(cx, -0.038, 0.84), mat='Mat_BrushedSteel', bevel=0.002)
    # Vertical steel pull handle + lock hasp on right edge
    dm.add_box((0.026, 0.048, 0.16), loc=(dw - 0.095, -0.056, 0.0), mat='Mat_BrushedSteel', bevel=0.004)
    dm.add_box((0.060, 0.020, 0.18), loc=(dw - 0.095, -0.036, 0.0), mat='Mat_DarkIron', bevel=0.003)
    dm.add_cyl(0.016, 0.032, loc=(dw - 0.095, -0.046, 0.12), rot=(math.pi * 0.5, 0, 0), segs=12, mat='Mat_CopperBrass')
    # 3 Hinge knuckles right at pivot X = 0
    for hz in (-0.72, 0.0, 0.72):
        dm.add_cyl(0.016, 0.09, loc=(0.0, -0.006, hz), segs=12, mat='Mat_BrushedSteel')

    door_obj = dm.build(col, uv_scale=1.2)
    parent_keep_local(door_obj, door_pivot)

    return root


def build_elevator_doors(col):
    """#3 Prop_ElevatorDoors — 2.40 W x 2.60 H x 0.45 D freight elevator portal, floor pivot Z = 0.
    Children: DoorLeft & DoorRight (slide along +-X).
    """
    W, H, D = 2.40, 2.60, 0.45
    mb = MeshBuilder('Prop_ElevatorDoors')

    # Heavy left & right steel jamb pillars
    mb.add_box((0.26, D, H), loc=(-W * 0.5 + 0.13, 0, H * 0.5), mat='Mat_DarkIron', bevel=0.012)
    mb.add_box((0.26, D, H), loc=(W * 0.5 - 0.13, 0, H * 0.5), mat='Mat_DarkIron', bevel=0.012)
    # Recessed inner trim frames
    mb.add_box((0.08, D - 0.10, H - 0.34), loc=(-0.92, 0.02, 1.13), mat='Mat_PaintedSteel', bevel=0.006)
    mb.add_box((0.08, D - 0.10, H - 0.34), loc=(0.92, 0.02, 1.13), mat='Mat_PaintedSteel', bevel=0.006)
    # Heavy lintel header
    mb.add_box((W, D + 0.04, 0.36), loc=(0, -0.01, H - 0.18), mat='Mat_DarkIron', bevel=0.012)
    # Anti-slip grooved steel threshold sill at Z = 0
    mb.add_box((W, D + 0.06, 0.036), loc=(0, -0.02, 0.018), mat='Mat_BrushedSteel', bevel=0.004)
    for gi in range(-5, 6):
        mb.add_box((1.92, 0.014, 0.008), loc=(0, gi * 0.038, 0.038), mat='Mat_DarkIron', bevel=0.0)

    # Outer jamb bumper guards & bolts
    for sx in (-1.07, 1.07):
        for sz in (0.35, 0.85, 1.35, 1.85, 2.35):
            mb.add_cyl(0.014, 0.020, loc=(sx, -D * 0.5 - 0.005, sz), rot=(math.pi * 0.5, 0, 0), segs=6, mat='Mat_BrushedSteel', smooth=False)
        mb.add_box((0.12, 0.04, 0.60), loc=(sx, -D * 0.5 - 0.01, 0.55), mat='Mat_HazardYellow', bevel=0.004)

    # Overhead floor indicator strip & housing
    mb.add_box((0.92, 0.10, 0.22), loc=(0, -D * 0.5 - 0.04, H - 0.17), mat='Mat_PaintedSteel', bevel=0.008)
    mb.add_box((0.76, 0.02, 0.10), loc=(0, -D * 0.5 - 0.09, H - 0.17), mat='Mat_DarkIron', bevel=0.002)
    for i in range(-3, 4):
        m = 'Mat_LED_Cyan' if i == 0 else 'Mat_ScreenGlow'
        mb.add_box((0.065, 0.018, 0.055), loc=(i * 0.105, -D * 0.5 - 0.095, H - 0.17), mat=m, bevel=0.002)
    # Overhead red alarm strobe bezel
    mb.add_cyl(0.042, 0.04, loc=(0.62, -D * 0.5 - 0.05, H - 0.17), rot=(math.pi * 0.5, 0, 0), segs=16, mat='Mat_CopperBrass')
    mb.add_sphere(0.032, loc=(0.62, -D * 0.5 - 0.07, H - 0.17), mat='Mat_LED_Red')

    # Side call button panel on right jamb facing -Y
    mb.add_box((0.16, 0.036, 0.36), loc=(1.07, -D * 0.5 - 0.02, 1.24), mat='Mat_BrushedSteel', bevel=0.005)
    mb.add_cyl(0.026, 0.022, loc=(1.07, -D * 0.5 - 0.044, 1.31), rot=(math.pi * 0.5, 0, 0), segs=16, mat='Mat_LED_Green')
    mb.add_cyl(0.026, 0.022, loc=(1.07, -D * 0.5 - 0.044, 1.22), rot=(math.pi * 0.5, 0, 0), segs=16, mat='Mat_LED_Red')
    mb.add_cyl(0.016, 0.018, loc=(1.07, -D * 0.5 - 0.040, 1.13), rot=(math.pi * 0.5, 0, 0), segs=12, mat='Mat_CopperBrass')

    root = mb.build(col, uv_scale=0.9)

    # Helper for symmetric reinforced sliding freight door panels
    def _make_door(name, side_sign):
        dm = MeshBuilder(name)
        dw, dh, dt = 0.94, 2.21, 0.068
        dm.add_box((dw, dt, dh), loc=(0, 0, 0), mat='Mat_PaintedSteel', bevel=0.008)
        # Heavy horizontal stiffening ribs
        for rz in (-0.82, -0.45, 0.18, 0.72, 0.98):
            dm.add_box((dw - 0.06, 0.026, 0.065), loc=(0, -dt * 0.5 - 0.008, rz), mat='Mat_RustyMetal' if rz < 0 else 'Mat_DarkIron', bevel=0.004)
        # Lower hazard chevron kickplate
        dm.add_box((dw - 0.06, 0.016, 0.34), loc=(0, -dt * 0.5 - 0.008, -0.82), mat='Mat_HazardYellow', bevel=0.003)
        for ci in range(-3, 4):
            dm.add_box((0.055, 0.020, 0.30), loc=(ci * 0.13, -dt * 0.5 - 0.011, -0.82), rot=(0, 0.52 * side_sign, 0), mat='Mat_DarkIron', bevel=0.0)
        # Narrow armored inspection glass slit with riveted bezel
        wx = -0.22 * side_sign
        dm.add_box((0.18, 0.032, 0.48), loc=(wx, -dt * 0.5 - 0.006, 0.44), mat='Mat_DarkIron', bevel=0.004)
        dm.add_box((0.11, 0.024, 0.40), loc=(wx, -dt * 0.5 - 0.004, 0.44), mat='Mat_GlassClear', bevel=0.002)
        # Center rubber meeting astragal seal
        dm.add_box((0.034, dt + 0.018, dh), loc=(-dw * 0.5 * side_sign, 0, 0), mat='Mat_RubberDark', bevel=0.004)
        dobj = dm.build(col, uv_scale=1.0)
        parent_keep_local(dobj, root, local_loc=(0.47 * side_sign, 0.04, 1.14))
        return dobj

    _make_door('DoorLeft', -1.0)
    _make_door('DoorRight', 1.0)
    return root


def build_containment_pod(col, broken=False):
    """#4 Prop_ContainmentPod / #5 Prop_ContainmentPod_Broken — 2.90m tall cylindrical cryo tank, floor pivot Z = 0."""
    name = 'Prop_ContainmentPod_Broken' if broken else 'Prop_ContainmentPod'
    mb = MeshBuilder(name)
    rng = random.Random(42 if broken else 7)

    # Heavy octagonal concrete plinth base (Z = 0..0.24)
    mb.add_cyl(0.76, 0.24, loc=(0, 0, 0.12), segs=12, mat='Mat_ConcreteBase', smooth=False, bevel=0.015, bevel_segs=2)
    mb.add_cyl(0.68, 0.08, loc=(0, 0, 0.26), segs=28, mat='Mat_HazardYellow', smooth=True, bevel=0.008)
    # Thick bolted bottom steel flange ring
    mb.add_cyl(0.62, 0.16, loc=(0, 0, 0.36), segs=32, mat='Mat_RustyMetal' if broken else 'Mat_DarkIron', smooth=True, bevel=0.012)
    mb.add_bolt_ring(0.57, 14, 0.445, bolt_r=0.018, bolt_h=0.022, mat='Mat_BrushedSteel')
    # Floor recessed steel drain lip
    mb.add_torus(0.52, 0.025, major_segs=32, minor_segs=10, loc=(0, 0, 0.44), mat='Mat_BrushedSteel')

    # Radial gusset support fins around base
    for i in range(6):
        a = (i / 6.0) * math.tau
        mb.add_box(
            (0.06, 0.22, 0.26),
            loc=(math.cos(a) * 0.62, math.sin(a) * 0.62, 0.26),
            rot=(0.35, 0, a - math.pi * 0.5),
            mat='Mat_PaintedSteel',
            bevel=0.006,
        )

    # Top heavy steel cap housing (Z = 2.42..2.90)
    mb.add_cyl(0.62, 0.18, loc=(0, 0, 2.46), segs=32, mat='Mat_DarkIron', smooth=True, bevel=0.012)
    mb.add_bolt_ring(0.57, 14, 2.365, bolt_r=0.018, bolt_h=0.022, mat='Mat_BrushedSteel')
    mb.add_cyl(0.54, 0.20, loc=(0, 0, 2.64), segs=24, mat='Mat_PaintedSteel', smooth=True, bevel=0.014)
    mb.add_cyl(0.36, 0.18, loc=(0, 0, 2.81), segs=20, mat='Mat_DarkIron', smooth=True, bevel=0.012)
    # Top glowing status ring LED
    led_mat = 'Mat_LED_Red' if broken else 'Mat_LED_Cyan'
    mb.add_torus(0.56, 0.016, major_segs=32, minor_segs=10, loc=(0, 0, 2.55), mat=led_mat)
    # Overhead cooling ribs
    for i in range(8):
        a = (i / 8.0) * math.tau
        mb.add_box((0.036, 0.22, 0.18), loc=(math.cos(a) * 0.44, math.sin(a) * 0.44, 2.64), rot=(0, 0, a), mat='Mat_RustyMetal' if broken else 'Mat_BrushedSteel', bevel=0.004)
    # Top lift lugs
    for sx in (-0.28, 0.28):
        mb.add_torus(0.055, 0.016, major_segs=16, minor_segs=8, loc=(sx, 0, 2.86), rot=(math.pi * 0.5, 0, 0), mat='Mat_BrushedSteel')

    # 4 heavy vertical structural stanchions around tank
    # Front-facing angles are around -Y (-pi/2) -> (-125°, -55°, +55°, +125°)
    stanchion_angles = [math.radians(a) for a in (-128, -52, 52, 128)]
    for idx, a in enumerate(stanchion_angles):
        ca, sa = math.cos(a), math.sin(a)
        if broken and idx in (0, 1):
            # Violently bent OUTWARD as if creature burst out toward -Y!
            p0 = (ca * 0.57, sa * 0.57, 0.40)
            p1 = (ca * 0.72, sa * 0.76 - 0.18, 1.05)
            p2 = (ca * 0.92, sa * 0.95 - 0.34, 1.56)
            p3 = (ca * 0.64, sa * 0.66 - 0.08, 2.38)
            mb.add_pipe_between(p0, p1, radius=0.034, segs=12, mat='Mat_RustyMetal')
            mb.add_pipe_between(p1, p2, radius=0.032, segs=12, mat='Mat_RustyMetal')
            mb.add_pipe_between(p2, p3, radius=0.030, segs=12, mat='Mat_DarkIron')
            # Snapped clamp ring
            mb.add_box((0.08, 0.08, 0.05), loc=p2, rot=(0.4, -0.3 if idx == 0 else 0.3, a), mat='Mat_HazardYellow', bevel=0.005)
        else:
            p0 = (ca * 0.56, sa * 0.56, 0.40)
            p1 = (ca * 0.56, sa * 0.56, 2.40)
            mb.add_pipe_between(p0, p1, radius=0.036, segs=12, mat='Mat_DarkIron')
            # Horizontal clamping collars
            for cz in (0.95, 1.85):
                mb.add_cyl(0.056, 0.055, loc=(ca * 0.56, sa * 0.56, cz), segs=12, mat='Mat_BrushedSteel')

    if not broken:
        # Intact armored glass cylinder
        mb.add_hollow_cyl(0.50, 0.47, 1.94, segs=36, loc=(0, 0, 1.41), mat='Mat_GlassClear')
        # Mid horizontal steel reinforcing band
        mb.add_hollow_cyl(0.518, 0.495, 0.06, segs=36, loc=(0, 0, 1.41), mat='Mat_PaintedSteel')
        # Internal glowing cryo fluid core column
        mb.add_cyl(0.16, 1.88, loc=(0, 0, 1.41), segs=24, mat='Mat_ScreenGlow')
        mb.add_cyl(0.09, 1.92, loc=(0, 0, 1.41), segs=18, mat='Mat_LED_Cyan')
        for bz in (0.58, 0.98, 1.41, 1.84, 2.22):
            mb.add_torus(0.19, 0.020, major_segs=24, minor_segs=8, loc=(0, 0, bz), mat='Mat_CopperBrass')
    else:
        # Partial shattered back arc of armored glass cylinder
        mb.add_hollow_cyl(0.50, 0.47, 1.94, segs=24, loc=(0, 0, 1.41), rot=(0, 0, math.radians(15)), mat='Mat_GlassClear', arc=math.radians(155))
        # Blown-open front hatch panel hanging askew on twisted left hinge!
        hx, hy, hz = -0.52, -0.40, 1.38
        mb.add_box((0.52, 0.055, 1.28), loc=(hx - 0.14, hy - 0.24, hz - 0.08), rot=(0.18, 0.24, -0.82), mat='Mat_RustyMetal', bevel=0.008)
        mb.add_box((0.40, 0.070, 0.10), loc=(hx - 0.14, hy - 0.24, hz + 0.44), rot=(0.18, 0.24, -0.82), mat='Mat_HazardYellow', bevel=0.004)
        # Tilted cracked internal core column
        mb.add_cyl(0.15, 1.62, loc=(0.08, -0.05, 1.26), rot=(0.16, -0.14, 0), segs=20, mat='Mat_DarkIron')
        mb.add_cyl(0.08, 0.85, loc=(0.04, -0.03, 0.88), rot=(0.16, -0.14, 0), segs=16, mat='Mat_LED_Red')
        mb.add_torus(0.19, 0.022, major_segs=20, minor_segs=8, loc=(0.06, -0.04, 1.15), rot=(0.24, -0.18, 0), mat='Mat_CopperBrass')

        # Jagged glass shards ringing bottom & top flange rims
        for i in range(11):
            a = math.radians(-165 + i * 24 + rng.uniform(-6, 6))
            r = 0.485
            p1 = (math.cos(a - 0.11) * r, math.sin(a - 0.11) * r, 0.44)
            p2 = (math.cos(a + 0.11) * r, math.sin(a + 0.11) * r, 0.44)
            p3 = (math.cos(a) * (r + rng.uniform(0.02, 0.08)), math.sin(a) * (r + rng.uniform(0.02, 0.08)), 0.44 + rng.uniform(0.14, 0.44))
            mb.add_shard([p1, p2, p3], thickness=0.018, mat='Mat_GlassClear')
        for i in range(7):
            a = math.radians(-150 + i * 28 + rng.uniform(-8, 8))
            r = 0.485
            p1 = (math.cos(a - 0.10) * r, math.sin(a - 0.10) * r, 2.38)
            p2 = (math.cos(a + 0.10) * r, math.sin(a + 0.10) * r, 2.38)
            p3 = (math.cos(a) * r, math.sin(a) * r, 2.38 - rng.uniform(0.14, 0.40))
            mb.add_shard([p1, p2, p3], thickness=0.018, mat='Mat_GlassClear')
        # Scattered glass shards on floor in front (-Y)
        for i in range(16):
            sx = rng.uniform(-0.85, 0.85)
            sy = rng.uniform(-1.35, -0.58)
            ang = rng.uniform(0, math.tau)
            sz = rng.uniform(0.08, 0.22)
            p0 = (sx, sy, 0.008)
            p1 = (sx + math.cos(ang) * sz, sy + math.sin(ang) * sz, 0.012)
            p2 = (sx + math.cos(ang + 1.1) * sz * 0.65, sy + math.sin(ang + 1.1) * sz * 0.65, 0.010)
            mb.add_shard([p0, p1, p2], thickness=0.014, mat='Mat_GlassClear')

    # Side instrument pod: twin analog brass pressure gauges + valve wheel (on +X side facing front-right)
    gx, gy = 0.62, -0.22
    mb.add_box((0.18, 0.16, 0.44), loc=(gx, gy, 1.32), mat='Mat_PaintedSteel', bevel=0.008)
    for gz in (1.42, 1.24):
        mb.add_cyl(0.068, 0.036, loc=(gx, gy - 0.09, gz), rot=(math.pi * 0.5, 0, 0), segs=20, mat='Mat_CopperBrass')
        mb.add_cyl(0.052, 0.014, loc=(gx, gy - 0.105, gz), rot=(math.pi * 0.5, 0, 0), segs=18, mat='Mat_PaperOffwhite' if not broken else 'Mat_ScreenGlow')
        mb.add_box((0.008, 0.008, 0.044), loc=(gx + 0.01, gy - 0.114, gz + 0.01), rot=(0, 0.6, 0), mat='Mat_PaintedRed', bevel=0.0)
    mb.add_handwheel((gx + 0.12, gy, 1.32), rot=(0, math.pi * 0.5, 0), radius=0.09, mat_rim='Mat_PaintedRed')

    # Umbilical rubber hoses
    if not broken:
        for h_ang in (math.radians(-160), math.radians(-18), math.radians(145)):
            ca, sa = math.cos(h_ang), math.sin(h_ang)
            pts = [
                (ca * 0.56, sa * 0.56, 2.48),
                (ca * 0.72, sa * 0.72, 2.15),
                (ca * 0.78, sa * 0.78, 1.45),
                (ca * 0.70, sa * 0.70, 0.76),
                (ca * 0.58, sa * 0.58, 0.36),
            ]
            mb.add_tube_path(pts, radius=0.028, segs=10, mat='Mat_RubberDark')
            mb.add_cyl(0.042, 0.055, loc=pts[0], segs=12, mat='Mat_CopperBrass')
            mb.add_cyl(0.042, 0.055, loc=pts[-1], segs=12, mat='Mat_CopperBrass')
    else:
        # Torn severed hoses hanging from top cap & curling on floor
        hang_1 = [(-0.56, -0.18, 2.48), (-0.76, -0.30, 2.10), (-0.82, -0.44, 1.58), (-0.74, -0.52, 1.15)]
        hang_2 = [(0.56, -0.22, 2.48), (0.76, -0.38, 2.02), (0.68, -0.58, 1.45), (0.78, -0.68, 1.05)]
        floor_1 = [(-0.56, -0.18, 0.36), (-0.72, -0.48, 0.22), (-0.64, -0.82, 0.06), (-0.38, -1.04, 0.03)]
        for hp in (hang_1, hang_2, floor_1):
            mb.add_tube_path(hp, radius=0.028, segs=10, mat='Mat_RubberDark')
            mb.add_cyl(0.040, 0.045, loc=hp[0], segs=10, mat='Mat_CopperBrass')

    return mb.build(col, uv_scale=0.8)


def build_diesel_generator(col):
    """#6 Prop_DieselGenerator — 3.20 L x 1.60 W x 1.90 H, floor pivot Z = 0, front console faces -Y."""
    mb = MeshBuilder('Prop_DieselGenerator')
    L, W = 3.20, 1.60

    # Heavy I-beam steel skid frame (Z = 0..0.24)
    for sy in (-0.68, 0.68):
        mb.add_box((L, 0.16, 0.22), loc=(0, sy, 0.11), mat='Mat_DarkIron', bevel=0.010)
    for sx in (-1.48, -0.60, 0.40, 1.48):
        mb.add_box((0.14, W, 0.18), loc=(sx, 0, 0.10), mat='Mat_DarkIron', bevel=0.008)
    # Hazard yellow bumper ends
    for sx in (-1.58, 1.58):
        mb.add_box((0.06, W - 0.06, 0.18), loc=(sx, 0, 0.11), mat='Mat_HazardYellow', bevel=0.006)
    # Ribbed diesel fuel sub-tank inside skid frame
    mb.add_box((2.40, 1.18, 0.26), loc=(-0.10, 0, 0.26), mat='Mat_PaintedSteel', bevel=0.012)
    mb.add_cyl(0.048, 0.06, loc=(-1.05, -0.52, 0.41), segs=14, mat='Mat_CopperBrass')

    # Massive cast engine block (center-left X = -0.35) with angled V-cylinder banks & cooling fins
    mb.add_box((1.35, 0.78, 0.64), loc=(-0.25, 0, 0.70), mat='Mat_PaintedSteel', bevel=0.016)
    mb.add_box((1.30, 0.86, 0.14), loc=(-0.25, 0, 0.44), mat='Mat_DarkIron', bevel=0.008)
    for side in (-1, 1):
        # Angled V-bank cylinder block
        mb.add_box((1.16, 0.30, 0.46), loc=(-0.25, side * 0.36, 1.06), rot=(side * 0.48, 0, 0), mat='Mat_RustyMetal', bevel=0.010)
        # Valve cover top
        mb.add_box((1.10, 0.22, 0.10), loc=(-0.25, side * 0.47, 1.28), rot=(side * 0.48, 0, 0), mat='Mat_BrushedSteel', bevel=0.012)
        # Layered cooling fins along cylinder heads
        for fi in range(10):
            fx = -0.76 + fi * 0.115
            mb.add_box((0.022, 0.34, 0.42), loc=(fx, side * 0.38, 1.08), rot=(side * 0.48, 0, 0), mat='Mat_DarkIron', bevel=0.002)

    # Front tall radiator housing & horizontal louvered grille (X = -1.28)
    mb.add_box((0.46, 1.28, 1.22), loc=(-1.28, 0, 1.00), mat='Mat_PaintedSteel', bevel=0.016)
    mb.add_box((0.06, 1.04, 0.98), loc=(-1.50, 0, 1.00), mat='Mat_DarkIron', bevel=0.006)
    for gz in range(11):
        mb.add_box((0.05, 0.98, 0.036), loc=(-1.52, 0, 0.58 + gz * 0.082), rot=(0, 0.4, 0), mat='Mat_BrushedSteel', bevel=0.002)
    mb.add_cyl(0.06, 0.08, loc=(-1.28, 0, 1.64), segs=16, mat='Mat_CopperBrass')
    # Fan shroud ring between engine and radiator
    mb.add_cyl(0.42, 0.18, loc=(-1.00, 0, 0.92), rot=(0, math.pi * 0.5, 0), segs=24, mat='Mat_DarkIron')

    # Rear cylindrical alternator housing (X = +0.92)
    mb.add_cyl(0.50, 0.92, loc=(0.88, 0, 0.86), rot=(0, math.pi * 0.5, 0), segs=28, mat='Mat_PaintedSteel', bevel=0.02, bevel_segs=2)
    for rx in (0.58, 0.78, 0.98, 1.18):
        mb.add_torus(0.51, 0.020, major_segs=28, minor_segs=8, loc=(rx, 0, 0.86), rot=(0, math.pi * 0.5, 0), mat='Mat_DarkIron')
    # Rear terminal junction box & copper busbars
    mb.add_box((0.36, 0.44, 0.40), loc=(0.94, 0.0, 1.44), mat='Mat_DarkIron', bevel=0.008)
    for bx in (0.84, 0.94, 1.04):
        mb.add_pipe_between((bx, -0.22, 1.44), (bx, -0.34, 1.32), radius=0.014, segs=8, mat='Mat_CopperBrass')

    # Dual vertical exhaust stacks rising to Z = 1.90m (with heat shields & rain flaps!)
    for sy in (-0.36, 0.36):
        mb.add_pipe_between((-0.35, sy * 1.4, 1.24), (0.15, sy, 1.36), radius=0.055, segs=12, mat='Mat_RustyMetal')
        mb.add_cyl(0.068, 0.62, loc=(0.15, sy, 1.56), segs=16, mat='Mat_RustyMetal')
        # Perforated heat shield sleeve
        mb.add_hollow_cyl(0.092, 0.082, 0.42, segs=16, loc=(0.15, sy, 1.56), mat='Mat_BrushedSteel')
        # Curved rain cap flap on top
        mb.add_cyl(0.078, 0.016, loc=(0.15, sy, 1.88), rot=(0, -0.28, 0), segs=16, mat='Mat_DarkIron')

    # Protective overhead steel roll-bar canopy struts
    for sx in (-1.35, 1.32):
        for sy in (-0.70, 0.70):
            mb.add_pipe_between((sx, sy, 0.22), (sx, sy, 1.72), radius=0.032, segs=10, mat='Mat_DarkIron')
    for sy in (-0.70, 0.70):
        mb.add_pipe_between((-1.35, sy, 1.72), (1.32, sy, 1.72), radius=0.032, segs=10, mat='Mat_DarkIron')
    for sx in (-1.35, 0.0, 1.32):
        mb.add_pipe_between((sx, -0.70, 1.72), (sx, 0.70, 1.72), radius=0.030, segs=10, mat='Mat_DarkIron')

    # Front-side analog control console facing -Y (X = +0.55, Y = -0.66)
    cx, cy, cz = 0.55, -0.66, 1.18
    mb.add_box((0.76, 0.28, 0.54), loc=(cx, cy, cz), mat='Mat_DarkIron', bevel=0.010)
    mb.add_box((0.68, 0.06, 0.46), loc=(cx, cy - 0.14, cz), rot=(0.18, 0, 0), mat='Mat_PaintedSteel', bevel=0.006)
    # 3 analog gauges
    for i, gx in enumerate((-0.20, 0.0, 0.20)):
        mb.add_cyl(0.064, 0.028, loc=(cx + gx, cy - 0.18, cz + 0.10), rot=(math.pi * 0.5 + 0.18, 0, 0), segs=18, mat='Mat_CopperBrass')
        mb.add_cyl(0.050, 0.012, loc=(cx + gx, cy - 0.192, cz + 0.10), rot=(math.pi * 0.5 + 0.18, 0, 0), segs=16, mat='Mat_ScreenGlow' if i == 1 else 'Mat_PaperOffwhite')
    # Emergency stop red mushroom button + status LEDs
    mb.add_cyl(0.034, 0.036, loc=(cx + 0.24, cy - 0.17, cz - 0.10), rot=(math.pi * 0.5 + 0.18, 0, 0), segs=16, mat='Mat_PaintedRed')
    mb.add_sphere(0.016, loc=(cx - 0.24, cy - 0.18, cz - 0.06), mat='Mat_LED_Green')
    mb.add_sphere(0.016, loc=(cx - 0.18, cy - 0.18, cz - 0.06), mat='Mat_LED_Red')
    # Twin control throttle levers
    for lx in (-0.06, 0.06):
        mb.add_pipe_between((cx + lx, cy - 0.16, cz - 0.10), (cx + lx, cy - 0.27, cz - 0.02), radius=0.009, segs=8, mat='Mat_BrushedSteel')
        mb.add_sphere(0.020, loc=(cx + lx, cy - 0.275, cz - 0.015), mat='Mat_HazardYellow' if lx < 0 else 'Mat_PaintedRed')

    return mb.build(col, uv_scale=0.65)


def build_server_rack(col):
    """#7 Prop_ServerRack — 0.80 W x 1.00 D x 2.30 H 19-inch telemetry rack, floor pivot Z = 0."""
    W, D, H = 0.80, 1.00, 2.30
    mb = MeshBuilder('Prop_ServerRack')

    # 4 leveling feet
    for sx in (-0.34, 0.34):
        for sy in (-0.42, 0.42):
            mb.add_cyl(0.034, 0.06, loc=(sx, sy, 0.03), segs=12, mat='Mat_RubberDark')
    # Bottom & top heavy frame plates
    mb.add_box((W, D, 0.06), loc=(0, 0, 0.09), mat='Mat_DarkIron', bevel=0.008)
    mb.add_box((W, D, 0.07), loc=(0, 0, H - 0.035), mat='Mat_DarkIron', bevel=0.008)
    # Top cable grommets & exhaust fan domes
    for fx in (-0.18, 0.18):
        mb.add_cyl(0.11, 0.03, loc=(fx, 0.10, H + 0.008), segs=20, mat='Mat_BrushedSteel')
    # 4 main vertical corner frame posts
    for sx in (-W * 0.5 + 0.032, W * 0.5 - 0.032):
        for sy in (-D * 0.5 + 0.032, D * 0.5 - 0.032):
            mb.add_box((0.064, 0.064, H - 0.12), loc=(sx, sy, H * 0.5 + 0.025), mat='Mat_DarkIron', bevel=0.006)
    # Recessed side panels with louver ribs
    for sx in (-W * 0.5 + 0.022, W * 0.5 - 0.022):
        mb.add_box((0.018, D - 0.14, H - 0.18), loc=(sx, 0, H * 0.5 + 0.025), mat='Mat_PaintedSteel', bevel=0.003)
    # Back door panel
    mb.add_box((W - 0.12, 0.022, H - 0.18), loc=(0, D * 0.5 - 0.03, H * 0.5 + 0.025), mat='Mat_PaintedSteel', bevel=0.003)

    # Front door outer perforated frame trim (open interior view so rack blades read clearly!)
    mb.add_box((0.048, 0.036, H - 0.16), loc=(-W * 0.5 + 0.028, -D * 0.5 + 0.018, H * 0.5 + 0.025), mat='Mat_BrushedSteel', bevel=0.004)
    mb.add_box((0.048, 0.036, H - 0.16), loc=(W * 0.5 - 0.028, -D * 0.5 + 0.018, H * 0.5 + 0.025), mat='Mat_BrushedSteel', bevel=0.004)
    mb.add_box((0.032, 0.032, 0.14), loc=(W * 0.5 - 0.06, -D * 0.5 - 0.012, 1.15), mat='Mat_CopperBrass', bevel=0.004)

    # Vertical LED status strips along front rack rails
    for side, lmat in ((-1, 'Mat_LED_Cyan'), (1, 'Mat_LED_Green')):
        mb.add_box((0.012, 0.012, H - 0.34), loc=(side * 0.315, -D * 0.5 + 0.055, H * 0.5 + 0.025), mat=lmat, bevel=0.0)

    # 9 stacked rackmount server units (varied 1U / 2U / 4U heights)
    rng = random.Random(101)
    z_cur = 0.18
    unit_heights = [0.24, 0.18, 0.14, 0.22, 0.14, 0.26, 0.18, 0.22, 0.20]
    for ui, uh in enumerate(unit_heights):
        zc = z_cur + uh * 0.5
        body_mat = 'Mat_PaintedSteel' if ui % 2 == 0 else 'Mat_DarkIron'
        mb.add_box((0.60, 0.78, uh - 0.018), loc=(0, -0.02, zc), mat=body_mat, bevel=0.004)
        mb.add_box((0.62, 0.026, uh - 0.016), loc=(0, -0.415, zc), mat='Mat_BrushedSteel' if ui % 3 == 0 else body_mat, bevel=0.003)
        # Dual rack-pull handles
        for hx in (-0.27, 0.27):
            mb.add_box((0.018, 0.044, uh * 0.58), loc=(hx, -0.445, zc), mat='Mat_BrushedSteel', bevel=0.003)
        # Hot-swap drive bay slots
        cols = 4 if uh >= 0.20 else 6
        dw = 0.44 / cols
        for ci in range(cols):
            dx = -0.22 + dw * (ci + 0.5)
            mb.add_box((dw - 0.012, 0.012, uh * 0.62), loc=(dx, -0.432, zc), mat='Mat_DarkIron', bevel=0.002)
            # Tiny status LED
            lm = rng.choice(['Mat_LED_Cyan', 'Mat_LED_Green', 'Mat_LED_Green', 'Mat_LED_Red'])
            mb.add_box((0.012, 0.008, 0.012), loc=(dx + dw * 0.24, -0.439, zc + uh * 0.18), mat=lm, bevel=0.0)
        z_cur += uh + 0.024

    # Rear cable management rails & bundled cables
    for rx in (-0.24, 0.24):
        mb.add_box((0.04, 0.04, H - 0.24), loc=(rx, D * 0.5 - 0.09, H * 0.5 + 0.02), mat='Mat_DarkIron', bevel=0.003)
        mb.add_tube_path(
            [(rx, D * 0.5 - 0.12, 0.24), (rx * 1.15, D * 0.5 - 0.14, 0.90), (rx * 0.9, D * 0.5 - 0.12, 1.55), (rx, D * 0.5 - 0.11, 2.15)],
            radius=0.024, segs=8, mat='Mat_RubberDark'
        )

    return mb.build(col, uv_scale=1.0)


def build_security_desk(col):
    """#8 Prop_SecurityDesk — L-shaped console (~2.40 x 1.60 x 1.18m), floor pivot Z = 0, operator faces from -Y toward monitors."""
    mb = MeshBuilder('Prop_SecurityDesk')

    # Main desk wing along X (2.40 W x 0.80 D, back edge at Y = +0.80, front edge at Y = 0.0)
    # Return wing on right (+X) extending toward -Y (0.72 W x 0.80 D -> total depth 1.60m!)
    # Shift slightly so overall footprint centered near (0,0)
    # Main slab: X [-1.20, 1.20], Y [0.0, 0.80] -> Z = 0.74..0.80
    # Return slab: X [0.48, 1.20], Y [-0.80, 0.0] -> Z = 0.74..0.80
    mb.add_box((2.40, 0.80, 0.06), loc=(0, 0.40, 0.77), mat='Mat_PaintedSteel', bevel=0.008)
    mb.add_box((0.72, 0.80, 0.06), loc=(0.84, -0.40, 0.77), mat='Mat_PaintedSteel', bevel=0.008)
    # Dark rubber edge bumper trim
    mb.add_box((2.42, 0.022, 0.05), loc=(0, -0.005, 0.77), mat='Mat_RubberDark', bevel=0.004)
    mb.add_box((0.74, 0.022, 0.05), loc=(0.84, -0.805, 0.77), mat='Mat_RubberDark', bevel=0.004)

    # Desk base modesty back wall + steel drawer pedestal left + return pedestal
    mb.add_box((2.32, 0.06, 0.72), loc=(0, 0.74, 0.38), mat='Mat_DarkIron', bevel=0.006)
    mb.add_box((0.06, 0.74, 0.72), loc=(-1.14, 0.40, 0.38), mat='Mat_DarkIron', bevel=0.006)
    # Left drawer bank
    mb.add_box((0.52, 0.68, 0.70), loc=(-0.82, 0.38, 0.38), mat='Mat_PaintedSteel', bevel=0.008)
    for dz in (0.18, 0.38, 0.58):
        mb.add_box((0.46, 0.022, 0.16), loc=(-0.82, 0.03, dz), mat='Mat_DarkIron', bevel=0.004)
        mb.add_box((0.14, 0.026, 0.020), loc=(-0.82, 0.012, dz), mat='Mat_BrushedSteel', bevel=0.003)
    # Return leg cabinet
    mb.add_box((0.64, 0.66, 0.72), loc=(0.84, -0.40, 0.38), mat='Mat_PaintedSteel', bevel=0.008)
    mb.add_box((0.66, 0.04, 0.10), loc=(0.84, -0.74, 0.06), mat='Mat_HazardYellow', bevel=0.003)

    # Elevated rear cable riser shelf (Z = 0.80..0.94)
    mb.add_box((2.28, 0.32, 0.04), loc=(0, 0.60, 0.92), mat='Mat_DarkIron', bevel=0.006)
    for sx in (-0.98, 0.0, 0.98):
        mb.add_box((0.06, 0.28, 0.12), loc=(sx, 0.60, 0.85), mat='Mat_DarkIron', bevel=0.004)

    # Dual beveled CRT monitors angled slightly toward operator (-Y)
    def _add_crt(mx, my, mz, yaw):
        rot_z = Euler((0, 0, yaw), 'XYZ').to_matrix().to_4x4()
        xf = Matrix.Translation((mx, my, mz)) @ rot_z
        # Stand base & neck
        mb.add_cyl(0.11, 0.026, loc=(mx, my, mz - 0.18), segs=18, mat='Mat_DarkIron')
        mb.add_cyl(0.038, 0.09, loc=(mx, my, mz - 0.13), segs=12, mat='Mat_DarkIron')
        # Outer front bezel
        mb.add_box((0.46, 0.10, 0.36), loc=xf @ Vector((0, -0.10, 0)), rot=(0, 0, yaw), mat='Mat_PaintedSteel', bevel=0.012)
        # Rear tapered CRT tube box
        mb.add_box((0.36, 0.30, 0.28), loc=xf @ Vector((0, 0.09, 0.01)), rot=(0, 0, yaw), mat='Mat_DarkIron', bevel=0.014)
        # Glowing curved phosphor screen
        mb.add_box((0.36, 0.022, 0.26), loc=xf @ Vector((0, -0.148, 0.012)), rot=(0, 0, yaw), mat='Mat_ScreenGlow', bevel=0.006)
        # Power LED & buttons
        mb.add_box((0.018, 0.016, 0.012), loc=xf @ Vector((0.16, -0.152, -0.135)), rot=(0, 0, yaw), mat='Mat_LED_Green', bevel=0.0)
        mb.add_box((0.04, 0.018, 0.016), loc=xf @ Vector((0.10, -0.152, -0.135)), rot=(0, 0, yaw), mat='Mat_CopperBrass', bevel=0.002)

    _add_crt(-0.46, 0.56, 1.13, -0.22)
    _add_crt(0.24, 0.56, 1.13, 0.20)

    # Angled switchboard panel on right return wing / between monitors
    sbx, sby, sbz = 0.84, 0.22, 0.89
    mb.add_box((0.52, 0.36, 0.18), loc=(sbx, sby, sbz), rot=(0.42, 0, 0.12), mat='Mat_DarkIron', bevel=0.008)
    for r in range(3):
        for c in range(4):
            lx = sbx - 0.16 + c * 0.105
            ly = sby - 0.08 + r * 0.085
            lz = sbz + 0.09 + (r - 1) * 0.038
            if r == 2:
                mb.add_cyl(0.022, 0.028, loc=(lx, ly, lz), rot=(0.42, 0, 0), segs=12, mat='Mat_CopperBrass')
            elif (r + c) % 3 == 0:
                mb.add_box((0.032, 0.032, 0.022), loc=(lx, ly, lz), rot=(0.42, 0, 0.12), mat='Mat_LED_Red' if c == 0 else 'Mat_LED_Cyan', bevel=0.003)
            else:
                mb.add_box((0.032, 0.032, 0.022), loc=(lx, ly, lz), rot=(0.42, 0, 0.12), mat='Mat_HazardYellow' if c == 2 else 'Mat_PaintedSteel', bevel=0.003)

    # Mechanical keyboard + trackball unit
    kbx, kby, kbz = -0.10, 0.16, 0.818
    mb.add_box((0.46, 0.16, 0.030), loc=(kbx, kby, kbz), rot=(0.10, 0, 0), mat='Mat_DarkIron', bevel=0.005)
    for kr in range(4):
        mb.add_box((0.40, 0.022, 0.016), loc=(kbx, kby - 0.045 + kr * 0.030, kbz + 0.018), rot=(0.10, 0, 0), mat='Mat_PaperOffwhite' if kr == 0 else 'Mat_RubberDark', bevel=0.002)
    mb.add_box((0.11, 0.13, 0.028), loc=(0.24, 0.16, 0.816), mat='Mat_DarkIron', bevel=0.005)
    mb.add_sphere(0.026, loc=(0.24, 0.16, 0.834), mat='Mat_PaintedRed')

    # Articulated desk lamp arm on left side
    lpx, lpy = -0.96, 0.24
    mb.add_cyl(0.088, 0.028, loc=(lpx, lpy, 0.814), segs=18, mat='Mat_DarkIron')
    mb.add_pipe_between((lpx, lpy, 0.825), (lpx - 0.10, lpy + 0.08, 1.12), radius=0.012, segs=8, mat='Mat_BrushedSteel')
    mb.add_pipe_between((lpx - 0.10, lpy + 0.08, 1.12), (lpx + 0.16, lpy - 0.02, 1.24), radius=0.011, segs=8, mat='Mat_BrushedSteel')
    mb.add_cyl(0.085, 0.11, loc=(lpx + 0.20, lpy - 0.04, 1.20), rot=(0.35, -0.55, 0), r2=0.042, segs=16, mat='Mat_HazardYellow')
    mb.add_sphere(0.036, loc=(lpx + 0.22, lpy - 0.05, 1.15), mat='Mat_WarmBulb')

    # Tucked swivel chair (facing +Y toward monitors, placed neatly in L-pocket)
    chx, chy = -0.10, -0.44
    # 5-spoke caster base
    mb.add_cyl(0.045, 0.08, loc=(chx, chy, 0.10), segs=12, mat='Mat_DarkIron')
    for i in range(5):
        a = (i / 5.0) * math.tau + 0.2
        ex, ey = chx + math.cos(a) * 0.28, chy + math.sin(a) * 0.28
        mb.add_pipe_between((chx, chy, 0.10), (ex, ey, 0.055), radius=0.018, segs=8, mat='Mat_BrushedSteel')
        mb.add_cyl(0.026, 0.024, loc=(ex, ey, 0.026), rot=(0, math.pi * 0.5, a), segs=10, mat='Mat_RubberDark')
    # Pneumatic cylinder + seat + backrest + armrests
    mb.add_cyl(0.028, 0.34, loc=(chx, chy, 0.28), segs=14, mat='Mat_BrushedSteel')
    mb.add_box((0.48, 0.46, 0.075), loc=(chx, chy, 0.48), mat='Mat_RubberDark', bevel=0.022, segs=2, smooth=True)
    mb.add_box((0.44, 0.068, 0.46), loc=(chx, chy - 0.23, 0.78), rot=(-0.12, 0, 0), mat='Mat_RubberDark', bevel=0.022, segs=2, smooth=True)
    mb.add_pipe_between((chx, chy - 0.16, 0.46), (chx, chy - 0.24, 0.68), radius=0.020, segs=8, mat='Mat_DarkIron')
    for sx in (-0.25, 0.25):
        mb.add_pipe_between((chx + sx, chy, 0.46), (chx + sx, chy, 0.66), radius=0.014, segs=8, mat='Mat_BrushedSteel')
        mb.add_box((0.055, 0.26, 0.028), loc=(chx + sx, chy + 0.02, 0.67), mat='Mat_RubberDark', bevel=0.008)

    return mb.build(col, uv_scale=0.8)


def build_anechoic_dish(col):
    """#9 Prop_AnechoicDish — ~2.0m dia parabolic collector dish, ~2.4m tall on gantry tripod, floor pivot Z = 0."""
    mb = MeshBuilder('Prop_AnechoicDish')

    # Heavy tripod steel gantry legs + circular bolted stabilizer floor pads
    hub_z = 1.08
    for i in range(3):
        a = (i / 3.0) * math.tau + math.pi * 0.5
        fx, fy = math.cos(a) * 0.92, math.sin(a) * 0.92
        mb.add_cyl(0.16, 0.045, loc=(fx, fy, 0.0225), segs=16, mat='Mat_ConcreteBase', bevel=0.006)
        mb.add_cyl(0.11, 0.036, loc=(fx, fy, 0.062), segs=14, mat='Mat_HazardYellow')
        mb.add_pipe_between((fx, fy, 0.075), (math.cos(a) * 0.20, math.sin(a) * 0.20, hub_z), radius=0.046, segs=10, mat='Mat_DarkIron')
        # Cross tie brace to adjacent leg
        na = ((i + 1) / 3.0) * math.tau + math.pi * 0.5
        mb.add_pipe_between(
            (fx * 0.62, fy * 0.62, 0.44),
            (math.cos(na) * 0.92 * 0.62, math.sin(na) * 0.92 * 0.62, 0.44),
            radius=0.024, segs=8, mat='Mat_PaintedSteel',
        )

    # Central azimuth turret pedestal & machined brass ring gear
    mb.add_cyl(0.26, 0.34, loc=(0, 0, hub_z), segs=24, mat='Mat_PaintedSteel', bevel=0.012)
    mb.add_cyl(0.29, 0.065, loc=(0, 0, hub_z + 0.19), segs=24, mat='Mat_CopperBrass')
    mb.add_bolt_ring(0.23, 12, hub_z - 0.17, bolt_r=0.014, bolt_h=0.02, mat='Mat_BrushedSteel')
    # Gear teeth nodules around brass azimuth ring
    for ti in range(18):
        a = (ti / 18.0) * math.tau
        mb.add_box((0.028, 0.028, 0.056), loc=(math.cos(a) * 0.295, math.sin(a) * 0.295, hub_z + 0.19), rot=(0, 0, a), mat='Mat_CopperBrass', bevel=0.002)

    # Fork yoke & elevation gear housing + handwheel
    pivot_z = 1.44
    mb.add_box((0.68, 0.24, 0.10), loc=(0, 0, hub_z + 0.27), mat='Mat_DarkIron', bevel=0.008)
    for sx in (-0.30, 0.30):
        mb.add_box((0.08, 0.20, 0.32), loc=(sx, 0, pivot_z - 0.02), mat='Mat_DarkIron', bevel=0.008)
    mb.add_cyl(0.056, 0.72, loc=(0, 0, pivot_z + 0.06), rot=(0, math.pi * 0.5, 0), segs=16, mat='Mat_BrushedSteel')
    mb.add_cyl(0.16, 0.055, loc=(0.39, 0, pivot_z + 0.06), rot=(0, math.pi * 0.5, 0), segs=20, mat='Mat_CopperBrass')
    mb.add_handwheel((0.46, 0, pivot_z + 0.06), rot=(0, math.pi * 0.5, 0), radius=0.14, mat_rim='Mat_PaintedRed')

    # Parabolic collector dish aimed slightly UPWARD toward -Y (+18° elevation)!
    # Note: Rx(+72°) maps local +Z to (0, -sin72°, +cos72°) = (0, -0.951, +0.309)
    dish_rot = (math.radians(72), 0, 0)
    dish_center = Vector((0, -0.34, pivot_z + 0.16))
    d_mat = Matrix.Translation(dish_center) @ Euler(dish_rot, 'XYZ').to_matrix().to_4x4()

    # Sturdy rear mounting neck & yoke flange connecting elevation shaft to dish back
    mb.add_pipe_between((0, 0, pivot_z + 0.06), (0, -0.32, pivot_z + 0.16), radius=0.095, segs=16, mat='Mat_DarkIron')
    mb.add_cyl(0.20, 0.05, loc=d_mat @ Vector((0, 0, -0.055)), rot=dish_rot, segs=20, mat='Mat_DarkIron')

    mb.add_parabolic_dish(
        radius=1.00,
        depth=0.38,
        thickness=0.036,
        radial_segs=36,
        ring_segs=10,
        loc=dish_center,
        rot=dish_rot,
        mat_front='Mat_BrushedSteel',
        mat_back='Mat_PaintedSteel',
    )
    # Protective rubber rim hoop
    mb.add_torus(1.00, 0.028, major_segs=36, minor_segs=8, loc=d_mat @ Vector((0, 0, 0.38)), rot=dish_rot, mat='Mat_RubberDark')
    # Concentric inner acoustic baffle ring
    mb.add_torus(0.54, 0.016, major_segs=28, minor_segs=8, loc=d_mat @ Vector((0, 0, 0.115)), rot=dish_rot, mat='Mat_HazardYellow')
    # Brass central hub plate
    mb.add_cyl(0.16, 0.08, loc=d_mat @ Vector((0, 0, 0.03)), rot=dish_rot, segs=20, mat='Mat_CopperBrass')

    # Central feedhorn receiver tripod struts converging at focal point (Z_local = 0.88)
    focus_local = Vector((0, 0, 0.88))
    focus_world = d_mat @ focus_local
    for i in range(3):
        a = (i / 3.0) * math.tau + math.pi * 0.5
        rim_p = d_mat @ Vector((math.cos(a) * 0.90, math.sin(a) * 0.90, 0.31))
        mb.add_pipe_between(rim_p, d_mat @ Vector((math.cos(a) * 0.07, math.sin(a) * 0.07, 0.88)), radius=0.018, segs=8, mat='Mat_DarkIron')

    # Detailed stepped brass/steel transducer feedhorn cone + glowing cyan pickup ring
    mb.add_cyl(0.095, 0.18, loc=focus_world, rot=dish_rot, r2=0.055, segs=20, mat='Mat_CopperBrass')
    mb.add_cyl(0.11, 0.04, loc=d_mat @ Vector((0, 0, 0.81)), rot=dish_rot, segs=20, mat='Mat_DarkIron')
    mb.add_torus(0.098, 0.012, major_segs=24, minor_segs=8, loc=d_mat @ Vector((0, 0, 0.79)), rot=dish_rot, mat='Mat_LED_Cyan')

    # Also keep studio stands clean and slightly lower for unobstructed desk sightline
    # Coaxial signal cable draped from feedhorn to base turret
    mb.add_tube_path(
        [
            d_mat @ Vector((0.05, -0.05, 0.90)),
            d_mat @ Vector((0.36, -0.45, 0.56)),
            (0.36, -0.36, 1.38),
            (0.22, -0.18, 0.98),
        ],
        radius=0.018, segs=8, mat='Mat_RubberDark',
    )

    return mb.build(col, uv_scale=0.8)


def build_lab_bench(col):
    """#10 Prop_LabBench — 2.00 W x 0.85 D x 0.90 table top (+ instruments up to ~1.30m), floor pivot Z = 0."""
    W, D, H = 2.00, 0.85, 0.90
    mb = MeshBuilder('Prop_LabBench')

    # 4 heavy square steel legs + rubber leveling feet
    for sx in (-W * 0.5 + 0.06, W * 0.5 - 0.06):
        for sy in (-D * 0.5 + 0.06, D * 0.5 - 0.06):
            mb.add_box((0.064, 0.064, H - 0.06), loc=(sx, sy, (H - 0.06) * 0.5 + 0.03), mat='Mat_DarkIron', bevel=0.005)
            mb.add_cyl(0.042, 0.03, loc=(sx, sy, 0.015), segs=12, mat='Mat_RubberDark')
    # Perimeter aprons & lower utility shelf (Z = 0.24m)
    mb.add_box((W - 0.10, D - 0.10, 0.032), loc=(0, 0, 0.24), mat='Mat_PaintedSteel', bevel=0.005)
    for sy in (-D * 0.5 + 0.06, D * 0.5 - 0.06):
        mb.add_box((W - 0.12, 0.044, 0.07), loc=(0, sy, H - 0.095), mat='Mat_DarkIron', bevel=0.004)
    # Beveled tabletop (rubberized dark worktop + stainless front rim + rear backsplash)
    mb.add_box((W, D, 0.055), loc=(0, 0, H - 0.0275), mat='Mat_RubberDark', bevel=0.008)
    mb.add_box((W + 0.006, 0.020, 0.055), loc=(0, -D * 0.5 - 0.004, H - 0.0275), mat='Mat_BrushedSteel', bevel=0.004)
    mb.add_box((W, 0.032, 0.10), loc=(0, D * 0.5 - 0.016, H + 0.05), mat='Mat_BrushedSteel', bevel=0.004)

    # 1) Oscilloscope box (left-back)
    ox, oy = -0.58, 0.14
    mb.add_box((0.46, 0.34, 0.28), loc=(ox, oy, H + 0.14), rot=(0, 0, -0.14), mat='Mat_PaintedSteel', bevel=0.010)
    mb.add_box((0.20, 0.018, 0.16), loc=(ox - 0.09, oy - 0.172, H + 0.16), rot=(0, 0, -0.14), mat='Mat_ScreenGlow', bevel=0.004)
    mb.add_box((0.22, 0.016, 0.18), loc=(ox - 0.09, oy - 0.168, H + 0.16), rot=(0, 0, -0.14), mat='Mat_DarkIron', bevel=0.003)
    for ki in range(3):
        for kj in range(2):
            mb.add_cyl(0.020, 0.026, loc=(ox + 0.06 + ki * 0.058, oy - 0.185 + ki * 0.008, H + 0.12 + kj * 0.075), rot=(math.pi * 0.5, 0, -0.14), segs=12, mat='Mat_CopperBrass')
    # Top carrying handle
    mb.add_pipe_between((ox - 0.12, oy, H + 0.31), (ox + 0.12, oy - 0.03, H + 0.31), radius=0.012, segs=8, mat='Mat_RubberDark')

    # 2) Three glass specimen jars (center-back)
    jar_specs = [
        (0.04, 0.18, 0.072, 0.26, 'Mat_LED_Cyan'),
        (0.24, 0.22, 0.060, 0.21, 'Mat_LED_Green'),
        (0.14, 0.05, 0.052, 0.16, 'Mat_ScreenGlow'),
    ]
    for jx, jy, jr, jh, core_mat in jar_specs:
        mb.add_hollow_cyl(jr, jr - 0.008, jh, segs=20, loc=(jx, jy, H + jh * 0.5), mat='Mat_GlassClear')
        mb.add_cyl(jr * 0.94, 0.014, loc=(jx, jy, H + 0.007), segs=18, mat='Mat_GlassClear')
        mb.add_cyl(jr + 0.004, 0.032, loc=(jx, jy, H + jh + 0.014), segs=18, mat='Mat_CopperBrass')
        mb.add_cyl(jr * 0.44, jh * 0.65, loc=(jx, jy, H + jh * 0.42), segs=12, mat=core_mat)

    # 3) Metal tool tray (front-left) with wrench & hex nut
    tx, ty = -0.52, -0.22
    mb.add_box((0.36, 0.22, 0.022), loc=(tx, ty, H + 0.011), mat='Mat_BrushedSteel', bevel=0.004)
    mb.add_box((0.36, 0.018, 0.036), loc=(tx, ty - 0.10, H + 0.020), mat='Mat_BrushedSteel', bevel=0.003)
    mb.add_box((0.36, 0.018, 0.036), loc=(tx, ty + 0.10, H + 0.020), mat='Mat_BrushedSteel', bevel=0.003)
    mb.add_box((0.20, 0.022, 0.010), loc=(tx - 0.04, ty, H + 0.028), rot=(0, 0, 0.25), mat='Mat_RustyMetal', bevel=0.002)
    mb.add_cyl(0.022, 0.018, loc=(tx + 0.10, ty + 0.02, H + 0.030), segs=6, mat='Mat_CopperBrass', smooth=False)

    # 4) Acoustic sensor probe on miniature tripod (right side)
    px, py = 0.64, 0.08
    mb.add_cyl(0.055, 0.028, loc=(px, py, H + 0.014), segs=14, mat='Mat_DarkIron')
    mb.add_pipe_between((px, py, H + 0.025), (px, py, H + 0.24), radius=0.014, segs=10, mat='Mat_BrushedSteel')
    mb.add_cyl(0.026, 0.28, loc=(px, py - 0.04, H + 0.26), rot=(math.pi * 0.42, 0, -0.35), segs=14, mat='Mat_BrushedSteel')
    mb.add_cyl(0.032, 0.045, loc=(px - 0.04, py - 0.16, H + 0.29), rot=(math.pi * 0.42, 0, -0.35), segs=14, mat='Mat_CopperBrass')
    mb.add_sphere(0.018, loc=(px - 0.05, py - 0.18, H + 0.30), mat='Mat_LED_Cyan')

    # 5) Clipboard (front-center-right)
    cx, cy = 0.28, -0.22
    mb.add_box((0.22, 0.30, 0.010), loc=(cx, cy, H + 0.005), rot=(0, 0, 0.24), mat='Mat_DarkIron', bevel=0.002)
    mb.add_box((0.19, 0.25, 0.006), loc=(cx, cy - 0.01, H + 0.012), rot=(0, 0, 0.24), mat='Mat_PaperOffwhite', bevel=0.0)
    mb.add_box((0.09, 0.030, 0.018), loc=(cx - 0.028, cy + 0.12, H + 0.018), rot=(0, 0, 0.24), mat='Mat_CopperBrass', bevel=0.003)

    return mb.build(col, uv_scale=0.9)


def build_boiler_tank(col):
    """#11 Prop_BoilerTank — horizontal industrial pressure tank (~2.80 x 1.20 x 1.70m), floor pivot Z = 0."""
    mb = MeshBuilder('Prop_BoilerTank')
    tank_z = 0.96
    tank_r = 0.56
    tank_len = 2.04

    # Dual heavy concrete/steel cradle saddles
    for sx in (-0.72, 0.72):
        mb.add_box((0.34, 1.18, 0.58), loc=(sx, 0, 0.29), mat='Mat_ConcreteBase', bevel=0.020, segs=2)
        mb.add_box((0.38, 1.06, 0.08), loc=(sx, 0, 0.58), mat='Mat_DarkIron', bevel=0.008)
        # Upper curved steel strap collar holding tank
        mb.add_torus(tank_r + 0.016, 0.028, major_segs=32, minor_segs=8, loc=(sx, 0, tank_z), rot=(0, math.pi * 0.5, 0), mat='Mat_DarkIron')

    # Main horizontal pressure cylinder
    mb.add_cyl(tank_r, tank_len, loc=(0, 0, tank_z), rot=(0, math.pi * 0.5, 0), segs=32, mat='Mat_RustyMetal', smooth=True)
    # Center painted hazard band
    mb.add_cyl(tank_r + 0.006, 0.34, loc=(0, 0, tank_z), rot=(0, math.pi * 0.5, 0), segs=32, mat='Mat_HazardYellow', smooth=True)

    # Rounded riveted end caps
    for side in (-1, 1):
        ex = side * (tank_len * 0.5)
        mb.add_sphere(tank_r, loc=(ex, 0, tank_z), scale=(0.56, 1.0, 1.0), u_segs=28, v_segs=14, mat='Mat_RustyMetal')
        mb.add_torus(tank_r + 0.008, 0.024, major_segs=32, minor_segs=8, loc=(ex, 0, tank_z), rot=(0, math.pi * 0.5, 0), mat='Mat_DarkIron')
        mb.add_bolt_ring(tank_r - 0.02, 16, ex, axis='X', bolt_r=0.016, bolt_h=0.032, center=(0, 0, tank_z), mat='Mat_BrushedSteel')

    # Inspection manway hatch on left end cap (-X)
    mb.add_cyl(0.24, 0.14, loc=(-tank_len * 0.5 - 0.28, 0, tank_z), rot=(0, math.pi * 0.5, 0), segs=20, mat='Mat_DarkIron', bevel=0.01)
    mb.add_bolt_ring(0.20, 8, -tank_len * 0.5 - 0.355, axis='X', bolt_r=0.016, bolt_h=0.024, center=(0, 0, tank_z), mat='Mat_CopperBrass')

    # Top pressure gauge dome + blow-off valve stack
    mb.add_cyl(0.22, 0.26, loc=(-0.18, 0, tank_z + tank_r + 0.06), segs=20, mat='Mat_PaintedSteel', bevel=0.012)
    mb.add_cyl(0.25, 0.04, loc=(-0.18, 0, tank_z + tank_r + 0.17), segs=20, mat='Mat_DarkIron')
    # Large analog pressure dial facing -Y
    mb.add_cyl(0.11, 0.05, loc=(-0.18, -0.22, tank_z + tank_r + 0.08), rot=(math.pi * 0.5, 0, 0), segs=22, mat='Mat_CopperBrass')
    mb.add_cyl(0.086, 0.016, loc=(-0.18, -0.244, tank_z + tank_r + 0.08), rot=(math.pi * 0.5, 0, 0), segs=20, mat='Mat_PaperOffwhite')
    mb.add_box((0.010, 0.010, 0.070), loc=(-0.16, -0.254, tank_z + tank_r + 0.095), rot=(0, 0.65, 0), mat='Mat_PaintedRed', bevel=0.0)
    # Safety blow-off riser pipe
    mb.add_cyl(0.048, 0.24, loc=(0.42, 0, tank_z + tank_r + 0.08), segs=14, mat='Mat_CopperBrass')
    mb.add_cyl(0.068, 0.04, loc=(0.42, 0, tank_z + tank_r + 0.19), segs=6, mat='Mat_BrushedSteel', smooth=False)

    # Front horizontal pipe manifold & 3 spoked industrial wheel valves
    mb.add_pipe_between((-1.05, -0.62, 0.88), (1.05, -0.62, 0.88), radius=0.042, segs=12, mat='Mat_DarkIron')
    mb.add_pipe_between((-0.90, -0.62, 1.18), (0.60, -0.62, 1.18), radius=0.032, segs=12, mat='Mat_RustyMetal')
    for vx in (-0.52, 0.0, 0.52):
        mb.add_pipe_between((vx, -0.44, 0.88), (vx, -0.66, 0.88), radius=0.032, segs=10, mat='Mat_BrushedSteel')
        mb.add_handwheel((vx, -0.74, 0.88), rot=(math.pi * 0.5, 0, 0), radius=0.13, mat_rim='Mat_PaintedRed' if vx != 0 else 'Mat_HazardYellow')

    return mb.build(col, uv_scale=0.65)


def build_supply_crate(col):
    """#12 Prop_SupplyCrate — 1.10 W x 0.75 D x 0.65 H ribbed industrial crate, floor pivot Z = 0."""
    W, D, H = 1.10, 0.75, 0.65
    mb = MeshBuilder('Prop_SupplyCrate')

    # Main crate body (Z = 0.02..0.52)
    mb.add_box((W - 0.04, D - 0.04, 0.50), loc=(0, 0, 0.27), mat='Mat_PaintedSteel', bevel=0.012)
    # Recessed lid with overhanging lip (Z = 0.52..0.64)
    mb.add_box((W, D, 0.12), loc=(0, 0, 0.58), mat='Mat_PaintedSteel', bevel=0.012)
    # Vertical structural strengthening ribs around body
    for rx in (-0.36, 0.0, 0.36):
        mb.add_box((0.055, D - 0.01, 0.44), loc=(rx, 0, 0.27), mat='Mat_DarkIron', bevel=0.005)
        mb.add_box((0.055, D + 0.015, 0.04), loc=(rx, 0, 0.63), mat='Mat_DarkIron', bevel=0.004)
    # Front hazard caution band + label plate
    mb.add_box((0.88, 0.012, 0.075), loc=(0, -D * 0.5 + 0.012, 0.38), mat='Mat_HazardYellow', bevel=0.002)
    mb.add_box((0.26, 0.014, 0.14), loc=(0.0, -D * 0.5 + 0.012, 0.22), mat='Mat_BrushedSteel', bevel=0.003)

    # 8 chunky rubber corner bumpers
    for sx in (-1, 1):
        for sy in (-1, 1):
            for sz, bh in ((0.06, 0.12), (0.58, 0.12)):
                mb.add_box((0.11, 0.11, bh), loc=(sx * (W * 0.5 - 0.03), sy * (D * 0.5 - 0.03), sz), mat='Mat_RubberDark', bevel=0.010)

    # 2 front latch clasps
    for lx in (-0.28, 0.28):
        mb.add_box((0.065, 0.042, 0.12), loc=(lx, -D * 0.5 - 0.005, 0.50), mat='Mat_BrushedSteel', bevel=0.004)
        mb.add_box((0.040, 0.022, 0.055), loc=(lx, -D * 0.5 - 0.026, 0.48), mat='Mat_CopperBrass', bevel=0.003)

    # 2 recessed side carry handles
    for sx in (-1, 1):
        hx = sx * (W * 0.5 - 0.01)
        mb.add_box((0.024, 0.22, 0.12), loc=(hx, 0, 0.34), mat='Mat_DarkIron', bevel=0.004)
        mb.add_pipe_between((hx + sx * 0.025, -0.08, 0.32), (hx + sx * 0.025, 0.08, 0.32), radius=0.014, segs=8, mat='Mat_RubberDark')
        mb.add_pipe_between((hx, -0.08, 0.37), (hx + sx * 0.025, -0.08, 0.32), radius=0.012, segs=8, mat='Mat_BrushedSteel')
        mb.add_pipe_between((hx, 0.08, 0.37), (hx + sx * 0.025, 0.08, 0.32), radius=0.012, segs=8, mat='Mat_BrushedSteel')

    return mb.build(col, uv_scale=1.1)


def build_steel_barrel(col):
    """#13 Prop_SteelBarrel — 0.60m dia x 0.90m tall 200L corrugated industrial drum, floor pivot Z = 0."""
    mb = MeshBuilder('Prop_SteelBarrel')
    r = 0.292
    h = 0.90

    # Main drum body with recessed top & bottom chime rims
    mb.add_cyl(r, h - 0.02, loc=(0, 0, h * 0.5), segs=32, mat='Mat_PaintedSteel', smooth=True)
    # Center painted hazard band
    mb.add_cyl(r + 0.003, 0.22, loc=(0, 0, h * 0.5), segs=32, mat='Mat_HazardYellow', smooth=True)
    # Rolled bottom & top chime rims
    for rz in (0.016, h - 0.016):
        mb.add_torus(r + 0.006, 0.016, major_segs=32, minor_segs=8, loc=(0, 0, rz), mat='Mat_RustyMetal')
    # 2 prominent rolling hoops + secondary stiffening flutes
    for rz, tr in ((0.30, 0.018), (0.60, 0.018), (0.15, 0.008), (0.75, 0.008)):
        mb.add_torus(r + 0.002, tr, major_segs=32, minor_segs=8, loc=(0, 0, rz), mat='Mat_RustyMetal' if tr > 0.01 else 'Mat_PaintedSteel')
    # Recessed top lid plate
    mb.add_cyl(r - 0.016, 0.018, loc=(0, 0, h - 0.032), segs=32, mat='Mat_RustyMetal', smooth=True)
    # Large 2" brass bung cap & small 3/4" vent bung cap
    mb.add_cyl(0.036, 0.028, loc=(-0.14, -0.06, h - 0.014), segs=12, mat='Mat_CopperBrass')
    mb.add_box((0.044, 0.012, 0.012), loc=(-0.14, -0.06, h + 0.002), mat='Mat_DarkIron', bevel=0.0)
    mb.add_cyl(0.022, 0.024, loc=(0.15, 0.05, h - 0.014), segs=6, mat='Mat_BrushedSteel', smooth=False)

    return mb.build(col, uv_scale=1.2)


def build_emergency_light(col):
    """#14 Prop_EmergencyLight — wall-mounted wire-caged bulkhead sconce (back plate at Y = 0, faces -Y)."""
    mb = MeshBuilder('Prop_EmergencyLight')

    # Cast beveled steel back base plate (Y = -0.024..0.0)
    mb.add_box((0.24, 0.024, 0.34), loc=(0, -0.012, 0), mat='Mat_DarkIron', bevel=0.010, segs=2)
    # 4 corner mounting bolts
    for sx in (-0.095, 0.095):
        for sz in (-0.14, 0.14):
            mb.add_cyl(0.010, 0.014, loc=(sx, -0.028, sz), rot=(math.pi * 0.5, 0, 0), segs=6, mat='Mat_BrushedSteel', smooth=False)
    # Stepped collar gasket housing
    mb.add_cyl(0.088, 0.038, loc=(0, -0.042, 0), rot=(math.pi * 0.5, 0, 0), segs=20, mat='Mat_PaintedSteel')

    # Inner glowing red emitter pill & thick glass diffuser dome
    mb.add_sphere(0.042, loc=(0, -0.068, 0), scale=(0.95, 1.15, 1.15), mat='Mat_LED_Red')
    mb.add_sphere(0.072, loc=(0, -0.062, 0), scale=(0.98, 1.20, 1.12), u_segs=20, v_segs=12, mat='Mat_GlassClear')

    # Protective industrial wire cage guard
    mb.add_torus(0.092, 0.008, major_segs=24, minor_segs=6, loc=(0, -0.056, 0), rot=(math.pi * 0.5, 0, 0), mat='Mat_BrushedSteel')
    mb.add_torus(0.076, 0.006, major_segs=20, minor_segs=6, loc=(0, -0.118, 0), rot=(math.pi * 0.5, 0, 0), mat='Mat_BrushedSteel')
    for i in range(4):
        a = (i / 4.0) * math.tau
        pts = []
        for s in range(9):
            t = s / 8.0 * math.pi
            rr = 0.094 * math.sin(t)
            yy = -0.056 - 0.104 * math.sin(t)
            # Clean arched rib across the dome
            pts.append((math.cos(a) * 0.094 * math.cos(t), -0.056 - 0.102 * math.sin(t), math.sin(a) * 0.094 * math.cos(t)))
        mb.add_tube_path(pts, radius=0.0055, segs=6, mat='Mat_BrushedSteel')

    # Top threaded conduit collar
    mb.add_cyl(0.024, 0.07, loc=(0, -0.026, 0.195), segs=12, mat='Mat_RustyMetal')
    mb.add_cyl(0.032, 0.020, loc=(0, -0.026, 0.175), segs=6, mat='Mat_CopperBrass', smooth=False)

    return mb.build(col, uv_scale=3.0)


def build_thrown_nut(col):
    """#15 Prop_ThrownNut — heavy 0.08m hex steel nut, centered at (0,0,0), threaded hole illusion."""
    mb = MeshBuilder('Prop_ThrownNut')
    r_outer = 0.040  # 0.08m outer diameter
    r_inner = 0.020
    thick = 0.036

    # Build true hexagonal prism with central bore + chamfered outer bevel edges
    segs = 6
    hz = thick * 0.5
    cham = 0.0045
    # Outer hex ring (4 vertical rings for crisp top/bottom chamfers)
    rings = []
    for z, r in ((-hz, r_outer - cham), (-hz + cham, r_outer), (hz - cham, r_outer), (hz, r_outer - cham)):
        ring = []
        for i in range(segs):
            a = (i / segs) * math.tau
            ring.append(mb.bm.verts.new((r * math.cos(a), r * math.sin(a), z)))
        rings.append(ring)
    mi_steel = mb._mat_idx('Mat_BrushedSteel')
    for ri in range(len(rings) - 1):
        for i in range(segs):
            ni = (i + 1) % segs
            f = mb.bm.faces.new((rings[ri][i], rings[ri][ni], rings[ri + 1][ni], rings[ri + 1][i]))
            f.material_index = mi_steel
            f.smooth = False

    # Inner bore face bridge at top & bottom (create clean circular outer-to-inner annulus)
    bore_segs = 24
    top_inner = []
    bot_inner = []
    top_outer = []
    bot_outer = []
    for i in range(bore_segs):
        a = (i / bore_segs) * math.tau
        ca, sa = math.cos(a), math.sin(a)
        # Snap outer ring radius to hex boundary ray
        sector = ((a % (math.tau / 6)) - math.tau / 12)
        r_hex = (r_outer - cham) * math.cos(math.tau / 12) / max(0.01, math.cos(sector))
        top_outer.append(mb.bm.verts.new((r_hex * ca, r_hex * sa, hz)))
        bot_outer.append(mb.bm.verts.new((r_hex * ca, r_hex * sa, -hz)))
        top_inner.append(mb.bm.verts.new((r_inner * ca, r_inner * sa, hz)))
        bot_inner.append(mb.bm.verts.new((r_inner * ca, r_inner * sa, -hz)))
    for i in range(bore_segs):
        ni = (i + 1) % bore_segs
        f1 = mb.bm.faces.new((top_inner[i], top_outer[i], top_outer[ni], top_inner[ni]))
        f2 = mb.bm.faces.new((bot_outer[i], bot_inner[i], bot_inner[ni], bot_outer[ni]))
        f1.material_index = mi_steel
        f2.material_index = mi_steel
        f1.smooth = False
        f2.smooth = False

    # Stacked chamfered internal thread rings inside the bore for realistic close-up threading!
    n_threads = 7
    thread_rings = []
    for ti in range(n_threads * 2 + 1):
        frac = ti / (n_threads * 2)
        tz = -hz + frac * thick
        tr = r_inner + (0.0028 if ti % 2 == 1 else -0.001)
        ring = []
        for i in range(bore_segs):
            a = (i / bore_segs) * math.tau
            ring.append(mb.bm.verts.new((tr * math.cos(a), tr * math.sin(a), tz)))
        thread_rings.append(ring)
    mi_dark = mb._mat_idx('Mat_DarkIron')
    for ti in range(len(thread_rings) - 1):
        for i in range(bore_segs):
            ni = (i + 1) % bore_segs
            f = mb.bm.faces.new((thread_rings[ti][ni], thread_rings[ti][i], thread_rings[ti + 1][i], thread_rings[ti + 1][ni]))
            f.material_index = mi_dark if ti % 2 == 0 else mi_steel
            f.smooth = True

    return mb.build(col, uv_scale=8.0)


def build_strip_light(col):
    """Twin tubes with ceramic end caps, wire guards and suspended channel."""
    mb = MeshBuilder('Prop_StripLight')
    mb.add_box((1.62, 0.36, 0.095), mat='Mat_DarkIron', bevel=0.025)
    mb.add_box((1.49, 0.315, 0.035), loc=(0, 0, -0.055), mat='Mat_BrushedSteel')
    for side in (-1, 1):
        mb.add_box((0.105, 0.34, 0.145), loc=(side * 0.746, 0, -0.07), bevel=0.014)
        mb.add_box((0.022, 0.345, 0.15), loc=(side * 0.743, 0, -0.07), mat='Mat_HazardYellow')
        mb.add_cyl(0.014, 0.61, loc=(side * 0.60, 0, 0.31), mat='Mat_BrushedSteel', segs=8)
        mb.add_pipe_between((-0.69, side * 0.14, -0.128), (0.69, side * 0.14, -0.128),
                            radius=0.009, segs=8, mat='Mat_DarkIron')
    for i in range(-3, 4):
        x = i * 0.194
        mb.add_tube_path([(x, -0.16, -0.04), (x, -0.14, -0.15),
                          (x, 0.14, -0.15), (x, 0.16, -0.04)],
                         radius=0.006, segs=6, mat='Mat_DarkIron')
    root = mb.build(col, uv_scale=2.0)
    tubes = MeshBuilder('Phosphor')
    for side in (-1, 1):
        tubes.add_cyl(0.026, 1.40, loc=(0, side * 0.065, -0.106),
                      rot=(0, math.pi / 2, 0), segs=14, mat='Mat_ScreenGlow')
    parent_keep_local(tubes.build(col), root)
    return root


def build_handheld_sonar(col):
    """#16 Prop_HandheldSonar — hero FPS viewmodel (~0.24m long), grip centered at (0,0,0),
    emitter faces -Y (Unity +Z forward), analog dial faces +Y (toward player eye).
    Child: PulseRingLED (glowing cyan torus ring mesh inside parabolic emitter).
    """
    mb = MeshBuilder('Prop_HandheldSonar')

    # Ergonomic slightly raked dark rubber grip centered right around (0, 0, 0)
    mb.add_box((0.036, 0.048, 0.118), loc=(0, 0.012, -0.012), rot=(-0.22, 0, 0), mat='Mat_RubberDark', bevel=0.012, segs=2, smooth=True)
    # Molded ergonomic horizontal grip ribs
    for ri in range(5):
        rz = -0.048 + ri * 0.020
        mb.add_box((0.040, 0.052, 0.008), loc=(0, 0.012 - rz * 0.22, rz), rot=(-0.22, 0, 0), mat='Mat_DarkIron', bevel=0.003)
    # Battery pack base cap + lanyard ring
    mb.add_box((0.042, 0.054, 0.020), loc=(0, 0.028, -0.072), rot=(-0.22, 0, 0), mat='Mat_BrushedSteel', bevel=0.005)
    mb.add_torus(0.010, 0.0028, major_segs=14, minor_segs=6, loc=(0, 0.042, -0.088), rot=(0, math.pi * 0.5, 0), mat='Mat_CopperBrass')

    # Main brushed steel trigger & electronics housing (~0.16m long along Y)
    mb.add_box((0.054, 0.145, 0.068), loc=(0, -0.030, 0.068), mat='Mat_PaintedSteel', bevel=0.010, segs=2)
    mb.add_box((0.060, 0.078, 0.042), loc=(0, -0.018, 0.074), mat='Mat_BrushedSteel', bevel=0.006)
    # Side cooling vents & brass screws
    for sx in (-0.031, 0.031):
        for vy in (-0.04, -0.02, 0.0):
            mb.add_box((0.006, 0.008, 0.022), loc=(sx, vy, 0.076), mat='Mat_DarkIron', bevel=0.001)
        mb.add_cyl(0.005, 0.008, loc=(sx, -0.065, 0.084), rot=(0, math.pi * 0.5, 0), segs=6, mat='Mat_CopperBrass', smooth=False)

    # Trigger guard loop + physical red/brass trigger
    mb.add_tube_path(
        [(0, -0.012, 0.034), (0, -0.054, 0.022), (0, -0.058, -0.006), (0, -0.010, -0.012)],
        radius=0.0045, segs=8, mat='Mat_DarkIron',
    )
    mb.add_box((0.012, 0.016, 0.028), loc=(0, -0.030, 0.022), rot=(0.35, 0, 0), mat='Mat_PaintedRed', bevel=0.003)

    # Front parabolic mini-emitter dish facing -Y (front tip at Y = -0.155)
    dish_loc = Vector((0, -0.105, 0.074))
    dish_rot = (math.pi * 0.5, 0, 0)  # +Z rotated +90 around X -> opens toward -Y!
    d_mat = Matrix.Translation(dish_loc) @ Euler(dish_rot, 'XYZ').to_matrix().to_4x4()
    mb.add_parabolic_dish(
        radius=0.056,
        depth=0.038,
        thickness=0.008,
        radial_segs=28,
        ring_segs=7,
        loc=dish_loc,
        rot=dish_rot,
        mat_front='Mat_BrushedSteel',
        mat_back='Mat_DarkIron',
    )
    # Protective knurled outer rim collar
    mb.add_torus(0.057, 0.008, major_segs=28, minor_segs=8, loc=d_mat @ Vector((0, 0, 0.038)), rot=dish_rot, mat='Mat_RubberDark')
    mb.add_torus(0.058, 0.004, major_segs=28, minor_segs=6, loc=d_mat @ Vector((0, 0, 0.030)), rot=dish_rot, mat='Mat_HazardYellow')

    # 3 radial brass transducer pins converging on emitter tip
    tip_pt = d_mat @ Vector((0, 0, 0.052))
    for i in range(3):
        a = (i / 3.0) * math.tau + math.pi * 0.5
        base_p = d_mat @ Vector((math.cos(a) * 0.048, math.sin(a) * 0.048, 0.028))
        mb.add_pipe_between(base_p, tip_pt, radius=0.0036, segs=8, mat='Mat_CopperBrass')
    mb.add_cyl(0.011, 0.024, loc=d_mat @ Vector((0, 0, 0.042)), rot=dish_rot, r2=0.005, segs=12, mat='Mat_CopperBrass')
    mb.add_sphere(0.007, loc=tip_pt, mat='Mat_LED_Cyan')

    # Rear-facing (toward +Y player camera!) round analog frequency dial
    dial = (math.pi * 0.5, 0, 0)
    mb.add_cyl(0.035, 0.020, loc=(0, 0.046, 0.082), rot=dial, segs=36, mat='Mat_CopperBrass')
    mb.add_cyl(0.029, 0.004, loc=(0, 0.056, 0.082), rot=dial, segs=36, mat='Mat_ScreenGlow')
    mb.add_torus(0.031, 0.003, major_segs=36, minor_segs=8, loc=(0, 0.058, 0.082), rot=dial, mat='Mat_DarkIron')
    for i in range(-8, 9):
        a = math.radians(8 * i)
        r = 0.024
        mb.add_box((0.0018, 0.001, 0.006 if i % 4 == 0 else 0.003),
                   loc=(r * math.sin(a), 0.059, 0.082 + r * math.cos(a)),
                   rot=(0, a, 0), mat='Mat_DarkIron', bevel=0)
    mb.add_cyl(0.004, 0.006, loc=(0, 0.061, 0.082), rot=dial, segs=12, mat='Mat_DarkIron')
    # Side knurled tuning wheel + toggle switch
    mb.add_cyl(0.016, 0.014, loc=(0.036, 0.008, 0.080), rot=(0, math.pi * 0.5, 0), segs=14, mat='Mat_CopperBrass')
    mb.add_pipe_between((-0.028, 0.015, 0.095), (-0.040, 0.022, 0.108), radius=0.003, segs=6, mat='Mat_BrushedSteel')

    # Top guard rail / roll-bar protecting emitter & dial
    mb.add_tube_path(
        [
            (0, 0.028, 0.102),
            (0, 0.024, 0.128),
            (0, -0.108, 0.136),
            (0, -0.118, 0.124),
        ],
        radius=0.0055, segs=8, mat='Mat_BrushedSteel',
    )
    for gy in (-0.088, -0.048, -0.008):
        mb.add_box((0.016, 0.014, 0.008), loc=(0, gy, 0.134), mat='Mat_DarkIron', bevel=0.002)

    root = mb.build(col, uv_scale=4.5)

    pointer = MeshBuilder('ChargeNeedle')
    pointer.add_box((0.0027, 0.0016, 0.028), loc=(0, 0, 0.009), mat='Mat_PaintedRed', bevel=0.0004)
    parent_keep_local(pointer.build(col), root, local_loc=(0, 0.061, 0.082))

    # Child: PulseRingLED (separate glowing cyan pulse ring mesh inside emitter!)
    pm = MeshBuilder('PulseRingLED')
    pm.add_torus(0.046, 0.0055, major_segs=28, minor_segs=8, loc=(0, 0, 0), rot=(math.pi * 0.5, 0, 0), mat='Mat_LED_Cyan')
    pulse_obj = pm.build(col, uv_scale=6.0)
    parent_keep_local(pulse_obj, root, local_loc=(0, -0.138, 0.074))

    return root


# ---------------------------------------------------------------------------
# Hierarchy inspection, FBX export, and verification stats
# ---------------------------------------------------------------------------
def gather_hierarchy(root):
    objs = [root]
    for c in root.children:
        objs.extend(gather_hierarchy(c))
    return objs


def compute_stats(root):
    objs = gather_hierarchy(root)
    tris = 0
    child_names = []
    min_v = Vector((1e9, 1e9, 1e9))
    max_v = Vector((-1e9, -1e9, -1e9))
    deps = bpy.context.evaluated_depsgraph_get()
    for o in objs:
        if o is not root:
            child_names.append(o.name)
        if o.type == 'MESH':
            eo = o.evaluated_get(deps)
            m = eo.to_mesh()
            m.calc_loop_triangles()
            tris += len(m.loop_triangles)
            eo.to_mesh_clear()
            for corner in o.bound_box:
                wc = o.matrix_world @ Vector(corner)
                min_v.x = min(min_v.x, wc.x)
                min_v.y = min(min_v.y, wc.y)
                min_v.z = min(min_v.z, wc.z)
                max_v.x = max(max_v.x, wc.x)
                max_v.y = max(max_v.y, wc.y)
                max_v.z = max(max_v.z, wc.z)
    size = max_v - min_v
    return tris, (size.x, size.y, size.z), (min_v.x, min_v.y, min_v.z), (max_v.x, max_v.y, max_v.z), child_names


def export_prop_fbx(root, fbx_path):
    bpy.ops.object.select_all(action='DESELECT')
    objs = gather_hierarchy(root)
    for o in objs:
        o.hide_viewport = False
        o.hide_set(False)
        o.select_set(True)
    bpy.context.view_layer.objects.active = root

    bpy.ops.export_scene.fbx(
        filepath=fbx_path,
        use_selection=True,
        global_scale=1.0,
        apply_scale_options='FBX_SCALE_ALL',
        axis_forward='-Z',
        axis_up='Y',
        bake_space_transform=True,
        object_types={'MESH', 'EMPTY'},
        mesh_smooth_type='FACE',
    )


# ---------------------------------------------------------------------------
# Studio Showcase Lighting & Camera Rendering
# ---------------------------------------------------------------------------
def configure_render_engine(scene, width=1280, height=720, samples=32):
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.view_settings.view_transform = 'AgX' if 'AgX' in [i.identifier for i in scene.view_settings.bl_rna.properties['view_transform'].enum_items] else 'Filmic'
    scene.view_settings.exposure = 0.25

    try:
        scene.render.engine = 'CYCLES'
        scene.cycles.device = 'CPU'
        scene.cycles.samples = samples
        scene.cycles.use_adaptive_sampling = True
        scene.cycles.adaptive_threshold = 0.06
        scene.cycles.use_denoising = True
        scene.cycles.max_bounces = 4
        scene.cycles.diffuse_bounces = 2
        scene.cycles.glossy_bounces = 2
        scene.cycles.transmission_bounces = 2
        scene.cycles.transparent_max_bounces = 2
        print(f"[RENDER] Using CYCLES CPU (samples={samples}, adaptive)", flush=True)
    except Exception as e:
        print(f"[RENDER] Cycles unavailable ({e}), falling back to BLENDER_EEVEE", flush=True)
        scene.render.engine = 'BLENDER_EEVEE'


def aim_camera(cam_obj, loc, target, lens=38.0):
    cam_obj.location = Vector(loc)
    direction = Vector(target) - cam_obj.location
    cam_obj.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
    cam_obj.data.lens = lens
    cam_obj.data.clip_start = 0.01
    cam_obj.data.clip_end = 150.0


def add_area_light(col, name, loc, target, energy, color, size=4.0, size_y=None):
    ld = bpy.data.lights.new(name=name, type='AREA')
    ld.energy = energy
    ld.color = color
    if size_y is not None:
        ld.shape = 'RECTANGLE'
        ld.size = size
        ld.size_y = size_y
    else:
        ld.size = size
    obj = bpy.data.objects.new(name, ld)
    col.objects.link(obj)
    obj.location = Vector(loc)
    direction = Vector(target) - obj.location
    obj.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
    return obj


def build_studio_env(scene):
    col = get_or_create_collection('Studio_Env')
    # Dark moody industrial backdrop world
    world = bpy.data.worlds.new('StudioWorld')
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    bg = next(n for n in nt.nodes if n.type == 'BACKGROUND')
    bg.inputs['Color'].default_value = (0.032, 0.038, 0.046, 1.0)
    bg.inputs['Strength'].default_value = 0.9

    # Studio floor with subtle dark-grey grid lines
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=24.0)
    floor_mesh = bpy.data.meshes.new('StudioFloor')
    bm.to_mesh(floor_mesh)
    bm.free()

    fmat = bpy.data.materials.new('Mat_StudioFloor')
    fmat.use_nodes = True
    nt = fmat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    tc = nt.nodes.new('ShaderNodeTexCoord')
    brick = nt.nodes.new('ShaderNodeTexBrick')
    brick.offset = 0.0
    brick.inputs['Scale'].default_value = 12.0
    brick.inputs['Mortar Size'].default_value = 0.015
    brick.inputs['Mortar Smooth'].default_value = 0.2
    brick.inputs['Color1'].default_value = (0.068, 0.072, 0.080, 1.0)
    brick.inputs['Color2'].default_value = (0.062, 0.066, 0.074, 1.0)
    brick.inputs['Mortar'].default_value = (0.125, 0.140, 0.155, 1.0)
    nt.links.new(tc.outputs['Object'], brick.inputs['Vector'])
    nt.links.new(brick.outputs['Color'], bsdf.inputs['Base Color'])
    _set_input(bsdf, ['Roughness'], 0.56)
    _set_input(bsdf, ['Metallic'], 0.15)
    floor_mesh.materials.append(fmat)

    floor_obj = bpy.data.objects.new('StudioFloor', floor_mesh)
    floor_obj.location = (0, 0, 0)
    col.objects.link(floor_obj)

    # Dramatic 3-point + cool rim industrial studio lighting
    add_area_light(col, 'KeyLight', (-6.5, -11.0, 9.0), (0.0, 0.5, 1.0), 4200, (1.0, 0.94, 0.86), size=6.0, size_y=4.0)
    add_area_light(col, 'FillLight', (8.5, -8.0, 5.5), (0.0, 0.0, 1.0), 1600, (0.62, 0.82, 1.0), size=7.0, size_y=4.0)
    add_area_light(col, 'RimLight', (0.0, 10.0, 6.5), (0.0, 0.0, 1.2), 3400, (0.45, 0.84, 1.0), size=12.0, size_y=2.8)
    add_area_light(col, 'TopStrip', (0.0, -1.5, 9.5), (0.0, 0.0, 0.5), 1400, (0.90, 0.94, 1.0), size=14.0, size_y=1.6)

    cam_data = bpy.data.cameras.new('ShowcaseCamera')
    cam_obj = bpy.data.objects.new('ShowcaseCamera', cam_data)
    col.objects.link(cam_obj)
    scene.camera = cam_obj
    return col, cam_obj


def main():
    clear_scene()
    scene = bpy.context.scene
    build_materials()

    props_col = get_or_create_collection('Props')

    # Build specs: (builder_fn, showcase_loc, showcase_rot_z_deg, pivot_note)
    specs = [
        # Row 1 (Back row, Y = +3.6) — tall monumental hero industrial pieces
        (lambda: build_containment_pod(props_col, broken=False), (-5.8, 3.6, 0.0), 0, 'floor center-bottom (Z=0), faces -Y'),
        (lambda: build_containment_pod(props_col, broken=True), (-3.2, 3.6, 0.0), 10, 'floor center-bottom (Z=0), faces -Y'),
        (lambda: build_elevator_doors(props_col), (-0.1, 3.6, 0.0), 0, 'floor center-bottom (Z=0), faces -Y'),
        (lambda: build_diesel_generator(props_col), (3.5, 3.6, 0.0), 0, 'floor center-bottom (Z=0), faces -Y'),
        (lambda: build_boiler_tank(props_col), (7.1, 3.6, 0.0), 0, 'floor center-bottom (Z=0), faces -Y'),

        # Row 2 (Mid row, Y = +0.2) — interactive & room centerpieces
        (lambda: build_hiding_locker(props_col), (-5.6, 0.2, 0.0), 14, 'floor center-bottom (Z=0), faces -Y'),
        (lambda: build_server_rack(props_col), (-3.8, 0.2, 0.0), 8, 'floor center-bottom (Z=0), faces -Y'),
        (lambda: build_security_desk(props_col), (-1.1, 0.2, 0.0), 0, 'floor center-bottom (Z=0), operator faces from -Y'),
        (lambda: build_anechoic_dish(props_col), (2.2, 0.2, 0.0), -18, 'floor center-bottom (Z=0), aims -Y'),
        (lambda: build_lab_bench(props_col), (5.2, 0.2, 0.0), -6, 'floor center-bottom (Z=0), faces -Y'),

        # Row 3 (Front row, Y = -2.8) — floor props, wall-mounted props, hero viewmodel & thrown nut
        (lambda: build_supply_crate(props_col), (-4.4, -2.7, 0.0), 16, 'floor center-bottom (Z=0), faces -Y'),
        (lambda: build_steel_barrel(props_col), (-2.9, -2.7, 0.0), 0, 'floor center-bottom (Z=0)'),
        (lambda: build_breaker_box(props_col), (-1.5, -2.8, 0.96), 0, 'wall back mount (Y=0), faces -Y'),
        (lambda: build_emergency_light(props_col), (0.35, -2.8, 0.96), 0, 'wall back mount (Y=0), faces -Y'),
        (lambda: build_thrown_nut(props_col), (1.75, -2.7, 0.72), 0, 'centered at (0,0,0)'),
        (lambda: build_strip_light(props_col), (0, 0, 2.95), 0, 'suspended channel, emits down'),
        (lambda: build_handheld_sonar(props_col), (3.0, -2.7, 0.90), -25, 'FP grip at (0,0,0), emitter faces -Y (Unity +Z)'),
    ]

    print("=" * 90)
    print("ECHO OF FLOOR — EXPORTING 17 INDIVIDUAL PROP FBX FILES")
    print("Axis convention: Blender -Y front -> Unity +Z (transform.forward), Blender +Z -> Unity +Y")
    print("=" * 90)

    built_props = []
    # Build every prop at origin, measure stats, export clean origin-centered FBX!
    for builder_fn, show_loc, show_rot_z, pivot_note in specs:
        root = builder_fn()
        root.location = (0, 0, 0)
        root.rotation_euler = (0, 0, 0)
        bpy.context.view_layer.update()

        tris, size, bmin, bmax, children = compute_stats(root)
        fbx_path = os.path.join(FBX_DIR, f"{root.name}.fbx")
        if not os.environ.get('EOF_FIXTURES_ONLY') or root.name in ('Prop_StripLight', 'Prop_HandheldSonar'):
            export_prop_fbx(root, fbx_path)
        fsize = os.path.getsize(fbx_path)

        print(
            f"[FBX] {root.name:28s} | tris={tris:6d} | size=({size[0]:.2f}x{size[1]:.2f}x{size[2]:.2f}m) | "
            f"bytes={fsize:7d} | children={children} | pivot={pivot_note}",
            flush=True,
        )
        built_props.append((root, show_loc, show_rot_z))

    # Arrange all 17 props in a crisp studio showcase grid for master .blend & showcase render
    pedestal_col = get_or_create_collection('Show_Pedestals')
    for root, show_loc, show_rot_z in built_props:
        root.location = Vector(show_loc)
        root.rotation_euler = (0, 0, math.radians(show_rot_z))
        # Subtle visual studio stands for elevated/tiny front-row props (NOT exported to FBX!)
        if root.name in ('Prop_BreakerBox', 'Prop_EmergencyLight'):
            pm = MeshBuilder(f'Stand_{root.name}')
            h = 1.48 if 'Breaker' in root.name else 1.28
            pm.add_box((0.70 if 'Breaker' in root.name else 0.36, 0.14, h), loc=(show_loc[0], show_loc[1] + 0.07, h * 0.5), mat='Mat_ConcreteBase', bevel=0.01)
            pm.build(pedestal_col, uv_scale=1.0)
        elif root.name in ('Prop_ThrownNut', 'Prop_HandheldSonar'):
            pm = MeshBuilder(f'Pedestal_{root.name}')
            top_z = 0.65 if 'Nut' in root.name else 0.78
            pm.add_cyl(0.24, top_z, loc=(show_loc[0], show_loc[1], top_z * 0.5), segs=24, mat='Mat_DarkIron', bevel=0.008)
            pm.add_torus(0.24, 0.010, major_segs=24, minor_segs=6, loc=(show_loc[0], show_loc[1], top_z), mat='Mat_LED_Cyan')
            pm.build(pedestal_col, uv_scale=1.5)
            # Slightly scale up tiny hero props ONLY in showcase display? No, keep true scale in .blend and frame tightly in hero closeup!

    env_col, cam_obj = build_studio_env(scene)
    configure_render_engine(scene, width=1280, height=720, samples=12)
    scene.cycles.adaptive_threshold = 0.07

    # Save master EchoOfFloor_Props.blend
    bpy.ops.wm.save_as_mainfile(filepath=BLEND_OUT)
    print(f"[BLEND] Saved master file: {BLEND_OUT}", flush=True)

    if os.environ.get("EOF_SKIP_PROOFS"):
        return

    # Render 1: Full 17-prop studio showcase grid
    aim_camera(cam_obj, loc=(0.4, -10.8, 4.9), target=(0.4, 0.6, 1.05), lens=28.0)
    showcase_art = os.path.join(ARTIFACT_DIR, 'props_showcase.png')
    showcase_rnd = os.path.join(RENDERS_DIR, 'props_showcase.png')
    scene.render.filepath = showcase_art
    bpy.ops.render.render(write_still=True)
    import shutil
    shutil.copy2(showcase_art, showcase_rnd)
    print(f"[RENDER] Saved {showcase_art} & {showcase_rnd}", flush=True)

    # Render 2: Dramatic Hero Close-Up stage framing:
    # Prop_ContainmentPod_Broken, Prop_SecurityDesk, Prop_BreakerBox, Prop_HandheldSonar
    # Temporarily reposition those 4 hero props onto a dramatic tight diorama stage
    # (restore positions after render so saved .blend stays in the clean showcase grid)
    by_name = {r.name: (r, loc, rz) for r, loc, rz in built_props}
    saved = {}
    for r, loc, rz in built_props:
        saved[r.name] = (r.location.copy(), r.rotation_euler.copy(), r.scale.copy(), r.hide_render)
        r.hide_render = True
        for ch in gather_hierarchy(r):
            ch.hide_render = True

    for obj in pedestal_col.objects:
        obj.hide_render = True

    hero_names = ['Prop_ContainmentPod_Broken', 'Prop_SecurityDesk', 'Prop_BreakerBox', 'Prop_HandheldSonar']
    for hn in hero_names:
        r = by_name[hn][0]
        for ch in gather_hierarchy(r):
            ch.hide_render = False

    # Dramatic hero quartet arrangement (all 4 props clearly visible, zero overlap!)
    pod = by_name['Prop_ContainmentPod_Broken'][0]
    pod.location = (-1.95, 1.45, 0.0)
    pod.rotation_euler = (0, 0, math.radians(22))

    desk = by_name['Prop_SecurityDesk'][0]
    desk.location = (1.55, 1.35, 0.0)
    desk.rotation_euler = (0, 0, math.radians(-26))

    # Breaker box mounted on a dark concrete backdrop slab (left-center, fully unobstructed!)
    bb = by_name['Prop_BreakerBox'][0]
    bb.location = (-0.32, 0.65, 1.38)
    bb.rotation_euler = (0, 0, math.radians(10))
    hero_wall = MeshBuilder('TempHeroWall')
    hero_wall.add_box((0.96, 0.16, 2.35), loc=(-0.31, 0.74, 1.175), rot=(0, 0, math.radians(10)), mat='Mat_ConcreteBase', bevel=0.01)
    hw_obj = hero_wall.build(env_col, uv_scale=1.0)

    # Handheld sonar prominently framed in lower-right foreground (doesn't cover BreakerBox!)
    sonar = by_name['Prop_HandheldSonar'][0]
    sonar.location = (0.34, -1.72, 1.00)
    sonar.rotation_euler = (math.radians(-6), math.radians(8), math.radians(-52))

    # Dim global studio lights so dramatic hero lighting shines with rich contrast
    studio_dim = []
    for lo in list(env_col.objects):
        if lo.type == 'LIGHT':
            studio_dim.append((lo, lo.data.energy))
            lo.data.energy *= 0.18

    # Dramatic moody teal + amber + crimson horror hero lighting
    h_key = add_area_light(env_col, 'HeroKey', (-2.8, -3.0, 2.6), (-0.2, 0.8, 1.15), 260, (1.0, 0.86, 0.70), size=2.4)
    h_rim = add_area_light(env_col, 'HeroCyanRim', (2.6, -2.4, 2.1), (0.2, -0.6, 1.05), 220, (0.22, 0.88, 1.0), size=2.2)
    h_red = add_area_light(env_col, 'HeroCrimsonBack', (-2.6, 3.4, 2.4), (-1.7, 1.2, 1.3), 480, (1.0, 0.20, 0.14), size=2.0)

    # Dramatic Studio Floor darken for hero closeup mood
    floor_mat = bpy.data.materials.get('Mat_StudioFloor')
    if floor_mat:
        f_bsdf = next(n for n in floor_mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
        _set_input(f_bsdf, ['Roughness'], 0.36)

    aim_camera(cam_obj, loc=(-0.10, -2.65, 1.24), target=(-0.12, 1.15, 1.18), lens=28.0)
    hero_art = os.path.join(ARTIFACT_DIR, 'hero_props_closeup.png')
    hero_rnd = os.path.join(RENDERS_DIR, 'hero_props_closeup.png')
    scene.render.filepath = hero_art
    bpy.ops.render.render(write_still=True)
    shutil.copy2(hero_art, hero_rnd)
    print(f"[RENDER] Saved {hero_art} & {hero_rnd}", flush=True)

    # Clean up temporary hero stage objects & restore grid if anyone opens the .blend
    bpy.data.objects.remove(hw_obj, do_unlink=True)
    for lo in (h_key, h_rim, h_red):
        bpy.data.objects.remove(lo, do_unlink=True)
    for lo, orig_e in studio_dim:
        lo.data.energy = orig_e
    for obj in pedestal_col.objects:
        obj.hide_render = False
    for r, loc, rz in built_props:
        oloc, orot, oscale, ohide = saved[r.name]
        r.location = oloc
        r.rotation_euler = orot
        r.scale = oscale
        for ch in gather_hierarchy(r):
            ch.hide_render = False

    bpy.ops.wm.save_as_mainfile(filepath=BLEND_OUT)
    print("[DONE] All 17 FBX exports, master .blend, and 2 showcase renders completed.", flush=True)


if __name__ == '__main__':
    main()
