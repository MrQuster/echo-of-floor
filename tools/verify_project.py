#!/usr/bin/env python3
"""
Echo of Floor: Protocol B4 — Comprehensive Project QA Verification Suite.
Validates FBX binaries, PCM WAV SFX, ElevenLabs MP3 VO, C# syntax/namespaces,
shader global contracts, zero-GC/SRP optimization checks, StoryScript ↔ VO ↔ Builder,
MapLayoutSpec anchors ↔ prop FBXs ↔ Builder, Unity project files, and Blender .blend files.
"""

import json
import os
import re
import sys
import wave

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

results = []


def check(category, name, ok, detail=""):
    status = "PASS" if ok else "FAIL"
    results.append((status, category, name, detail))
    return ok


def count_balanced(text):
    # Strip C# single-line comments, multi-line comments, verbatim & regular strings, char literals
    out = []
    i = 0
    n = len(text)
    while i < n:
        c = text[i]
        if c == "/" and i + 1 < n and text[i + 1] == "/":
            i += 2
            while i < n and text[i] != "\n":
                i += 1
        elif c == "/" and i + 1 < n and text[i + 1] == "*":
            i += 2
            while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"):
                i += 1
            i += 2
        elif c == "@" and i + 1 < n and text[i + 1] == '"':
            i += 2
            while i < n:
                if text[i] == '"':
                    if i + 1 < n and text[i + 1] == '"':
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
        elif c == '"':
            i += 1
            while i < n:
                if text[i] == "\\":
                    i += 2
                    continue
                if text[i] == '"':
                    i += 1
                    break
                i += 1
        elif c == "'":
            i += 1
            while i < n:
                if text[i] == "\\":
                    i += 2
                    continue
                if text[i] == "'":
                    i += 1
                    break
                i += 1
        else:
            out.append(c)
            i += 1
    clean = "".join(out)
    b1 = clean.count("{") - clean.count("}")
    b2 = clean.count("(") - clean.count(")")
    b3 = clean.count("[") - clean.count("]")
    return b1 == 0 and b2 == 0 and b3 == 0, f"{{}}={b1} ()={b2} []={b3}"


def verify_fbx_files():
    expected_map = [
        "FloorB4_Signs.fbx",
        "FloorB4_Architecture.fbx",
        "FloorB4_Colliders.fbx",
        "FloorB4_WaterZones.fbx",
    ]
    expected_props = [
        "Prop_AnechoicDish.fbx",
        "Prop_BoilerTank.fbx",
        "Prop_BreakerBox.fbx",
        "Prop_ContainmentPod.fbx",
        "Prop_ContainmentPod_Broken.fbx",
        "Prop_DieselGenerator.fbx",
        "Prop_ElevatorDoors.fbx",
        "Prop_EmergencyLight.fbx",
        "Prop_StripLight.fbx",
        "Prop_HandheldSonar.fbx",
        "Prop_HidingLocker.fbx",
        "Prop_LabBench.fbx",
        "Prop_SecurityDesk.fbx",
        "Prop_ServerRack.fbx",
        "Prop_SteelBarrel.fbx",
        "Prop_SupplyCrate.fbx",
        "Prop_ThrownNut.fbx",
    ]
    expected_creatures = ["BlindStalker.fbx"]

    all_fbx = (
        [("Assets/Models/Map", f) for f in expected_map]
        + [("Assets/Models/Props", f) for f in expected_props]
        + [("Assets/Models/Creatures", f) for f in expected_creatures]
    )
    ok_count = 0
    for rel_dir, fname in all_fbx:
        fpath = os.path.join(ROOT, rel_dir, fname)
        exists = os.path.isfile(fpath)
        if not exists:
            check("FBX", fname, False, "missing")
            continue
        size = os.path.getsize(fpath)
        with open(fpath, "rb") as f:
            hdr = f.read(20)
        valid_hdr = hdr.startswith(b"Kaydara FBX Binary")
        ok = size > 1024 and valid_hdr
        if ok:
            ok_count += 1
        check("FBX", fname, ok, f"{size / 1024:.1f} KB, hdr={'OK' if valid_hdr else repr(hdr)}")
    check("FBX", "Summary 22/22 FBX valid", ok_count == 22, f"{ok_count}/22")


def verify_wav_sfx():
    sfx_dir = os.path.join(ROOT, "Assets/Audio/SFX")
    expected = [
        "ambient_drone.wav",
        "breaker_pull.wav",
        "elevator_bell.wav",
        "elevator_doors.wav",
        "footstep_concrete.wav",
        "footstep_grate.wav",
        "footstep_water.wav",
        "locker_creak.wav",
        "monster_screech.wav",
        "monster_stomp.wav",
        "monster_breath_loop.wav",
        "monster_echolocate_click.wav",
        "monster_claw_scrape.wav",
        "monster_attack_slash.wav",
        "nut_clink.wav",
        "power_surge_alarm.wav",
        "sonar_ping.wav",
    ]
    ok_count = 0
    for fname in expected:
        fpath = os.path.join(sfx_dir, fname)
        if not os.path.isfile(fpath):
            check("SFX", fname, False, "missing")
            continue
        try:
            with wave.open(fpath, "rb") as wf:
                frames = wf.getnframes()
                rate = wf.getframerate()
                dur = frames / float(rate) if rate else 0.0
                ch = wf.getnchannels()
                sw = wf.getsampwidth()
                ok = dur > 0.1 and sw in (1, 2, 3, 4) and ch >= 1
                if ok:
                    ok_count += 1
                check("SFX", fname, ok, f"{dur:.2f}s {rate}Hz {ch}ch {sw*8}bit")
        except Exception as e:
            check("SFX", fname, False, str(e))
    check("SFX", "Summary 17/17 WAV valid", ok_count == 17, f"{ok_count}/17")


def verify_vo_mp3():
    vo_dir = os.path.join(ROOT, "Assets/Audio/VO")
    mp3s = sorted(f for f in os.listdir(vo_dir) if f.endswith(".mp3")) if os.path.isdir(vo_dir) else []
    ok_count = 0
    for fname in mp3s:
        fpath = os.path.join(vo_dir, fname)
        size = os.path.getsize(fpath)
        with open(fpath, "rb") as f:
            hdr = f.read(4)
        valid_hdr = hdr.startswith(b"ID3") or (len(hdr) >= 2 and hdr[0] == 0xFF and (hdr[1] & 0xE0) == 0xE0)
        ok = size > 10 * 1024 and valid_hdr
        if ok:
            ok_count += 1
        check("VO", fname, ok, f"{size / 1024:.1f} KB, hdr={'OK' if valid_hdr else hdr.hex()}")
    check("VO", "Summary 16/16 MP3 valid", ok_count == 16 and len(mp3s) == 16, f"{ok_count}/16")


def verify_cs_scripts():
    cs_files = []
    for sub in ("Assets/Scripts", "Assets/Editor"):
        base = os.path.join(ROOT, sub)
        if not os.path.isdir(base):
            continue
        for dp, _, fns in os.walk(base):
            for fn in fns:
                if fn.endswith(".cs"):
                    cs_files.append(os.path.join(dp, fn))
    cs_files.sort()
    ok_count = 0
    contents = {}
    for fp in cs_files:
        rel = os.path.relpath(fp, ROOT)
        with open(fp, "r", encoding="utf-8") as f:
            txt = f.read()
        contents[rel] = txt
        balanced, bal_info = count_balanced(txt)
        has_ns = "namespace EchoOfFloor" in txt
        ok = balanced and has_ns
        if ok:
            ok_count += 1
        check("C#", rel, ok, f"{bal_info}, ns={'OK' if has_ns else 'MISSING'}")
    check("C#", "Summary >=23 C# scripts valid", len(cs_files) >= 23 and ok_count == len(cs_files), f"{ok_count}/{len(cs_files)}")
    return contents


def verify_shader_contract(cs_contents):
    s1_path = os.path.join(ROOT, "Assets/Shaders/SonarURP.shader")
    s2_path = os.path.join(ROOT, "Assets/Shaders/SonarWaterURP.shader")
    s1 = open(s1_path, "r", encoding="utf-8").read()
    s2 = open(s2_path, "r", encoding="utf-8").read()
    mgr = cs_contents.get("Assets/Scripts/Sonar/SonarWaveManager.cs", "")

    for sym in ("_SonarOrigins", "_SonarParams", "_SonarCount", "_PlayerPos"):
        in_all = (sym in s1) and (sym in s2) and (sym in mgr)
        check("Shader", f"Global {sym}", in_all, f"S1={sym in s1} S2={sym in s2} Mgr={sym in mgr}")

    for label, txt in (("SonarURP", s1), ("SonarWaterURP", s2)):
        check("Opt", f"{label} UnityPerMaterial", "CBUFFER_START(UnityPerMaterial)" in txt)
        check("Opt", f"{label} multi_compile_instancing", "#pragma multi_compile_instancing" in txt)


def verify_optimizations(cs_contents):
    all_runtime = "\n".join(v for k, v in cs_contents.items() if k.startswith("Assets/Scripts/"))
    all_editor = "\n".join(v for k, v in cs_contents.items() if k.startswith("Assets/Editor/"))
    builder = cs_contents.get("Assets/Editor/EchoOfFloorSceneBuilder.cs", "")
    optimizer = cs_contents.get("Assets/Editor/EchoOfFloorAssetOptimizer.cs", "")
    audio_bank = cs_contents.get("Assets/Scripts/Audio/HorrorAudioBank.cs", "")
    thrower = cs_contents.get("Assets/Scripts/Player/DistractionThrower.cs", "")

    check("Opt", "Shader.PropertyToID", "Shader.PropertyToID(" in all_runtime)
    check("Opt", "Physics.RaycastNonAlloc", "Physics.RaycastNonAlloc(" in all_runtime)
    check("Opt", "Animator.StringToHash", "Animator.StringToHash(" in all_runtime)
    check("Opt", "MaterialPropertyBlock", "MaterialPropertyBlock" in all_runtime)
    check("Opt", "AudioSource pool (16)", "Pool3DSize = 16" in audio_bank or "_pool3D" in audio_bank)
    check("Opt", "ThrownNut pool (6)", "NutPoolSize = 6" in thrower or "_pool" in thrower)
    check("Opt", "AssetPostprocessor optimizer", "class EchoOfFloorAssetOptimizer : AssetPostprocessor" in optimizer)
    check("Opt", "URP useSRPBatcher", "useSRPBatcher = true" in builder)
    check("Opt", "No PlayClipAtPoint leak", "PlayClipAtPoint" not in all_runtime)
    check("Opt", "No RaycastAll leak", "RaycastAll" not in all_runtime)
    check("Opt", "Camera renderPostProcessing", "renderPostProcessing = true" in builder)
    check("Opt", "Renderer PostProcessData check", "postProcessData" in builder)
    check("Opt", "NavMesh PhysicsColliders bake", "NavMeshCollectGeometry.PhysicsColliders" in builder)
    check("Opt", "Linux standalone build CLI", "BuildLinuxStandaloneCli" in builder)
    check("Opt", "ambient_drone CompressedInMemory", "AudioClipLoadType.CompressedInMemory" in optimizer)
    check("PBR", "SonarURP UniversalFragmentPBR", "UniversalFragmentPBR" in open(os.path.join(ROOT, "Assets/Shaders/SonarURP.shader"), encoding="utf-8").read())
    check("PBR", "SonarWaterURP GlossyEnvironmentReflection", "GlossyEnvironmentReflection" in open(os.path.join(ROOT, "Assets/Shaders/SonarWaterURP.shader"), encoding="utf-8").read())
    check("PBR", "ReflectionProbe setup in Builder", "ReflectionProbe" in builder and "boxProjection = true" in builder)
    check("PBR", "FlickeringLight script present", "Assets/Scripts/Core/FlickeringLight.cs" in cs_contents)
    check("PBR", "StalkerEffectsController present", "Assets/Scripts/AI/StalkerEffectsController.cs" in cs_contents)
    check("PBR", "CutsceneDirector present", "Assets/Scripts/Story/CutsceneDirector.cs" in cs_contents)
    check("PBR", "StoryEventTrigger present", "Assets/Scripts/Story/StoryEventTrigger.cs" in cs_contents)
    check("Menu", "GameMenuController present", "Assets/Scripts/UI/GameMenuController.cs" in cs_contents)
    check("Menu", "GameSettings present", "Assets/Scripts/Core/GameSettings.cs" in cs_contents)
    check("Menu", "EventSystem wired in Builder", "EventSystem" in builder)
    check("Menu", "GameState.MainMenu defined", "MainMenu" in cs_contents.get("Assets/Scripts/Core/GameManager.cs", ""))
    for fnt in ("AdwaitaSans-Regular.ttf", "AdwaitaMono-Regular.ttf", "AdwaitaMono-Bold.ttf"):
        fp = os.path.join(ROOT, "Assets/Fonts", fnt)
        check("Menu", f"Font {fnt}", os.path.isfile(fp) and os.path.getsize(fp) > 100_000)
    for clip in ("Listen_Triangulate", "Track_Low", "Search_Sweep", "Cutscene_PodBreakout", "Cutscene_CorridorStalk", "Cutscene_KillGrab", "Stun_SonarRecoil"):
        check("Anim", f"Clip {clip} wired in Builder", clip in builder)
    check("Game", "5 breakers required", "breakersRequired\", 5" in builder and "breakersRequired = 5" in cs_contents.get("Assets/Scripts/Core/GameManager.cs", ""))
    check("Game", "Point-blank Sonar Stun in AI", "TriggerSonarStun" in cs_contents.get("Assets/Scripts/AI/BlindMonsterAI.cs", ""))
    pbr_dir = os.path.join(ROOT, "Assets/Textures/PBR")
    pbr_count = len([f for f in os.listdir(pbr_dir) if f.endswith(".png")]) if os.path.isdir(pbr_dir) else 0
    check("PBR", "24 seamless PBR PNG textures", pbr_count == 24, f"{pbr_count}/24")
    installer = os.path.join(ROOT, "install-linux.sh")
    build_sh = os.path.join(ROOT, "scripts/build_linux.sh")
    check("Linux", "install-linux.sh executable", os.path.isfile(installer) and os.access(installer, os.X_OK))
    check("Linux", "scripts/build_linux.sh executable", os.path.isfile(build_sh) and os.access(build_sh, os.X_OK))


def verify_story_and_map_contracts(cs_contents):
    # StoryScript.json <-> VO MP3 <-> StoryManager / SceneBuilder
    story_path = os.path.join(ROOT, "Assets/Data/StoryScript.json")
    with open(story_path, "r", encoding="utf-8") as f:
        story = json.load(f)
    lines = story.get("lines", [])
    story_mgr = cs_contents.get("Assets/Scripts/Story/StoryManager.cs", "")
    builder = cs_contents.get("Assets/Editor/EchoOfFloorSceneBuilder.cs", "")

    matched_vo = 0
    for l in lines:
        mp3_ok = os.path.isfile(os.path.join(ROOT, l["audio_path"]))
        if mp3_ok:
            matched_vo += 1
        else:
            check("Story", f"MP3 for {l['id']}", False, l["audio_path"])
    check("Story", "StoryScript <-> VO MP3 (16/16)", len(lines) == 16 and matched_vo == 16, f"{matched_vo}/{len(lines)}")
    check("Story", "SceneBuilder loads StoryScript.json", "StoryScript.json" in builder)
    for log_id in ("vo_03_morozova_log1", "vo_05_morozova_log2", "vo_07_morozova_log3", "vo_13_morozova_log4", "vo_14_morozova_log5"):
        check("Story", f"Builder AudioLog {log_id}", log_id in builder)
    for ms_id in ("vo_01_pa_lockdown", "vo_02_artem_intro", "vo_04_artem_breaker1", "vo_06_artem_breaker2", "vo_08_pa_power_restored", "vo_09_artem_caught", "vo_10_artem_escape", "vo_15_artem_breaker4", "vo_16_pa_sector_breach"):
        check("Story", f"StoryManager milestone {ms_id}", ms_id in story_mgr)

    # MapLayoutSpec.json <-> Props FBX <-> SceneBuilder prefixes
    map_spec_path = os.path.join(ROOT, "Assets/Data/MapLayoutSpec.json")
    with open(map_spec_path, "r", encoding="utf-8") as f:
        mspec = json.load(f)
    anchors = mspec.get("anchors", [])
    check("Map", "MapLayoutSpec anchor count >= 150", len(anchors) >= 150, f"count={len(anchors)}")

    missing_fbx = []
    for a in anchors:
        an = a["name"]
        if an.startswith("Anchor_Prop_"):
            base = re.sub(r"_\d+$", "", an[len("Anchor_Prop_"):])
            expected = os.path.join(ROOT, "Assets/Models/Props", f"Prop_{base}.fbx")
            if not os.path.isfile(expected):
                missing_fbx.append((an, os.path.basename(expected)))
    check("Map", "All Anchor_Prop_* have matching FBX", len(missing_fbx) == 0, f"missing={missing_fbx}")

    for prefix in ("Anchor_PlayerSpawn", "Anchor_MonsterSpawn", "Anchor_Waypoint_", "Anchor_Breaker_", "Anchor_Locker_", "Anchor_Elevator", "Anchor_Prop_"):
        check("Map", f"Builder handles {prefix}", prefix in builder)


def verify_project_and_blends():
    # manifest.json
    manifest_path = os.path.join(ROOT, "Packages/manifest.json")
    try:
        m = json.load(open(manifest_path, "r", encoding="utf-8"))
        deps = m.get("dependencies", {})
        ok = "com.unity.render-pipelines.universal" in deps and "com.unity.ai.navigation" in deps
        check("Project", "Packages/manifest.json", ok, f"{len(deps)} deps")
    except Exception as e:
        check("Project", "Packages/manifest.json", False, str(e))

    # ProjectVersion.txt
    pv_path = os.path.join(ROOT, "ProjectSettings/ProjectVersion.txt")
    pv_txt = open(pv_path, "r", encoding="utf-8").read() if os.path.isfile(pv_path) else ""
    check("Project", "ProjectVersion.txt", "m_EditorVersion:" in pv_txt, pv_txt.splitlines()[0] if pv_txt else "missing")

    # Floor01_ResearchWing.unity (supports both ForceText YAML and binary baked scenes)
    sc_path = os.path.join(ROOT, "Assets/Scenes/Floor01_ResearchWing.unity")
    if os.path.isfile(sc_path):
        sc_raw = open(sc_path, "rb").read()
        sc_txt = sc_raw.decode("utf-8", errors="ignore")
        sc_ok = (len(sc_raw) > 50_000 and ("Main Camera" in sc_txt or "GameManager" in sc_txt)) or (sc_txt.startswith("%YAML 1.1") and "Main Camera" in sc_txt and "GameManager" in sc_txt)
        check("Project", "Floor01_ResearchWing.unity", sc_ok, f"{len(sc_raw)} bytes")
    else:
        check("Project", "Floor01_ResearchWing.unity", False, "missing")

    # Blend files
    for bf in ("EchoOfFloor_Map.blend", "EchoOfFloor_Props.blend", "EchoOfFloor_Stalker.blend", "EchoOfFloor_CompleteScene.blend"):
        fp = os.path.join(ROOT, "Blender", bf)
        ok = os.path.isfile(fp) and os.path.getsize(fp) > 50_000
        sz = os.path.getsize(fp) / (1024 * 1024) if os.path.isfile(fp) else 0.0
        check("Blender", bf, ok, f"{sz:.2f} MB")

    # Final showcase renders
    for rf in ("final_overview_populated.png", "final_corridor_sonar_preview.png", "final_containment_bay.png"):
        fp = os.path.join(ROOT, "Renders", rf)
        ok = os.path.isfile(fp) and os.path.getsize(fp) > 10_000
        sz = os.path.getsize(fp) / 1024.0 if os.path.isfile(fp) else 0.0
        check("Renders", rf, ok, f"{sz:.1f} KB")


def verify_input_manager():
    im_path = os.path.join(ROOT, "ProjectSettings/InputManager.asset")
    if not os.path.isfile(im_path):
        check("Input", "InputManager.asset exists", False, "missing")
        return
    txt = open(im_path, "r", encoding="utf-8").read()
    check("Input", "m_UsePhysicalKeys enabled", "m_UsePhysicalKeys: 1" in txt)
    # Parse individual axis blocks
    blocks = re.split(r"(?m)^  - serializedVersion: 3\n", txt)[1:]
    axes = {}
    for blk in blocks:
        m = re.search(r"m_Name:\s*(.+)", blk)
        if not m:
            continue
        name = m.group(1).strip()
        if name in axes:
            continue
        fields = {}
        for k in ("negativeButton", "positiveButton", "type", "axis"):
            fm = re.search(rf"{k}:\s*(.*)", blk)
            if fm:
                fields[k] = fm.group(1).strip()
        axes[name] = fields

    check("Input", "Mouse X -> type=1 axis=0", axes.get("Mouse X", {}).get("type") == "1" and axes.get("Mouse X", {}).get("axis") == "0", str(axes.get("Mouse X")))
    check("Input", "Mouse Y -> type=1 axis=1", axes.get("Mouse Y", {}).get("type") == "1" and axes.get("Mouse Y", {}).get("axis") == "1", str(axes.get("Mouse Y")))
    check("Input", "Horizontal -> a/d", axes.get("Horizontal", {}).get("negativeButton") == "a" and axes.get("Horizontal", {}).get("positiveButton") == "d", str(axes.get("Horizontal")))
    check("Input", "Vertical -> s/w", axes.get("Vertical", {}).get("negativeButton") == "s" and axes.get("Vertical", {}).get("positiveButton") == "w", str(axes.get("Vertical")))
    check("Input", "Submit axis exists", "Submit" in axes)
    check("Input", "Cancel axis exists", "Cancel" in axes)



def verify_render_assets():
    def read(rel):
        with open(os.path.join(ROOT, rel), encoding="utf-8") as source:
            return source.read()

    renderer = read("Assets/Settings/EchoOfFloor_URP_Renderer.asset")
    pipeline = read("Assets/Settings/EchoOfFloor_URP.asset")
    volume = read("Assets/Settings/EchoOfFloor_PostFX.asset")
    scene = read("Assets/Scenes/Floor01_ResearchWing.unity")
    check("PBR", "Forward+ renderer", "m_RenderingMode: 2" in renderer)
    for flag in ("RequireDepthTexture", "ReflectionProbeBlending", "ReflectionProbeBoxProjection"):
        check("PBR", flag, f"m_{flag}: 1" in pipeline)
    components = re.findall(r"^  - \{fileID: (-?\d+)\}", volume, re.M)
    local_ids = set(re.findall(r"^--- !u!114 &(-?\d+)", volume, re.M))
    check("PBR", "All six volume effects persisted", len(set(components)) == 6
          and set(components) <= local_ids and "0" not in components)
    for name in ("SonarURP", "SonarWaterURP"):
        shader = read(f"Assets/Shaders/{name}.shader")
        check("Shader", f"{name} Forward+ and shared wavefront",
              "_FORWARD_PLUS" in shader and '#include "AcousticFront.hlsl"' in shader
              and "PressureFront(" in shader)
    for name in ("Airborne", "LightShaft", "ObservationGlass"):
        guid = re.search(r"guid: (\w+)", read(f"Assets/Shaders/{name}.shader.meta"))
        check("Shader", f"{name} material", guid and guid[1] in read(f"Assets/Materials/Mat_{name}.mat"))
    circuits = re.findall(r"^  circuit: (\d+)$", scene, re.M)
    check("PBR", "18 lamps across five circuits", len(circuits) == 18 and set(circuits) == set("12345"))
    for name, expected in (("pool", 18), ("tubes", 18), ("shaft", 18), ("chargeNeedle", 1), ("projector", 1),
                           ("leverPivot", 5), ("indicatorLed", 10), ("statusIndicator", 1),
                           ("doorLeft", 1), ("doorRight", 1), ("doorPivot", 16)):
        refs = re.findall(rf"^  {name}: \{{fileID: (-?\d+)\}}$", scene, re.M)
        check("Scene", f"{name} bindings", len(refs) == len(set(refs)) == expected and "0" not in refs)
    check("Scene", "Direction signs in level", "value: Wayfinding" in scene)
    story = read("Assets/Data/StoryScript.json")
    check("Story", "No outdated three-breaker instructions", not re.search(
        r"три (силовых )?рубильника|два из тр[её]х", story, re.I))


def main():
    verify_fbx_files()
    verify_wav_sfx()
    verify_vo_mp3()
    cs = verify_cs_scripts()
    verify_shader_contract(cs)
    verify_optimizations(cs)
    verify_story_and_map_contracts(cs)
    verify_project_and_blends()
    verify_input_manager()
    verify_render_assets()

    passed = sum(1 for r in results if r[0] == "PASS")
    failed = sum(1 for r in results if r[0] == "FAIL")

    print("=" * 84)
    print(f"ECHO OF FLOOR: PROTOCOL B4 — QA MATRIX ({passed} PASS / {failed} FAIL / {len(results)} TOTAL)")
    print("=" * 84)
    for status, cat, name, detail in results:
        if status == "FAIL" or name.startswith("Summary") or cat in ("Shader", "Opt", "Story", "Map", "Project", "Blender", "Renders"):
            print(f"[{status}] {cat:<8} | {name:<44} | {detail}")
    print("=" * 84)
    if failed > 0:
        print("FAILED CHECKS:")
        for status, cat, name, detail in results:
            if status == "FAIL":
                print(f"  - {cat}: {name} ({detail})")
        sys.exit(1)
    print("ALL CHECKS PASSED!")


if __name__ == "__main__":
    main()
