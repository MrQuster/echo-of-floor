using UnityEditor;
using UnityEngine;

namespace EchoOfFloor.Editor
{
    /// <summary>
    /// Enforces production import optimization settings for Echo of Floor models and audio:
    /// - Static/prop/map meshes: medium compression, optimized vertices/polys, non-readable, no cams/lights/blendshapes.
    /// - BlindStalker creature: Generic rig, max 4 GPU skin weights/vertex, animations resampled.
    /// - Long ambient drone & ElevenLabs VO: Streaming Vorbis.
    /// - Short gameplay SFX: DecompressOnLoad ADPCM for zero-latency playback.
    /// </summary>
    public class EchoOfFloorAssetOptimizer : AssetPostprocessor
    {
        private void OnPreprocessModel()
        {
            string path = assetPath.Replace('\\', '/');
            if (!path.StartsWith("Assets/Models/"))
                return;

            ModelImporter importer = assetImporter as ModelImporter;
            if (importer == null)
                return;

            // Preserve millimetre spacing of the raised lettering over a 78 m span.
            importer.meshCompression = path.EndsWith("FloorB4_Signs.fbx")
                ? ModelImporterMeshCompression.Off : ModelImporterMeshCompression.Medium;
            importer.optimizeMeshPolygons = true;
            importer.optimizeMeshVertices = true;
            importer.importCameras = false;
            importer.importLights = false;
            importer.importBlendShapes = false;
            importer.isReadable = false;
            importer.importVisibility = false;

            if (path.EndsWith("Creatures/BlindStalker.fbx"))
            {
                importer.animationType = ModelImporterAnimationType.Generic;
                importer.skinWeights = ModelImporterSkinWeights.Standard;
                importer.importAnimation = true;
                importer.resampleCurves = true;
                importer.avatarSetup = ModelImporterAvatarSetup.CreateFromThisModel;
            }
            else
            {
                importer.animationType = ModelImporterAnimationType.None;
                importer.importAnimation = false;
            }
        }

        internal static bool Loops(string clip)
        {
            switch (clip.Substring(clip.LastIndexOf('|') + 1))
            {
                case "Idle_Listen":
                case "Walk_Stalk":
                case "Run_Chase":
                case "Investigate_Sniff":
                case "Search_Sweep":
                case "Listen_Triangulate":
                case "Track_Low":
                    return true;
                default:
                    return false;
            }
        }

        private void OnPostprocessAnimation(GameObject root, AnimationClip clip)
        {
            if (!assetPath.EndsWith("Creatures/BlindStalker.fbx")) return;
            var settings = AnimationUtility.GetAnimationClipSettings(clip);
            settings.loopTime = Loops(clip.name);
            AnimationUtility.SetAnimationClipSettings(clip, settings);
        }

        private void OnPreprocessAudio()
        {
            string path = assetPath.Replace('\\', '/');
            if (!path.StartsWith("Assets/Audio/"))
                return;

            AudioImporter importer = assetImporter as AudioImporter;
            if (importer == null)
                return;

            AudioImporterSampleSettings settings = importer.defaultSampleSettings;
            settings.sampleRateSetting = AudioSampleRateSetting.PreserveSampleRate;

            if (path.EndsWith("SFX/ambient_drone.wav") || path.EndsWith("SFX/monster_breath_loop.wav"))
            {
                importer.forceToMono = true;
                importer.loadInBackground = true;
                settings.loadType = AudioClipLoadType.CompressedInMemory;
                settings.compressionFormat = AudioCompressionFormat.Vorbis;
                settings.quality = 0.65f;
                importer.defaultSampleSettings = settings;
            }
            else if (path.StartsWith("Assets/Audio/VO/") && path.EndsWith(".mp3"))
            {
                importer.forceToMono = true;
                importer.loadInBackground = false; // Streaming already loads asynchronously in Unity
                settings.loadType = AudioClipLoadType.Streaming;
                settings.compressionFormat = AudioCompressionFormat.Vorbis;
                settings.quality = 0.70f;
                importer.defaultSampleSettings = settings;
            }
            else if (path.StartsWith("Assets/Audio/SFX/") && path.EndsWith(".wav"))
            {
                importer.forceToMono = true;
                importer.loadInBackground = false;
                settings.loadType = AudioClipLoadType.DecompressOnLoad;
                settings.compressionFormat = AudioCompressionFormat.ADPCM;
                importer.defaultSampleSettings = settings;
            }
        }

        private void OnPreprocessTexture()
        {
            string path = assetPath.Replace('\\', '/');
            if (!path.StartsWith("Assets/Textures/PBR/"))
                return;

            TextureImporter importer = assetImporter as TextureImporter;
            if (importer == null)
                return;

            importer.mipmapEnabled = true;
            importer.anisoLevel = 4;
            importer.wrapMode = TextureWrapMode.Repeat;
            importer.textureCompression = TextureImporterCompression.Compressed;

            if (path.EndsWith("_BumpMap.png"))
            {
                importer.textureType = TextureImporterType.NormalMap;
                importer.sRGBTexture = false;
            }
            else if (path.EndsWith("_MaskMap.png"))
            {
                importer.textureType = TextureImporterType.Default;
                importer.sRGBTexture = false;
            }
            else
            {
                importer.textureType = TextureImporterType.Default;
                importer.sRGBTexture = true;
            }
        }
    }
}
