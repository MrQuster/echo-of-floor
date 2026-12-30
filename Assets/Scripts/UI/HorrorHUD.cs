using UnityEngine;
using UnityEngine.UI;

namespace EchoOfFloor
{
    /// <summary>
    /// Crisp, zero-dependency dark diegetic uGUI HUD constructed cleanly at runtime
    /// so it never depends on imported TMP font assets. Includes ambient drone audio hook.
    /// </summary>
    public class HorrorHUD : MonoBehaviour
    {
        [Header("References")]
        [SerializeField] private PlayerController player;
        [SerializeField] private PlayerInteractor interactor;
        [SerializeField] private SonarWaveManager sonarManager;
        [SerializeField] private DistractionThrower thrower;
        [SerializeField] private BlindMonsterAI monster;
        [SerializeField] private StoryManager storyManager;
        [SerializeField] private HorrorAudioBank audioBank;

        [Header("Fonts")]
        [SerializeField] private Font displayFont;
        [SerializeField] private Font monoFont;

        [Header("Ambience")]
        [SerializeField] private float ambientVolume = 0.28f;

        private Canvas _canvas;
        private Font _font;
        private CanvasGroup _gameplayGroup;

        private Text _objectiveText;
        private Text _logsText;
        private Text _promptText;
        private Text _nutsText;
        private Text _subtitleSpeakerText;
        private Text _subtitleBodyText;
        private CanvasGroup _subtitleGroup;
        private Text _stateOverlayTitle;
        private Text _stateOverlayHint;
        private GameObject _stateOverlayPanel;
        private GameObject _hidingVignette;
        private Image _dangerVignette;
        private Image _fadeOverlay;
        private RectTransform _letterboxTop;
        private RectTransform _letterboxBottom;
        private GameObject _reticleDot;
        private float _subtitleTargetAlpha;
        private bool _subscribedStory;

        private Image _sonarFill;
        private Image _noiseFill;
        private Image _staminaFill;
        private CanvasGroup _staminaGroup;
        private AudioSource _droneSource;

        // Cached display values to eliminate per-frame string/UI allocations
        private int _lastNuts = -1;
        private int _lastMaxNuts = -1;
        private string _lastPrompt;
        private bool _lastPromptVisible;
        private bool _lastHiding;
        private bool _lastCanPing;
        private bool _hasCanPingState;

        private static readonly Color SonarReadyColor = new Color(0.14f, 0.90f, 1.0f, 0.95f);
        private static readonly Color SonarCoolingColor = new Color(0.08f, 0.42f, 0.52f, 0.75f);
        private static readonly Color NoiseLowColor = new Color(0.16f, 0.85f, 0.95f, 0.85f);
        private static readonly Color NoiseMidColor = new Color(1.0f, 0.70f, 0.16f, 0.92f);
        private static readonly Color NoiseHighColor = new Color(1.0f, 0.16f, 0.20f, 0.96f);

        private void Start()
        {
            AutoResolveReferences();
            BuildRuntimeHUD();
            SetupAmbientDrone();
            RefreshObjective(
                GameManager.Instance != null ? GameManager.Instance.BreakersActive : 0,
                GameManager.Instance != null ? GameManager.Instance.BreakersRequired : 5
            );

            if (GameManager.Instance != null)
            {
                GameManager.Instance.OnBreakersChanged += RefreshObjective;
                GameManager.Instance.OnGameStateChanged += RefreshGameState;
                RefreshGameState(GameManager.Instance.CurrentState);
            }

            TrySubscribeStory();
        }

        private void OnDestroy()
        {
            if (GameManager.Instance != null)
            {
                GameManager.Instance.OnBreakersChanged -= RefreshObjective;
                GameManager.Instance.OnGameStateChanged -= RefreshGameState;
            }

            UnsubscribeStory();
        }

        private void Update()
        {
            if (_sonarFill != null && sonarManager != null)
            {
                SetMeter(_sonarFill, sonarManager.CooldownNormalized);
                bool canPing = sonarManager.CanPing;
                if (!_hasCanPingState || canPing != _lastCanPing)
                {
                    _hasCanPingState = true;
                    _lastCanPing = canPing;
                    _sonarFill.color = canPing ? SonarReadyColor : SonarCoolingColor;
                }
            }

            if (_nutsText != null && thrower != null)
            {
                int cur = thrower.CurrentNuts;
                int max = thrower.MaxNuts;
                if (cur != _lastNuts || max != _lastMaxNuts)
                {
                    _lastNuts = cur;
                    _lastMaxNuts = max;
                    _nutsText.text = $"ГАЙКИ  [{cur}/{max}]";
                }
            }

            if (_promptText != null)
            {
                string prompt = interactor != null ? interactor.CurrentPrompt : string.Empty;
                bool visible = !string.IsNullOrEmpty(prompt);
                if (visible != _lastPromptVisible)
                {
                    _lastPromptVisible = visible;
                    _promptText.enabled = visible;
                }
                if (visible && !string.Equals(_lastPrompt, prompt))
                {
                    _lastPrompt = prompt;
                    _promptText.text = prompt;
                }
            }

            if (_noiseFill != null && player != null)
            {
                float n = player.CurrentNoiseLevel;
                SetMeter(_noiseFill, Mathf.Lerp(_noiseFill.rectTransform.anchorMax.x, Mathf.Clamp01(n), Time.unscaledDeltaTime * 12f));
                _noiseFill.color = n < 0.35f ? NoiseLowColor : (n < 0.70f ? NoiseMidColor : NoiseHighColor);
            }

            if (_staminaFill != null && player != null)
            {
                float s = player.Stamina01;
                SetMeter(_staminaFill, s);
                if (_staminaGroup != null)
                    _staminaGroup.alpha = Mathf.MoveTowards(_staminaGroup.alpha, s < 0.99f ? 0.92f : 0.18f, Time.unscaledDeltaTime * 4f);
            }

            if (_hidingVignette != null && player != null)
            {
                bool hiding = player.IsHiding;
                if (hiding != _lastHiding)
                {
                    _lastHiding = hiding;
                    _hidingVignette.SetActive(hiding);
                }
            }

            if (_dangerVignette != null && monster != null && player != null)
            {
                float d = Vector3.Distance(monster.transform.position, player.transform.position);
                float prox = 1f - Mathf.Clamp01((d - 2.0f) / 10.0f);
                float chaseBoost = monster.CurrentState == MonsterState.Chase ? 0.28f : 0.0f;
                float pulse = 0.65f + 0.35f * Mathf.Sin(Time.time * (monster.CurrentState == MonsterState.Chase ? 8.5f : 3.2f));
                float alpha = Mathf.Clamp((prox * 0.26f + chaseBoost) * pulse, 0f, 0.48f);
                _dangerVignette.color = new Color(0.65f, 0.03f, 0.05f, alpha);
            }

            if (_subtitleGroup != null)
            {
                if (!Mathf.Approximately(_subtitleGroup.alpha, _subtitleTargetAlpha))
                    _subtitleGroup.alpha = Mathf.MoveTowards(_subtitleGroup.alpha, _subtitleTargetAlpha, Time.unscaledDeltaTime * 3.8f);
            }

            if (_gameplayGroup != null)
            {
                bool showGameplay = (GameManager.Instance == null || GameManager.Instance.CurrentState == GameState.Playing)
                    && (CutsceneDirector.Instance == null || !CutsceneDirector.Instance.IsInCutscene);
                float targetAlpha = showGameplay ? 1f : 0f;
                if (!Mathf.Approximately(_gameplayGroup.alpha, targetAlpha))
                    _gameplayGroup.alpha = Mathf.MoveTowards(_gameplayGroup.alpha, targetAlpha, Time.unscaledDeltaTime * 4.5f);
            }

            if (CutsceneDirector.Instance != null)
            {
                float lb = Mathf.Clamp01(CutsceneDirector.Instance.Letterbox01);
                if (_letterboxTop != null)
                    _letterboxTop.anchorMin = new Vector2(0f, Mathf.Lerp(1f, 0.87f, lb));
                if (_letterboxBottom != null)
                    _letterboxBottom.anchorMax = new Vector2(1f, Mathf.Lerp(0f, 0.13f, lb));

                if (_fadeOverlay != null)
                {
                    float fade = Mathf.Clamp01(CutsceneDirector.Instance.FadeAlpha01);
                    _fadeOverlay.color = new Color(0f, 0f, 0f, fade);
                }

                if (_reticleDot != null)
                    _reticleDot.SetActive(!CutsceneDirector.Instance.IsInCutscene && !_lastHiding);
            }
        }

        private void AutoResolveReferences()
        {
            if (player == null) player = FindObjectOfType<PlayerController>();
            if (interactor == null) interactor = FindObjectOfType<PlayerInteractor>();
            if (sonarManager == null) sonarManager = FindObjectOfType<SonarWaveManager>();
            if (thrower == null) thrower = FindObjectOfType<DistractionThrower>();
            if (monster == null) monster = FindObjectOfType<BlindMonsterAI>();
            if (storyManager == null) storyManager = StoryManager.Instance != null ? StoryManager.Instance : FindObjectOfType<StoryManager>();
        }

        private void TrySubscribeStory()
        {
            if (_subscribedStory)
                return;

            if (storyManager == null)
                storyManager = StoryManager.Instance;
            if (storyManager == null)
                return;

            storyManager.OnSubtitleChanged += RefreshSubtitle;
            storyManager.OnLogsChanged += RefreshLogs;
            _subscribedStory = true;
            RefreshLogs(storyManager.LogsCollected, storyManager.LogsTotal);
        }

        private void UnsubscribeStory()
        {
            if (!_subscribedStory || storyManager == null)
                return;

            storyManager.OnSubtitleChanged -= RefreshSubtitle;
            storyManager.OnLogsChanged -= RefreshLogs;
            _subscribedStory = false;
        }

        private void RefreshLogs(int collected, int total)
        {
            if (_logsText == null)
                return;

            _logsText.text = $"ДНЕВНИКИ: {collected} / {total}";
            _logsText.color = collected >= total
                ? new Color(1.0f, 0.80f, 0.34f, 0.96f)
                : new Color(0.76f, 0.84f, 0.90f, 0.80f);
        }

        private void RefreshSubtitle(string speaker, string subtitle, float duration)
        {
            if (_subtitleBodyText == null || _subtitleSpeakerText == null || _subtitleGroup == null)
                return;

            if (string.IsNullOrEmpty(subtitle))
            {
                _subtitleTargetAlpha = 0f;
                return;
            }

            _subtitleSpeakerText.text = string.IsNullOrEmpty(speaker) ? string.Empty : speaker.ToUpperInvariant();
            _subtitleBodyText.text = subtitle;
            _subtitleTargetAlpha = 1f;
        }

        private void SetupAmbientDrone()
        {
            if (audioBank == null || audioBank.ambientDrone == null)
                return;

            _droneSource = gameObject.AddComponent<AudioSource>();
            _droneSource.clip = audioBank.ambientDrone;
            _droneSource.loop = true;
            _droneSource.spatialBlend = 0f;
            _droneSource.volume = ambientVolume;
            _droneSource.playOnAwake = false;
            _droneSource.Play();
        }

        private void RefreshObjective(int active, int required)
        {
            if (_objectiveText == null)
                return;

            if (active >= required)
            {
                _objectiveText.text = "ЛИФТ ЗАПИТАН — ВЕРНИТЕСЬ В ЛОББИ";
                _objectiveText.color = new Color(0.28f, 1.0f, 0.56f, 0.96f);
            }
            else
            {
                _objectiveText.text = $"РУБИЛЬНИКИ: {active} / {required}";
                _objectiveText.color = new Color(0.84f, 0.93f, 0.98f, 0.92f);
            }
        }

        private void RefreshGameState(GameState state)
        {
            if (_stateOverlayPanel == null)
                return;

            // GameMenuController exclusively renders Pause / Caught / Victory menus when present
            if (GameMenuController.Instance != null)
            {
                _stateOverlayPanel.SetActive(false);
                return;
            }

            switch (state)
            {
                case GameState.Playing:
                    _stateOverlayPanel.SetActive(false);
                    break;
                case GameState.Paused:
                    _stateOverlayPanel.SetActive(true);
                    _stateOverlayTitle.text = "ПАУЗА";
                    _stateOverlayTitle.color = new Color(0.76f, 0.94f, 1.0f, 1f);
                    _stateOverlayHint.text = "[ESC] ПРОДОЛЖИТЬ     [R] ЗАНОВО";
                    break;
                case GameState.Caught:
                    _stateOverlayPanel.SetActive(true);
                    _stateOverlayTitle.text = "ПОЙМАН";
                    _stateOverlayTitle.color = new Color(1.0f, 0.16f, 0.18f, 1f);
                    _stateOverlayHint.text = "[R] НАЧАТЬ ЗАНОВО";
                    break;
                case GameState.Victory:
                    _stateOverlayPanel.SetActive(true);
                    _stateOverlayTitle.text = "ЭТАЖ B4 ПРОЙДЕН";
                    _stateOverlayTitle.color = new Color(0.26f, 1.0f, 0.58f, 1f);
                    _stateOverlayHint.text = "[R] ИГРАТЬ СНОВА";
                    break;
            }
        }

        private void BuildRuntimeHUD()
        {
            _font = displayFont != null ? displayFont : Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf");
            if (_font == null)
                _font = Resources.GetBuiltinResource<Font>("Arial.ttf");
            Font mono = monoFont != null ? monoFont : _font;

            GameObject canvasGo = new GameObject("HorrorHUD_Canvas");
            canvasGo.transform.SetParent(transform, false);
            _canvas = canvasGo.AddComponent<Canvas>();
            _canvas.renderMode = RenderMode.ScreenSpaceOverlay;
            _canvas.sortingOrder = 50;

            CanvasScaler scaler = canvasGo.AddComponent<CanvasScaler>();
            scaler.uiScaleMode = CanvasScaler.ScaleMode.ScaleWithScreenSize;
            scaler.referenceResolution = new Vector2(1920f, 1080f);
            scaler.matchWidthOrHeight = 0.5f;

            canvasGo.AddComponent<GraphicRaycaster>();
            RectTransform root = canvasGo.GetComponent<RectTransform>();

            // Danger red pulse vignette
            _dangerVignette = CreatePanel(root, "DangerVignette", Vector2.zero, Vector2.one, Vector2.zero, Vector2.zero, new Color(0.6f, 0f, 0f, 0f));

            // Hiding locker slit vignette (dark bars mimicking louvered metal door)
            _hidingVignette = new GameObject("HidingVignette");
            _hidingVignette.transform.SetParent(root, false);
            RectTransform hvRect = _hidingVignette.AddComponent<RectTransform>();
            hvRect.anchorMin = Vector2.zero;
            hvRect.anchorMax = Vector2.one;
            hvRect.offsetMin = Vector2.zero;
            hvRect.offsetMax = Vector2.zero;
            CreatePanel(hvRect, "TopBar", new Vector2(0f, 0.72f), Vector2.one, Vector2.zero, Vector2.zero, new Color(0f, 0f, 0f, 0.94f));
            CreatePanel(hvRect, "BottomBar", Vector2.zero, new Vector2(1f, 0.28f), Vector2.zero, Vector2.zero, new Color(0f, 0f, 0f, 0.94f));
            CreatePanel(hvRect, "LeftBar", Vector2.zero, new Vector2(0.18f, 1f), Vector2.zero, Vector2.zero, new Color(0f, 0f, 0f, 0.95f));
            CreatePanel(hvRect, "RightBar", new Vector2(0.82f, 0f), Vector2.one, Vector2.zero, Vector2.zero, new Color(0f, 0f, 0f, 0.95f));
            CreatePanel(hvRect, "Slit1", new Vector2(0f, 0.58f), new Vector2(1f, 0.62f), Vector2.zero, Vector2.zero, new Color(0f, 0f, 0f, 0.92f));
            CreatePanel(hvRect, "Slit2", new Vector2(0f, 0.44f), new Vector2(1f, 0.48f), Vector2.zero, Vector2.zero, new Color(0f, 0f, 0f, 0.92f));
            _hidingVignette.SetActive(false);

            // Gameplay HUD root CanvasGroup (hidden cleanly during MainMenu)
            GameObject gpGo = new GameObject("GameplayHUD_Root");
            gpGo.transform.SetParent(root, false);
            RectTransform gpRoot = gpGo.AddComponent<RectTransform>();
            gpRoot.anchorMin = Vector2.zero;
            gpRoot.anchorMax = Vector2.one;
            gpRoot.offsetMin = Vector2.zero;
            gpRoot.offsetMax = Vector2.zero;
            _gameplayGroup = gpGo.AddComponent<CanvasGroup>();
            _gameplayGroup.alpha = (GameManager.Instance != null && GameManager.Instance.CurrentState == GameState.MainMenu) ? 0f : 1f;
            _gameplayGroup.interactable = false;
            _gameplayGroup.blocksRaycasts = false;

            // Minimal center crosshair dot
            _reticleDot = CreatePanel(gpRoot, "ReticleDot", new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(-2.5f, -2.5f), new Vector2(2.5f, 2.5f), new Color(0.75f, 0.95f, 1f, 0.65f)).gameObject;

            // Interaction prompt
            _promptText = CreateText(gpRoot, "PromptText", "", 24, TextAnchor.MiddleCenter,
                new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(-320f, -86f), new Vector2(320f, -38f),
                new Color(0.82f, 0.96f, 1.0f, 0.95f));
            _promptText.enabled = false;

            // Top-left objective counter + audio logs counter
            _objectiveText = CreateText(gpRoot, "ObjectiveText", "РУБИЛЬНИКИ: 0 / 5", 24, TextAnchor.UpperLeft,
                new Vector2(0f, 1f), new Vector2(0f, 1f), new Vector2(42f, -80f), new Vector2(620f, -34f),
                new Color(0.84f, 0.93f, 0.98f, 0.92f));
            _objectiveText.font = mono;
            _logsText = CreateText(gpRoot, "LogsText", "ДНЕВНИКИ: 0 / 5", 18, TextAnchor.UpperLeft,
                new Vector2(0f, 1f), new Vector2(0f, 1f), new Vector2(42f, -110f), new Vector2(480f, -76f),
                new Color(0.76f, 0.84f, 0.90f, 0.80f));
            _logsText.font = mono;

            // Cinematic bottom-center Russian subtitle bar
            GameObject subGo = new GameObject("SubtitleBar");
            subGo.transform.SetParent(root, false);
            RectTransform subRt = subGo.AddComponent<RectTransform>();
            subRt.anchorMin = new Vector2(0.5f, 0f);
            subRt.anchorMax = new Vector2(0.5f, 0f);
            subRt.pivot = new Vector2(0.5f, 0f);
            subRt.anchoredPosition = new Vector2(0f, 105f);
            subRt.sizeDelta = new Vector2(1030f, 134f);
            Image subBg = subGo.AddComponent<Image>();
            subBg.color = new Color(0.01f, 0.02f, 0.035f, 0.80f);
            subBg.raycastTarget = false;
            _subtitleGroup = subGo.AddComponent<CanvasGroup>();
            _subtitleGroup.alpha = 0f;
            _subtitleSpeakerText = CreateText(subRt, "SubtitleSpeaker", "", 15, TextAnchor.UpperCenter,
                new Vector2(0f, 0.72f), new Vector2(1f, 1f), new Vector2(24f, 0f), new Vector2(-24f, -8f),
                new Color(0.32f, 0.88f, 1.0f, 0.94f));
            _subtitleBodyText = CreateText(subRt, "SubtitleBody", "", 22, TextAnchor.MiddleCenter,
                new Vector2(0f, 0f), new Vector2(1f, 0.76f), new Vector2(28f, 8f), new Vector2(-28f, -2f),
                new Color(0.93f, 0.96f, 0.99f, 0.98f));
            _subtitleBodyText.horizontalOverflow = HorizontalWrapMode.Wrap;
            _subtitleBodyText.resizeTextForBestFit = true;
            _subtitleBodyText.resizeTextMinSize = 17;
            _subtitleBodyText.resizeTextMaxSize = 23;
            _subtitleBodyText.verticalOverflow = VerticalWrapMode.Truncate;

            // Bottom-left Sonar cooldown bar
            Text sonarLbl = CreateText(gpRoot, "SonarLabel", "СОНАР [ЛКМ / ПРОБЕЛ]", 15, TextAnchor.LowerLeft,
                new Vector2(0f, 0f), new Vector2(0f, 0f), new Vector2(42f, 76f), new Vector2(320f, 100f),
                new Color(0.55f, 0.78f, 0.88f, 0.78f));
            sonarLbl.font = mono;
            _sonarFill = CreateBar(gpRoot, "SonarBar", new Vector2(0f, 0f), new Vector2(42f, 54f), new Vector2(220f, 8f), new Color(0.14f, 0.90f, 1.0f, 0.95f));

            // Bottom-left Stamina bar
            _staminaFill = CreateBar(gpRoot, "StaminaBar", new Vector2(0f, 0f), new Vector2(42f, 34f), new Vector2(220f, 5f), new Color(0.82f, 0.88f, 0.92f, 0.8f));
            _staminaGroup = _staminaFill.transform.parent.gameObject.AddComponent<CanvasGroup>();
            _staminaGroup.alpha = 0.18f;

            // Bottom-right Nuts counter & Noise pulse meter
            _nutsText = CreateText(gpRoot, "NutsText", "ГАЙКИ  [4/4]", 20, TextAnchor.LowerRight,
                new Vector2(1f, 0f), new Vector2(1f, 0f), new Vector2(-280f, 72f), new Vector2(-42f, 104f),
                new Color(1.0f, 0.76f, 0.28f, 0.92f));
            _nutsText.font = mono;
            Text noiseLbl = CreateText(gpRoot, "NoiseLabel", "ШУМ", 14, TextAnchor.LowerRight,
                new Vector2(1f, 0f), new Vector2(1f, 0f), new Vector2(-280f, 44f), new Vector2(-216f, 64f),
                new Color(0.68f, 0.74f, 0.80f, 0.74f));
            noiseLbl.font = mono;
            _noiseFill = CreateBar(gpRoot, "NoiseBar", new Vector2(1f, 0f), new Vector2(-206f, 48f), new Vector2(164f, 7f), new Color(0.16f, 0.85f, 0.95f, 0.85f));

            // Subtle bottom-center control hint
            Text hintTxt = CreateText(gpRoot, "HintText", "[SHIFT] БЕГ   [CTRL] ПРИСЕД   [ПКМ/G] ГАЙКА   [E] ДЕЙСТВИЕ", 15, TextAnchor.LowerCenter,
                new Vector2(0.5f, 0f), new Vector2(0.5f, 0f), new Vector2(-420f, 20f), new Vector2(420f, 42f),
                new Color(0.68f, 0.76f, 0.79f, 0.65f));
            hintTxt.font = mono;

            // State overlay panel (Pause / Caught / Victory)
            _stateOverlayPanel = new GameObject("StateOverlay");
            _stateOverlayPanel.transform.SetParent(root, false);
            RectTransform ovRect = _stateOverlayPanel.AddComponent<RectTransform>();
            ovRect.anchorMin = Vector2.zero;
            ovRect.anchorMax = Vector2.one;
            ovRect.offsetMin = Vector2.zero;
            ovRect.offsetMax = Vector2.zero;
            CreatePanel(ovRect, "Backdrop", Vector2.zero, Vector2.one, Vector2.zero, Vector2.zero, new Color(0.01f, 0.01f, 0.02f, 0.78f));
            _stateOverlayTitle = CreateText(ovRect, "Title", "", 54, TextAnchor.MiddleCenter,
                new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(-480f, -10f), new Vector2(480f, 90f),
                Color.white);
            _stateOverlayHint = CreateText(ovRect, "Hint", "", 22, TextAnchor.MiddleCenter,
                new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(-420f, -72f), new Vector2(420f, -20f),
                new Color(0.84f, 0.90f, 0.94f, 0.85f));
            _stateOverlayPanel.SetActive(false);

            // Cinematic cutscene letterbox bars & black fade overlay (rendered above HUD, below Pause/End state)
            _letterboxTop = CreatePanel(root, "LetterboxTop", new Vector2(0f, 1f), Vector2.one, Vector2.zero, Vector2.zero, Color.black).rectTransform;
            _letterboxBottom = CreatePanel(root, "LetterboxBottom", Vector2.zero, new Vector2(1f, 0f), Vector2.zero, Vector2.zero, Color.black).rectTransform;
            _fadeOverlay = CreatePanel(root, "CutsceneFade", Vector2.zero, Vector2.one, Vector2.zero, Vector2.zero, new Color(0f, 0f, 0f, 0f));
            // Keep state overlay on top of fade so "ПОЙМАН" / "ПРОЙДЕН" is crisp
            _stateOverlayPanel.transform.SetAsLastSibling();
            // Keep subtitles legible above letterbox bars during cutscenes
            subGo.transform.SetAsLastSibling();
            _stateOverlayPanel.transform.SetAsLastSibling();
        }

        private Image CreatePanel(RectTransform parent, string name, Vector2 anchorMin, Vector2 anchorMax, Vector2 offsetMin, Vector2 offsetMax, Color color)
        {
            GameObject go = new GameObject(name);
            go.transform.SetParent(parent, false);
            RectTransform rt = go.AddComponent<RectTransform>();
            rt.anchorMin = anchorMin;
            rt.anchorMax = anchorMax;
            rt.offsetMin = offsetMin;
            rt.offsetMax = offsetMax;
            Image img = go.AddComponent<Image>();
            img.color = color;
            img.raycastTarget = false;
            return img;
        }

        private static void SetMeter(Image image, float fraction)
        {
            Vector2 edge = new Vector2(Mathf.Clamp01(fraction), 1f);
            if (image.rectTransform.anchorMax != edge)
                image.rectTransform.anchorMax = edge;
        }

        private Image CreateBar(RectTransform parent, string name, Vector2 anchor, Vector2 pos, Vector2 size, Color fillColor)
        {
            GameObject bgGo = new GameObject(name);
            bgGo.transform.SetParent(parent, false);
            RectTransform bgRt = bgGo.AddComponent<RectTransform>();
            bgRt.anchorMin = anchor;
            bgRt.anchorMax = anchor;
            bgRt.pivot = Vector2.zero;
            bgRt.anchoredPosition = pos;
            bgRt.sizeDelta = size;
            Image bgImg = bgGo.AddComponent<Image>();
            bgImg.color = new Color(0.08f, 0.12f, 0.16f, 0.65f);
            bgImg.raycastTarget = false;

            GameObject fillGo = new GameObject("Fill");
            fillGo.transform.SetParent(bgRt, false);
            RectTransform fRt = fillGo.AddComponent<RectTransform>();
            fRt.anchorMin = Vector2.zero;
            fRt.anchorMax = Vector2.one;
            fRt.offsetMin = Vector2.zero;
            fRt.offsetMax = Vector2.zero;
            Image fImg = fillGo.AddComponent<Image>();
            fImg.color = fillColor;
            SetMeter(fImg, 1f);
            fImg.raycastTarget = false;
            return fImg;
        }

        private Text CreateText(RectTransform parent, string name, string content, int fontSize, TextAnchor alignment, Vector2 anchorMin, Vector2 anchorMax, Vector2 offsetMin, Vector2 offsetMax, Color color)
        {
            GameObject go = new GameObject(name);
            go.transform.SetParent(parent, false);
            RectTransform rt = go.AddComponent<RectTransform>();
            rt.anchorMin = anchorMin;
            rt.anchorMax = anchorMax;
            rt.offsetMin = offsetMin;
            rt.offsetMax = offsetMax;
            Text txt = go.AddComponent<Text>();
            txt.font = _font;
            txt.text = content;
            txt.fontSize = fontSize;
            txt.alignment = alignment;
            txt.color = color;
            txt.horizontalOverflow = HorizontalWrapMode.Overflow;
            txt.verticalOverflow = VerticalWrapMode.Overflow;
            txt.raycastTarget = false;
            return txt;
        }

        public void SetReferences(PlayerController pc, PlayerInteractor pi, SonarWaveManager sm, DistractionThrower dt, BlindMonsterAI ai, HorrorAudioBank bank)
        {
            player = pc;
            interactor = pi;
            sonarManager = sm;
            thrower = dt;
            monster = ai;
            audioBank = bank;
        }

        public void SetStoryManager(StoryManager sm)
        {
            UnsubscribeStory();
            storyManager = sm;
            TrySubscribeStory();
        }

        public void SetFonts(Font display, Font mono)
        {
            displayFont = display;
            monoFont = mono;
        }
    }
}
