"""Generate two-sided wayfinding from the existing B4 room and doorway survey."""
import json
from pathlib import Path
import bpy
from mathutils import Matrix, Vector

PROJECT = Path(__file__).resolve().parent.parent
DATA = json.loads((PROJECT / "Assets/Data/MapLayoutSpec.json").read_text())
LABELS = {
    "LiftLobby": "ГРУЗОВОЙ ЛИФТ", "WestAccessHall": "ЗАПАДНЫЙ ЗАЛ",
    "SecurityCheckpoint": "ПОСТ ОХРАНЫ", "CentralAtrium": "АТРИУМ",
    "MainSpine": "ГЛАВНЫЙ ХОД", "GeneratorRoom": "ГЕНЕРАТОРНАЯ",
    "AnechoicLab": "БЕЗЭХОВАЯ", "ContainmentBay": "ИЗОЛЯТОР",
    "ServerArchive": "СЕРВЕРНАЯ", "FloodedTunnel": "КОЛЛЕКТОР",
    "NorthDeconCorridor": "САНПРОПУСКНИК", "CryoColdStorage": "КРИОБЛОК",
    "AuxiliarySubstation": "ПОДСТАНЦИЯ", "NorthAcousticGallery": "ГАЛЕРЕЯ",
    "WestTransitSpine": "ЗАПАДНЫЙ ХОД", "MedicalInfirmary": "МЕДБЛОК",
    "CrewBarracks": "КАЗАРМА", "WestCargoDock": "ГРУЗОВОЙ ДОК",
    "EastPipeway": "ТРУБОПРОВОД", "DeepFloodedSump": "НАСОСНАЯ",
    "SouthArchiveBunker": "АРХИВ", "SouthEscapeConduit": "ЮЖНЫЙ ХОД",
}


def room_at(point):
    for room in DATA["rooms"]:
        x0, x1, y0, y1 = room["bounds_xy"]
        if x0 < point.x < x1 and y0 < point.y < y1:
            return room
    return None


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    font = bpy.data.fonts.load(str(PROJECT / "Assets/Fonts/AdwaitaMono-Bold.ttf"))
    lamps = [Vector(a["blender_pos"]) for a in DATA["anchors"]
             if a["name"].startswith("Anchor_Prop_EmergencyLight")]
    feeds = {room_at(Vector(a["blender_pos"]))["id"] for a in DATA["anchors"]
             if a["category"] == "breaker"}
    assert len(feeds) == 5
    materials = [bpy.data.materials.new("Way_" + key) for key in ("Enamel", "Letter", "Power", "Index")]
    groups = {}
    labelled = set()
    boards = 0
    for door in DATA["openings"]:
        if door["kind"] != "door":
            continue
        for side in (1, -1):
            pos = Vector(door["center"])
            outward = Vector((side, 0, 0) if door["axis"] == "Y" else (0, side, 0))
            # Short airlocks may separate two rooms. Label the room at the far end.
            room = room_at(pos - outward * 0.6) or room_at(pos - outward * 2.6)
            if not room or room == room_at(pos + outward * 0.6):
                continue
            pos.z = door["z1"] + 0.23
            pos += outward * (DATA["wall_thickness"] / 2 + 0.074)
            right = Vector((-outward.y, outward.x, 0))
            if any(abs((lp - pos).dot(outward)) < 0.16 and abs((lp - pos).dot(right)) < 1.12
                   for lp in lamps):
                continue
            basis = Matrix((right, Vector((0, 0, 1)), outward)).transposed().to_4x4()
            basis.translation = pos
            room_id = room["id"]
            labelled.add(room_id)
            boards += 1
            verts, faces, slots = groups.setdefault(room["sector"], ([], [], []))

            def quad(x, y, w, h, depth, slot):
                start = len(verts)
                verts.extend(basis @ Vector((x + dx*w/2, y + dy*h/2, depth))
                             for dx, dy in ((-1,-1),(1,-1),(1,1),(-1,1)))
                faces.append(tuple(range(start, start+4)))
                slots.append(slot)

            def lettering(text, x, width, size, slot):
                curve = bpy.data.curves.new("Stencil", "FONT")
                curve.body, curve.font, curve.size = text, font, size
                curve.align_x, curve.align_y, curve.resolution_u = 'CENTER', 'CENTER', 2
                obj = bpy.data.objects.new("Lettering", curve)
                bpy.context.collection.objects.link(obj)
                bpy.context.view_layer.update()
                mesh = obj.to_mesh()
                scale = min(1, width / max(0.01, obj.dimensions.x))
                start = len(verts)
                for v in mesh.vertices:
                    verts.append(basis @ Vector((x + v.co.x * scale, v.co.y, 0.007)))
                for poly in mesh.polygons:
                    faces.append(tuple(start + v for v in poly.vertices))
                    slots.append(slot)
                obj.to_mesh_clear()
                bpy.data.objects.remove(obj, do_unlink=True)
                bpy.data.curves.remove(curve)

            accent = 2 if room_id in feeds else 3
            quad(0, 0, 1.78, 0.295, 0, 0)
            quad(-0.865, 0, 0.05, 0.295, 0.004, accent)
            quad(-0.57, 0, 0.009, 0.21, 0.004, 1)
            lettering(room["sector"], -0.709, 0.20, 0.175, accent)
            lettering(LABELS[room_id], 0.155, 1.30, 0.182, 1)
            if room_id in feeds:
                for y in (-0.075, 0, 0.075):
                    quad(0.85, y, 0.038, 0.04, 0.005, 2)

    assert labelled == set(LABELS), set(LABELS) - labelled
    for key, (verts, faces, slots) in groups.items():
        mesh = bpy.data.meshes.new("SignBank_" + key)
        mesh.from_pydata(verts, [], faces)
        for material in materials:
            mesh.materials.append(material)
        mesh.polygons.foreach_set("material_index", slots)
        mesh.update()
        obj = bpy.data.objects.new(mesh.name, mesh)
        bpy.context.collection.objects.link(obj)
    bpy.ops.export_scene.fbx(filepath=str(PROJECT / 'Assets/Models/Map/FloorB4_Signs.fbx'),
                             axis_forward='-Z', axis_up='Y', bake_space_transform=True,
                             apply_scale_options='FBX_SCALE_ALL', bake_anim=False, object_types={'MESH'})
    print(f"[Signs] {boards} boards, {len(labelled)} destinations, {len(groups)} batches")


if __name__ == "__main__":
    build()
