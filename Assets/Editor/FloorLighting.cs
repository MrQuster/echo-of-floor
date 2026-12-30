using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;

namespace EchoOfFloor.Editor
{
    public static partial class EchoOfFloorSceneBuilder
    {
        private static Material AirMaterial(string name)
        {
            string path = $"Assets/Materials/Mat_{name}.mat";
            Material material = AssetDatabase.LoadAssetAtPath<Material>(path);
            if (material != null) return material;
            Shader shader = Shader.Find("EchoOfFloor/" + name);
            if (shader == null) throw new System.InvalidOperationException("Missing shader " + name);
            material = new Material(shader);
            AssetDatabase.CreateAsset(material, path);
            return material;
        }

        [System.Serializable]
        private class FixtureLayout
        {
            public Fixture[] lamps = System.Array.Empty<Fixture>();
        }

        [System.Serializable]
        private class Fixture
        {
            public float x = 0f, z = 0f, yaw = 0f;
            public string tint = "ice";
            public int circuit = 0;
        }

        private static void BuildSigns()
        {
            GameObject signs = InstantiateAsset("Assets/Models/Map/FloorB4_Signs.fbx", "Wayfinding", null);
            if (signs == null) throw new System.IO.FileNotFoundException("Rebuild Blender/build_wayfinding.py");
            Material ink = EnsureSonarMaterial("Assets/Materials/Mat_Letter.mat", "EchoOfFloor/SonarURP",
                new Color(0.52f, 0.57f, 0.54f), new Color(0.83f, 0.94f, 0.88f), 0.34f, false);
            Material index = EnsureSonarMaterial("Assets/Materials/Mat_Index.mat", "EchoOfFloor/SonarURP",
                Color.black, new Color(0.56f, 0.82f, 0.9f), 0.61f, false);
            Material power = EnsureSonarMaterial("Assets/Materials/Mat_Power.mat", "EchoOfFloor/SonarURP",
                Color.black, new Color(1f, 0.65f, 0.14f), 1.25f, false);
            Material enamel = EnsureSonarMaterial("Assets/Materials/Mat_Enamel.mat", "EchoOfFloor/SonarURP",
                new Color(0.063f, 0.074f, 0.077f), Color.black, 0f, false);
            foreach (Renderer r in signs.GetComponentsInChildren<Renderer>())
            {
                Material[] slots = r.sharedMaterials;
                for (int i = 0; i < slots.Length; i++)
                {
                    string key = slots[i].name;
                    slots[i] = key.Contains("Power") ? power : key.Contains("Index") ? index :
                        key.Contains("Letter") ? ink : enamel;
                }
                r.sharedMaterials = slots;
                r.shadowCastingMode = ShadowCastingMode.Off;
            }
        }

        private static void BuildStripLights(Transform root)
        {
            Color ice = new Color(0.49f, 0.81f, 0.94f);
            Color sodium = new Color(1f, 0.62f, 0.32f);
            Color alarm = new Color(1f, 0.25f, 0.15f);
            Color mist = new Color(0.34f, 0.93f, 0.79f);
            Material steel = PbrMats["IndustrialMetal"];
            Material phosphor = AssetDatabase.LoadAssetAtPath<Material>(MatEmissiveCyanPath);
            Material beam = AirMaterial("LightShaft");
            int count = 0;

            // Positions in Unity metres. Suspensions terminate in the 3.60 m slab.
            void Strip(float x, float z, float yaw, Color color, int circuit)
            {
                GameObject fixture = InstantiateAsset(PropsDir + "/Prop_StripLight.fbx",
                    $"Strip_{++count:D2}", root);
                fixture.transform.SetPositionAndRotation(new Vector3(x, 3.04f, z), Quaternion.Euler(0, yaw, 0));
                Renderer tubes = FindRendererContains(fixture.transform, "Phosphor");
                if (tubes == null) throw new System.InvalidOperationException("Missing Phosphor mesh");
                foreach (Renderer r in fixture.GetComponentsInChildren<Renderer>())
                {
                    Material[] slots = r.sharedMaterials;
                    for (int i = 0; i < slots.Length; i++)
                        slots[i] = r == tubes ? phosphor : PickPbrMaterial(slots[i].name, "", steel);
                    r.sharedMaterials = slots;
                }

                Light pool = new GameObject("Downlight").AddComponent<Light>();
                pool.transform.SetParent(fixture.transform, false);
                pool.transform.localPosition = Vector3.down * 0.25f;
                pool.transform.localRotation = Quaternion.Euler(90, 0, 0);
                pool.type = LightType.Spot;
                pool.color = color;
                pool.spotAngle = 103f;
                pool.innerSpotAngle = 38f;
                pool.range = 5.8f;
                pool.intensity = 10f;

                GameObject volume = GameObject.CreatePrimitive(PrimitiveType.Cube);
                UnityEngine.Object.DestroyImmediate(volume.GetComponent<BoxCollider>());
                volume.name = "DustVolume";
                volume.transform.SetParent(fixture.transform, false);
                volume.transform.localScale = new Vector3(4.3f, 2.92f, 3.55f);
                volume.transform.localPosition = Vector3.down * 1.58f;
                Renderer shaft = volume.GetComponent<Renderer>();
                shaft.sharedMaterial = beam;
                shaft.shadowCastingMode = ShadowCastingMode.Off;
                shaft.receiveShadows = false;
                shaft.reflectionProbeUsage = ReflectionProbeUsage.Off;
                shaft.lightProbeUsage = LightProbeUsage.Off;
                fixture.AddComponent<StripLight>().Setup(pool, tubes, shaft, circuit);

                ParticleSystem dust = CreateStalkerParticleSystem("SuspendedDust", fixture.transform,
                    Vector3.down * 1.1f, new Color(color.r, color.g, color.b, 0.45f), 0.015f, 5f, 7f, true);
                var main = dust.main;
                main.prewarm = true;
                main.startSpeed = 0.09f;
                main.startSize = new ParticleSystem.MinMaxCurve(0.006f, 0.021f);
                main.gravityModifier = 0.003f;
                var shape = dust.shape;
                shape.radius = 0.8f;
            }

            var layout = JsonUtility.FromJson<FixtureLayout>(System.IO.File.ReadAllText("Assets/Data/StripLayout.json"));
            foreach (Fixture lamp in layout.lamps)
            {
                if (lamp.circuit < 1 || lamp.circuit > 5)
                    throw new System.IO.InvalidDataException("Invalid strip circuit");
                Color tint = lamp.tint == "sodium" ? sodium : lamp.tint == "mist" ? mist :
                    lamp.tint == "alarm" ? alarm : ice;
                Strip(lamp.x, lamp.z, lamp.yaw, tint, lamp.circuit);
            }
            Debug.Log($"[EchoOfFloor] {count} suspended strips on 5 power circuits.");
        }
    }
}
