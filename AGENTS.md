# AGENTS.md — Echo of Floor: Protocol B4 («Эхо Этажа: Протокол B4»)

Instructions automatically loaded by **Codex** when working in `/home/honey/EchoOfFloor`.

## Project Identity
- **Game:** **«Эхо Этажа: Протокол B4» (Echo of Floor)** — first-person Unity URP acoustic-sonar horror game.
- **Engine:** Unity `2022.3.40f1` (URP 14, Linux `x86_64` standalone) + Blender `5.3.1` headless procedural assets.
- **GitHub Repo:** `https://github.com/MrQuster/echo-of-floor` (branch `main`, latest release **`v2.1.1`**).
- **Local installed copy:** `/home/honey/Games/EchoOfFloor/Build/Linux/EchoOfFloor.x86_64` (launcher: `~/.local/bin/echo-of-floor`, desktop entry: `~/.local/share/applications/echo-of-floor.desktop`).
- **One-command Linux installer (zero Unity required):**
  ```bash
  curl -fsSL https://raw.githubusercontent.com/MrQuster/echo-of-floor/main/install-linux.sh | bash
  ```

## User Preferences & Quality Bar
- **Language:** Reply concisely in **Russian**.
- **UI aesthetic:** **Zero AI slop** — stark brutalist industrial horror (carbon horizontal scrim, `1px` rules, crisp bundled Cyrillic fonts `AdwaitaSans` + `AdwaitaMono`, oxidized red `#C9382E` hairline active marker, **no** neon cards, **no** rounded modal boxes, **no** glassmorphism).
- **Verification before claiming done:** Always inspect real command outputs (`verify_project.py`, `build_linux.log`, `/tmp/player_smoke.log`), never skip checks, and when shipping a release update both GitHub Releases (`--latest`) and the local install via `install-linux.sh`.
- **Disk space:** `/dev/sda2` (~116 GB) stays tight (~12 GB free). Always delete `/tmp/*.tar.gz` and `/tmp/player_smoke.log` after uploading.

## Exact Build, Test & Release Commands

### 1. QA Suite (`172/172 PASS` baseline)
```bash
python3 /home/honey/EchoOfFloor/tools/verify_project.py
```

### 2. Unity Linux Standalone Build (Arch Linux `libxml2.so.2` fix — NO sudo needed)
Arch rolling ships `libxml2.so.16`, while Unity `2022.3.40f1` requires `libxml2.so.2`. Reuse the Android NDK copy via `LD_LIBRARY_PATH`:
```bash
LD_LIBRARY_PATH="/home/honey/Android/Sdk/ndk/27.2.12479018/toolchains/llvm/prebuilt/linux-x86_64/lib:${LD_LIBRARY_PATH:-}" \
UNITY_BIN=/home/honey/Unity/Hub/Editor/2022.3.40f1/Editor/Unity \
/home/honey/EchoOfFloor/scripts/build_linux.sh
```
Check log:
```bash
grep -E "\[EchoOfFloor\]|BuildResult|Shader error|error CS|Exception" /home/honey/EchoOfFloor/build_linux.log | tail -n 30
```

### 3. Live Headless Smoke Test (mandatory before every release)
```bash
rm -f /tmp/player_smoke.log
timeout 8s /home/honey/EchoOfFloor/Build/Linux/EchoOfFloor.x86_64 -batchmode -nographics -logFile /tmp/player_smoke.log || true
grep -iE "exception|crash|segfault|abort|missing|error|fail|navmesh|agent|echooffloor" /tmp/player_smoke.log \
  | grep -v "not supported on this GPU" | grep -v "Unsupported" | grep -v "only_renderers" | grep -v "Fallback"
```
Expected clean markers:
- `[EchoOfFloor] MainMenu initialized (state=MainMenu, live3D=True)`
- `[EchoOfFloor] BlindStalker NavMesh verified at spawn: valid=True, waypoints=28`
- ZERO exceptions, ZERO `Failed to create agent`.

### 4. Blender 5.3.1 Headless Rebuilds
No live Blender MCP GUI runs — execute scripts directly:
```bash
/usr/bin/blender --background --python /home/honey/EchoOfFloor/Blender/build_map.py
/usr/bin/blender --background --python /home/honey/EchoOfFloor/Blender/build_props.py
/usr/bin/blender --background --python /home/honey/EchoOfFloor/Blender/build_monster.py
/usr/bin/blender --background --python /home/honey/EchoOfFloor/Blender/assemble_showcase.py
```

### 5. Package & Publish GitHub Release
Always exclude `./EchoOfFloor_BurstDebugInformation_DoNotShip` and pass release notes via `--notes-file` (never double-quoted inline backticks!).
```bash
tar -czf /tmp/EchoOfFloor-Linux-x86_64.tar.gz -C /home/honey/EchoOfFloor/Build/Linux --exclude='./EchoOfFloor_BurstDebugInformation_DoNotShip' .
gh release create vX.Y.Z /tmp/EchoOfFloor-Linux-x86_64.tar.gz \
  --repo MrQuster/echo-of-floor \
  --title "Echo of Floor: Protocol B4 vX.Y.Z (Linux x86_64)" \
  --latest \
  --notes-file /tmp/release_notes.md
curl -fsSL https://raw.githubusercontent.com/MrQuster/echo-of-floor/main/install-linux.sh | bash
rm -f /tmp/EchoOfFloor-Linux-x86_64.tar.gz /tmp/release_notes.md /tmp/player_smoke.log
```

## Architecture Map

### C# Scripts (26 total — `namespace EchoOfFloor` / `EchoOfFloor.Editor`)
- **Core:**
  - `Assets/Scripts/Core/SoundManager.cs` — global acoustic event bus (`OnSoundEmitted`).
  - `Assets/Scripts/Core/GameManager.cs` — `GameState { MainMenu, Playing, Paused, Caught, Victory }`, `breakersRequired = 5`, `StartGame()`, `ReturnToMainMenu()`, `RestartScene()`, `SkipMenuOnNextLoad`.
  - `Assets/Scripts/Core/GameSettings.cs` — `PlayerPrefs` persistence (`eof_sens`, `eof_vol`, `eof_fov`, `eof_fullscreen`, `eof_invert_y`).
  - `Assets/Scripts/Core/FlickeringLight.cs` — Perlin-noise emergency light flicker.
- **Sonar & Player:**
  - `Assets/Scripts/Sonar/SonarWaveManager.cs` — 8 concurrent expanding acoustic waves pushed to shaders (`_SonarOrigins`, `_SonarParams`, `_SonarCount`, `_PlayerPos`); `0.25s` input guard after leaving `MainMenu`/`Paused` so menu clicks don't fire a ping; ticks ambient waves during `MainMenu`.
  - `Assets/Scripts/Player/PlayerController.cs` — responsive FPS `CharacterController` (`3.8/2.0/6.2 m/s`, accel/decel `20/24`), `Ctrl` hold / `C` toggle crouch (`Shift` cancels toggle), `±42°` clamped locker peek, Linux X11/Wayland mouse warp-spike guard (3 frames + `±12` delta clamp), LMB cursor re-lock, `InvertY`, sprint FOV kick `+4°`, `SetCutsceneControl(bool)`, `SyncPitchFromCamera()`.
  - `Assets/Scripts/Player/PlayerInteractor.cs` — `3.0m` raycast @ 20 Hz + `0.16m` `SphereCast` fallback on `Interactable` layer.
  - `Assets/Scripts/Player/DistractionThrower.cs` & `ThrownNut.cs` — **6-slot zero-GC reusable nut pool**, 4 max ammo, 12s recharge.
- **AI («Слухач» / BlindStalker):**
  - `Assets/Scripts/AI/BlindMonsterAI.cs` — `NavMeshAgent` FSM (`Patrol`, `Investigate`, `Listen`, `Chase`, `Search`, `Attack`, `Stunned`, `Cutscene`), zero-GC `Physics.RaycastNonAlloc[16]` wall occlusion, **Point-Blank Sonar Stun** (`stunDistance = 5.2f`, `stunDuration = 2.0f`, `stunCooldown = 12f`), `EnterMenuShowcase` / `ExitMenuShowcaseAndStart`, `EnterCutscenePose` / `ExitCutscenePose` / `TriggerKillGrab`.
  - `Assets/Scripts/AI/StalkerEffectsController.cs` — crimson head light, 3D wet breathing loop, ambient spores, scream/attack burst particles.
- **Interactables:**
  - `IInteractable.cs`, `AcousticZone.cs` (concrete `1.0×`, grate `1.6×`, water `2.2×`), `BreakerSwitch.cs` (5 total), `HidingLocker.cs` (16 total), `ElevatorController.cs`.
- **Story & Cutscenes:**
  - `Assets/Scripts/Story/StoryManager.cs` — 16 ElevenLabs Russian VO lines (`StoryScript.json`), FIFO queue + urgent interrupts, `logsTotal = 5`, milestones (`1→vo_04`, `2→vo_06`, `3→vo_16`, `4→vo_15`, `5→vo_08`, `Caught→vo_09`, `Victory→vo_10`), `BeginIntroSequence()`.
  - `Assets/Scripts/Story/AudioLogPickup.cs` — 5 dictaphone pickups (`Anchor_StoryLog_01..05`).
  - `Assets/Scripts/Story/CutsceneDirector.cs` — 5 real-time cutscenes (`PlayIntroSequence`, `PlayPodBreachCutscene`, `PlayCorridorSightingCutscene`, `PlayKillGrabCutscene`, `PlayVictoryEscapeCutscene`), exposes `IsInCutscene`, `Letterbox01`, `FadeAlpha01`, `SetDefaultFov(float)`.
  - `Assets/Scripts/Story/StoryEventTrigger.cs` — 3 one-shot trigger volumes (Pod Breach, Corridor Sighting, Sector B breach alert).
- **Audio & UI:**
  - `Assets/Scripts/Audio/HorrorAudioBank.cs` — **16-slot zero-GC 3D `AudioSource` pool** (no `PlayClipAtPoint`), 17 WAV SFX slots.
  - `Assets/Scripts/UI/GameMenuController.cs` — stark brutalist menu (`MainMenu`, `Pause`, `Caught`, `Victory`, `Settings` drawer, `Controls` drawer), live 3D `MenuCamera` in North Decon Corridor with distant `BlindStalker` & soft sonar pulse every `6.5s`, procedural `256×1` carbon scrim, `AdwaitaSans`/`AdwaitaMono` fonts, full mouse + keyboard (`W/S`, `↑/↓`, `Enter`, `Esc`).
  - `Assets/Scripts/UI/HorrorHUD.cs` — runtime gameplay HUD under `GameplayHUD_Root` `CanvasGroup` (fades to `0` on `MainMenu`), subtitles, letterbox bars, cutscene fade; defers Pause/Caught/Victory overlays to `GameMenuController`.
- **Editor:**
  - `Assets/Editor/EchoOfFloorSceneBuilder.cs` — one-click / batchmode scene builder (`BuildFloorB4Scene`, `BuildLinuxStandaloneCli`).
  - `Assets/Editor/EchoOfFloorAutoSetup.cs`, `Assets/Editor/EchoOfFloorAssetOptimizer.cs` (`AssetPostprocessor`).

### Shaders, Textures & Lighting
- `Assets/Shaders/SonarURP.shader` — full URP 14 `UniversalFragmentPBR` + soft shadows + 8 sonar waves (`CBUFFER_START(UnityPerMaterial)`, `#pragma multi_compile_instancing`, `distSq` early-out).
- `Assets/Shaders/SonarWaterURP.shader` — `GlossyEnvironmentReflection` + additional-light speculars + ripples.
- Shared shader globals (must match across both shaders and `SonarWaveManager.cs`): `_SonarOrigins[8]`, `_SonarParams[8]`, `_SonarCount`, `_PlayerPos`.
- `Assets/Textures/PBR/` — **24 seamless 512×512 PNGs** (8 sets × `_BaseMap`, `_BumpMap`, `_MaskMap`).
- Lighting & Audio: 34 bulkhead lights (5 soft-shadowed), 8 hero room lights, **9 box-projected `ReflectionProbe`s**, **7 `AudioReverbZone`s** (dead anechoic lab to cavernous sump).
- Fonts: `Assets/Fonts/{AdwaitaSans-Regular,AdwaitaMono-Regular,AdwaitaMono-Bold}.ttf`.

### Blender 5.3.1 Assets
- **Map (`FloorB4_Architecture.fbx`):** `78m × 62m` (`4,836 m²`), **22/22 connected rooms** (Sectors A, B, C1, C2), **73 open doorways**, **176,536 tris** arch, **4,260 tris** colliders, **8 water zones** (`16 tris`), **205 unique `Anchor_*` Empties** (`5` breakers, `16` lockers, `28` waypoints, `8` water zones, `2` cutscene anchors, `5` story logs, `138` props).
- **Props (`Assets/Models/Props/`):** 16 industrial beveled FBXs (**92,448 tris** total, front `-Y` Blender → `+Z` Unity).
- **Monster (`Assets/Models/Creatures/BlindStalker.fbx`):** **57 bones** (56 deform + `Root`), **24,492 tris**, `0` unweighted verts, max `4` influences/vert, **11 clips @ 30fps**: `Idle_Listen` (3.00s), `Walk_Stalk` (1.60s), `Run_Chase` (0.80s), `Attack_Lunge` (1.20s), `Scream_Alert` (1.60s), `Investigate_Sniff` (2.40s), `Search_Sweep` (2.00s), `Cutscene_PodBreakout` (3.00s), `Cutscene_CorridorStalk` (2.40s), `Cutscene_KillGrab` (1.60s), `Stun_SonarRecoil` (1.40s).
- **Complete scene:** `Blender/EchoOfFloor_CompleteScene.blend` (5.95 MB, 160/160 props placed) + renders in `Renders/`.

### Audio (SFX + ElevenLabs VO)
- **17 procedural WAV SFX** (`44.1 kHz` 16-bit mono PCM) in `Assets/Audio/SFX/`.
- **16 ElevenLabs `eleven_v4` Russian VO MP3s** in `Assets/Audio/VO/` (`vo_01..vo_16.mp3`) mapped in `Assets/Data/StoryScript.json`:
  - Flow ID to reuse: `WPCw6xtDaP9upb9sK45p` (free tier: 1 generation per call/turn, `generations_count: 1`).
  - Voice IDs: PA `cGQ0yV4EEBtuwK64h3uH`, Artem `c7WqOA9MMYkDnQ69Cw6W`, Dr. Morozova `seIHqWQq9SYCZ7fyUJqf`.

## Critical Invariants & Solved Pitfalls (DO NOT Regress!)
1. **`ProjectSettings/InputManager.asset`:** Earlier axes were shifted off-by-one (`Mouse X` read vertical `axis: 1`, `Mouse Y` was bound to `Enter`!). Keep `Mouse X → type: 1, axis: 0`, `Mouse Y → type: 1, axis: 1`, `Mouse ScrollWheel → type: 1, axis: 2`, `Horizontal → a/d`, `Vertical → s/w`, `Submit`, `Cancel`, and `m_UsePhysicalKeys: 1` (enforced by `verify_project.py`).
2. **NavMesh persistence & execution order:** `NavMeshSurface.BuildNavMesh()` creates an **in-memory** asset that Unity strips on `SaveScene()`. Always persist to `Assets/Scenes/Floor01_ResearchWing_NavMesh.asset` after `Physics.SyncTransforms()`, and keep `agent.enabled = false` in the scene until `BlindMonsterAI.Start()` samples & enables it (native C++ `NavMeshAgent.AwakeFromLoad` runs before C# `NavMeshSurface.OnEnable()`).
3. **Never use `??` on Unity `Object`/`Component`:** It bypasses Unity's fake-null `== null` overload and causes `MissingComponentException` (always use `if (x == null)`).
4. **URP 14 `ShadowCaster` pass:** Always `#include "Packages/com.unity.render-pipelines.core/ShaderLibrary/CommonMaterial.hlsl"` before `Shadows.hlsl` (for `LerpWhiteTo`).
5. **URP 14 `UniversalRendererData`:** `urp.scriptableRendererData` is internal — load via `AssetDatabase.LoadAssetAtPath<UniversalRendererData>(UrpRendererPath)`.
6. **Blender 5.3.1 headless:** `mesh.use_auto_smooth` does not exist; look up Principled BSDF by `n.type == 'BSDF_PRINCIPLED'`; static FBX uses `bake_space_transform=True, axis_forward='-Z', axis_up='Y'`, rigged creature FBX uses `bake_space_transform=False, add_leaf_bones=False, bake_anim=True, bake_anim_use_all_actions=True, bake_anim_use_nla_strips=True`.
7. **Build/Library stay ignored:** Never commit `Build/`, `Library/`, `Logs/`, `UserSettings/`, or `build_linux.log`.
