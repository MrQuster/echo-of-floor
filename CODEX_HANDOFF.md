# CODEX_HANDOFF.md — Full Session Summary

Snapshot of everything built, fixed, verified, and released in **«Эхо Этажа: Протокол B4»** (`/home/honey/EchoOfFloor`) up to **`v2.2.0`**. Read [AGENTS.md](AGENTS.md) for permanent architecture rules and build/test commands.

## Chronological Releases & Commits (`origin/main`)

| Version / Commit | Summary |
|---|---|
| `v1.0.0` (`535f4ab`) | Initial full game: 9-room Floor B4 (`44×36m`, 78 anchors), 16 beveled props, 57-bone 7-anim `BlindStalker`, 24 seamless 512×512 PBR textures, URP 14 `SonarURP` & `SonarWaterURP` shaders, 17 WAV SFX, 10 ElevenLabs `eleven_v4` Russian VO MP3s, zero-GC pools, Linux `x86_64` build + 1-command GitHub Releases installer (`install-linux.sh`). |
| `v2.0.0` (`1944848`) | **3× map expansion** (`78×62m`, `4,836 m²`, **22/22 connected rooms**, 73 unobstructed doorways, **205 anchors**, 176,536 tris), **11 BlindStalker animations @ 30fps** (added `Cutscene_PodBreakout`, `Cutscene_CorridorStalk`, `Cutscene_KillGrab`, `Stun_SonarRecoil`), **+6 ElevenLabs VO lines** (16/16 total), **5 real-time story cutscenes** (`CutsceneDirector.cs` + `StoryEventTrigger.cs`), **Point-Blank Sonar Stun** (`≤ 5.2m`), 5 breakers, 5 AudioLogs, 9 `ReflectionProbe`s, 7 `AudioReverbZone`s. Fixed silent `NavMeshData` loss by persisting `Assets/Scenes/Floor01_ResearchWing_NavMesh.asset` (`3,852` verts / `1,742` tris) and deferring `NavMeshAgent.enabled = true` to `BlindMonsterAI.Start()`. |
| `v2.1.0` (`a71290b`) | **Zero-slop brutalist industrial horror menu** (`GameMenuController.cs` + `GameSettings.cs`): live 3D `MenuCamera` in 44m North Decon Corridor with distant `BlindStalker` & soft periodic sonar pulse, bundled Cyrillic fonts (`AdwaitaSans-Regular`, `AdwaitaMono-Regular`, `AdwaitaMono-Bold`), `256×1` carbon scrim, `1px` rules, `#C9382E` hairline marker, `PlayerPrefs` Settings (`Sens`, `Volume`, `FOV`, `Fullscreen`), Controls ledger, unified Pause / Caught / Victory overlays, full keyboard + mouse navigation. |
| `v2.1.1` (`140a69a`) | **Controls overhaul:** Fixed shifted axes in `ProjectSettings/InputManager.asset` (`Mouse X` was reading vertical `axis: 1`, `Mouse Y` was bound to `Enter`, `Jump` was bound to `Mouse X`, `Mouse ScrollWheel` to `Esc`, `Submit`/`Cancel` missing). Preserved `m_UsePhysicalKeys: 1`. Polished `PlayerController.cs` (accel/decel, speeds `3.8/2.0/6.2`, Linux cursor warp-spike guard, LMB cursor re-lock, `Ctrl` hold / `C` toggle crouch, `±42°` locker peek clamp, sprint FOV kick `+4°`, `SyncPitchFromCamera`), `PlayerInteractor.cs` (`3.0m` + `SphereCast` fallback), `SonarWaveManager.cs` (`0.25s` post-menu LMB guard), `GameSettings.cs` (`InvertY` toggle), `CharacterController.radius = 0.34f`, and added `InputManager.asset` regression checks in `verify_project.py`. |
| `v2.2.0` | «Свет и эхо» adds 18 reactive fixtures, 117 signs, a moving sonar gauge, two new Stalker clips, linear HDR Forward+ rendering and scene exposure (`eof_exposure`). Three existing recordings were trimmed to remove old objective counts. |

## Verification for `v2.2.0`

- Unity 2022.3.40f1 built Linux x86_64 with 205 anchors, 13/13 animation clips and 16/16 voice clips. The persisted NavMesh has 3,962 vertices and 1,794 triangles.
- `tools/verify_project.py` passed 203 checks. `EchoOfFloor.Editor.FloorPlayCheck.Run` passed 37 assertions, including complete routes to all five switches and five recorders, line of sight, power sequencing, the lift threshold and victory. Run in batch mode without `-quit`. This isolates evacuation from combat by disabling the stalker after the stun check.
- The headless player logged a valid spawn and all 28 waypoints. Vulkan screenshots from the Linux build are in `Renders/menu_linux.png` and `Renders/sonar_linux.png`. The separate `Renders/stalker_motion.mp4` is a Blender rig preview.
- Build signs with `Blender/build_wayfinding.py` after changing the map. `Assets/Data/StripLayout.json` feeds both Unity and the Blender showcase. Keep the six post-processing components embedded in the profile.
- [Linux release](https://github.com/MrQuster/echo-of-floor/releases/tag/v2.2.0) archive SHA-256 `bfe1931e7404488812a36d26a5c889e1915eb6f1e5606b8d6ecd7220263c68a9`.

## Previous verification (at `140a69a` / `v2.1.1`)
- **GitHub release:** https://github.com/MrQuster/echo-of-floor/releases/tag/v2.1.1 (`EchoOfFloor-Linux-x86_64.tar.gz`, 48 MB, `--latest`).
- **Local installed binary:** `/home/honey/Games/EchoOfFloor/Build/Linux/EchoOfFloor.x86_64` (`INSTALLED_PLAYER_ALL_LIBS_OK`).
- **QA suite:** `python3 /home/honey/EchoOfFloor/tools/verify_project.py` → **`172 PASS / 0 FAIL / 172 TOTAL`**.
- **Unity build log:** 205 anchors, 11/11 clips, 16/16 VO MP3s, 34 bulkhead lights (5 soft-shadowed) + 8 hero lights + 9 `ReflectionProbe`s, `NavMesh`: 3,852 verts / 1,742 tris, **0** compile errors, **0** shader errors, `BuildResult: Succeeded`.
- **Headless runtime smoke test:**
  - `[EchoOfFloor] MainMenu initialized (state=MainMenu, live3D=True)`
  - `[EchoOfFloor] BlindStalker NavMesh verified at spawn: valid=True, waypoints=28`
  - **0** exceptions, **0** NavMesh errors, **0** crashes.

## Known Minor / Optional Future Polish
- In `Renders/final_containment_bay.png` (Blender showcase render only), the blown-off door slab of `Prop_ContainmentPod_Broken` floats slightly near the pod; gameplay geometry & colliders are unaffected.
- Potential next features if the user asks: pause-menu keybind remapping, additional Monster AI sound behaviors / vent shafts, audio/volume mixer groups (SFX vs VO vs Ambience), or a Windows `x86_64` build target.
