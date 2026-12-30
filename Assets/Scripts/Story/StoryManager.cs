using System;
using System.Collections.Generic;
using UnityEngine;

namespace EchoOfFloor
{
    [Serializable]
    public class StoryLine
    {
        public string id;
        public string speakerName;
        [TextArea(2, 4)] public string subtitleRu;
        public AudioClip clip;
        public float fallbackDuration = 4.5f;
        public bool isUrgent;
    }

    /// <summary>
    /// Zero-GC narrative & ElevenLabs Russian voiceover manager.
    /// Drives a non-overlapping FIFO queue for normal dialogue/logs, immediate
    /// interruption for urgent ending lines, GameManager milestone hooks,
    /// and unscaled-time subtitle playback (works on Caught/Victory timeScale).
    /// </summary>
    public class StoryManager : MonoBehaviour
    {
        public static StoryManager Instance { get; private set; }

        [Header("Dialogue Bank")]
        [SerializeField] private StoryLine[] lines;
        [SerializeField] private AudioSource voSource;

        [Header("Timing & Progress")]
        [SerializeField] private int logsTotal = 5;
        [SerializeField] private float introDelay = 0.8f;
        [SerializeField] private float logAutoPlayGap = 0.45f;
        [SerializeField] private bool autoPlayIntro = true;

        public event Action<string, string, float> OnSubtitleChanged;
        public event Action<int, int> OnLogsChanged;

        public int LogsCollected { get; private set; }
        public int LogsTotal => logsTotal;
        public bool IsPlayingVO => _activeLine != null;

        private readonly Dictionary<string, StoryLine> _lookup = new Dictionary<string, StoryLine>(16);
        private readonly Queue<StoryLine> _queue = new Queue<StoryLine>(8);
        private StoryLine _activeLine;
        private float _activeTimer;
        private float _gapTimer;
        private float _introTimer;
        private bool _introPending;
        private bool _introStarted;
        private bool _subscribedToGameManager;
        private int _lastBreakerMilestone;

        private void Awake()
        {
            if (Instance != null && Instance != this)
            {
                Destroy(gameObject);
                return;
            }

            Instance = this;
            EnsureAudioSource();
            RebuildLookup();
        }

        private void Start()
        {
            TrySubscribeGameManager();
            OnLogsChanged?.Invoke(LogsCollected, logsTotal);

            if (autoPlayIntro && (GameManager.Instance == null || GameManager.Instance.CurrentState == GameState.Playing))
            {
                BeginIntroSequence();
            }
        }

        public void BeginIntroSequence()
        {
            if (_introStarted || !autoPlayIntro)
                return;

            _introStarted = true;
            _introPending = true;
            _introTimer = introDelay;
        }

        private void OnDestroy()
        {
            UnsubscribeGameManager();
            if (Instance == this)
                Instance = null;
        }

        private void Update()
        {
            if (!_subscribedToGameManager)
                TrySubscribeGameManager();

            if (GameManager.Instance != null && GameManager.Instance.CurrentState == GameState.Paused)
                return;
            float dt = Time.unscaledDeltaTime;

            if (_introPending)
            {
                _introTimer -= dt;
                if (_introTimer <= 0f)
                {
                    _introPending = false;
                    PlayLine("vo_01_pa_lockdown", false);
                    PlayLine("vo_02_artem_intro", false);
                }
            }

            if (_activeLine != null)
            {
                _activeTimer -= dt;
                if (_activeTimer <= 0f)
                {
                    _activeLine = null;
                    _gapTimer = logAutoPlayGap;
                    OnSubtitleChanged?.Invoke(string.Empty, string.Empty, 0f);
                }
                return;
            }

            if (_gapTimer > 0f)
            {
                _gapTimer -= dt;
                return;
            }

            if (_queue.Count > 0)
            {
                BeginLine(_queue.Dequeue());
            }
        }

        public void SetLines(StoryLine[] newLines)
        {
            lines = newLines;
            RebuildLookup();
        }

        public void SetAudioSource(AudioSource source)
        {
            voSource = source;
            EnsureAudioSource();
        }

        public void PlayLine(string id, bool interrupt = false)
        {
            if (string.IsNullOrEmpty(id))
                return;

            if (!_lookup.TryGetValue(id, out StoryLine line) || line == null)
                return;

            if (interrupt || line.isUrgent)
            {
                _queue.Clear();
                if (voSource != null)
                    voSource.Stop();
                _gapTimer = 0f;
                BeginLine(line);
                return;
            }

            if (_activeLine == null && _gapTimer <= 0f && _queue.Count == 0)
            {
                BeginLine(line);
                return;
            }

            // Prevent queueing exact duplicate back-to-back
            if (_activeLine != null && string.Equals(_activeLine.id, line.id))
                return;

            _queue.Enqueue(line);
        }

        public void RegisterLogCollected()
        {
            LogsCollected = Mathf.Clamp(LogsCollected + 1, 0, logsTotal);
            OnLogsChanged?.Invoke(LogsCollected, logsTotal);
        }

        public void NotifyBreakerCount(int count)
        {
            if (count <= _lastBreakerMilestone)
                return;

            _lastBreakerMilestone = count;

            if (count == 1)
                PlayLine("vo_04_artem_breaker1", false);
            else if (count == 2)
                PlayLine("vo_06_artem_breaker2", false);
            else if (count == 3)
                PlayLine("vo_16_pa_sector_breach", false);
            else if (count == 4)
                PlayLine("vo_15_artem_breaker4", false);
            else if (count >= 5)
                PlayLine("vo_08_pa_power_restored", false);
        }

        public void NotifyCaught()
        {
            if (_activeLine != null && string.Equals(_activeLine.id, "vo_09_artem_caught"))
                return;
            PlayLine("vo_09_artem_caught", true);
        }

        public void NotifyVictory()
        {
            if (_activeLine != null && string.Equals(_activeLine.id, "vo_10_artem_escape"))
                return;
            PlayLine("vo_10_artem_escape", true);
        }

        private void BeginLine(StoryLine line)
        {
            _activeLine = line;
            float duration = line.fallbackDuration > 0.2f ? line.fallbackDuration : 4.5f;

            if (line.clip != null)
            {
                EnsureAudioSource();
                voSource.Stop();
                voSource.clip = line.clip;
                voSource.Play();
                duration = Mathf.Max(line.clip.length, 0.5f);
            }

            _activeTimer = duration;
            OnSubtitleChanged?.Invoke(line.speakerName ?? string.Empty, line.subtitleRu ?? string.Empty, duration);
        }

        private void RebuildLookup()
        {
            _lookup.Clear();
            if (lines == null)
                return;

            for (int i = 0; i < lines.Length; i++)
            {
                StoryLine l = lines[i];
                if (l != null && !string.IsNullOrEmpty(l.id))
                    _lookup[l.id] = l;
            }
        }

        private void EnsureAudioSource()
        {
            if (voSource == null)
            {
                voSource = GetComponent<AudioSource>();
                if (voSource == null)
                    voSource = gameObject.AddComponent<AudioSource>();
            }

            voSource.spatialBlend = 0f;
            voSource.playOnAwake = false;
            voSource.loop = false;
            voSource.ignoreListenerPause = true;
        }

        private void TrySubscribeGameManager()
        {
            if (_subscribedToGameManager || GameManager.Instance == null)
                return;

            GameManager.Instance.OnBreakersChanged += HandleBreakersChanged;
            GameManager.Instance.OnGameStateChanged += HandleGameStateChanged;
            _subscribedToGameManager = true;
        }

        private void UnsubscribeGameManager()
        {
            if (!_subscribedToGameManager || GameManager.Instance == null)
                return;

            GameManager.Instance.OnBreakersChanged -= HandleBreakersChanged;
            GameManager.Instance.OnGameStateChanged -= HandleGameStateChanged;
            _subscribedToGameManager = false;
        }

        private void HandleBreakersChanged(int active, int required)
        {
            if (active <= 0)
                return;

            NotifyBreakerCount(active);
        }

        private void HandleGameStateChanged(GameState state)
        {
            if (voSource != null && _activeLine != null)
            {
                if (state == GameState.Paused) voSource.Pause();
                else if (state == GameState.Playing) voSource.UnPause();
            }
            if (state == GameState.Caught)
                NotifyCaught();
            else if (state == GameState.Victory)
                NotifyVictory();
        }
    }
}
