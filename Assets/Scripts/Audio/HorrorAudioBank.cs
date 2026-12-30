using UnityEngine;

namespace EchoOfFloor
{
    /// <summary>
    /// Centralized audio clip bank holding all 13 procedural horror SFX clips
    /// and lightweight one-shot 3D/2D playback helpers.
    /// </summary>
    [CreateAssetMenu(fileName = "HorrorAudioBank", menuName = "EchoOfFloor/Horror Audio Bank")]
    public class HorrorAudioBank : ScriptableObject
    {
        [Header("Player & Sonar")]
        public AudioClip sonarPing;
        public AudioClip footstepConcrete;
        public AudioClip footstepWater;
        public AudioClip footstepGrate;
        public AudioClip nutClink;

        [Header("Interactables & Facility")]
        public AudioClip breakerPull;
        public AudioClip powerSurgeAlarm;
        public AudioClip lockerCreak;
        public AudioClip elevatorBell;
        public AudioClip elevatorDoors;

        [Header("Monster & Ambience")]
        public AudioClip monsterStomp;
        public AudioClip monsterScreech;
        public AudioClip monsterBreathLoop;
        public AudioClip monsterEcholocateClick;
        public AudioClip monsterClawScrape;
        public AudioClip monsterAttackSlash;
        public AudioClip ambientDrone;

        private const int Pool3DSize = 16;
        private static GameObject _poolRoot;
        private static AudioSource[] _pool3D;
        private static AudioSource _source2D;
        private static int _poolCursor;

        private static void EnsurePool()
        {
            if (_poolRoot != null && _pool3D != null)
                return;

            _poolRoot = new GameObject("EchoOfFloor_AudioPool");
            Object.DontDestroyOnLoad(_poolRoot);

            _pool3D = new AudioSource[Pool3DSize];
            for (int i = 0; i < Pool3DSize; i++)
            {
                GameObject slot = new GameObject($"SFX3D_{i:00}");
                slot.transform.SetParent(_poolRoot.transform, false);
                AudioSource src = slot.AddComponent<AudioSource>();
                src.playOnAwake = false;
                src.spatialBlend = 1f;
                src.rolloffMode = AudioRolloffMode.Logarithmic;
                src.minDistance = 1.6f;
                src.dopplerLevel = 0.2f;
                _pool3D[i] = src;
            }

            GameObject go2D = new GameObject("SFX2D");
            go2D.transform.SetParent(_poolRoot.transform, false);
            _source2D = go2D.AddComponent<AudioSource>();
            _source2D.playOnAwake = false;
            _source2D.spatialBlend = 0f;
            _poolCursor = 0;
        }

        private static AudioSource Acquire3DSource()
        {
            EnsurePool();

            // Prefer an idle source first to avoid cutting off active echoes
            for (int i = 0; i < Pool3DSize; i++)
            {
                int idx = (_poolCursor + i) % Pool3DSize;
                if (!_pool3D[idx].isPlaying)
                {
                    _poolCursor = (idx + 1) % Pool3DSize;
                    return _pool3D[idx];
                }
            }

            // All 16 busy: round-robin steal oldest slot
            AudioSource stolen = _pool3D[_poolCursor];
            _poolCursor = (_poolCursor + 1) % Pool3DSize;
            return stolen;
        }

        /// <summary>
        /// Plays a spatialized 3D one-shot using a reusable 16-slot AudioSource pool
        /// (zero runtime GameObject instantiate/destroy GC spikes).
        /// </summary>
        public static void Play3D(AudioClip clip, Vector3 position, float volume = 1f, float pitchJitter = 0.08f, float maxDist = 28f)
        {
            if (clip == null)
                return;

            AudioSource src = Acquire3DSource();
            src.Stop();
            src.transform.position = position;
            src.clip = clip;
            src.volume = Mathf.Clamp01(volume);
            src.pitch = 1f + Random.Range(-pitchJitter, pitchJitter);
            src.maxDistance = Mathf.Max(4f, maxDist);
            src.Play();
        }

        /// <summary>
        /// Plays a non-spatialized 2D one-shot through the pooled 2D source
        /// (used for power surge alarm or close UI chimes).
        /// </summary>
        public static void Play2D(AudioClip clip, float volume = 0.9f, float pitch = 1f)
        {
            if (clip == null)
                return;

            EnsurePool();
            _source2D.pitch = Mathf.Clamp(pitch, 0.25f, 2.5f);
            _source2D.PlayOneShot(clip, Mathf.Clamp01(volume));
        }

        /// <summary>
        /// Stops all currently playing pooled sounds (e.g., on scene restart).
        /// </summary>
        public static void StopAll()
        {
            if (_pool3D != null)
            {
                for (int i = 0; i < _pool3D.Length; i++)
                {
                    if (_pool3D[i] != null)
                        _pool3D[i].Stop();
                }
            }

            if (_source2D != null)
                _source2D.Stop();
        }
    }
}
