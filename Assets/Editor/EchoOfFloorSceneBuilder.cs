using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text.RegularExpressions;
using UnityEditor;
using UnityEditor.Animations;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using UnityEngine.SceneManagement;

namespace EchoOfFloor.Editor
{
    /// <summary>
    /// One-click automated assembler for «Эхо Этажа: Протокол B4».
    /// Builds URP pipeline & post-FX assets, HorrorAudioBank, BlindStalker AnimatorController,
    /// instantiates Floor B4 architecture/colliders/water zones, populates all anchors with
    /// interactive props, player viewmodel, monster AI, 16 Russian VO lines,
    /// 5 audio log dictaphones, room-accurate AudioReverbZones, and bakes NavMesh.
    /// Compatible with Unity 2022.3 LTS and Unity 6.
    /// </summary>
    public static partial class EchoOfFloorSceneBuilder
    {
        private const string ScenePath = "Assets/Scenes/Floor01_ResearchWing.unity";
        private const string UrpAssetPath = "Assets/Settings/EchoOfFloor_URP.asset";
        private const string UrpRendererPath = "Assets/Settings/EchoOfFloor_URP_Renderer.asset";
        private const string PostFxPath = "Assets/Settings/EchoOfFloor_PostFX.asset";
        private const string AudioBankPath = "Assets/Data/HorrorAudioBank.asset";
        private const string ControllerPath = "Assets/Animations/BlindStalker.controller";
        private const string NutPrefabPath = "Assets/Prefabs/ThrownNut.prefab";

        private const string MatWorldPath = "Assets/Materials/Mat_SonarWorld.mat";
        private const string MatWaterPath = "Assets/Materials/Mat_SonarWater.mat";
        private const string MatEmissiveCyanPath = "Assets/Materials/Mat_SonarEmissiveCyan.mat";
        private const string MatEmissiveRedPath = "Assets/Materials/Mat_SonarEmissiveRed.mat";
        private const string MatEmissiveAmberPath = "Assets/Materials/Mat_SonarEmissiveAmber.mat";
        private const string MatEmissiveGreenPath = "Assets/Materials/Mat_SonarEmissiveGreen.mat";

        private const string MapArchFbx = "Assets/Models/Map/FloorB4_Architecture.fbx";
        private const string MapCollidersFbx = "Assets/Models/Map/FloorB4_Colliders.fbx";
        private const string MapWaterFbx = "Assets/Models/Map/FloorB4_WaterZones.fbx";
        private const string MonsterFbx = "Assets/Models/Creatures/BlindStalker.fbx";
        private const string PropsDir = "Assets/Models/Props";
        private const string SfxDir = "Assets/Audio/SFX";
        private const string VoDir = "Assets/Audio/VO";

        private const int LayerPlayer = 6;
        private const int LayerMonster = 7;
        private const int LayerInteractable = 8;
        private const int LayerAcousticObstacle = 9;
        private const int LayerViewmodel = 10;

        private static readonly StaticEditorFlags ArchStaticFlags =
            StaticEditorFlags.BatchingStatic |
            StaticEditorFlags.OccluderStatic |
            StaticEditorFlags.OccludeeStatic;

        private static readonly StaticEditorFlags PropStaticFlags =
            StaticEditorFlags.BatchingStatic |
            StaticEditorFlags.OccludeeStatic;

        [Serializable]
        private class StoryScriptJson
        {
            public StoryLineJson[] lines;
        }

        [Serializable]
        private class StoryLineJson
        {
            public string id;
            public string speaker_name;
            public string audio_path;
            public string subtitle_ru;
            public bool is_urgent;
        }

        [MenuItem("Tools/Echo of Floor/Build Floor B4 Scene", false, 1)]
        public static void BuildFloorB4Scene()
        {
            try
            {
                EditorUtility.DisplayProgressBar("Echo of Floor Builder", "Preparing folders & URP assets...", 0.05f);
                EnsureFolders();
                EnsureUrpAsset();

                Material matWorld = EnsureSonarMaterial(MatWorldPath, "EchoOfFloor/SonarURP",
                    new Color(0.28f, 0.30f, 0.34f, 1f), Color.black, 0f, false);
                Material matWater = EnsureWaterMaterial(MatWaterPath);
                Material matCyan = EnsureSonarMaterial(MatEmissiveCyanPath, "EchoOfFloor/SonarURP",
                    new Color(0.08f, 0.16f, 0.22f, 1f), new Color(0.10f, 0.90f, 1.0f, 1f), 2.4f, false);
                Material matRed = EnsureSonarMaterial(MatEmissiveRedPath, "EchoOfFloor/SonarURP",
                    new Color(0.18f, 0.06f, 0.07f, 1f), new Color(1.0f, 0.14f, 0.16f, 1f), 2.4f, false);
                Material matAmber = EnsureSonarMaterial(MatEmissiveAmberPath, "EchoOfFloor/SonarURP",
                    new Color(0.18f, 0.12f, 0.04f, 1f), new Color(1.0f, 0.68f, 0.16f, 1f), 2.4f, false);
                EnsureSonarMaterial(MatEmissiveGreenPath, "EchoOfFloor/SonarURP",
                    new Color(0.06f, 0.16f, 0.08f, 1f), new Color(0.18f, 1.0f, 0.42f, 1f), 2.4f, false);

                BuildPbrMaterialLibrary();

                EditorUtility.DisplayProgressBar("Echo of Floor Builder", "Building HorrorAudioBank (17 SFX)...", 0.15f);
                HorrorAudioBank audioBank = BuildOrUpdateAudioBank();

                EditorUtility.DisplayProgressBar("Echo of Floor Builder", "Creating ThrownNut prefab...", 0.22f);
                GameObject nutPrefab = BuildThrownNutPrefab(matAmber);

                EditorUtility.DisplayProgressBar("Echo of Floor Builder", "Creating Floor01_ResearchWing scene...", 0.28f);
                Scene scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
                ConfigureDarkEnvironment();

                // 1. Architecture, Colliders, Water Zones
                GameObject mapRoot = InstantiateAsset(MapArchFbx, "FloorB4_Architecture", null);
                if (mapRoot == null)
                    throw new FileNotFoundException($"Missing required map asset: {MapArchFbx}");

                ApplyWorldMaterialRecursive(mapRoot, matWorld, matWater, matRed, true);
                MarkStaticRecursive(mapRoot, ArchStaticFlags);
                BuildSigns();

                GameObject collidersRoot = InstantiateAsset(MapCollidersFbx, "FloorB4_Colliders", null);
                if (collidersRoot != null)
                    SetupCollidersHierarchy(collidersRoot);

                GameObject waterRoot = InstantiateAsset(MapWaterFbx, "FloorB4_WaterZones", null);
                if (waterRoot != null)
                    SetupWaterZonesHierarchy(waterRoot, matWater);

                // 2. Scan ALL Anchor_* transforms inside architecture
                Dictionary<string, Transform> anchors = CollectAnchors(mapRoot.transform);
                Debug.Log($"[EchoOfFloor] Discovered {anchors.Count} Anchor_* transforms inside FloorB4_Architecture.");

                Transform propsParent = new GameObject("Props_FloorB4").transform;
                Transform interactablesParent = new GameObject("Interactables_FloorB4").transform;
                Transform waypointsParent = new GameObject("MonsterWaypoints").transform;
                List<Transform> waypoints = new List<Transform>();

                // 3. Build Player
                EditorUtility.DisplayProgressBar("Echo of Floor Builder", "Spawning Player & Handheld Sonar...", 0.42f);
                Transform playerSpawn = GetAnchor(anchors, "Anchor_PlayerSpawn");
                PlayerBundle playerBundle = BuildPlayer(playerSpawn, matWorld, matCyan, nutPrefab, audioBank);

                // 4. Collect Waypoints & Build Monster + Animator Controller
                EditorUtility.DisplayProgressBar("Echo of Floor Builder", "Generating BlindStalker Animator (13 clips)...", 0.54f);
                foreach (var kv in anchors.OrderBy(k => k.Key))
                {
                    if (kv.Key.StartsWith("Anchor_Waypoint_"))
                    {
                        GameObject wp = new GameObject(kv.Key.Replace("Anchor_", ""));
                        wp.transform.SetParent(waypointsParent, false);
                        wp.transform.SetPositionAndRotation(kv.Value.position, kv.Value.rotation);
                        waypoints.Add(wp.transform);
                    }
                }

                Transform monsterSpawn = GetAnchor(anchors, "Anchor_MonsterSpawn");
                AnimatorController stalkerController = BuildBlindStalkerController();
                BlindMonsterAI monsterAi = BuildMonster(monsterSpawn, waypoints.ToArray(), playerBundle.controller, stalkerController, matWorld, matRed, audioBank);

                // 5. Interactables: Breakers, Lockers, Elevator
                EditorUtility.DisplayProgressBar("Echo of Floor Builder", "Populating Breakers, Lockers, Elevator & Props...", 0.66f);
                Transform elevatorAnchor = null;
                foreach (var kv in anchors.OrderBy(k => k.Key))
                {
                    string name = kv.Key;
                    Transform a = kv.Value;

                    if (name.StartsWith("Anchor_Breaker_"))
                    {
                        BuildBreaker(name, a, interactablesParent, matWorld, matRed, audioBank);
                    }
                    else if (name.StartsWith("Anchor_Locker_"))
                    {
                        BuildLocker(name, a, interactablesParent, matWorld, audioBank);
                    }
                    else if (name == "Anchor_Elevator")
                    {
                        elevatorAnchor = a;
                        BuildElevator(a, interactablesParent, matWorld, matRed, audioBank);
                    }
                    else if (name.StartsWith("Anchor_Prop_"))
                    {
                        BuildPropFromAnchor(name, a, propsParent, matWorld, matAmber, matRed, matCyan);
                    }
                }

                // 6. Core Systems: GameManager, StoryManager (16 ElevenLabs VO), 5 AudioLogPickups, CutsceneDirector, HorrorHUD
                EditorUtility.DisplayProgressBar("Echo of Floor Builder", "Wiring StoryManager (16 VO), Cutscenes & 5 AudioLogs...", 0.78f);
                GameObject systemsRoot = new GameObject("GameSystems");
                GameManager gm = systemsRoot.AddComponent<GameManager>();
                SetSerialized(gm, "breakersRequired", 5);
                SetSerialized(gm, "alarmOrigin", elevatorAnchor != null ? elevatorAnchor : playerBundle.root.transform);
                SetSerialized(gm, "powerSurgeWaveRadius", 72f);
                SetSerialized(gm, "audioBank", audioBank);
                SetSerialized(gm, "player", playerBundle.controller);

                StoryManager storyMgr = BuildStoryManager(systemsRoot.transform);
                PlaceAudioLogStations(anchors, interactablesParent, matWorld, matAmber, audioBank);
                CutsceneDirector director = BuildCutsceneDirectorAndTriggers(
                    systemsRoot.transform,
                    interactablesParent,
                    anchors,
                    playerBundle,
                    monsterAi,
                    storyMgr,
                    audioBank,
                    elevatorAnchor);

                // Bundled crisp Cyrillic fonts (AdwaitaSans + AdwaitaMono)
                Font displayFont = AssetDatabase.LoadAssetAtPath<Font>("Assets/Fonts/AdwaitaSans-Regular.ttf");
                Font monoFont = AssetDatabase.LoadAssetAtPath<Font>("Assets/Fonts/AdwaitaMono-Regular.ttf");
                Font monoBoldFont = AssetDatabase.LoadAssetAtPath<Font>("Assets/Fonts/AdwaitaMono-Bold.ttf");

                // Dedicated live 3D MenuCamera in North Decon Corridor + EventSystem
                EnsureSceneEventSystem();
                Camera menuCam = BuildMenuCamera(anchors);

                GameObject hudGo = new GameObject("HorrorHUD");
                hudGo.transform.SetParent(systemsRoot.transform, false);
                HorrorHUD hud = hudGo.AddComponent<HorrorHUD>();
                hud.SetReferences(
                    playerBundle.controller,
                    playerBundle.interactor,
                    playerBundle.sonar,
                    playerBundle.thrower,
                    monsterAi,
                    audioBank);
                hud.SetStoryManager(storyMgr);
                hud.SetFonts(displayFont, monoFont);

                GameObject menuGo = new GameObject("GameMenuController");
                menuGo.transform.SetParent(systemsRoot.transform, false);
                GameMenuController menuCtrl = menuGo.AddComponent<GameMenuController>();
                menuCtrl.SetReferences(
                    displayFont,
                    monoFont,
                    monoBoldFont,
                    menuCam,
                    playerBundle.camera,
                    playerBundle.viewmodelRoot,
                    playerBundle.controller,
                    monsterAi,
                    director,
                    audioBank,
                    GetAnchor(anchors, "Anchor_Cutscene_CorridorSighting"));
                Debug.Log("[EchoOfFloor] GameMenuController + live 3D MenuCamera + EventSystem + Cyrillic fonts wired.");

                // 7. URP Post-Processing Volume, PBR Emergency Lights, Shadows, Reflection Probes & AudioReverbZones
                EditorUtility.DisplayProgressBar("Echo of Floor Builder", "Configuring Post-FX, Lights, Reflection Probes & Reverb...", 0.88f);
                BuildPostFxVolume();
                BuildHorrorLightingAndProbes(anchors);
                BuildReverbZones(anchors);

                // 8. Bake NavMesh using com.unity.ai.navigation (reflection-safe)
                EditorUtility.DisplayProgressBar("Echo of Floor Builder", "Baking NavMesh...", 0.94f);
                TryBuildNavMesh();

                // 9. Save Scene & Register in Build Settings
                EditorSceneManager.MarkSceneDirty(scene);
                EditorSceneManager.SaveScene(scene, ScenePath);
                RegisterSceneInBuildSettings(ScenePath);
                AssetDatabase.SaveAssets();
                AssetDatabase.Refresh();

                Debug.Log("[EchoOfFloor] SUCCESS: Built complete Floor B4 scene at " + ScenePath);
                if (!Application.isBatchMode)
                {
                    EditorUtility.DisplayDialog(
                        "Эхо Этажа — Сборка завершена",
                        "Сцена Floor01_ResearchWing.unity успешно собрана!\n\n" +
                        $"• Якорей обработано: {anchors.Count}\n" +
                        $"• Точек патруля: {waypoints.Count}\n" +
                        "• 17 SFX в HorrorAudioBank\n" +
                        "• 16 реплик ElevenLabs в StoryManager + 5 диктофонов\n" +
                        "• 11 клипов анимаций BlindStalker + CutsceneDirector\n\n" +
                        "Нажмите Play для запуска!",
                        "Отлично");
                }
            }
            catch (Exception ex)
            {
                Debug.LogException(ex);
                if (Application.isBatchMode)
                    throw;
                EditorUtility.DisplayDialog("Echo of Floor — Build Error", ex.Message, "OK");
            }
            finally
            {
                EditorUtility.ClearProgressBar();
            }
        }

        private static void EnsureFolders()
        {
            string[] folders =
            {
                "Assets/Settings",
                "Assets/Materials",
                "Assets/Data",
                "Assets/Animations",
                "Assets/Prefabs",
                "Assets/Scenes"
            };
            foreach (string folder in folders)
            {
                if (!AssetDatabase.IsValidFolder(folder))
                {
                    string parent = Path.GetDirectoryName(folder).Replace('\\', '/');
                    string leaf = Path.GetFileName(folder);
                    AssetDatabase.CreateFolder(parent, leaf);
                }
            }
        }

        private static void EnsureUrpAsset()
        {
            UniversalRenderPipelineAsset urp = AssetDatabase.LoadAssetAtPath<UniversalRenderPipelineAsset>(UrpAssetPath);
            if (urp == null)
            {
                UniversalRendererData rendererData = ScriptableObject.CreateInstance<UniversalRendererData>();
                AssetDatabase.CreateAsset(rendererData, UrpRendererPath);

                urp = UniversalRenderPipelineAsset.Create(rendererData);
                AssetDatabase.CreateAsset(urp, UrpAssetPath);
            }

            // Ensure URP Renderer has PostProcessData assigned so post-processing passes are never null
            UniversalRendererData urd = AssetDatabase.LoadAssetAtPath<UniversalRendererData>(UrpRendererPath);
            if (urd != null && urd.postProcessData == null)
            {
                PostProcessData ppData = AssetDatabase.LoadAssetAtPath<PostProcessData>(
                    "Packages/com.unity.render-pipelines.universal/Runtime/Data/PostProcessData.asset");
                if (ppData != null)
                {
                    urd.postProcessData = ppData;
                    EditorUtility.SetDirty(urd);
                }
                else
                {
                    try
                    {
                        Type reloaderType = Type.GetType("UnityEngine.Rendering.ResourceReloader, Unity.RenderPipelines.Core.Runtime");
                        MethodInfo reload = reloaderType?.GetMethod("TryReloadAllNullIn", BindingFlags.Public | BindingFlags.Static);
                        reload?.Invoke(null, new object[] { urd, UniversalRenderPipelineAsset.packagePath });
                        EditorUtility.SetDirty(urd);
                    }
                    catch (Exception ex)
                    {
                        Debug.LogWarning($"[EchoOfFloor] PostProcessData auto-reload skipped: {ex.Message}");
                    }
                }
            }

            if (urd == null) throw new InvalidOperationException("Missing URP renderer");
            // The architecture combines whole corridors in one mesh. Forward's
            // per-object light limit was discarding nearby fixtures on these meshes.
            urd.renderingMode = RenderingMode.ForwardPlus;
            EditorUtility.SetDirty(urd);
            urp.supportsCameraDepthTexture = true;
            urp.useSRPBatcher = true;
            urp.shadowDistance = 30f;
            urp.supportsHDR = true;
            urp.msaaSampleCount = 2;
            urp.maxAdditionalLightsCount = 8;
            urp.renderScale = 1.0f;

            // Enable per-pixel additional lights, soft shadows & additional-light shadow maps via SerializedObject
            SerializedObject urpSo = new SerializedObject(urp);
            urpSo.FindProperty("m_ReflectionProbeBoxProjection").boolValue = true;
            urpSo.FindProperty("m_ReflectionProbeBlending").boolValue = true;
            SerializedProperty addLightMode = urpSo.FindProperty("m_AdditionalLightsRenderingMode");
            if (addLightMode != null) addLightMode.intValue = 1; // PerPixel
            SerializedProperty addLightShadows = urpSo.FindProperty("m_AdditionalLightShadowsSupported");
            if (addLightShadows != null) addLightShadows.boolValue = true;
            SerializedProperty softShadows = urpSo.FindProperty("m_SoftShadowsSupported");
            if (softShadows != null) softShadows.boolValue = true;
            SerializedProperty addShadowRes = urpSo.FindProperty("m_AdditionalLightsShadowmapResolution");
            if (addShadowRes != null) addShadowRes.intValue = 1024;
            SerializedProperty mainShadowRes = urpSo.FindProperty("m_MainLightShadowmapResolution");
            if (mainShadowRes != null) mainShadowRes.intValue = 2048;
            urpSo.ApplyModifiedPropertiesWithoutUndo();

            EditorUtility.SetDirty(urp);

            GraphicsSettings.renderPipelineAsset = urp;
            QualitySettings.renderPipeline = urp;
        }

        private static Material EnsureSonarMaterial(string path, string shaderName, Color baseColor, Color emissiveHint, float emissiveStrength, bool isWater)
        {
            Material mat = AssetDatabase.LoadAssetAtPath<Material>(path);
            Shader shader = Shader.Find(shaderName);
            if (mat == null)
            {
                mat = new Material(shader != null ? shader : Shader.Find("Universal Render Pipeline/Lit"));
                AssetDatabase.CreateAsset(mat, path);
            }
            else if (shader != null && mat.shader != shader)
            {
                mat.shader = shader;
            }

            mat.enableInstancing = true;
            if (!isWater)
            {
                if (mat.HasProperty("_BaseColor")) mat.SetColor("_BaseColor", baseColor);
                if (mat.HasProperty("_EmissiveHint")) mat.SetColor("_EmissiveHint", emissiveHint);
                if (mat.HasProperty("_EmissiveStrength")) mat.SetFloat("_EmissiveStrength", emissiveStrength);
                if (mat.HasProperty("_ScanlineScale")) mat.SetFloat("_ScanlineScale", 2.0f);
                if (mat.HasProperty("_GridIntensity")) mat.SetFloat("_GridIntensity", 0.28f);
                if (mat.HasProperty("_EdgeIntensity")) mat.SetFloat("_EdgeIntensity", 0.83f);
                if (mat.HasProperty("_LeadingGlow")) mat.SetFloat("_LeadingGlow", 1.65f);
            }

            EditorUtility.SetDirty(mat);
            return mat;
        }

        private static Material EnsureWaterMaterial(string path)
        {
            Material mat = AssetDatabase.LoadAssetAtPath<Material>(path);
            Shader shader = Shader.Find("EchoOfFloor/SonarWaterURP");
            if (mat == null)
            {
                mat = new Material(shader != null ? shader : Shader.Find("Universal Render Pipeline/Lit"));
                AssetDatabase.CreateAsset(mat, path);
            }
            else if (shader != null && mat.shader != shader)
            {
                mat.shader = shader;
            }

            mat.enableInstancing = true;
            mat.renderQueue = 3000;
            if (mat.HasProperty("_BaseColor"))
                mat.SetColor("_BaseColor", new Color(0.006f, 0.02f, 0.038f, 0.72f));
            EditorUtility.SetDirty(mat);
            return mat;
        }

        private static HorrorAudioBank BuildOrUpdateAudioBank()
        {
            HorrorAudioBank bank = AssetDatabase.LoadAssetAtPath<HorrorAudioBank>(AudioBankPath);
            if (bank == null)
            {
                bank = ScriptableObject.CreateInstance<HorrorAudioBank>();
                AssetDatabase.CreateAsset(bank, AudioBankPath);
            }

            bank.sonarPing = LoadSfx("sonar_ping.wav");
            bank.footstepConcrete = LoadSfx("footstep_concrete.wav");
            bank.footstepWater = LoadSfx("footstep_water.wav");
            bank.footstepGrate = LoadSfx("footstep_grate.wav");
            bank.nutClink = LoadSfx("nut_clink.wav");
            bank.breakerPull = LoadSfx("breaker_pull.wav");
            bank.powerSurgeAlarm = LoadSfx("power_surge_alarm.wav");
            bank.lockerCreak = LoadSfx("locker_creak.wav");
            bank.elevatorBell = LoadSfx("elevator_bell.wav");
            bank.elevatorDoors = LoadSfx("elevator_doors.wav");
            bank.monsterStomp = LoadSfx("monster_stomp.wav");
            bank.monsterScreech = LoadSfx("monster_screech.wav");
            bank.monsterBreathLoop = LoadSfx("monster_breath_loop.wav");
            bank.monsterEcholocateClick = LoadSfx("monster_echolocate_click.wav");
            bank.monsterClawScrape = LoadSfx("monster_claw_scrape.wav");
            bank.monsterAttackSlash = LoadSfx("monster_attack_slash.wav");
            bank.ambientDrone = LoadSfx("ambient_drone.wav");

            EditorUtility.SetDirty(bank);
            return bank;
        }

        private static AudioClip LoadSfx(string fileName)
        {
            return AssetDatabase.LoadAssetAtPath<AudioClip>($"{SfxDir}/{fileName}");
        }

        private static GameObject BuildThrownNutPrefab(Material matAmber)
        {
            GameObject fbx = AssetDatabase.LoadAssetAtPath<GameObject>($"{PropsDir}/Prop_ThrownNut.fbx");
            GameObject instance;
            if (fbx != null)
            {
                instance = (GameObject)PrefabUtility.InstantiatePrefab(fbx);
                foreach (Renderer r in instance.GetComponentsInChildren<Renderer>(true))
                    r.sharedMaterial = matAmber;
            }
            else
            {
                instance = GameObject.CreatePrimitive(PrimitiveType.Cylinder);
                instance.transform.localScale = new Vector3(0.08f, 0.03f, 0.08f);
                instance.GetComponent<Renderer>().sharedMaterial = matAmber;
            }

            instance.name = "ThrownNut";
            Rigidbody rb = instance.GetComponent<Rigidbody>();
            if (rb == null) rb = instance.AddComponent<Rigidbody>();
            rb.mass = 0.18f;
            rb.collisionDetectionMode = CollisionDetectionMode.Continuous;

            if (instance.GetComponent<Collider>() == null)
            {
                SphereCollider sc = instance.AddComponent<SphereCollider>();
                sc.radius = 0.045f;
            }

            if (instance.GetComponent<ThrownNut>() == null)
                instance.AddComponent<ThrownNut>();

            GameObject saved = PrefabUtility.SaveAsPrefabAsset(instance, NutPrefabPath);
            UnityEngine.Object.DestroyImmediate(instance);
            return saved;
        }

        private static readonly Dictionary<string, Material> PbrMats = new Dictionary<string, Material>();

        private static void BuildPbrMaterialLibrary()
        {
            PbrMats.Clear();
            PbrMats["Glass"] = AirMaterial("ObservationGlass");
            PbrMats["Screen"] = EnsureSonarMaterial("Assets/Materials/Mat_Screen.mat", "EchoOfFloor/SonarURP",
                Color.black, new Color(0.25f, 0.72f, 0.88f), 0.61f, false);
            PbrMats["Core"] = EnsureSonarMaterial("Assets/Materials/Mat_Core.mat", "EchoOfFloor/SonarURP",
                new Color(0.46f, 0.065f, 0.035f), new Color(0.97f, 0.085f, 0.032f), 0.28f, false);
            PbrMats["Bone"] = EnsureSonarMaterial("Assets/Materials/Mat_Bone.mat", "EchoOfFloor/SonarURP",
                new Color(0.78f, 0.69f, 0.55f), Color.black, 0f, false);
            PbrMats["Green"] = AssetDatabase.LoadAssetAtPath<Material>(MatEmissiveGreenPath);
            PbrMats["ConcreteWall"] = EnsurePbrSonarMaterial("ConcreteWall", new Color(0.75f, 0.78f, 0.82f, 1f), 0.0f, 0.25f, 1.0f);
            PbrMats["ConcreteFloor"] = EnsurePbrSonarMaterial("ConcreteFloor", new Color(0.72f, 0.75f, 0.80f, 1f), 0.05f, 0.58f, 1.0f);
            PbrMats["IndustrialMetal"] = EnsurePbrSonarMaterial("IndustrialMetal", new Color(0.78f, 0.82f, 0.86f, 1f), 0.78f, 0.62f, 1.1f);
            PbrMats["RustyPipe"] = EnsurePbrSonarMaterial("RustyPipe", new Color(0.84f, 0.78f, 0.74f, 1f), 0.52f, 0.42f, 1.25f);
            PbrMats["AcousticFoam"] = EnsurePbrSonarMaterial("AcousticFoam", new Color(0.65f, 0.68f, 0.72f, 1f), 0.0f, 0.12f, 1.5f);
            PbrMats["GrateMetal"] = EnsurePbrSonarMaterial("GrateMetal", new Color(0.78f, 0.80f, 0.84f, 1f), 0.82f, 0.55f, 1.35f);
            PbrMats["WarningStripe"] = EnsurePbrSonarMaterial("WarningStripe", new Color(0.92f, 0.90f, 0.85f, 1f), 0.08f, 0.40f, 0.8f);
            PbrMats["StalkerSkin"] = EnsurePbrSonarMaterial("StalkerSkin", new Color(0.82f, 0.78f, 0.78f, 1f), 0.04f, 0.66f, 1.35f);
        }

        private static Material EnsurePbrSonarMaterial(string texName, Color tint, float metallic, float smoothness, float bumpScale)
        {
            string path = $"Assets/Materials/Mat_PBR_{texName}.mat";
            Material mat = EnsureSonarMaterial(path, "EchoOfFloor/SonarURP", tint, Color.black, 0f, false);

            Texture2D baseMap = AssetDatabase.LoadAssetAtPath<Texture2D>($"Assets/Textures/PBR/{texName}_BaseMap.png");
            Texture2D bumpMap = AssetDatabase.LoadAssetAtPath<Texture2D>($"Assets/Textures/PBR/{texName}_BumpMap.png");
            Texture2D maskMap = AssetDatabase.LoadAssetAtPath<Texture2D>($"Assets/Textures/PBR/{texName}_MaskMap.png");

            mat.SetFloat("_Dampness", texName == "ConcreteFloor" ? 0.91f :
                texName == "ConcreteWall" ? 0.32f : texName == "IndustrialMetal" ? 0.18f : 0f);
            if (baseMap != null && mat.HasProperty("_BaseMap")) mat.SetTexture("_BaseMap", baseMap);
            if (bumpMap != null && mat.HasProperty("_BumpMap")) mat.SetTexture("_BumpMap", bumpMap);
            if (maskMap != null && mat.HasProperty("_MaskMap")) mat.SetTexture("_MaskMap", maskMap);
            if (mat.HasProperty("_BumpScale")) mat.SetFloat("_BumpScale", bumpScale);
            if (mat.HasProperty("_Metallic")) mat.SetFloat("_Metallic", metallic);
            if (mat.HasProperty("_Smoothness")) mat.SetFloat("_Smoothness", smoothness);
            if (mat.HasProperty("_EnvReflectionIntensity")) mat.SetFloat("_EnvReflectionIntensity", 1.0f);
            if (mat.HasProperty("_OcclusionStrength")) mat.SetFloat("_OcclusionStrength", 1.0f);

            EditorUtility.SetDirty(mat);
            return mat;
        }

        private static Material PickPbrMaterial(string matName, string objName, Material fallback)
        {
            string k = (matName + " " + objName).ToLowerInvariant();
            if (k.Contains("stalker") || k.Contains("skin") || k.Contains("tendon")) return PbrMats.TryGetValue("StalkerSkin", out var s) ? s : fallback;
            if (k.Contains("foam") || k.Contains("anechoic")) return PbrMats.TryGetValue("AcousticFoam", out var a) ? a : fallback;
            if (k.Contains("warning") || k.Contains("hazard") || k.Contains("stripe")) return PbrMats.TryGetValue("WarningStripe", out var w) ? w : fallback;
            if (k.Contains("grate") || k.Contains("catwalk")) return PbrMats.TryGetValue("GrateMetal", out var g) ? g : fallback;
            if (k.Contains("rust") || k.Contains("pipe") || k.Contains("boiler") || k.Contains("copper") || k.Contains("brass")) return PbrMats.TryGetValue("RustyPipe", out var r) ? r : fallback;
            if (k.Contains("floor") || k.Contains("slab") || k.Contains("raised")) return PbrMats.TryGetValue("ConcreteFloor", out var f) ? f : fallback;
            if (k.Contains("metal") || k.Contains("steel") || k.Contains("iron") || k.Contains("server") || k.Contains("locker") || k.Contains("door") || k.Contains("generator") || k.Contains("pod")) return PbrMats.TryGetValue("IndustrialMetal", out var m) ? m : fallback;
            if (k.Contains("wall") || k.Contains("concrete") || k.Contains("ceiling") || k.Contains("beam") || k.Contains("column")) return PbrMats.TryGetValue("ConcreteWall", out var cw) ? cw : fallback;
            return fallback;
        }

        private static void ConfigureDarkEnvironment()
        {
            RenderSettings.ambientMode = AmbientMode.Flat;
            RenderSettings.ambientLight = new Color(0.22f, 0.259f, 0.318f, 1f);
            RenderSettings.ambientIntensity = 0.85f;
            RenderSettings.skybox = null;
            RenderSettings.fog = true;
            RenderSettings.fogMode = FogMode.ExponentialSquared;
            RenderSettings.fogColor = new Color(0.127f, 0.174f, 0.202f, 1f);
            RenderSettings.fogDensity = 0.041f;
            RenderSettings.reflectionIntensity = 1.0f;
            RenderSettings.defaultReflectionResolution = 128;
        }

        private static GameObject InstantiateAsset(string path, string name, Transform parent)
        {
            GameObject prefab = AssetDatabase.LoadAssetAtPath<GameObject>(path);
            if (prefab == null)
                return null;

            GameObject go = (GameObject)PrefabUtility.InstantiatePrefab(prefab, parent);
            go.name = name;
            go.transform.localPosition = Vector3.zero;
            go.transform.localRotation = Quaternion.identity;
            go.transform.localScale = Vector3.one;
            return go;
        }

        private static void ApplyWorldMaterialRecursive(GameObject root, Material matWorld, Material matWater, Material matAccent, bool isArchitecture)
        {
            foreach (Renderer r in root.GetComponentsInChildren<Renderer>(true))
            {
                string n = r.gameObject.name.ToLowerInvariant();
                Material[] mats = r.sharedMaterials;
                if (mats == null || mats.Length == 0)
                    continue;

                bool isWaterObj = n.Contains("water") || n.Contains("puddle");
                bool isGlassObj = n.Contains("glass") || n.Contains("shard");
                for (int i = 0; i < mats.Length; i++)
                {
                    string mn = mats[i] != null ? mats[i].name.ToLowerInvariant() : string.Empty;
                    if (isWaterObj || mn.Contains("water") || mn.Contains("puddle"))
                        mats[i] = matWater;
                    else if (isGlassObj || mn.Contains("glass"))
                        mats[i] = PbrMats["Glass"];
                    else if (mn.Contains("acousticcore"))
                        mats[i] = PbrMats["Core"];
                    else if (mn.Contains("teeth"))
                        mats[i] = PbrMats["Bone"];
                    else if (mn.Contains("led_green"))
                        mats[i] = PbrMats["Green"];
                    else if (mn.Contains("led_cyan") || mn.Contains("screenglow"))
                        mats[i] = PbrMats["Screen"];
                    else if (!isArchitecture && mn.Contains("led_red"))
                        mats[i] = matAccent;
                    else
                        mats[i] = PickPbrMaterial(mn, n, matWorld);
                }
                r.sharedMaterials = mats;
            }
        }

        private static void MarkStaticRecursive(GameObject root, StaticEditorFlags flags)
        {
            foreach (Transform t in root.GetComponentsInChildren<Transform>(true))
            {
                if (t.name.StartsWith("Anchor_"))
                    continue;
                GameObjectUtility.SetStaticEditorFlags(t.gameObject, flags);
            }
        }

        private static void SetupCollidersHierarchy(GameObject collidersRoot)
        {
            foreach (MeshRenderer mr in collidersRoot.GetComponentsInChildren<MeshRenderer>(true))
                mr.enabled = false;

            foreach (MeshFilter mf in collidersRoot.GetComponentsInChildren<MeshFilter>(true))
            {
                if (mf.sharedMesh == null)
                    continue;

                GameObject go = mf.gameObject;
                go.layer = LayerAcousticObstacle;
                go.tag = "AcousticObstacle";
                MeshCollider mc = go.GetComponent<MeshCollider>();
                if (mc == null) mc = go.AddComponent<MeshCollider>();
                mc.sharedMesh = mf.sharedMesh;
                mc.convex = false;
            }
        }

        private static void SetupWaterZonesHierarchy(GameObject waterRoot, Material matWater)
        {
            foreach (MeshFilter mf in waterRoot.GetComponentsInChildren<MeshFilter>(true))
            {
                GameObject go = mf.gameObject;
                go.tag = "WaterZone";
                MeshRenderer mr = go.GetComponent<MeshRenderer>();
                if (mr != null)
                {
                    Material[] mats = new Material[Mathf.Max(1, mr.sharedMaterials.Length)];
                    for (int i = 0; i < mats.Length; i++) mats[i] = matWater;
                    mr.sharedMaterials = mats;
                }

                BoxCollider bc = go.GetComponent<BoxCollider>();
                if (bc == null) bc = go.AddComponent<BoxCollider>();
                Bounds b = mf.sharedMesh != null ? mf.sharedMesh.bounds : new Bounds(Vector3.zero, Vector3.one);
                bc.center = b.center + Vector3.up * 0.35f;
                bc.size = new Vector3(Mathf.Max(b.size.x, 0.5f), 0.9f, Mathf.Max(b.size.z, 0.5f));
                bc.isTrigger = true;

                AcousticZone zone = go.GetComponent<AcousticZone>();
                if (zone == null) zone = go.AddComponent<AcousticZone>();
                zone.SetSurfaceType(AcousticSurfaceType.Water);
            }
        }

        private static Dictionary<string, Transform> CollectAnchors(Transform root)
        {
            Dictionary<string, Transform> map = new Dictionary<string, Transform>();
            foreach (Transform t in root.GetComponentsInChildren<Transform>(true))
            {
                if (t.name.StartsWith("Anchor_") && !map.ContainsKey(t.name))
                    map.Add(t.name, t);
            }
            return map;
        }

        private static Transform GetAnchor(Dictionary<string, Transform> anchors, string key)
        {
            return anchors.TryGetValue(key, out Transform t) ? t : null;
        }

        private struct PlayerBundle
        {
            public GameObject root;
            public PlayerController controller;
            public PlayerInteractor interactor;
            public DistractionThrower thrower;
            public SonarWaveManager sonar;
            public Transform cameraPivot;
            public Camera camera;
            public GameObject viewmodelRoot;
        }

        private static PlayerBundle BuildPlayer(Transform spawn, Material matWorld, Material matCyan, GameObject nutPrefab, HorrorAudioBank audioBank)
        {
            GameObject player = new GameObject("Player");
            player.tag = "Player";
            player.layer = LayerPlayer;
            if (spawn != null)
                player.transform.SetPositionAndRotation(spawn.position, spawn.rotation);
            else
                player.transform.position = new Vector3(16f, 0f, 12f);

            CharacterController cc = player.AddComponent<CharacterController>();
            cc.height = 1.82f;
            cc.radius = 0.34f;
            cc.center = new Vector3(0f, 0.91f, 0f);
            cc.stepOffset = 0.35f;
            cc.skinWidth = 0.04f;
            cc.slopeLimit = 45f;

            GameObject camGo = new GameObject("Main Camera");
            camGo.tag = "MainCamera";
            camGo.transform.SetParent(player.transform, false);
            camGo.transform.localPosition = new Vector3(0f, 1.62f, 0f);
            camGo.transform.localRotation = Quaternion.identity;
            Camera cam = camGo.AddComponent<Camera>();
            cam.clearFlags = CameraClearFlags.SolidColor;
            cam.backgroundColor = Color.black;
            cam.nearClipPlane = 0.08f;
            cam.farClipPlane = 95f;
            cam.fieldOfView = 68f;
            camGo.AddComponent<AudioListener>();

            // Enable URP post-processing on the Base camera and include all volume layers
            UniversalAdditionalCameraData camData = camGo.GetComponent<UniversalAdditionalCameraData>();
            if (camData == null) camData = camGo.AddComponent<UniversalAdditionalCameraData>();
            camData.renderPostProcessing = true;
            camData.renderType = CameraRenderType.Base;
            camData.volumeLayerMask = ~0;

            // Subtle close-range handheld sonar emitter fill SpotLight casting real-time soft shadows
            GameObject spotGo = new GameObject("SonarEmitter_SpotLight");
            spotGo.transform.SetParent(camGo.transform, false);
            spotGo.transform.localPosition = new Vector3(0.09f, -0.06f, 0.71f);
            spotGo.transform.localRotation = Quaternion.identity;
            Light spot = spotGo.AddComponent<Light>();
            spot.type = LightType.Spot;
            spot.color = new Color(0.56f, 0.86f, 1.0f, 1f);
            spot.range = 8.5f;
            spot.spotAngle = 74f;
            spot.innerSpotAngle = 32f;
            spot.intensity = 4.8f;
            spot.shadows = LightShadows.Soft;
            spot.shadowStrength = 0.85f;

            // Right-hand handheld sonar viewmodel
            GameObject vmPivot = new GameObject("ViewmodelPivot");
            vmPivot.transform.SetParent(camGo.transform, false);
            vmPivot.transform.localPosition = new Vector3(0.225f, -0.235f, 0.395f);
            vmPivot.transform.localRotation = Quaternion.Euler(-7f, -15f, -4f);

            Renderer pulseLed = null;
            GameObject sonarModel = InstantiateAsset($"{PropsDir}/Prop_HandheldSonar.fbx", "Prop_HandheldSonar", vmPivot.transform);
            if (sonarModel != null)
            {
                SetLayerRecursive(sonarModel, LayerViewmodel);
                Material face = EnsureSonarMaterial("Assets/Materials/Mat_Dial.mat", "EchoOfFloor/SonarURP",
                    Color.black, new Color(0.66f, 0.89f, 0.75f), 0.82f, false);
                Material needle = EnsureSonarMaterial("Assets/Materials/Mat_Needle.mat", "EchoOfFloor/SonarURP",
                    Color.black, new Color(0.92f, 0.16f, 0.06f), 0.48f, false);
                Material brass = EnsureSonarMaterial("Assets/Materials/Mat_Brass.mat", "EchoOfFloor/SonarURP",
                    new Color(0.62f, 0.42f, 0.18f), new Color(0.72f, 0.44f, 0.20f), 0.13f, false);
                foreach (Renderer r in sonarModel.GetComponentsInChildren<Renderer>(true))
                {
                    r.shadowCastingMode = ShadowCastingMode.Off;
                    Material[] slots = r.sharedMaterials;
                    if (r.name.Contains("PulseRingLED")) pulseLed = r;
                    for (int i = 0; i < slots.Length; i++)
                    {
                        string n = slots[i].name.ToLowerInvariant();
                        slots[i] = n.Contains("led_cyan") ? matCyan : n.Contains("screenglow") ? face :
                            n.Contains("paintedred") ? needle : n.Contains("brass") || n.Contains("hazard") ? brass :
                            n.Contains("steel") ? PbrMats["IndustrialMetal"] : matWorld;
                    }
                    r.sharedMaterials = slots;
                }
            }

            PlayerController pc = player.AddComponent<PlayerController>();
            pc.SetReferences(camGo.transform, audioBank);

            PlayerInteractor pi = player.AddComponent<PlayerInteractor>();
            pi.SetCamera(cam);

            DistractionThrower dt = player.AddComponent<DistractionThrower>();
            dt.SetReferences(nutPrefab, camGo.transform, audioBank);

            SonarWaveManager swm = player.AddComponent<SonarWaveManager>();
            swm.SetReferences(player.transform, vmPivot.transform, pulseLed, audioBank);
            swm.BindInstrument(pc, FindChildContains(vmPivot.transform, "ChargeNeedle"), spot);

            return new PlayerBundle
            {
                root = player,
                controller = pc,
                interactor = pi,
                thrower = dt,
                sonar = swm,
                cameraPivot = camGo.transform,
                camera = cam,
                viewmodelRoot = vmPivot
            };
        }

        private static AnimatorController BuildBlindStalkerController()
        {
            if (AssetDatabase.LoadAssetAtPath<AnimatorController>(ControllerPath) != null)
                AssetDatabase.DeleteAsset(ControllerPath);

            AnimatorController controller = AnimatorController.CreateAnimatorControllerAtPath(ControllerPath);
            controller.AddParameter("Speed", AnimatorControllerParameterType.Float);
            controller.AddParameter("IsChasing", AnimatorControllerParameterType.Bool);
            controller.AddParameter("IsInvestigating", AnimatorControllerParameterType.Bool);
            controller.AddParameter("IsSearching", AnimatorControllerParameterType.Bool);
            controller.AddParameter("Listen", AnimatorControllerParameterType.Bool);
            controller.AddParameter("Attack", AnimatorControllerParameterType.Trigger);
            controller.AddParameter("Scream", AnimatorControllerParameterType.Trigger);
            controller.AddParameter("Stun", AnimatorControllerParameterType.Trigger);
            controller.AddParameter("CutsceneBreakout", AnimatorControllerParameterType.Trigger);
            controller.AddParameter("CutsceneStalk", AnimatorControllerParameterType.Trigger);
            controller.AddParameter("KillGrab", AnimatorControllerParameterType.Trigger);

            Dictionary<string, AnimationClip> clips = new Dictionary<string, AnimationClip>();
            UnityEngine.Object[] subAssets = AssetDatabase.LoadAllAssetsAtPath(MonsterFbx);
            foreach (UnityEngine.Object obj in subAssets)
            {
                if (obj is AnimationClip clip && !clip.name.StartsWith("__preview__"))
                {
                    // Normalize clip name in case FBX exporter prefixes armature name (e.g. "BlindStalker_Rig|Idle_Listen")
                    string key = clip.name.Contains("|") ? clip.name.Substring(clip.name.LastIndexOf('|') + 1) : clip.name;
                    if (!clips.ContainsKey(key))
                        clips.Add(key, clip);
                }
            }

            AnimatorStateMachine sm = controller.layers[0].stateMachine;
            AnimatorState sIdle = AddAnimState(sm, "Idle_Listen", FindClip(clips, "Idle_Listen"), new Vector3(260, 120));
            AnimatorState sWalk = AddAnimState(sm, "Walk_Stalk", FindClip(clips, "Walk_Stalk"), new Vector3(520, 40));
            AnimatorState sRun = AddAnimState(sm, "Run_Chase", FindClip(clips, "Run_Chase"), new Vector3(520, 180));
            AnimatorState sInvestigate = AddAnimState(sm, "Investigate_Sniff", FindClip(clips, "Investigate_Sniff"), new Vector3(260, -20));
            AnimatorState sSearch = AddAnimState(sm, "Search_Sweep", FindClip(clips, "Search_Sweep"), new Vector3(260, -140));
            AnimatorState sListen = AddAnimState(sm, "Listen_Triangulate", FindClip(clips, "Listen_Triangulate"), new Vector3(30, 100));
            AnimationClip track = FindClip(clips, "Track_Low");
            if (track == null || !track.isLooping) throw new InvalidDataException("Invalid Track_Low loop");
            // Stationary sniff/sweep poses blend to grounded steps while the agent moves.
            BlendSearchMotion(controller, sInvestigate, track);
            BlendSearchMotion(controller, sSearch, track);
            sWalk.speed = 1.32f;
            sRun.speed = 1.22f;
            AnimatorState sScream = AddAnimState(sm, "Scream_Alert", FindClip(clips, "Scream_Alert"), new Vector3(520, -100));
            AnimatorState sAttack = AddAnimState(sm, "Attack_Lunge", FindClip(clips, "Attack_Lunge"), new Vector3(260, 260));
            AnimatorState sStun = AddAnimState(sm, "Stun_SonarRecoil", FindClip(clips, "Stun_SonarRecoil"), new Vector3(520, 280));
            AnimatorState sPodBreakout = AddAnimState(sm, "Cutscene_PodBreakout", FindClip(clips, "Cutscene_PodBreakout"), new Vector3(760, -120));
            AnimatorState sCorridorStalk = AddAnimState(sm, "Cutscene_CorridorStalk", FindClip(clips, "Cutscene_CorridorStalk"), new Vector3(760, 20));
            AnimatorState sKillGrab = AddAnimState(sm, "Cutscene_KillGrab", FindClip(clips, "Cutscene_KillGrab"), new Vector3(760, 160));
            sStun.speed = 0.72f;
            sm.defaultState = sIdle;
            foreach (AnimatorState source in new[] { sIdle, sWalk, sInvestigate, sSearch, sRun })
                AddBoolTransition(source, sListen, "Listen", true);
            AddBoolTransition(sListen, sIdle, "Listen", false);

            // Core locomotion transitions
            AddCondTransition(sIdle, sWalk, AnimatorConditionMode.Greater, 0.25f, "Speed");
            AddCondTransition(sWalk, sIdle, AnimatorConditionMode.Less, 0.2f, "Speed");

            AddBoolTransition(sIdle, sInvestigate, "IsInvestigating", true);
            AddBoolTransition(sWalk, sInvestigate, "IsInvestigating", true);
            AddBoolTransition(sInvestigate, sIdle, "IsInvestigating", false);

            AddBoolTransition(sIdle, sSearch, "IsSearching", true);
            AddBoolTransition(sWalk, sSearch, "IsSearching", true);
            AddBoolTransition(sSearch, sIdle, "IsSearching", false);
            AddBoolTransition(sSearch, sRun, "IsChasing", true);

            AddBoolTransition(sIdle, sRun, "IsChasing", true);
            AddBoolTransition(sWalk, sRun, "IsChasing", true);
            AddBoolTransition(sInvestigate, sRun, "IsChasing", true);
            AddBoolTransition(sRun, sWalk, "IsChasing", false);

            // AnyState triggers for Scream_Alert & Attack_Lunge
            AnimatorStateTransition tScream = sm.AddAnyStateTransition(sScream);
            tScream.hasExitTime = false;
            tScream.duration = 0.1f;
            tScream.canTransitionToSelf = false;
            tScream.AddCondition(AnimatorConditionMode.If, 0f, "Scream");

            AnimatorStateTransition sToRun = sScream.AddTransition(sRun);
            sToRun.hasExitTime = true;
            sToRun.exitTime = 0.85f;
            sToRun.duration = 0.15f;

            AnimatorStateTransition tAttack = sm.AddAnyStateTransition(sAttack);
            tAttack.hasExitTime = false;
            tAttack.duration = 0.08f;
            tAttack.canTransitionToSelf = false;
            tAttack.AddCondition(AnimatorConditionMode.If, 0f, "Attack");

            AnimatorStateTransition aToIdle = sAttack.AddTransition(sIdle);
            aToIdle.hasExitTime = true;
            aToIdle.exitTime = 0.92f;
            aToIdle.duration = 0.18f;

            // AnyState triggers for Stun_SonarRecoil & 3 Cutscene clips
            AnimatorStateTransition tStun = sm.AddAnyStateTransition(sStun);
            tStun.hasExitTime = false;
            tStun.duration = 0.08f;
            tStun.canTransitionToSelf = false;
            tStun.AddCondition(AnimatorConditionMode.If, 0f, "Stun");
            AnimatorStateTransition stToSearch = sStun.AddTransition(sSearch);
            stToSearch.hasExitTime = true;
            stToSearch.exitTime = 0.95f;
            stToSearch.duration = 0.18f;

            AnimatorStateTransition tPod = sm.AddAnyStateTransition(sPodBreakout);
            tPod.hasExitTime = false;
            tPod.duration = 0.06f;
            tPod.canTransitionToSelf = false;
            tPod.AddCondition(AnimatorConditionMode.If, 0f, "CutsceneBreakout");
            AnimatorStateTransition podToIdle = sPodBreakout.AddTransition(sIdle);
            podToIdle.hasExitTime = true;
            podToIdle.exitTime = 0.96f;
            podToIdle.duration = 0.2f;

            AnimatorStateTransition tCorridor = sm.AddAnyStateTransition(sCorridorStalk);
            tCorridor.hasExitTime = false;
            tCorridor.duration = 0.12f;
            tCorridor.canTransitionToSelf = false;
            tCorridor.AddCondition(AnimatorConditionMode.If, 0f, "CutsceneStalk");
            AnimatorStateTransition corToIdle = sCorridorStalk.AddTransition(sIdle);
            corToIdle.hasExitTime = true;
            corToIdle.exitTime = 0.96f;
            corToIdle.duration = 0.2f;

            AnimatorStateTransition tKill = sm.AddAnyStateTransition(sKillGrab);
            tKill.hasExitTime = false;
            tKill.duration = 0.05f;
            tKill.canTransitionToSelf = false;
            tKill.AddCondition(AnimatorConditionMode.If, 0f, "KillGrab");

            EditorUtility.SetDirty(controller);
            Debug.Log($"[EchoOfFloor] BlindStalker.controller built with {clips.Count}/13 FBX clips: {string.Join(", ", clips.Keys)}");
            return controller;
        }

        private static void BlendSearchMotion(AnimatorController controller, AnimatorState state, AnimationClip stride)
        {
            var blend = new BlendTree { name = state.name + "_Movement", blendType = BlendTreeType.Simple1D,
                blendParameter = "Speed", useAutomaticThresholds = false };
            AssetDatabase.AddObjectToAsset(blend, controller);
            blend.AddChild(state.motion, 0.1f);
            blend.AddChild(stride, 1.7f);
            state.motion = blend;
        }

        private static AnimationClip FindClip(Dictionary<string, AnimationClip> clips, string exact)
        {
            if (clips.TryGetValue(exact, out AnimationClip c)) return c;
            foreach (var kv in clips)
                if (kv.Key.IndexOf(exact, StringComparison.OrdinalIgnoreCase) >= 0)
                    return kv.Value;
            return null;
        }

        private static AnimatorState AddAnimState(AnimatorStateMachine sm, string name, AnimationClip clip, Vector3 pos)
        {
            if (clip == null || (EchoOfFloorAssetOptimizer.Loops(name) && !clip.isLooping))
                throw new InvalidDataException("Missing or incorrectly looped animation " + name);
            AnimatorState st = sm.AddState(name, pos);
            st.motion = clip;
            return st;
        }

        private static void AddCondTransition(AnimatorState from, AnimatorState to, AnimatorConditionMode mode, float threshold, string param)
        {
            AnimatorStateTransition t = from.AddTransition(to);
            t.hasExitTime = false;
            t.duration = 0.18f;
            t.AddCondition(mode, threshold, param);
        }

        private static void AddBoolTransition(AnimatorState from, AnimatorState to, string param, bool value)
        {
            AnimatorStateTransition t = from.AddTransition(to);
            t.hasExitTime = false;
            t.hasFixedDuration = true;
            t.duration = 0.14f;
            t.AddCondition(value ? AnimatorConditionMode.If : AnimatorConditionMode.IfNot, 0f, param);
        }

        private static BlindMonsterAI BuildMonster(Transform spawn, Transform[] waypoints, PlayerController player,
            AnimatorController controller, Material matWorld, Material matRed, HorrorAudioBank audioBank)
        {
            GameObject monster = InstantiateAsset(MonsterFbx, "BlindStalker", null);
            if (monster == null)
                monster = GameObject.CreatePrimitive(PrimitiveType.Capsule);

            monster.tag = "Monster";
            SetLayerRecursive(monster, LayerMonster);
            if (spawn != null)
                monster.transform.SetPositionAndRotation(spawn.position, spawn.rotation);

            ApplyWorldMaterialRecursive(monster, matWorld, matWorld, matRed, false);

            UnityEngine.AI.NavMeshAgent agent = monster.GetComponent<UnityEngine.AI.NavMeshAgent>();
            if (agent == null) agent = monster.AddComponent<UnityEngine.AI.NavMeshAgent>();
            agent.height = 2.35f;
            agent.radius = 0.45f;
            agent.speed = 2.1f;
            agent.angularSpeed = 240f;
            agent.acceleration = 14f;
            agent.stoppingDistance = 0.8f;
            agent.enabled = false; // Enabled in BlindMonsterAI.Start() after NavMeshSurface.OnEnable() loads Floor01_ResearchWing_NavMesh.asset

            CapsuleCollider cap = monster.GetComponent<CapsuleCollider>();
            if (cap == null) cap = monster.AddComponent<CapsuleCollider>();
            cap.height = 2.35f;
            cap.radius = 0.42f;
            cap.center = new Vector3(0f, 1.18f, 0f);

            Animator anim = monster.GetComponent<Animator>();
            if (anim == null) anim = monster.AddComponent<Animator>();
            anim.runtimeAnimatorController = controller;
            anim.applyRootMotion = false;

            BlindMonsterAI ai = monster.AddComponent<BlindMonsterAI>();
            ai.SetReferences(waypoints, player, anim, audioBank);

            // Attach StalkerEffectsController: head crimson glow, 3D wet breathing, spores & scream/attack burst particles
            Transform headBone = FindChildContains(monster.transform, "Head");
            if (headBone == null) headBone = monster.transform;
            GameObject headFx = new GameObject("StalkerHeadFX");
            headFx.transform.SetParent(headBone, false);
            headFx.transform.localPosition = headBone == monster.transform ? new Vector3(0f, 2.0f, 0.25f) : new Vector3(0f, 0.36f, 0.12f);

            Light crimsonLight = headFx.AddComponent<Light>();
            crimsonLight.type = LightType.Point;
            crimsonLight.color = new Color(1.0f, 0.09f, 0.14f);
            crimsonLight.intensity = 0.19f;
            crimsonLight.range = 6.5f;
            crimsonLight.shadows = LightShadows.None;

            AudioSource breathSrc = headFx.AddComponent<AudioSource>();
            breathSrc.playOnAwake = false;
            breathSrc.loop = true;
            breathSrc.spatialBlend = 1f;
            breathSrc.rolloffMode = AudioRolloffMode.Logarithmic;
            breathSrc.minDistance = 1.4f;
            breathSrc.maxDistance = 16f;
            if (audioBank != null && audioBank.monsterBreathLoop != null)
                breathSrc.clip = audioBank.monsterBreathLoop;

            ParticleSystem spores = CreateStalkerParticleSystem("StalkerSpores", monster.transform, new Vector3(0f, 1.35f, 0f),
                new Color(0.28f, 0.08f, 0.11f, 0.55f), 0.07f, 1.8f, 10f, true);
            ParticleSystem burst = CreateStalkerParticleSystem("StalkerAcousticBurst", headFx.transform, Vector3.zero,
                new Color(1.0f, 0.14f, 0.20f, 0.85f), 0.11f, 0.75f, 0f, false);

            StalkerEffectsController fx = monster.AddComponent<StalkerEffectsController>();
            fx.Setup(headBone, crimsonLight, breathSrc, spores, burst, player, audioBank);
            ai.SetEffects(fx);
            return ai;
        }

        private static ParticleSystem CreateStalkerParticleSystem(string name, Transform parent, Vector3 localPos,
            Color color, float startSize, float lifetime, float rateOverTime, bool loop)
        {
            GameObject go = new GameObject(name);
            go.transform.SetParent(parent, false);
            go.transform.localPosition = localPos;
            ParticleSystem ps = go.AddComponent<ParticleSystem>();

            ParticleSystemRenderer particleRenderer = go.GetComponent<ParticleSystemRenderer>();
            particleRenderer.sharedMaterial = AirMaterial("Airborne");
            particleRenderer.shadowCastingMode = ShadowCastingMode.Off;
            var main = ps.main;
            main.loop = loop;
            main.playOnAwake = loop;
            main.startLifetime = lifetime;
            main.startSize = startSize;
            main.startSpeed = loop ? 0.35f : 4.2f;
            main.startColor = color;
            main.maxParticles = loop ? 40 : 60;
            main.simulationSpace = ParticleSystemSimulationSpace.World;

            var emission = ps.emission;
            emission.rateOverTime = rateOverTime;

            var shape = ps.shape;
            shape.enabled = true;
            shape.shapeType = ParticleSystemShapeType.Sphere;
            shape.radius = loop ? 0.65f : 0.22f;

            var colOverLife = ps.colorOverLifetime;
            colOverLife.enabled = true;
            Gradient grad = new Gradient();
            grad.SetKeys(
                new[] { new GradientColorKey(Color.white, 0f), new GradientColorKey(Color.white, 1f) },
                new[] { new GradientAlphaKey(0f, 0f), new GradientAlphaKey(1f, 0.13f), new GradientAlphaKey(0f, 1f) });
            colOverLife.color = grad;

            return ps;
        }

        private static void BuildBreaker(string anchorName, Transform anchor, Transform parent, Material matWorld, Material matRed, HorrorAudioBank bank)
        {
            GameObject go = InstantiateAsset($"{PropsDir}/Prop_BreakerBox.fbx", anchorName.Replace("Anchor_", ""), parent);
            if (go == null) return;

            go.transform.SetPositionAndRotation(anchor.position, anchor.rotation);
            go.tag = "Interactable";
            SetLayerRecursive(go, LayerInteractable);

            Transform lever = FindChildContains(go.transform, "LeverPivot");
            Transform ledTf = FindChildContains(go.transform, "IndicatorLED");
            Renderer ledRenderer = ledTf != null ? ledTf.GetComponentInChildren<Renderer>(true) : null;

            ApplyWorldMaterialRecursive(go, matWorld, matWorld, matRed, false);
            if (ledRenderer != null) ledRenderer.sharedMaterial = matRed;

            EnsureBoxColliderFromRenderers(go, false, 0.12f);

            BreakerSwitch sw = go.AddComponent<BreakerSwitch>();
            sw.Setup(lever, ledRenderer, bank);
        }

        private static void BuildLocker(string anchorName, Transform anchor, Transform parent, Material matWorld, HorrorAudioBank bank)
        {
            GameObject go = InstantiateAsset($"{PropsDir}/Prop_HidingLocker.fbx", anchorName.Replace("Anchor_", ""), parent);
            if (go == null) return;

            go.transform.SetPositionAndRotation(anchor.position, anchor.rotation);
            go.tag = "HidingLocker";
            SetLayerRecursive(go, LayerInteractable);
            ApplyWorldMaterialRecursive(go, matWorld, matWorld, matWorld, false);

            Transform door = FindChildContains(go.transform, "DoorPivot");
            GameObject inside = new GameObject("InsideAnchor");
            inside.transform.SetParent(go.transform, false);
            inside.transform.localPosition = new Vector3(0f, 0.05f, 0.02f);
            inside.transform.localRotation = Quaternion.identity;

            GameObject exit = new GameObject("ExitAnchor");
            exit.transform.SetParent(go.transform, false);
            exit.transform.localPosition = new Vector3(0f, 0.05f, 1.15f);
            exit.transform.localRotation = Quaternion.identity;

            EnsureBoxColliderFromRenderers(go, false, 0.02f);

            HidingLocker hl = go.AddComponent<HidingLocker>();
            hl.Setup(door, inside.transform, exit.transform, bank);
        }

        private static void BuildElevator(Transform anchor, Transform parent, Material matWorld, Material matRed, HorrorAudioBank bank)
        {
            GameObject go = InstantiateAsset($"{PropsDir}/Prop_ElevatorDoors.fbx", "Elevator_Exit", parent);
            if (go == null) return;

            go.transform.SetPositionAndRotation(anchor.position, anchor.rotation);
            go.tag = "Interactable";
            SetLayerRecursive(go, LayerInteractable);
            ApplyWorldMaterialRecursive(go, matWorld, matWorld, matRed, false);

            Transform left = FindChildContains(go.transform, "DoorLeft");
            Transform right = FindChildContains(go.transform, "DoorRight");
            // FBX axis conversion can mirror the local X axis. Animate outward.
            bool mirrored = left != null && right != null && left.localPosition.x > right.localPosition.x;
            if (mirrored) (left, right) = (right, left);

            // The model's panel is merged into the portal. Give the status bar
            // a dedicated renderer so its colour never tints the door frame.
            GameObject bar = GameObject.CreatePrimitive(PrimitiveType.Cube);
            UnityEngine.Object.DestroyImmediate(bar.GetComponent<BoxCollider>());
            bar.name = "LiftStatus";
            bar.transform.SetParent(go.transform, false);
            bar.transform.localPosition = new Vector3(0f, 2.43f, 0.336f);
            bar.transform.localScale = new Vector3(0.72f, 0.07f, 0.012f);
            Renderer indicator = bar.GetComponent<Renderer>();
            indicator.sharedMaterial = matRed;
            indicator.shadowCastingMode = ShadowCastingMode.Off;

            // Put solid sliding colliders & carving NavMeshObstacles on DoorLeft / DoorRight so doorway opens cleanly
            if (left != null)
            {
                EnsureBoxColliderFromRenderers(left.gameObject, false, 0.0f);
                var obsL = left.gameObject.GetComponent<UnityEngine.AI.NavMeshObstacle>();
                if (obsL == null) obsL = left.gameObject.AddComponent<UnityEngine.AI.NavMeshObstacle>();
                obsL.carving = true;
            }
            if (right != null)
            {
                EnsureBoxColliderFromRenderers(right.gameObject, false, 0.0f);
                var obsR = right.gameObject.GetComponent<UnityEngine.AI.NavMeshObstacle>();
                if (obsR == null) obsR = right.gameObject.AddComponent<UnityEngine.AI.NavMeshObstacle>();
                obsR.carving = true;
            }

            // Non-trigger call button collider on right jamb so [E] raycast hits cleanly without blocking doorway or triggering victory early
            GameObject callPanel = new GameObject("CallButtonCollider");
            callPanel.transform.SetParent(go.transform, false);
            callPanel.transform.localPosition = new Vector3(mirrored ? -1.07f : 1.07f, 1.24f, 0.27f);
            callPanel.layer = LayerInteractable;
            BoxCollider callCol = callPanel.AddComponent<BoxCollider>();
            callCol.size = new Vector3(0.55f, 1.2f, 0.45f);
            callCol.isTrigger = false;

            // Kinematic Rigidbody ensures child ElevatorEscapeTrigger events fire ElevatorController.OnTriggerStay
            Rigidbody rb = go.GetComponent<Rigidbody>();
            if (rb == null) rb = go.AddComponent<Rigidbody>();
            rb.isKinematic = true;
            rb.useGravity = false;

            // Victory escape trigger sitting strictly inside the shaft threshold
            GameObject triggerGo = new GameObject("ElevatorEscapeTrigger");
            triggerGo.transform.SetParent(go.transform, false);
            triggerGo.transform.localPosition = new Vector3(0f, 1.3f, -0.55f);
            BoxCollider trig = triggerGo.AddComponent<BoxCollider>();
            trig.size = new Vector3(2.2f, 2.5f, 1.4f);
            trig.isTrigger = true;

            ElevatorController ec = go.AddComponent<ElevatorController>();
            ec.Setup(left, right, indicator, bank);
        }

        private static void BuildPropFromAnchor(string anchorName, Transform anchor, Transform parent,
            Material matWorld, Material matAmber, Material matRed, Material matCyan)
        {
            // Strip "Anchor_Prop_" prefix and trailing "_NN" index (e.g. Anchor_Prop_ServerRack_01 -> ServerRack)
            string baseName = anchorName.Substring("Anchor_Prop_".Length);
            baseName = Regex.Replace(baseName, @"_\d+$", string.Empty);

            string fbxPath = $"{PropsDir}/Prop_{baseName}.fbx";
            GameObject go = InstantiateAsset(fbxPath, anchorName.Replace("Anchor_Prop_", ""), parent);
            if (go == null)
            {
                Debug.LogWarning($"[EchoOfFloor] Missing prop FBX for {anchorName}: {fbxPath}");
                return;
            }

            go.transform.SetPositionAndRotation(anchor.position, anchor.rotation);

            Material accent = baseName.Contains("EmergencyLight") ? matRed
                : (baseName.Contains("ServerRack") || baseName.Contains("ContainmentPod") ? matCyan : matAmber);
            ApplyWorldMaterialRecursive(go, matWorld, matCyan, accent, false);
            MarkStaticRecursive(go, PropStaticFlags);

            // High wall-mounted lights shouldn't block navigation/movement
            if (!baseName.Contains("EmergencyLight"))
            {
                // Use the work surface, not the tops of lamps/monitors, for
                // line of sight and player collision at recorder locations.
                if (baseName == "SecurityDesk")
                {
                    AddFurnitureBox(go, new Vector3(0f, 0.40f, -0.40f), new Vector3(2.40f, 0.80f, 0.80f));
                    AddFurnitureBox(go, new Vector3(-0.84f, 0.40f, 0.40f), new Vector3(0.72f, 0.80f, 0.80f));
                }
                else if (baseName == "LabBench")
                    AddFurnitureBox(go, new Vector3(0f, 0.45f, 0f), new Vector3(2f, 0.90f, 0.85f));
                else
                    EnsureBoxColliderFromRenderers(go, false, 0f);
                go.layer = LayerAcousticObstacle;
                go.tag = "AcousticObstacle";
            }
        }

        private static void AddFurnitureBox(GameObject go, Vector3 center, Vector3 size)
        {
            var box = go.AddComponent<BoxCollider>();
            box.center = center;
            box.size = size;
        }

        private static StoryManager BuildStoryManager(Transform parent)
        {
            GameObject smGo = new GameObject("StoryManager");
            smGo.transform.SetParent(parent, false);
            AudioSource voSrc = smGo.AddComponent<AudioSource>();
            voSrc.spatialBlend = 0f;
            voSrc.playOnAwake = false;
            voSrc.loop = false;
            voSrc.ignoreListenerPause = true;

            StoryManager sm = smGo.AddComponent<StoryManager>();
            sm.SetAudioSource(voSrc);

            List<StoryLine> lines = new List<StoryLine>();
            TextAsset jsonAsset = AssetDatabase.LoadAssetAtPath<TextAsset>("Assets/Data/StoryScript.json");
            if (jsonAsset != null)
            {
                StoryScriptJson data = JsonUtility.FromJson<StoryScriptJson>(jsonAsset.text);
                if (data != null && data.lines != null)
                {
                    foreach (StoryLineJson l in data.lines)
                    {
                        AudioClip clip = AssetDatabase.LoadAssetAtPath<AudioClip>(l.audio_path);
                        lines.Add(new StoryLine
                        {
                            id = l.id,
                            speakerName = l.speaker_name,
                            subtitleRu = l.subtitle_ru,
                            clip = clip,
                            fallbackDuration = clip != null ? Mathf.Max(clip.length, 3.0f) : 5.5f,
                            isUrgent = l.is_urgent
                        });
                    }
                }
            }

            if (lines.Count == 0)
            {
                Debug.LogWarning("[EchoOfFloor] StoryScript.json missing or empty; StoryManager has 0 lines.");
            }
            else
            {
                Debug.Log($"[EchoOfFloor] StoryManager wired with {lines.Count} ElevenLabs lines ({lines.Count(x => x.clip != null)} MP3 clips loaded).");
            }

            sm.SetLines(lines.ToArray());
            return sm;
        }

        private static void PlaceAudioLogStations(Dictionary<string, Transform> anchors, Transform parent,
            Material matWorld, Material matAmber, HorrorAudioBank bank)
        {
            // 1. Security Desk -> vo_03_morozova_log1
            Transform log1 = GetAnchor(anchors, "Anchor_StoryLog_01");
            SpawnAudioLog("AudioLog_01_Security",
                log1 != null ? log1 : GetAnchor(anchors, "Anchor_Prop_SecurityDesk_01"),
                log1 != null ? new Vector3(-0.15f, -0.019f, -0.39f) : new Vector3(0.45f, 0.84f, 0.0f),
                "vo_03_morozova_log1", "Запись д-ра Морозовой #1",
                parent, matWorld, matAmber, bank);

            // 2. Anechoic Lab Bench -> vo_05_morozova_log2
            Transform log2 = GetAnchor(anchors, "Anchor_StoryLog_02");
            SpawnAudioLog("AudioLog_02_Anechoic",
                log2 != null ? log2 : GetAnchor(anchors, "Anchor_Prop_LabBench_02"),
                log2 != null ? new Vector3(0f, 0.081f, 0f) : new Vector3(-0.35f, 0.92f, 0.0f),
                "vo_05_morozova_log2", "Запись д-ра Морозовой #2",
                parent, matWorld, matAmber, bank);

            // 3. Containment Cryo Bay -> vo_07_morozova_log3
            Transform log3 = GetAnchor(anchors, "Anchor_StoryLog_03");
            SpawnAudioLog("AudioLog_03_Containment",
                log3 != null ? log3 : GetAnchor(anchors, "Anchor_MonsterSpawn"),
                new Vector3(0.0f, 0.034f, 0.0f),
                "vo_07_morozova_log3", "Запись д-ра Морозовой #3",
                parent, matWorld, matAmber, bank);

            // 4. Cold Storage (Sector B) -> vo_13_morozova_log4
            Transform log4 = GetAnchor(anchors, "Anchor_StoryLog_04");
            SpawnAudioLog("AudioLog_04_ColdStorage",
                log4 != null ? log4 : GetAnchor(anchors, "Anchor_Waypoint_16"),
                new Vector3(0.0f, log4 != null ? 0.081f : 0.034f, 0.27f),
                "vo_13_morozova_log4", "Запись д-ра Морозовой #4",
                parent, matWorld, matAmber, bank);

            // 5. Medical Infirmary (Sector C1) -> vo_14_morozova_log5
            Transform log5 = GetAnchor(anchors, "Anchor_StoryLog_05");
            SpawnAudioLog("AudioLog_05_MedicalInfirmary",
                log5 != null ? log5 : GetAnchor(anchors, "Anchor_Waypoint_21"),
                new Vector3(0.0f, log5 != null ? 0.081f : 0.034f, -0.12f),
                "vo_14_morozova_log5", "Запись д-ра Морозовой #5",
                parent, matWorld, matAmber, bank);
        }

        private static CutsceneDirector BuildCutsceneDirectorAndTriggers(
            Transform systemsParent,
            Transform interactablesParent,
            Dictionary<string, Transform> anchors,
            PlayerBundle playerBundle,
            BlindMonsterAI monsterAi,
            StoryManager storyMgr,
            HorrorAudioBank audioBank,
            Transform elevatorAnchor)
        {
            Transform podAnchor = GetAnchor(anchors, "Anchor_Cutscene_PodBreach");
            Transform corridorAnchor = GetAnchor(anchors, "Anchor_Cutscene_CorridorSighting");

            GameObject cdGo = new GameObject("CutsceneDirector");
            cdGo.transform.SetParent(systemsParent, false);
            CutsceneDirector director = cdGo.AddComponent<CutsceneDirector>();
            director.SetReferences(
                playerBundle.controller,
                playerBundle.cameraPivot,
                playerBundle.camera,
                monsterAi,
                storyMgr,
                audioBank,
                podAnchor,
                corridorAnchor,
                elevatorAnchor);

            // 1. Containment Pod Breach trigger near Bay doorway
            Transform podTrigRef = GetAnchor(anchors, "Anchor_Waypoint_10");
            SpawnStoryTrigger("Trigger_PodBreach", podTrigRef != null ? podTrigRef : podAnchor,
                new Vector3(4.2f, 3.0f, 4.2f), StoryEventType.PodBreachCutscene, podAnchor, podAnchor, "vo_11_artem_pod_breach", interactablesParent);

            // 2. North Decon Corridor sighting trigger looking west down 44m corridor
            Transform corTrigRef = GetAnchor(anchors, "Anchor_Waypoint_14");
            SpawnStoryTrigger("Trigger_CorridorSighting", corTrigRef != null ? corTrigRef : corridorAnchor,
                new Vector3(4.8f, 3.2f, 4.8f), StoryEventType.CorridorSightingCutscene, corridorAnchor, corridorAnchor, "vo_12_artem_corridor_sighting", interactablesParent);

            // 3. Sector B alert volume near east end of North Corridor
            Transform secBRef = GetAnchor(anchors, "Anchor_Waypoint_15");
            SpawnStoryTrigger("Trigger_SectorB_Breach", secBRef,
                new Vector3(5.0f, 3.2f, 5.0f), StoryEventType.SectorBreachAlert, null, null, "vo_16_pa_sector_breach", interactablesParent);

            Debug.Log("[EchoOfFloor] CutsceneDirector + 3 StoryEventTrigger zones wired.");
            return director;
        }

        private static void EnsureSceneEventSystem()
        {
            if (UnityEngine.Object.FindObjectOfType<UnityEngine.EventSystems.EventSystem>() != null)
                return;

            GameObject esGo = new GameObject("EventSystem");
            esGo.AddComponent<UnityEngine.EventSystems.EventSystem>();
            esGo.AddComponent<UnityEngine.EventSystems.StandaloneInputModule>();
        }

        private static Camera BuildMenuCamera(Dictionary<string, Transform> anchors)
        {
            Transform camRef = GetAnchor(anchors, "Anchor_Waypoint_14");
            Transform lookRef = GetAnchor(anchors, "Anchor_Cutscene_CorridorSighting");

            GameObject go = new GameObject("MenuCamera");
            Vector3 pos = camRef != null ? camRef.position + Vector3.up * 1.32f : new Vector3(0f, 1.52f, 20f);
            Vector3 target = lookRef != null ? lookRef.position + Vector3.up * 1.35f : pos + Vector3.left * 18f;
            go.transform.position = pos;
            go.transform.rotation = Quaternion.LookRotation((target - pos).normalized);

            Camera cam = go.AddComponent<Camera>();
            cam.clearFlags = CameraClearFlags.SolidColor;
            cam.backgroundColor = Color.black;
            cam.nearClipPlane = 0.08f;
            cam.farClipPlane = 95f;
            cam.fieldOfView = 47f;
            // Leave the dark near wall for the menu column. Frame the creature to the right.
            go.transform.rotation *= Quaternion.Euler(2f, -14f, 0f);

            UniversalAdditionalCameraData camData = go.GetComponent<UniversalAdditionalCameraData>();
            if (camData == null) camData = go.AddComponent<UniversalAdditionalCameraData>();
            camData.renderPostProcessing = true;
            camData.renderType = CameraRenderType.Base;
            camData.volumeLayerMask = ~0;

            // These two sources travel with the menu rig and switch off with it.
            // Grazing light picks up the ridges without flooding the corridor.
            Vector3 axis = (target - pos).normalized;
            Vector3 side = Vector3.Cross(Vector3.up, axis);
            Vector3 mark = pos + axis * GameMenuController.ShowcaseDistance;
            void PortraitLight(string label, Vector3 position, Color color, float energy)
            {
                Light light = new GameObject(label).AddComponent<Light>();
                light.transform.SetParent(go.transform, false);
                light.transform.SetPositionAndRotation(position, Quaternion.LookRotation(mark - position));
                light.type = LightType.Spot;
                light.color = color;
                light.intensity = energy;
                light.range = 5.2f;
                light.spotAngle = 96f;
                light.innerSpotAngle = 52f;
            }
            PortraitLight("DeconRim", mark + axis * 1.4f - side * 1.2f + Vector3.up * 1.22f,
                new Color(0.37f, 0.79f, 1f), 29f);
            PortraitLight("DeconKey", mark - axis * 1.95f + side * 1.25f + Vector3.up * 0.83f,
                new Color(0.92f, 0.68f, 0.49f), 11f);

            go.AddComponent<AudioListener>();
            go.SetActive(false); // Enabled automatically by GameMenuController on MainMenu
            return cam;
        }

        private static void SpawnStoryTrigger(string name, Transform refAnchor, Vector3 size,
            StoryEventType type, Transform stageAnchor, Transform lookTarget, string voId, Transform parent)
        {
            if (refAnchor == null)
                return;

            GameObject go = new GameObject(name);
            go.transform.SetParent(parent, false);
            go.transform.position = refAnchor.position + Vector3.up * (size.y * 0.5f);
            go.layer = 2; // Ignore Raycast

            BoxCollider bc = go.AddComponent<BoxCollider>();
            bc.size = size;
            bc.isTrigger = true;

            StoryEventTrigger trig = go.AddComponent<StoryEventTrigger>();
            trig.Configure(type, stageAnchor, lookTarget, voId);
        }

        private static void SpawnAudioLog(string name, Transform refAnchor, Vector3 localOffset,
            string lineId, string title, Transform parent, Material matWorld, Material matAmber, HorrorAudioBank bank)
        {
            GameObject go = new GameObject(name);
            go.transform.SetParent(parent, false);
            go.tag = "Interactable";
            go.layer = LayerInteractable;

            if (refAnchor != null)
            {
                go.transform.position = refAnchor.TransformPoint(localOffset);
                go.transform.rotation = refAnchor.rotation;
            }

            // Compact industrial dictaphone body
            GameObject body = GameObject.CreatePrimitive(PrimitiveType.Cube);
            body.name = "DictaphoneBody";
            body.transform.SetParent(go.transform, false);
            body.transform.localScale = new Vector3(0.20f, 0.06f, 0.14f);
            body.GetComponent<Renderer>().sharedMaterial = matWorld;
            UnityEngine.Object.DestroyImmediate(body.GetComponent<Collider>());

            // Raised cassette window, take-up spools and transport keys.
            void Detail(string part, PrimitiveType type, Vector3 pos, Vector3 scale, Material finish)
            {
                GameObject piece = GameObject.CreatePrimitive(type);
                UnityEngine.Object.DestroyImmediate(piece.GetComponent<Collider>());
                piece.name = part;
                piece.transform.SetParent(go.transform, false);
                piece.transform.localPosition = pos;
                piece.transform.localScale = scale;
                var surface = piece.GetComponent<Renderer>();
                surface.sharedMaterial = finish;
                surface.shadowCastingMode = ShadowCastingMode.Off;
            }
            Detail("TapeWindow", PrimitiveType.Cube, new Vector3(-0.02f, 0.031f, 0.014f),
                new Vector3(0.124f, 0.005f, 0.074f), PbrMats["IndustrialMetal"]);
            for (int i = -1; i <= 1; i += 2)
            {
                float x = -0.02f + i * 0.031f;
                Detail("Spool", PrimitiveType.Cylinder, new Vector3(x, 0.035f, 0.014f),
                    new Vector3(0.045f, 0.002f, 0.045f), PbrMats["Bone"]);
                Detail("Hub", PrimitiveType.Cylinder, new Vector3(x, 0.037f, 0.014f),
                    new Vector3(0.014f, 0.002f, 0.014f), matWorld);
            }
            for (int i = 0; i < 5; i++)
                Detail("Key", PrimitiveType.Cube, new Vector3(i * 0.031f - 0.064f, 0.032f, -0.046f),
                    new Vector3(0.025f, 0.01f, 0.022f), i == 4 ? PbrMats["Core"] : PbrMats["IndustrialMetal"]);

            // Glowing amber beacon LED
            GameObject led = GameObject.CreatePrimitive(PrimitiveType.Sphere);
            led.name = "LogBeaconLED";
            led.transform.SetParent(go.transform, false);
            led.transform.localPosition = new Vector3(0.071f, 0.031f, 0.032f);
            led.transform.localScale = new Vector3(0.029f, 0.015f, 0.029f);
            Renderer ledRend = led.GetComponent<Renderer>();
            ledRend.sharedMaterial = matAmber;
            UnityEngine.Object.DestroyImmediate(led.GetComponent<Collider>());

            BoxCollider interactCol = go.AddComponent<BoxCollider>();
            interactCol.size = new Vector3(0.38f, 0.28f, 0.34f);

            SetLayerRecursive(go, LayerInteractable);
            AudioLogPickup pickup = go.AddComponent<AudioLogPickup>();
            pickup.Setup(lineId, title, ledRend, bank);
        }

        private static void BuildPostFxVolume()
        {
            VolumeProfile profile = AssetDatabase.LoadAssetAtPath<VolumeProfile>(PostFxPath);
            if (profile == null)
            {
                profile = ScriptableObject.CreateInstance<VolumeProfile>();
                AssetDatabase.CreateAsset(profile, PostFxPath);
            }

            profile.components.RemoveAll(component => component == null);
            Bloom bloom = EnsureVolumeComponent<Bloom>(profile);
            bloom.threshold.Override(1.05f);
            bloom.scatter.Override(0.62f);
            bloom.intensity.Override(0.23f);

            Vignette vignette = EnsureVolumeComponent<Vignette>(profile);
            vignette.intensity.Override(0.26f);
            vignette.smoothness.Override(0.45f);

            FilmGrain grain = EnsureVolumeComponent<FilmGrain>(profile);
            grain.type.Override(FilmGrainLookup.Medium1);
            grain.intensity.Override(0.13f);

            ChromaticAberration ca = EnsureVolumeComponent<ChromaticAberration>(profile);
            ca.intensity.Override(0.026f);

            ColorAdjustments grading = EnsureVolumeComponent<ColorAdjustments>(profile);
            grading.postExposure.Override(0.75f);
            grading.saturation.Override(-7f);

            Tonemapping tm = EnsureVolumeComponent<Tonemapping>(profile);
            tm.mode.Override(TonemappingMode.ACES);

            foreach (VolumeComponent component in profile.components)
                EditorUtility.SetDirty(component);
            EditorUtility.SetDirty(profile);

            GameObject volGo = new GameObject("GlobalPostFX_Volume");
            Volume vol = volGo.AddComponent<Volume>();
            vol.isGlobal = true;
            vol.priority = 1f;
            vol.sharedProfile = profile;
        }

        private static T EnsureVolumeComponent<T>(VolumeProfile profile) where T : VolumeComponent
        {
            if (profile.TryGet(out T existing))
                return existing;
            T component = profile.Add<T>(false);
            component.name = typeof(T).Name;
            AssetDatabase.AddObjectToAsset(component, profile);
            return component;
        }

        private static void BuildHorrorLightingAndProbes(Dictionary<string, Transform> anchors)
        {
            Transform lightRoot = new GameObject("Lighting_FloorB4").transform;
            Transform probeRoot = new GameObject("ReflectionProbes_FloorB4").transform;

            BuildStripLights(lightRoot);
            int shadowBudget = 0;
            int flickCount = 0;
            foreach (var kv in anchors.OrderBy(k => k.Key))
            {
                if (!kv.Key.StartsWith("Anchor_Prop_EmergencyLight_"))
                    continue;

                Vector3 pos = kv.Value.position + kv.Value.forward * 0.35f;
                bool isContainmentSide = pos.x < -6f && pos.z < -2f; // mapped world coords
                bool isWarm = (flickCount % 3 == 0) && !isContainmentSide;
                Color col = isContainmentSide
                    ? new Color(1.0f, 0.16f, 0.14f)
                    : (isWarm ? new Color(1.0f, 0.62f, 0.24f) : new Color(0.32f, 0.72f, 1.0f));

                GameObject lGo = new GameObject($"EmergencyLight_{kv.Key.Replace("Anchor_Prop_EmergencyLight_", "")}");
                lGo.transform.SetParent(lightRoot, false);
                lGo.transform.position = pos;

                Light l = lGo.AddComponent<Light>();
                l.type = LightType.Point;
                l.color = col;
                l.intensity = isContainmentSide ? 4.2f : 4.8f;
                l.range = 7.8f;
                if (shadowBudget < 5)
                {
                    l.shadows = LightShadows.Soft;
                    l.shadowStrength = 0.85f;
                    shadowBudget++;
                }
                else
                {
                    l.shadows = LightShadows.None;
                }

                if (flickCount == 1 || flickCount == 4 || flickCount == 8)
                {
                    FlickeringLight fl = lGo.AddComponent<FlickeringLight>();
                    fl.Configure(l.intensity, 0.42f, 8.0f + flickCount * 0.5f);
                }
                flickCount++;
            }

            // Key dramatic room accents (Sector A + B + C1 + C2)
            AddRoomPointLight("Light_ContainmentRed", lightRoot, GetAnchor(anchors, "Anchor_MonsterSpawn"),
                new Vector3(0f, 2.75f, 0f), new Color(1.0f, 0.12f, 0.14f), 4.2f, 13.5f, true);
            AddRoomPointLight("Light_AnechoicCyan", lightRoot, GetAnchor(anchors, "Anchor_Prop_AnechoicDish_01"),
                new Vector3(0f, 2.7f, 0f), new Color(0.18f, 0.80f, 1.0f), 2.8f, 12.0f, true);
            AddRoomPointLight("Light_ElevatorAmber", lightRoot, GetAnchor(anchors, "Anchor_Elevator"),
                new Vector3(0f, 2.5f, 1.4f), new Color(1.0f, 0.65f, 0.20f), 3.0f, 10.0f, false);
            AddRoomPointLight("Light_NorthDeconCyan", lightRoot, GetAnchor(anchors, "Anchor_Waypoint_14"),
                new Vector3(0f, 2.7f, 0f), new Color(0.16f, 0.78f, 1.0f), 2.6f, 16.0f, false);
            AddRoomPointLight("Light_ColdStorageBlue", lightRoot, GetAnchor(anchors, "Anchor_Waypoint_16"),
                new Vector3(0f, 2.6f, 0f), new Color(0.24f, 0.68f, 1.0f), 2.5f, 13.0f, false);
            AddRoomPointLight("Light_SubstationAmber", lightRoot, GetAnchor(anchors, "Anchor_Breaker_04"),
                new Vector3(0f, 1.4f, 1.5f), new Color(1.0f, 0.62f, 0.18f), 2.6f, 12.0f, false);
            AddRoomPointLight("Light_DeepSumpGreen", lightRoot, GetAnchor(anchors, "Anchor_Breaker_05"),
                new Vector3(0f, 1.4f, 1.8f), new Color(0.18f, 0.90f, 0.68f), 2.8f, 15.0f, false);
            AddRoomPointLight("Light_MedicalInfirmary", lightRoot, GetAnchor(anchors, "Anchor_Waypoint_21"),
                new Vector3(0f, 2.6f, 0f), new Color(0.75f, 0.88f, 1.0f), 2.3f, 12.0f, false);

            // 9 box-projected real-time Reflection Probes covering ALL 3 sectors (A, B, C1, C2)
            CreateReflectionProbe("Probe_MainSpine", probeRoot, GetAnchor(anchors, "Anchor_Waypoint_06"), new Vector3(24f, 4.0f, 6.5f));
            CreateReflectionProbe("Probe_ContainmentBay", probeRoot, GetAnchor(anchors, "Anchor_MonsterSpawn"), new Vector3(13f, 4.0f, 13f));
            CreateReflectionProbe("Probe_AnechoicLab", probeRoot, GetAnchor(anchors, "Anchor_Prop_AnechoicDish_01"), new Vector3(16f, 4.0f, 12f));
            CreateReflectionProbe("Probe_CentralAtrium", probeRoot, GetAnchor(anchors, "Anchor_Waypoint_04"), new Vector3(12f, 4.0f, 11f));
            CreateReflectionProbe("Probe_FloodedTunnel", probeRoot, GetAnchor(anchors, "Anchor_WaterZone_03"), new Vector3(16f, 4.0f, 7.5f));
            CreateReflectionProbe("Probe_NorthDeconCorridor", probeRoot, GetAnchor(anchors, "Anchor_Waypoint_14"), new Vector3(44f, 4.0f, 5.5f));
            CreateReflectionProbe("Probe_ColdStorage", probeRoot, GetAnchor(anchors, "Anchor_Waypoint_16"), new Vector3(20f, 4.0f, 12f));
            CreateReflectionProbe("Probe_WestTransitSpine", probeRoot, GetAnchor(anchors, "Anchor_Waypoint_19"), new Vector3(7f, 4.0f, 36f));
            CreateReflectionProbe("Probe_DeepFloodedSump", probeRoot, GetAnchor(anchors, "Anchor_Waypoint_26"), new Vector3(14f, 4.5f, 36f));

            Debug.Log($"[EchoOfFloor] PBR lighting built: {flickCount} bulkhead lights ({shadowBudget} soft-shadowed) + 8 hero room lights + 9 box-projected ReflectionProbes.");
        }

        private static void AddRoomPointLight(string name, Transform parent, Transform anchor, Vector3 offset,
            Color color, float intensity, float range, bool softShadows)
        {
            if (anchor == null) return;
            GameObject go = new GameObject(name);
            go.transform.SetParent(parent, false);
            go.transform.position = anchor.TransformPoint(offset);
            Light l = go.AddComponent<Light>();
            l.type = LightType.Point;
            l.color = color;
            l.intensity = intensity;
            l.range = range;
            l.shadows = softShadows ? LightShadows.Soft : LightShadows.None;
            l.shadowStrength = 0.85f;
        }

        private static void CreateReflectionProbe(string name, Transform parent, Transform anchor, Vector3 size)
        {
            if (anchor == null) return;
            GameObject go = new GameObject(name);
            go.transform.SetParent(parent, false);
            go.transform.position = anchor.position + Vector3.up * 1.8f;

            ReflectionProbe probe = go.AddComponent<ReflectionProbe>();
            probe.mode = ReflectionProbeMode.Realtime;
            probe.refreshMode = ReflectionProbeRefreshMode.OnAwake;
            probe.timeSlicingMode = ReflectionProbeTimeSlicingMode.IndividualFaces;
            probe.cullingMask = ~((1 << LayerViewmodel) | (1 << LayerPlayer) | (1 << LayerMonster));
            probe.farClipPlane = 29f;
            probe.resolution = 128;
            probe.boxProjection = true;
            probe.size = size;
            probe.intensity = 0.65f;
            probe.hdr = true;
        }

        private static void BuildReverbZones(Dictionary<string, Transform> anchors)
        {
            Transform root = new GameObject("AudioReverbZones").transform;

            // Anechoic Lab: dead zero-reverb acoustic silence
            AudioReverbZone anechoic = CreateReverbZone("Reverb_AnechoicLab", root,
                GetAnchor(anchors, "Anchor_Prop_AnechoicDish_01"), AudioReverbPreset.User, 4.5f, 8.5f);
            anechoic.room = -10000;
            anechoic.roomHF = -10000;
            anechoic.decayTime = 0.1f;
            anechoic.reflections = -10000;
            anechoic.reverb = -10000;

            // Main Spine & Central Atrium: cavernous echo
            CreateReverbZone("Reverb_MainSpine", root,
                GetAnchor(anchors, "Anchor_Waypoint_06"), AudioReverbPreset.StoneCorridor, 6.0f, 15.0f);
            CreateReverbZone("Reverb_CentralAtrium", root,
                GetAnchor(anchors, "Anchor_Waypoint_04"), AudioReverbPreset.Hallway, 4.5f, 10.5f);

            // Flooded Maintenance Tunnel: wet sewer pipe echo
            CreateReverbZone("Reverb_FloodedTunnel", root,
                GetAnchor(anchors, "Anchor_WaterZone_03"), AudioReverbPreset.SewerPipe, 5.5f, 12.0f);

            // Containment Cryo Bay: metallic hangar resonance
            CreateReverbZone("Reverb_ContainmentBay", root,
                GetAnchor(anchors, "Anchor_MonsterSpawn"), AudioReverbPreset.Hangar, 5.0f, 11.0f);

            // Sector B Cold Storage & Sector C2 Deep Flooded Sump
            CreateReverbZone("Reverb_ColdStorage", root,
                GetAnchor(anchors, "Anchor_Waypoint_16"), AudioReverbPreset.PaddedCell, 6.0f, 14.0f);
            CreateReverbZone("Reverb_DeepFloodedSump", root,
                GetAnchor(anchors, "Anchor_Waypoint_26"), AudioReverbPreset.Cave, 7.5f, 18.0f);
        }

        private static AudioReverbZone CreateReverbZone(string name, Transform parent, Transform anchor,
            AudioReverbPreset preset, float minDist, float maxDist)
        {
            GameObject go = new GameObject(name);
            go.transform.SetParent(parent, false);
            if (anchor != null)
                go.transform.position = anchor.position + Vector3.up * 1.5f;

            AudioReverbZone zone = go.AddComponent<AudioReverbZone>();
            zone.reverbPreset = preset;
            zone.minDistance = minDist;
            zone.maxDistance = maxDist;
            return zone;
        }

        [MenuItem("Tools/Echo of Floor/Build Linux Standalone", false, 20)]
        public static void BuildLinuxStandaloneCli()
        {
            BuildFloorB4Scene();

            string buildDir = "Build/Linux";
            Directory.CreateDirectory(buildDir);
            string exePath = Path.Combine(buildDir, "EchoOfFloor.x86_64");

            BuildPlayerOptions opts = new BuildPlayerOptions
            {
                scenes = new[] { ScenePath },
                locationPathName = exePath,
                target = BuildTarget.StandaloneLinux64,
                options = BuildOptions.None
            };

            var report = BuildPipeline.BuildPlayer(opts);
            bool ok = report.summary.result == UnityEditor.Build.Reporting.BuildResult.Succeeded;
            Debug.Log($"[EchoOfFloor] Linux standalone build result: {report.summary.result} -> {exePath}");

            if (Application.isBatchMode)
                EditorApplication.Exit(ok ? 0 : 1);
        }

        private const string NavMeshDataPath = "Assets/Scenes/Floor01_ResearchWing_NavMesh.asset";

        private static void TryBuildNavMesh()
        {
            Type navSurfaceType = Type.GetType("Unity.AI.Navigation.NavMeshSurface, Unity.AI.Navigation");
            if (navSurfaceType == null)
            {
                Debug.LogWarning("[EchoOfFloor] NavMeshSurface type not found; bake NavMesh via Window -> AI -> Navigation.");
                return;
            }

            Physics.SyncTransforms();

            GameObject go = new GameObject("NavMeshSurface_FloorB4");
            go.transform.SetSiblingIndex(0);
            Component surface = go.AddComponent(navSurfaceType);

            // Use PhysicsColliders (FloorB4_Colliders + prop box colliders) and exclude Player/Monster/Viewmodel layers
            PropertyInfo useGeomProp = navSurfaceType.GetProperty("useGeometry");
            if (useGeomProp != null)
                useGeomProp.SetValue(surface, UnityEngine.AI.NavMeshCollectGeometry.PhysicsColliders);

            PropertyInfo layerMaskProp = navSurfaceType.GetProperty("layerMask");
            if (layerMaskProp != null)
            {
                LayerMask mask = (1 << 0) | (1 << LayerInteractable) | (1 << LayerAcousticObstacle);
                layerMaskProp.SetValue(surface, mask);
            }

            MethodInfo buildMethod = navSurfaceType.GetMethod("BuildNavMesh", Type.EmptyTypes);
            buildMethod?.Invoke(surface, null);

            PropertyInfo navDataProp = navSurfaceType.GetProperty("navMeshData");
            UnityEngine.AI.NavMeshData data = navDataProp?.GetValue(surface) as UnityEngine.AI.NavMeshData;
            if (data != null)
            {
                if (AssetDatabase.LoadAssetAtPath<UnityEngine.AI.NavMeshData>(NavMeshDataPath) != null)
                    AssetDatabase.DeleteAsset(NavMeshDataPath);

                AssetDatabase.CreateAsset(data, NavMeshDataPath);
                AssetDatabase.SaveAssets();

                UnityEngine.AI.NavMeshData persisted = AssetDatabase.LoadAssetAtPath<UnityEngine.AI.NavMeshData>(NavMeshDataPath);
                navDataProp.SetValue(surface, persisted);
                EditorUtility.SetDirty(surface);
            }

            UnityEngine.AI.NavMeshTriangulation tri = UnityEngine.AI.NavMesh.CalculateTriangulation();
            int triCount = tri.indices != null ? tri.indices.Length / 3 : 0;
            int vertCount = tri.vertices != null ? tri.vertices.Length : 0;
            Debug.Log($"[EchoOfFloor] NavMesh baked & persisted to {NavMeshDataPath}: {vertCount} verts, {triCount} tris");

            if (data == null || triCount == 0)
            {
                Debug.LogError($"[EchoOfFloor] NavMesh bake failed or produced 0 triangles (data={(data != null ? "OK" : "NULL")}, tris={triCount}).");
                if (Application.isBatchMode)
                    throw new InvalidOperationException("NavMesh bake produced 0 triangles");
            }
        }

        private static void RegisterSceneInBuildSettings(string scenePath)
        {
            List<EditorBuildSettingsScene> scenes = EditorBuildSettings.scenes.ToList();
            if (!scenes.Any(s => s.path == scenePath))
            {
                scenes.Insert(0, new EditorBuildSettingsScene(scenePath, true));
                EditorBuildSettings.scenes = scenes.ToArray();
            }
        }

        private static void EnsureBoxColliderFromRenderers(GameObject go, bool isTrigger, float inflate)
        {
            Renderer[] rends = go.GetComponentsInChildren<Renderer>(true);
            if (rends.Length == 0)
                return;

            // Project each mesh's corners directly into the collider frame. The
            // world AABB swaps width and depth when the prop faces across a hall.
            Matrix4x4 worldToRoot = go.transform.worldToLocalMatrix;
            Bounds local = new Bounds();
            bool first = true;
            foreach (Renderer renderer in rends)
            {
                Matrix4x4 toRoot = worldToRoot * renderer.localToWorldMatrix;
                Bounds bounds = renderer.localBounds;
                Vector3 min = bounds.min, max = bounds.max;
                for (int corner = 0; corner < 8; corner++)
                {
                    var point = toRoot.MultiplyPoint3x4(new Vector3(
                        (corner & 1) == 0 ? min.x : max.x,
                        (corner & 2) == 0 ? min.y : max.y,
                        (corner & 4) == 0 ? min.z : max.z));
                    if (first) local = new Bounds(point, Vector3.zero);
                    else local.Encapsulate(point);
                    first = false;
                }
            }

            BoxCollider bc = go.GetComponent<BoxCollider>();
            if (bc == null) bc = go.AddComponent<BoxCollider>();
            bc.center = local.center;
            bc.size = local.size + Vector3.one * inflate;
            bc.isTrigger = isTrigger;
        }

        private static Transform FindChildContains(Transform root, string token)
        {
            foreach (Transform t in root.GetComponentsInChildren<Transform>(true))
                if (t.name.IndexOf(token, StringComparison.OrdinalIgnoreCase) >= 0)
                    return t;
            return null;
        }

        private static Renderer FindRendererContains(Transform root, string token)
        {
            foreach (Renderer r in root.GetComponentsInChildren<Renderer>(true))
                if (r.name.IndexOf(token, StringComparison.OrdinalIgnoreCase) >= 0)
                    return r;
            return null;
        }

        private static void SetLayerRecursive(GameObject go, int layer)
        {
            go.layer = layer;
            foreach (Transform t in go.transform)
                SetLayerRecursive(t.gameObject, layer);
        }

        private static void SetSerialized(Component target, string fieldName, object value)
        {
            SerializedObject so = new SerializedObject(target);
            SerializedProperty prop = so.FindProperty(fieldName);
            if (prop == null)
                return;

            if (value is int i) prop.intValue = i;
            else if (value is float f) prop.floatValue = f;
            else if (value is bool b) prop.boolValue = b;
            else if (value is string s) prop.stringValue = s;
            else if (value is UnityEngine.Object o) prop.objectReferenceValue = o;

            so.ApplyModifiedPropertiesWithoutUndo();
        }
    }
}
