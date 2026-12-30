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
    /// interactive props, player viewmodel, monster AI, 10 ElevenLabs Russian VO lines,
    /// 3 audio log dictaphones, room-accurate AudioReverbZones, and bakes NavMesh.
    /// Compatible with Unity 2022.3 LTS and Unity 6.
    /// </summary>
    public static class EchoOfFloorSceneBuilder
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
            StaticEditorFlags.OccludeeStatic |
            StaticEditorFlags.NavigationStatic;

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
                    new Color(0.008f, 0.012f, 0.024f, 1f), Color.black, 0f, false);
                Material matWater = EnsureWaterMaterial(MatWaterPath);
                Material matCyan = EnsureSonarMaterial(MatEmissiveCyanPath, "EchoOfFloor/SonarURP",
                    new Color(0.01f, 0.03f, 0.05f, 1f), new Color(0.10f, 0.90f, 1.0f, 1f), 2.4f, false);
                Material matRed = EnsureSonarMaterial(MatEmissiveRedPath, "EchoOfFloor/SonarURP",
                    new Color(0.04f, 0.008f, 0.01f, 1f), new Color(1.0f, 0.14f, 0.16f, 1f), 2.4f, false);
                Material matAmber = EnsureSonarMaterial(MatEmissiveAmberPath, "EchoOfFloor/SonarURP",
                    new Color(0.04f, 0.025f, 0.006f, 1f), new Color(1.0f, 0.68f, 0.16f, 1f), 2.4f, false);
                EnsureSonarMaterial(MatEmissiveGreenPath, "EchoOfFloor/SonarURP",
                    new Color(0.008f, 0.03f, 0.016f, 1f), new Color(0.18f, 1.0f, 0.42f, 1f), 2.4f, false);

                EditorUtility.DisplayProgressBar("Echo of Floor Builder", "Building HorrorAudioBank (13 SFX)...", 0.15f);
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
                EditorUtility.DisplayProgressBar("Echo of Floor Builder", "Generating BlindStalker Animator (6 clips)...", 0.54f);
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

                // 6. Core Systems: GameManager, StoryManager (10 ElevenLabs VO), 3 AudioLogPickups, HorrorHUD
                EditorUtility.DisplayProgressBar("Echo of Floor Builder", "Wiring StoryManager & 10 ElevenLabs VO lines...", 0.78f);
                GameObject systemsRoot = new GameObject("GameSystems");
                GameManager gm = systemsRoot.AddComponent<GameManager>();
                SetSerialized(gm, "breakersRequired", 3);
                SetSerialized(gm, "alarmOrigin", elevatorAnchor != null ? elevatorAnchor : playerBundle.root.transform);
                SetSerialized(gm, "powerSurgeWaveRadius", 48f);
                SetSerialized(gm, "audioBank", audioBank);
                SetSerialized(gm, "player", playerBundle.controller);

                StoryManager storyMgr = BuildStoryManager(systemsRoot.transform);
                PlaceAudioLogStations(anchors, interactablesParent, matWorld, matAmber, audioBank);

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

                // 7. URP Post-Processing Volume & Room-Accurate AudioReverbZones
                EditorUtility.DisplayProgressBar("Echo of Floor Builder", "Configuring Post-FX & AudioReverbZones...", 0.88f);
                BuildPostFxVolume();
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
                        "• 13 SFX в HorrorAudioBank\n" +
                        "• 10 реплик ElevenLabs в StoryManager + 3 диктофона\n" +
                        "• 6 клипов анимаций BlindStalker\n\n" +
                        "Нажмите Play для запуска!",
                        "Отлично");
                }
            }
            catch (Exception ex)
            {
                Debug.LogException(ex);
                if (!Application.isBatchMode)
                {
                    EditorUtility.DisplayDialog("Echo of Floor — Build Error", ex.Message, "OK");
                }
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
            if (urp.scriptableRendererData is UniversalRendererData urd && urd.postProcessData == null)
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

            urp.useSRPBatcher = true;
            urp.shadowDistance = 18f;
            urp.supportsHDR = true;
            urp.renderScale = 1.0f;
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
                if (mat.HasProperty("_GridIntensity")) mat.SetFloat("_GridIntensity", 0.65f);
                if (mat.HasProperty("_EdgeIntensity")) mat.SetFloat("_EdgeIntensity", 1.35f);
                if (mat.HasProperty("_LeadingGlow")) mat.SetFloat("_LeadingGlow", 2.4f);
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

        private static void ConfigureDarkEnvironment()
        {
            RenderSettings.ambientMode = AmbientMode.Flat;
            RenderSettings.ambientLight = Color.black;
            RenderSettings.ambientIntensity = 0f;
            RenderSettings.skybox = null;
            RenderSettings.fog = true;
            RenderSettings.fogMode = FogMode.ExponentialSquared;
            RenderSettings.fogColor = Color.black;
            RenderSettings.fogDensity = 0.035f;
            RenderSettings.reflectionIntensity = 0f;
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
                        mats[i] = matWater;
                    else if (!isArchitecture && (mn.Contains("led_red") || mn.Contains("acousticcore")))
                        mats[i] = matAccent;
                    else
                        mats[i] = matWorld;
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
                GameObjectUtility.SetStaticEditorFlags(go, StaticEditorFlags.NavigationStatic);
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
            cc.radius = 0.38f;
            cc.center = new Vector3(0f, 0.91f, 0f);
            cc.stepOffset = 0.32f;

            GameObject camGo = new GameObject("Main Camera");
            camGo.tag = "MainCamera";
            camGo.transform.SetParent(player.transform, false);
            camGo.transform.localPosition = new Vector3(0f, 1.62f, 0f);
            camGo.transform.localRotation = Quaternion.identity;
            Camera cam = camGo.AddComponent<Camera>();
            cam.clearFlags = CameraClearFlags.SolidColor;
            cam.backgroundColor = Color.black;
            cam.nearClipPlane = 0.08f;
            cam.farClipPlane = 75f;
            cam.fieldOfView = 68f;
            camGo.AddComponent<AudioListener>();

            // Enable URP post-processing on the Base camera and include all volume layers
            UniversalAdditionalCameraData camData = camGo.GetComponent<UniversalAdditionalCameraData>();
            if (camData == null) camData = camGo.AddComponent<UniversalAdditionalCameraData>();
            camData.renderPostProcessing = true;
            camData.renderType = CameraRenderType.Base;
            camData.volumeLayerMask = ~0;

            // Right-hand handheld sonar viewmodel
            GameObject vmPivot = new GameObject("ViewmodelPivot");
            vmPivot.transform.SetParent(camGo.transform, false);
            vmPivot.transform.localPosition = new Vector3(0.27f, -0.22f, 0.44f);
            vmPivot.transform.localRotation = Quaternion.Euler(4f, -8f, 0f);

            Renderer pulseLed = null;
            GameObject sonarModel = InstantiateAsset($"{PropsDir}/Prop_HandheldSonar.fbx", "Prop_HandheldSonar", vmPivot.transform);
            if (sonarModel != null)
            {
                SetLayerRecursive(sonarModel, LayerViewmodel);
                foreach (Renderer r in sonarModel.GetComponentsInChildren<Renderer>(true))
                {
                    if (r.name.Contains("PulseRingLED"))
                    {
                        r.sharedMaterial = matCyan;
                        pulseLed = r;
                    }
                    else
                    {
                        r.sharedMaterial = matWorld;
                    }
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

            return new PlayerBundle
            {
                root = player,
                controller = pc,
                interactor = pi,
                thrower = dt,
                sonar = swm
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
            controller.AddParameter("Listen", AnimatorControllerParameterType.Bool);
            controller.AddParameter("Attack", AnimatorControllerParameterType.Trigger);
            controller.AddParameter("Scream", AnimatorControllerParameterType.Trigger);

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
            AnimatorState sScream = AddAnimState(sm, "Scream_Alert", FindClip(clips, "Scream_Alert"), new Vector3(520, -100));
            AnimatorState sAttack = AddAnimState(sm, "Attack_Lunge", FindClip(clips, "Attack_Lunge"), new Vector3(260, 260));
            sm.defaultState = sIdle;

            // Core locomotion transitions
            AddCondTransition(sIdle, sWalk, AnimatorConditionMode.Greater, 0.25f, "Speed");
            AddCondTransition(sWalk, sIdle, AnimatorConditionMode.Less, 0.2f, "Speed");

            AddBoolTransition(sIdle, sInvestigate, "IsInvestigating", true);
            AddBoolTransition(sWalk, sInvestigate, "IsInvestigating", true);
            AddBoolTransition(sInvestigate, sIdle, "IsInvestigating", false);
            AddBoolTransition(sInvestigate, sIdle, "Listen", true);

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

            EditorUtility.SetDirty(controller);
            Debug.Log($"[EchoOfFloor] BlindStalker.controller built with {clips.Count}/6 FBX clips: {string.Join(", ", clips.Keys)}");
            return controller;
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
            t.duration = 0.16f;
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
            return ai;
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
            Renderer indicator = FindRendererContains(go.transform, "Indicator") ?? FindRendererContains(go.transform, "LED");
            if (indicator != null) indicator.sharedMaterial = matRed;

            // Put solid sliding colliders & carving NavMeshObstacles on DoorLeft / DoorRight so doorway opens cleanly
            if (left != null)
            {
                EnsureBoxColliderFromRenderers(left.gameObject, false, 0.0f);
                var obsL = left.gameObject.GetComponent<UnityEngine.AI.NavMeshObstacle>() ?? left.gameObject.AddComponent<UnityEngine.AI.NavMeshObstacle>();
                obsL.carving = true;
            }
            if (right != null)
            {
                EnsureBoxColliderFromRenderers(right.gameObject, false, 0.0f);
                var obsR = right.gameObject.GetComponent<UnityEngine.AI.NavMeshObstacle>() ?? right.gameObject.AddComponent<UnityEngine.AI.NavMeshObstacle>();
                obsR.carving = true;
            }

            // Non-trigger call button collider on right jamb so [E] raycast hits cleanly without blocking doorway or triggering victory early
            GameObject callPanel = new GameObject("CallButtonCollider");
            callPanel.transform.SetParent(go.transform, false);
            callPanel.transform.localPosition = new Vector3(1.15f, 1.35f, 0.35f);
            callPanel.layer = LayerInteractable;
            BoxCollider callCol = callPanel.AddComponent<BoxCollider>();
            callCol.size = new Vector3(0.55f, 1.2f, 0.45f);
            callCol.isTrigger = false;

            // Kinematic Rigidbody ensures child ElevatorEscapeTrigger events fire ElevatorController.OnTriggerEnter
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
                EnsureBoxColliderFromRenderers(go, false, 0f);
                go.layer = LayerAcousticObstacle;
                go.tag = "AcousticObstacle";
            }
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
            SpawnAudioLog("AudioLog_01_Security",
                GetAnchor(anchors, "Anchor_Prop_SecurityDesk_01"),
                new Vector3(0.45f, 0.84f, 0.0f),
                "vo_03_morozova_log1", "Запись д-ра Морозовой #1",
                parent, matWorld, matAmber, bank);

            // 2. Anechoic Lab Bench -> vo_05_morozova_log2
            SpawnAudioLog("AudioLog_02_Anechoic",
                GetAnchor(anchors, "Anchor_Prop_LabBench_02"),
                new Vector3(-0.35f, 0.92f, 0.0f),
                "vo_05_morozova_log2", "Запись д-ра Морозовой #2",
                parent, matWorld, matAmber, bank);

            // 3. Containment Cryo Bay -> vo_07_morozova_log3
            SpawnAudioLog("AudioLog_03_Containment",
                GetAnchor(anchors, "Anchor_Prop_SupplyCrate_07") ?? GetAnchor(anchors, "Anchor_MonsterSpawn"),
                new Vector3(0.0f, 0.72f, 0.0f),
                "vo_07_morozova_log3", "Запись д-ра Морозовой #3",
                parent, matWorld, matAmber, bank);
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

            // Glowing amber beacon LED
            GameObject led = GameObject.CreatePrimitive(PrimitiveType.Sphere);
            led.name = "LogBeaconLED";
            led.transform.SetParent(go.transform, false);
            led.transform.localPosition = new Vector3(0.06f, 0.045f, 0.03f);
            led.transform.localScale = new Vector3(0.04f, 0.04f, 0.04f);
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

            Bloom bloom = EnsureVolumeComponent<Bloom>(profile);
            bloom.threshold.Override(0.85f);
            bloom.intensity.Override(0.95f);

            Vignette vignette = EnsureVolumeComponent<Vignette>(profile);
            vignette.intensity.Override(0.38f);
            vignette.smoothness.Override(0.45f);

            FilmGrain grain = EnsureVolumeComponent<FilmGrain>(profile);
            grain.type.Override(FilmGrainLookup.Medium1);
            grain.intensity.Override(0.28f);

            ChromaticAberration ca = EnsureVolumeComponent<ChromaticAberration>(profile);
            ca.intensity.Override(0.12f);

            Tonemapping tm = EnsureVolumeComponent<Tonemapping>(profile);
            tm.mode.Override(TonemappingMode.ACES);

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
            return profile.Add<T>(true);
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

        private static void TryBuildNavMesh()
        {
            Type navSurfaceType = Type.GetType("Unity.AI.Navigation.NavMeshSurface, Unity.AI.Navigation");
            if (navSurfaceType == null)
            {
                Debug.LogWarning("[EchoOfFloor] NavMeshSurface type not found; bake NavMesh via Window -> AI -> Navigation.");
                return;
            }

            GameObject go = new GameObject("NavMeshSurface_FloorB4");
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

            Bounds worldBounds = rends[0].bounds;
            for (int i = 1; i < rends.Length; i++)
                worldBounds.Encapsulate(rends[i].bounds);

            BoxCollider bc = go.GetComponent<BoxCollider>();
            if (bc == null) bc = go.AddComponent<BoxCollider>();
            bc.center = go.transform.InverseTransformPoint(worldBounds.center);
            Vector3 lossy = go.transform.lossyScale;
            bc.size = new Vector3(
                Mathf.Abs(lossy.x) > 0.001f ? worldBounds.size.x / Mathf.Abs(lossy.x) + inflate : worldBounds.size.x + inflate,
                Mathf.Abs(lossy.y) > 0.001f ? worldBounds.size.y / Mathf.Abs(lossy.y) + inflate : worldBounds.size.y + inflate,
                Mathf.Abs(lossy.z) > 0.001f ? worldBounds.size.z / Mathf.Abs(lossy.z) + inflate : worldBounds.size.z + inflate);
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
