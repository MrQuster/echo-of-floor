using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace EchoOfFloor
{
    /// <summary>
    /// Persistent PlayerPrefs settings for «Эхо Этажа: Протокол B4».
    /// Zero-GC static helper applied at scene start and whenever adjusted in Settings.
    /// </summary>
    public static class GameSettings
    {
        private const string KeySensitivity = "eof_sens";
        private const string KeyVolume = "eof_vol";
        private const string KeyExposure = "eof_exposure";
        public const float MinExposure = -1f;
        public const float MaxExposure = 2f;
        public static float Exposure { get; set; }

        private const string KeyFov = "eof_fov";
        private const string KeyFullscreen = "eof_fullscreen";
        private const string KeyInvertY = "eof_invert_y";

        public const float DefaultSensitivity = 2.1f;
        public const float DefaultVolume = 1.0f;
        public const float DefaultFov = 68f;
        public const bool DefaultFullscreen = true;
        public const bool DefaultInvertY = false;

        public static float MouseSensitivity { get; set; } = DefaultSensitivity;
        public static float MasterVolume { get; set; } = DefaultVolume;
        public static float FieldOfView { get; set; } = DefaultFov;
        public static bool Fullscreen { get; set; } = DefaultFullscreen;
        public static bool InvertY { get; set; } = DefaultInvertY;

        private static bool _loaded;

        public static void Load()
        {
            MouseSensitivity = Mathf.Clamp(PlayerPrefs.GetFloat(KeySensitivity, DefaultSensitivity), 0.5f, 5.0f);
            MasterVolume = Mathf.Clamp(PlayerPrefs.GetFloat(KeyVolume, DefaultVolume), 0.0f, 1.0f);
            Exposure = Mathf.Clamp(PlayerPrefs.GetFloat(KeyExposure, 0f), MinExposure, MaxExposure);
            FieldOfView = Mathf.Clamp(PlayerPrefs.GetFloat(KeyFov, DefaultFov), 60f, 95f);
            Fullscreen = PlayerPrefs.GetInt(KeyFullscreen, DefaultFullscreen ? 1 : 0) != 0;
            InvertY = PlayerPrefs.GetInt(KeyInvertY, DefaultInvertY ? 1 : 0) != 0;
            _loaded = true;
        }

        public static void Save()
        {
            MouseSensitivity = Mathf.Clamp(MouseSensitivity, 0.5f, 5.0f);
            MasterVolume = Mathf.Clamp(MasterVolume, 0.0f, 1.0f);
            FieldOfView = Mathf.Clamp(FieldOfView, 60f, 95f);

            PlayerPrefs.SetFloat(KeySensitivity, MouseSensitivity);
            PlayerPrefs.SetFloat(KeyVolume, MasterVolume);
            PlayerPrefs.SetFloat(KeyFov, FieldOfView);
            PlayerPrefs.SetFloat(KeyExposure, Mathf.Clamp(Exposure, MinExposure, MaxExposure));
            PlayerPrefs.SetInt(KeyFullscreen, Fullscreen ? 1 : 0);
            PlayerPrefs.SetInt(KeyInvertY, InvertY ? 1 : 0);
            PlayerPrefs.Save();
        }

        public static void ResetDefaults()
        {
            MouseSensitivity = DefaultSensitivity;
            MasterVolume = DefaultVolume;
            FieldOfView = DefaultFov;
            Exposure = 0f;
            Fullscreen = DefaultFullscreen;
            InvertY = DefaultInvertY;
            Save();
        }

        private static Volume _volume;

        public static void ApplyExposure()
        {
            if (_volume == null) _volume = Object.FindObjectOfType<Volume>();
            // Always offset the authored value. Only write to this scene's
            // runtime instance, so dragging the slider cannot alter the asset.
            if (_volume != null && _volume.sharedProfile != null &&
                _volume.sharedProfile.TryGet(out ColorAdjustments authored) &&
                _volume.profile.TryGet(out ColorAdjustments active))
                active.postExposure.Override(authored.postExposure.value + Mathf.Clamp(Exposure, MinExposure, MaxExposure));
        }

        public static void Apply(PlayerController player, Camera mainCamera, CutsceneDirector director)
        {
            if (!_loaded)
                Load();

            AudioListener.volume = MasterVolume;
            ApplyExposure();

            if (Screen.fullScreen != Fullscreen)
                Screen.fullScreen = Fullscreen;

            if (player != null)
                player.SetMouseSensitivity(MouseSensitivity);

            if (mainCamera != null)
                mainCamera.fieldOfView = FieldOfView;

            if (director != null)
                director.SetDefaultFov(FieldOfView);
        }
    }
}
