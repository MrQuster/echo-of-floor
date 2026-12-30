using System;
using System.Collections;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;

namespace EchoOfFloor
{
    /// <summary>
    /// Stark, brutalist industrial-horror menu controller for «Эхо Этажа: Протокол B4».
    /// Zero modal cards, zero neon glows, zero rounded boxes: live 3D North Corridor camera
    /// with ambient sonar pulses, distant «Слухач» silhouette, horizontal carbon scrim,
    /// left-aligned Cyrillic typography (AdwaitaSans / AdwaitaMono), hairline sliders,
    /// full keyboard + mouse navigation, and unified MainMenu / Pause / Caught / Victory UI.
    /// </summary>
    public class GameMenuController : MonoBehaviour
    {
        public static GameMenuController Instance { get; private set; }

        private enum SubPanel
        {
            None,
            Settings,
            Controls
        }

        private enum ActiveScreen
        {
            Hidden,
            MainMenu,
            Pause,
            Caught,
            Victory
        }

        [Header("Bundled Cyrillic Fonts")]
        [SerializeField] private Font displayFont;
        [SerializeField] private Font monoFont;
        [SerializeField] private Font monoBoldFont;

        [Header("Live 3D Menu Vista")]
        [SerializeField] private Camera menuCamera;
        [SerializeField] private Camera playerCamera;
        [SerializeField] private GameObject viewmodelRoot;
        [SerializeField] private Transform monsterVistaAnchor;
        [SerializeField] private float ambientPingInterval = 6.5f;

        [Header("Systems")]
        [SerializeField] private PlayerController player;
        [SerializeField] private BlindMonsterAI monster;
        [SerializeField] private CutsceneDirector cutsceneDirector;
        [SerializeField] private HorrorAudioBank audioBank;

        // Palette — stark industrial carbon, muted ash, oxidized emergency red
        private static readonly Color TitleColor = new Color32(0xEC, 0xEE, 0xE9, 0xFF);
        private static readonly Color TextIdleColor = new Color32(0xB8, 0xBF, 0xC2, 0xE8);
        private static readonly Color TextActiveColor = new Color32(0xF6, 0xF7, 0xF4, 0xFF);
        private static readonly Color MutedLabelColor = new Color32(0x8C, 0x96, 0x9C, 0xFF);
        private static readonly Color FooterColor = new Color32(0x6F, 0x78, 0x7E, 0xFF);
        private static readonly Color AccentRed = new Color32(0xC9, 0x38, 0x2E, 0xFF);
        private static readonly Color SubRed = new Color32(0xB7, 0x38, 0x30, 0xFF);
        private static readonly Color VictoryMuted = new Color32(0x90, 0xB8, 0x9C, 0xFF);
        private static readonly Color RuleColor = new Color(0.925f, 0.933f, 0.914f, 0.18f);
        private static readonly Color TrackBgColor = new Color(0.925f, 0.933f, 0.914f, 0.22f);

        private sealed class MenuRow
        {
            public GameObject root;
            public RectTransform textRect;
            public Text label;
            public Image marker;
            public Action onClick;
            public float targetOffset;
            public float currentOffset;
            public bool focused;
        }

        private Canvas _canvas;
        private RectTransform _canvasRoot;
        private Image _scrimImage;
        private Image _transitionVeil;
        private Texture2D _scrimTexture;

        private RectTransform _primaryColumn;
        private Text _stampText;
        private Text _titleText;
        private Text _subtitleText;
        private Text _footerText;
        private RectTransform _rowsParent;

        private RectTransform _settingsDrawer;
        private RectTransform _controlsDrawer;
        private Text _sensValueText;
        private Text _volValueText;
        private Text _fovValueText;
        private Text _screenModeText;
        private Text _invertYText;
        private Slider _sensSlider;
        private Slider _volSlider;
        private Slider _fovSlider;
        private Slider _exposureSlider;
        private Text _exposureValue;

        private readonly List<MenuRow> _activeRows = new List<MenuRow>(8);
        private int _selectedIndex;
        private SubPanel _subPanel = SubPanel.None;
        private ActiveScreen _activeScreen = ActiveScreen.Hidden;
        private bool _transitioning;
        private bool _subscribed;

        private Vector3 _menuCamBasePos;
        private Quaternion _menuCamBaseRot;
        private bool _menuCamCached;
        public const float ShowcaseDistance = 7.35f;
        private float _pingTimer = 1.1f;
        private AudioListener _menuListener;
        private AudioListener _playerListener;
        private AudioSource _uiAudioSource;
        private AudioClip _clickClip;

        private void Awake()
        {
            if (Instance != null && Instance != this)
            {
                Destroy(gameObject);
                return;
            }

            Instance = this;
            EnsureEventSystem();
            ResolveReferences();
            ResolveFonts();
            BuildClickAudio();
            BuildMenuCanvas();
        }

        private void Start()
        {
            ResolveReferences();
            TrySubscribe();

            if (menuCamera != null && !_menuCamCached)
            {
                _menuCamBasePos = menuCamera.transform.position;
                _menuCamBaseRot = menuCamera.transform.rotation;
                _menuCamCached = true;
            }

            GameState initialState = GameManager.Instance != null ? GameManager.Instance.CurrentState : GameState.Playing;
            if (initialState == GameState.MainMenu)
            {
                ActivateMainMenuVista();
                ShowScreen(ActiveScreen.MainMenu);
                Debug.Log("[EchoOfFloor] MainMenu initialized (state=MainMenu, live3D=True)");
            }
            else
            {
                SetMenuCameraActive(false);
                ShowScreen(ActiveScreen.Hidden);
                Debug.Log($"[EchoOfFloor] MainMenu skipped (state={initialState})");
            }
        }

        private void OnDestroy()
        {
            if (_subscribed && GameManager.Instance != null)
            {
                GameManager.Instance.OnGameStateChanged -= HandleGameStateChanged;
                _subscribed = false;
            }

            if (_scrimTexture != null)
            {
                Destroy(_scrimTexture);
                _scrimTexture = null;
            }

            if (Instance == this)
                Instance = null;
        }

        private void Update()
        {
            float dt = Time.unscaledDeltaTime;

            if (_activeScreen == ActiveScreen.MainMenu && !_transitioning)
            {
                UpdateLiveMenuVista(dt);
            }

            if (_activeScreen != ActiveScreen.Hidden && !_transitioning)
            {
                UpdateKeyboardNavigation();
            }

            // Smooth horizontal hairline shift on focused menu row
            for (int i = 0; i < _activeRows.Count; i++)
            {
                MenuRow row = _activeRows[i];
                if (row.textRect == null) continue;
                row.currentOffset = Mathf.MoveTowards(row.currentOffset, row.targetOffset, dt * 110f);
                row.textRect.anchoredPosition = new Vector2(row.currentOffset, 0f);
            }
        }

        public bool ConsumeEscape()
        {
            if (_subPanel != SubPanel.None)
            {
                PlayClick();
                SetSubPanel(SubPanel.None);
                return true;
            }
            return false;
        }

        public void SetReferences(
            Font display,
            Font mono,
            Font monoBold,
            Camera menuCam,
            Camera playerCam,
            GameObject vmRoot,
            PlayerController pc,
            BlindMonsterAI ai,
            CutsceneDirector director,
            HorrorAudioBank bank,
            Transform vistaAnchor)
        {
            displayFont = display;
            monoFont = mono;
            monoBoldFont = monoBold;
            menuCamera = menuCam;
            playerCamera = playerCam;
            viewmodelRoot = vmRoot;
            player = pc;
            monster = ai;
            cutsceneDirector = director;
            audioBank = bank;
            monsterVistaAnchor = vistaAnchor;
        }

        private void ResolveReferences()
        {
            if (player == null) player = FindObjectOfType<PlayerController>();
            if (playerCamera == null && player != null) playerCamera = player.GetComponentInChildren<Camera>(true);
            if (playerCamera == null && Camera.main != null && Camera.main != menuCamera) playerCamera = Camera.main;
            if (monster == null) monster = FindObjectOfType<BlindMonsterAI>();
            if (cutsceneDirector == null) cutsceneDirector = CutsceneDirector.Instance != null ? CutsceneDirector.Instance : FindObjectOfType<CutsceneDirector>();

            if (menuCamera != null)
                _menuListener = menuCamera.GetComponent<AudioListener>();
            if (playerCamera != null)
                _playerListener = playerCamera.GetComponent<AudioListener>();
        }

        private void ResolveFonts()
        {
            Font fallback = Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf");
            if (fallback == null) fallback = Resources.GetBuiltinResource<Font>("Arial.ttf");
            if (displayFont == null) displayFont = fallback;
            if (monoFont == null) monoFont = displayFont;
            if (monoBoldFont == null) monoBoldFont = monoFont;
        }

        private void TrySubscribe()
        {
            if (_subscribed || GameManager.Instance == null)
                return;

            GameManager.Instance.OnGameStateChanged += HandleGameStateChanged;
            _subscribed = true;
        }

        private void HandleGameStateChanged(GameState state)
        {
            if (_transitioning)
                return;

            switch (state)
            {
                case GameState.MainMenu:
                    ActivateMainMenuVista();
                    ShowScreen(ActiveScreen.MainMenu);
                    break;
                case GameState.Playing:
                    ShowScreen(ActiveScreen.Hidden);
                    break;
                case GameState.Paused:
                    ShowScreen(ActiveScreen.Pause);
                    break;
                case GameState.Caught:
                    ShowScreen(ActiveScreen.Caught);
                    break;
                case GameState.Victory:
                    ShowScreen(ActiveScreen.Victory);
                    break;
            }
        }

        private void ActivateMainMenuVista()
        {
            SetMenuCameraActive(true);
            _pingTimer = 0.6f;

            if (monster != null && monsterVistaAnchor != null)
            {
                Vector3 toCam = menuCamera != null ? (menuCamera.transform.position - monsterVistaAnchor.position) : Vector3.forward;
                toCam.y = 0f;
                Quaternion facing = toCam.sqrMagnitude > 0.001f ? Quaternion.LookRotation(toCam.normalized) : monsterVistaAnchor.rotation;
                Vector3 mark = monsterVistaAnchor.position;
                if (menuCamera != null)
                {
                    mark = menuCamera.transform.position - toCam.normalized * ShowcaseDistance;
                    mark.y = monsterVistaAnchor.position.y;
                }
                monster.EnterMenuShowcase(mark, facing);
            }
        }

        private void SetMenuCameraActive(bool active)
        {
            if (menuCamera != null)
                menuCamera.gameObject.SetActive(active);
            if (_menuListener != null)
                _menuListener.enabled = active;

            if (playerCamera != null)
                playerCamera.gameObject.SetActive(!active);
            if (_playerListener != null)
                _playerListener.enabled = !active;

            if (viewmodelRoot != null)
                viewmodelRoot.SetActive(!active);
        }

        private void UpdateLiveMenuVista(float dt)
        {
            if (menuCamera != null && _menuCamCached)
            {
                float t = Time.unscaledTime;
                float bobY = Mathf.Sin(t * 0.55f) * 0.032f;
                float swayYaw = Mathf.Sin(t * 0.28f) * 0.55f;
                float swayPitch = Mathf.Cos(t * 0.37f) * 0.35f;
                menuCamera.transform.position = _menuCamBasePos + new Vector3(0f, bobY, 0f);
                menuCamera.transform.rotation = _menuCamBaseRot * Quaternion.Euler(swayPitch, swayYaw, 0f);
            }

            _pingTimer -= dt;
            if (_pingTimer <= 0f)
            {
                _pingTimer = ambientPingInterval;
                Vector3 origin = menuCamera != null
                    ? menuCamera.transform.position + menuCamera.transform.forward * 1.4f
                    : Vector3.zero;
                SoundManager.Emit(origin, 26f, 0.55f, SoundSourceType.PlayerSonar, gameObject);
                if (audioBank != null && audioBank.sonarPing != null)
                    HorrorAudioBank.Play2D(audioBank.sonarPing, 0.16f);
            }
        }

        private void UpdateKeyboardNavigation()
        {
            if (_subPanel != SubPanel.None || _activeRows.Count == 0)
                return;

            if (Input.GetKeyDown(KeyCode.DownArrow) || Input.GetKeyDown(KeyCode.S))
            {
                SetSelectedIndex((_selectedIndex + 1) % _activeRows.Count, true);
            }
            else if (Input.GetKeyDown(KeyCode.UpArrow) || Input.GetKeyDown(KeyCode.W))
            {
                SetSelectedIndex((_selectedIndex - 1 + _activeRows.Count) % _activeRows.Count, true);
            }
            else if (Input.GetKeyDown(KeyCode.Return) || Input.GetKeyDown(KeyCode.KeypadEnter))
            {
                MenuRow row = _activeRows[_selectedIndex];
                if (row.onClick != null)
                {
                    PlayClick();
                    row.onClick.Invoke();
                }
            }
        }

        private void ShowScreen(ActiveScreen screen)
        {
            _activeScreen = screen;
            _subPanel = SubPanel.None;
            UpdateDrawers();

            bool visible = screen != ActiveScreen.Hidden;
            _scrimImage.gameObject.SetActive(visible);
            _primaryColumn.gameObject.SetActive(visible);

            ClearRows();
            if (!visible)
                return;

            switch (screen)
            {
                case ActiveScreen.MainMenu:
                    _stampText.text = "НИИ «РЕЗОНАНС»  /  СЕКТОР B4";
                    _titleText.text = "ЭХО ЭТАЖА";
                    _titleText.color = TitleColor;
                    _subtitleText.text = "ПРОТОКОЛ B4";
                    _subtitleText.color = SubRed;
                    _footerText.text = "v" + Application.version + "  /  LINUX x86_64";
                    AddRow("НАЧАТЬ", BeginGameTransition);
                    AddRow("НАСТРОЙКИ", () => SetSubPanel(SubPanel.Settings));
                    AddRow("УПРАВЛЕНИЕ", () => SetSubPanel(SubPanel.Controls));
                    AddRow("ВЫХОД", OnQuitClicked);
                    break;

                case ActiveScreen.Pause:
                    _stampText.text = "СИСТЕМА ПРИОСТАНОВЛЕНА";
                    _titleText.text = "ПАУЗА";
                    _titleText.color = TitleColor;
                    _subtitleText.text = "СЕКТОР B4  /  В ОЖИДАНИИ";
                    _subtitleText.color = MutedLabelColor;
                    _footerText.text = "[ESC] ПРОДОЛЖИТЬ";
                    AddRow("ПРОДОЛЖИТЬ", () => GameManager.Instance?.SetPaused(false));
                    AddRow("НАСТРОЙКИ", () => SetSubPanel(SubPanel.Settings));
                    AddRow("ЗАНОВО", () => GameManager.Instance?.RestartScene());
                    AddRow("В ГЛАВНОЕ МЕНЮ", () => GameManager.Instance?.ReturnToMainMenu());
                    AddRow("ВЫХОД", OnQuitClicked);
                    break;

                case ActiveScreen.Caught:
                    _stampText.text = "ИНЦИДЕНТ  /  СЕКТОР B4";
                    _titleText.text = "ПОТЕРЯ СИГНАЛА";
                    _titleText.color = AccentRed;
                    _subtitleText.text = "ОБЪЕКТ-04 ПЕРЕХВАТИЛ ЦЕЛЬ";
                    _subtitleText.color = MutedLabelColor;
                    _footerText.text = "[R] ПОВТОРИТЬ ПОПЫТКУ";
                    AddRow("ЗАНОВО", () => GameManager.Instance?.RestartScene());
                    AddRow("В ГЛАВНОЕ МЕНЮ", () => GameManager.Instance?.ReturnToMainMenu());
                    break;

                case ActiveScreen.Victory:
                    _stampText.text = "СТАТУС  /  ПОДЪЁМ";
                    _titleText.text = "ЭВАКУАЦИЯ ЗАВЕРШЕНА";
                    _titleText.color = TitleColor;
                    _subtitleText.text = "ЭТАЖ B4 ПРОЙДЕН";
                    _subtitleText.color = VictoryMuted;
                    _footerText.text = "[R] ИГРАТЬ СНОВА";
                    AddRow("ИГРАТЬ СНОВА", () => GameManager.Instance?.RestartScene());
                    AddRow("В ГЛАВНОЕ МЕНЮ", () => GameManager.Instance?.ReturnToMainMenu());
                    break;
            }

            SetSelectedIndex(0, false);
        }

        private void BeginGameTransition()
        {
            if (_transitioning)
                return;
            StartCoroutine(StartGameRoutine());
        }

        private IEnumerator StartGameRoutine()
        {
            _transitioning = true;
            _subPanel = SubPanel.None;
            UpdateDrawers();

            float t = 0f;
            const float fadeOut = 0.55f;
            while (t < fadeOut)
            {
                t += Time.unscaledDeltaTime;
                SetVeilAlpha(Mathf.Clamp01(t / fadeOut));
                yield return null;
            }

            SetVeilAlpha(1f);
            ShowScreen(ActiveScreen.Hidden);
            SetMenuCameraActive(false);

            if (monster != null)
                monster.ExitMenuShowcaseAndStart();

            GameSettings.Apply(player, playerCamera, cutsceneDirector);

            if (GameManager.Instance != null)
                GameManager.Instance.StartGame();

            // Let CutsceneDirector take ownership cleanly while veil dissolves
            t = 0f;
            const float fadeIn = 0.65f;
            while (t < fadeIn)
            {
                t += Time.unscaledDeltaTime;
                SetVeilAlpha(1f - Mathf.Clamp01(t / fadeIn));
                yield return null;
            }

            SetVeilAlpha(0f);
            _transitioning = false;
        }

        private void OnQuitClicked()
        {
            if (GameManager.Instance != null)
                GameManager.Instance.QuitGame();
            else
                Application.Quit();
        }

        private void SetSubPanel(SubPanel panel)
        {
            _subPanel = (_subPanel == panel) ? SubPanel.None : panel;
            if (_subPanel == SubPanel.Settings)
                SyncSettingsUI();
            UpdateDrawers();
        }

        private void UpdateDrawers()
        {
            if (_settingsDrawer != null)
                _settingsDrawer.gameObject.SetActive(_subPanel == SubPanel.Settings);
            if (_controlsDrawer != null)
                _controlsDrawer.gameObject.SetActive(_subPanel == SubPanel.Controls);
        }

        private void SetVeilAlpha(float a)
        {
            if (_transitionVeil == null) return;
            _transitionVeil.color = new Color(0f, 0f, 0f, a);
            _transitionVeil.raycastTarget = a > 0.05f;
        }

        private void ClearRows()
        {
            for (int i = 0; i < _activeRows.Count; i++)
            {
                if (_activeRows[i].root != null)
                    Destroy(_activeRows[i].root);
            }
            _activeRows.Clear();
            _selectedIndex = 0;
        }

        private void AddRow(string text, Action onClick)
        {
            int idx = _activeRows.Count;
            GameObject rowGo = new GameObject($"Row_{idx}");
            rowGo.transform.SetParent(_rowsParent, false);
            RectTransform rt = rowGo.AddComponent<RectTransform>();
            rt.anchorMin = new Vector2(0f, 1f);
            rt.anchorMax = new Vector2(1f, 1f);
            rt.pivot = new Vector2(0f, 1f);
            rt.anchoredPosition = new Vector2(0f, -idx * 48f);
            rt.sizeDelta = new Vector2(0f, 40f);

            // Transparent hit target
            Image hit = rowGo.AddComponent<Image>();
            hit.color = new Color(0f, 0f, 0f, 0f);
            hit.raycastTarget = true;

            // Left vertical hairline marker (#C9382E, 2px x 22px)
            GameObject barGo = new GameObject("ActiveBar");
            barGo.transform.SetParent(rt, false);
            RectTransform barRt = barGo.AddComponent<RectTransform>();
            barRt.anchorMin = new Vector2(0f, 0.5f);
            barRt.anchorMax = new Vector2(0f, 0.5f);
            barRt.pivot = new Vector2(0f, 0.5f);
            barRt.anchoredPosition = new Vector2(0f, 0f);
            barRt.sizeDelta = new Vector2(2f, 22f);
            Image barImg = barGo.AddComponent<Image>();
            barImg.color = AccentRed;
            barImg.raycastTarget = false;
            barImg.enabled = false;

            GameObject lblGo = new GameObject("Label");
            lblGo.transform.SetParent(rt, false);
            RectTransform lblRt = lblGo.AddComponent<RectTransform>();
            lblRt.anchorMin = new Vector2(0f, 0f);
            lblRt.anchorMax = new Vector2(1f, 1f);
            lblRt.offsetMin = Vector2.zero;
            lblRt.offsetMax = Vector2.zero;
            Text lbl = lblGo.AddComponent<Text>();
            lbl.font = displayFont;
            lbl.text = text;
            lbl.fontSize = 23;
            lbl.alignment = TextAnchor.MiddleLeft;
            lbl.color = TextIdleColor;
            lbl.horizontalOverflow = HorizontalWrapMode.Overflow;
            lbl.raycastTarget = false;

            Button btn = rowGo.AddComponent<Button>();
            btn.transition = Selectable.Transition.None;
            btn.onClick.AddListener(() =>
            {
                PlayClick();
                onClick?.Invoke();
            });

            MenuRow row = new MenuRow
            {
                root = rowGo,
                textRect = lblRt,
                label = lbl,
                marker = barImg,
                onClick = onClick
            };
            _activeRows.Add(row);

            MenuRowHover hover = rowGo.AddComponent<MenuRowHover>();
            hover.onEnter = () => SetSelectedIndex(idx, true);
        }

        private void SetSelectedIndex(int idx, bool playSound)
        {
            if (_activeRows.Count == 0)
                return;

            idx = Mathf.Clamp(idx, 0, _activeRows.Count - 1);
            bool changed = idx != _selectedIndex;
            _selectedIndex = idx;

            for (int i = 0; i < _activeRows.Count; i++)
            {
                MenuRow r = _activeRows[i];
                bool active = i == _selectedIndex;
                r.focused = active;
                r.label.color = active ? TextActiveColor : TextIdleColor;
                r.marker.enabled = active;
                r.targetOffset = active ? 12f : 0f;
            }

            if (playSound && changed)
                PlayClick();
        }

        private void BuildMenuCanvas()
        {
            GameObject canvasGo = new GameObject("GameMenu_Canvas");
            canvasGo.transform.SetParent(transform, false);
            _canvas = canvasGo.AddComponent<Canvas>();
            _canvas.renderMode = RenderMode.ScreenSpaceOverlay;
            _canvas.sortingOrder = 100;

            CanvasScaler scaler = canvasGo.AddComponent<CanvasScaler>();
            scaler.uiScaleMode = CanvasScaler.ScaleMode.ScaleWithScreenSize;
            scaler.referenceResolution = new Vector2(1920f, 1080f);
            scaler.matchWidthOrHeight = 0.5f;

            canvasGo.AddComponent<GraphicRaycaster>();
            _canvasRoot = canvasGo.GetComponent<RectTransform>();

            // Procedural horizontal left-edge carbon scrim (256x1, alpha 0.88 -> 0.0 at 56% width)
            _scrimTexture = new Texture2D(256, 1, TextureFormat.RGBA32, false);
            _scrimTexture.wrapMode = TextureWrapMode.Clamp;
            for (int x = 0; x < 256; x++)
            {
                float u = x / 255f;
                float fade = u < 0.56f ? Mathf.Pow(1f - (u / 0.56f), 1.45f) : 0f;
                byte a = (byte)Mathf.Clamp(Mathf.RoundToInt(fade * 0.90f * 255f), 0, 255);
                _scrimTexture.SetPixel(x, 0, new Color32(0x03, 0x05, 0x07, a));
            }
            _scrimTexture.Apply();

            GameObject scrimGo = new GameObject("CarbonScrim");
            scrimGo.transform.SetParent(_canvasRoot, false);
            RectTransform scrimRt = scrimGo.AddComponent<RectTransform>();
            scrimRt.anchorMin = Vector2.zero;
            scrimRt.anchorMax = Vector2.one;
            scrimRt.offsetMin = Vector2.zero;
            scrimRt.offsetMax = Vector2.zero;
            _scrimImage = scrimGo.AddComponent<Image>();
            _scrimImage.sprite = Sprite.Create(_scrimTexture, new Rect(0, 0, 256, 1), new Vector2(0.5f, 0.5f));
            _scrimImage.color = Color.white;
            _scrimImage.raycastTarget = false;

            // Left-aligned editorial column (no card background!)
            GameObject colGo = new GameObject("PrimaryColumn");
            colGo.transform.SetParent(_canvasRoot, false);
            _primaryColumn = colGo.AddComponent<RectTransform>();
            _primaryColumn.anchorMin = new Vector2(0f, 0f);
            _primaryColumn.anchorMax = new Vector2(0f, 1f);
            _primaryColumn.pivot = new Vector2(0f, 0.5f);
            _primaryColumn.anchoredPosition = new Vector2(96f, 0f);
            _primaryColumn.sizeDelta = new Vector2(440f, 0f);

            _stampText = CreateText(_primaryColumn, "FacilityStamp", "НИИ «РЕЗОНАНС»  /  СЕКТОР B4", monoFont, 13,
                TextAnchor.UpperLeft, new Vector2(0f, 0.5f), new Vector2(0f, 224f), new Vector2(440f, 24f), MutedLabelColor);

            _titleText = CreateText(_primaryColumn, "Title", "ЭХО ЭТАЖА", displayFont, 58,
                TextAnchor.UpperLeft, new Vector2(0f, 0.5f), new Vector2(0f, 194f), new Vector2(680f, 76f), TitleColor);

            // Thin 1px editorial rule
            GameObject ruleGo = new GameObject("Rule");
            ruleGo.transform.SetParent(_primaryColumn, false);
            RectTransform ruleRt = ruleGo.AddComponent<RectTransform>();
            ruleRt.anchorMin = new Vector2(0f, 0.5f);
            ruleRt.anchorMax = new Vector2(0f, 0.5f);
            ruleRt.pivot = new Vector2(0f, 1f);
            ruleRt.anchoredPosition = new Vector2(0f, 114f);
            ruleRt.sizeDelta = new Vector2(360f, 1f);
            Image ruleImg = ruleGo.AddComponent<Image>();
            ruleImg.color = RuleColor;
            ruleImg.raycastTarget = false;

            _subtitleText = CreateText(_primaryColumn, "Subtitle", "ПРОТОКОЛ B4", monoBoldFont, 16,
                TextAnchor.UpperLeft, new Vector2(0f, 0.5f), new Vector2(0f, 98f), new Vector2(440f, 28f), SubRed);

            GameObject rowsGo = new GameObject("MenuRows");
            rowsGo.transform.SetParent(_primaryColumn, false);
            _rowsParent = rowsGo.AddComponent<RectTransform>();
            _rowsParent.anchorMin = new Vector2(0f, 0.5f);
            _rowsParent.anchorMax = new Vector2(0f, 0.5f);
            _rowsParent.pivot = new Vector2(0f, 1f);
            _rowsParent.anchoredPosition = new Vector2(0f, 26f);
            _rowsParent.sizeDelta = new Vector2(360f, 260f);

            _footerText = CreateText(_primaryColumn, "Footer", "v" + Application.version + "  /  LINUX x86_64", monoFont, 12,
                TextAnchor.LowerLeft, new Vector2(0f, 0f), new Vector2(0f, 44f), new Vector2(440f, 22f), FooterColor);

            BuildSettingsDrawer();
            BuildControlsDrawer();

            // Full-screen black fade veil (for clean start-game transition)
            GameObject veilGo = new GameObject("TransitionVeil");
            veilGo.transform.SetParent(_canvasRoot, false);
            RectTransform vRt = veilGo.AddComponent<RectTransform>();
            vRt.anchorMin = Vector2.zero;
            vRt.anchorMax = Vector2.one;
            vRt.offsetMin = Vector2.zero;
            vRt.offsetMax = Vector2.zero;
            _transitionVeil = veilGo.AddComponent<Image>();
            _transitionVeil.color = new Color(0f, 0f, 0f, 0f);
            _transitionVeil.raycastTarget = false;
        }

        private void BuildSettingsDrawer()
        {
            _settingsDrawer = CreateDrawerRoot("SettingsDrawer");
            _settingsDrawer.sizeDelta = new Vector2(480f, 536f);

            CreateText(_settingsDrawer, "Header", "НАСТРОЙКИ", monoBoldFont, 15,
                TextAnchor.UpperLeft, new Vector2(0f, 1f), new Vector2(32f, 0f), new Vector2(420f, 28f), TitleColor);

            float y = -54f;
            _sensSlider = CreateHairlineSlider(_settingsDrawer, "ЧУВСТВИТЕЛЬНОСТЬ МЫШИ", y, 0.5f, 5.0f, GameSettings.MouseSensitivity,
                out _sensValueText, v =>
                {
                    GameSettings.MouseSensitivity = v;
                    GameSettings.Save();
                    GameSettings.Apply(player, playerCamera, cutsceneDirector);
                    _sensValueText.text = v.ToString("0.0");
                });
            y -= 76f;

            _volSlider = CreateHairlineSlider(_settingsDrawer, "ГРОМКОСТЬ ЗВУКА", y, 0f, 1f, GameSettings.MasterVolume,
                out _volValueText, v =>
                {
                    GameSettings.MasterVolume = v;
                    GameSettings.Save();
                    GameSettings.Apply(player, playerCamera, cutsceneDirector);
                    _volValueText.text = $"{Mathf.RoundToInt(v * 100f)}%";
                });
            y -= 76f;

            _fovSlider = CreateHairlineSlider(_settingsDrawer, "ПОЛЕ ЗРЕНИЯ (FOV)", y, 60f, 95f, GameSettings.FieldOfView,
                out _fovValueText, v =>
                {
                    GameSettings.FieldOfView = v;
                    GameSettings.Save();
                    GameSettings.Apply(player, playerCamera, cutsceneDirector);
                    _fovValueText.text = $"{Mathf.RoundToInt(v)}°";
                });
            y -= 78f;

            _exposureSlider = CreateHairlineSlider(_settingsDrawer, "ЯРКОСТЬ СЦЕНЫ", y,
                GameSettings.MinExposure, GameSettings.MaxExposure, GameSettings.Exposure, out _exposureValue, v =>
                {
                    GameSettings.Exposure = v;
                    GameSettings.ApplyExposure();
                    GameSettings.Save();
                    _exposureValue.text = ExposureLabel(v);
                });
            y -= 78f;

            // Screen mode toggle
            CreateText(_settingsDrawer, "ScreenLabel", "РЕЖИМ ЭКРАНА", monoFont, 15,
                TextAnchor.MiddleLeft, new Vector2(0f, 1f), new Vector2(32f, y), new Vector2(240f, 28f), MutedLabelColor);
            _screenModeText = CreateInlineAction(_settingsDrawer, GameSettings.Fullscreen ? "ПОЛНЫЙ ЭКРАН" : "В ОКНЕ",
                new Vector2(280f, y), new Vector2(180f, 28f), TextAnchor.MiddleRight, monoBoldFont, 14, TitleColor, () =>
                {
                    GameSettings.Fullscreen = !GameSettings.Fullscreen;
                    GameSettings.Save();
                    GameSettings.Apply(player, playerCamera, cutsceneDirector);
                    _screenModeText.text = GameSettings.Fullscreen ? "ПОЛНЫЙ ЭКРАН" : "В ОКНЕ";
                });
            y -= 42f;

            // Invert Y toggle
            CreateText(_settingsDrawer, "InvertYLabel", "ИНВЕРСИЯ МЫШИ (Y)", monoFont, 15,
                TextAnchor.MiddleLeft, new Vector2(0f, 1f), new Vector2(32f, y), new Vector2(240f, 28f), MutedLabelColor);
            _invertYText = CreateInlineAction(_settingsDrawer, GameSettings.InvertY ? "ВКЛ" : "ВЫКЛ",
                new Vector2(280f, y), new Vector2(180f, 28f), TextAnchor.MiddleRight, monoBoldFont, 14, TitleColor, () =>
                {
                    GameSettings.InvertY = !GameSettings.InvertY;
                    GameSettings.Save();
                    _invertYText.text = GameSettings.InvertY ? "ВКЛ" : "ВЫКЛ";
                });
            y -= 58f;

            CreateInlineAction(_settingsDrawer, "СБРОСИТЬ ПО УМОЛЧАНИЮ", new Vector2(32f, y), new Vector2(260f, 28f),
                TextAnchor.MiddleLeft, monoFont, 13, MutedLabelColor, () =>
                {
                    GameSettings.ResetDefaults();
                    GameSettings.Apply(player, playerCamera, cutsceneDirector);
                    SyncSettingsUI();
                });

            CreateInlineAction(_settingsDrawer, "НАЗАД  [ESC]", new Vector2(32f, y - 38f), new Vector2(200f, 28f),
                TextAnchor.MiddleLeft, monoBoldFont, 14, AccentRed, () => SetSubPanel(SubPanel.None));

            _settingsDrawer.gameObject.SetActive(false);
        }

        private void BuildControlsDrawer()
        {
            _controlsDrawer = CreateDrawerRoot("ControlsDrawer");

            CreateText(_controlsDrawer, "Header", "УПРАВЛЕНИЕ", monoBoldFont, 15,
                TextAnchor.UpperLeft, new Vector2(0f, 1f), new Vector2(32f, 0f), new Vector2(420f, 28f), TitleColor);

            string[,] bindings =
            {
                { "WASD", "Перемещение" },
                { "SHIFT", "Бег (шумная волна)" },
                { "CTRL / C", "Приседание (тихо)" },
                { "ЛКМ / ПРОБЕЛ", "Импульс сонара" },
                { "ПКМ / G", "Бросить гайку (4 шт.)" },
                { "E", "Взаимодействие" },
                { "ESC", "Пауза / Назад" },
                { "R", "Перезапуск после финала" }
            };

            float y = -48f;
            for (int i = 0; i < bindings.GetLength(0); i++)
            {
                CreateText(_controlsDrawer, $"Key_{i}", bindings[i, 0], monoBoldFont, 13,
                    TextAnchor.MiddleLeft, new Vector2(0f, 1f), new Vector2(32f, y), new Vector2(160f, 24f), TitleColor);
                CreateText(_controlsDrawer, $"Act_{i}", bindings[i, 1], displayFont, 15,
                    TextAnchor.MiddleLeft, new Vector2(0f, 1f), new Vector2(204f, y), new Vector2(260f, 24f), TextIdleColor);
                y -= 32f;
            }

            CreateText(_controlsDrawer, "Tip", "Импульс сонара в упор (≤ 5 м) оглушает Слухача на 2 сек.", displayFont, 13,
                TextAnchor.UpperLeft, new Vector2(0f, 1f), new Vector2(32f, y - 16f), new Vector2(420f, 40f), MutedLabelColor);

            CreateInlineAction(_controlsDrawer, "НАЗАД  [ESC]", new Vector2(32f, y - 62f), new Vector2(200f, 28f),
                TextAnchor.MiddleLeft, monoBoldFont, 14, AccentRed, () => SetSubPanel(SubPanel.None));

            _controlsDrawer.gameObject.SetActive(false);
        }

        private RectTransform CreateDrawerRoot(string name)
        {
            GameObject go = new GameObject(name);
            go.transform.SetParent(_canvasRoot, false);
            RectTransform rt = go.AddComponent<RectTransform>();
            rt.anchorMin = new Vector2(0f, 0.5f);
            rt.anchorMax = new Vector2(0f, 0.5f);
            rt.pivot = new Vector2(0f, 0.5f);
            rt.anchoredPosition = new Vector2(500f, -12f);
            rt.sizeDelta = new Vector2(480f, 440f);

            // Thin 1px vertical editorial divider (no box background!)
            GameObject divGo = new GameObject("LeftDivider");
            divGo.transform.SetParent(rt, false);
            RectTransform divRt = divGo.AddComponent<RectTransform>();
            divRt.anchorMin = new Vector2(0f, 0f);
            divRt.anchorMax = new Vector2(0f, 1f);
            divRt.pivot = new Vector2(0f, 0.5f);
            divRt.anchoredPosition = Vector2.zero;
            divRt.sizeDelta = new Vector2(1f, 0f);
            Image divImg = divGo.AddComponent<Image>();
            divImg.color = new Color(0.925f, 0.933f, 0.914f, 0.16f);
            divImg.raycastTarget = false;

            return rt;
        }

        private Slider CreateHairlineSlider(RectTransform parent, string label, float y, float min, float max, float initial,
            out Text valueText, Action<float> onChanged)
        {
            CreateText(parent, $"Lbl_{label}", label, monoFont, 15,
                TextAnchor.MiddleLeft, new Vector2(0f, 1f), new Vector2(32f, y), new Vector2(310f, 22f), MutedLabelColor);

            valueText = CreateText(parent, $"Val_{label}", "", monoBoldFont, 14,
                TextAnchor.MiddleRight, new Vector2(0f, 1f), new Vector2(340f, y), new Vector2(120f, 22f), TitleColor);

            GameObject slGo = new GameObject($"Slider_{label}");
            slGo.transform.SetParent(parent, false);
            RectTransform slRt = slGo.AddComponent<RectTransform>();
            slRt.anchorMin = new Vector2(0f, 1f);
            slRt.anchorMax = new Vector2(0f, 1f);
            slRt.pivot = new Vector2(0f, 1f);
            slRt.anchoredPosition = new Vector2(32f, y - 30f);
            slRt.sizeDelta = new Vector2(428f, 20f);

            // Track background (2px hairline)
            GameObject bgGo = new GameObject("Track");
            bgGo.transform.SetParent(slRt, false);
            RectTransform bgRt = bgGo.AddComponent<RectTransform>();
            bgRt.anchorMin = new Vector2(0f, 0.5f);
            bgRt.anchorMax = new Vector2(1f, 0.5f);
            bgRt.sizeDelta = new Vector2(0f, 2f);
            Image bgImg = bgGo.AddComponent<Image>();
            bgImg.color = TrackBgColor;
            bgImg.raycastTarget = false;

            // Fill area
            GameObject fillArea = new GameObject("FillArea");
            fillArea.transform.SetParent(slRt, false);
            RectTransform faRt = fillArea.AddComponent<RectTransform>();
            faRt.anchorMin = new Vector2(0f, 0.5f);
            faRt.anchorMax = new Vector2(1f, 0.5f);
            faRt.sizeDelta = new Vector2(0f, 2f);

            GameObject fillGo = new GameObject("Fill");
            fillGo.transform.SetParent(faRt, false);
            RectTransform fRt = fillGo.AddComponent<RectTransform>();
            fRt.anchorMin = Vector2.zero;
            fRt.anchorMax = Vector2.one;
            fRt.offsetMin = Vector2.zero;
            fRt.offsetMax = Vector2.zero;
            Image fImg = fillGo.AddComponent<Image>();
            fImg.color = TitleColor;
            fImg.raycastTarget = false;

            // Handle slide area
            GameObject handleArea = new GameObject("HandleArea");
            handleArea.transform.SetParent(slRt, false);
            RectTransform haRt = handleArea.AddComponent<RectTransform>();
            haRt.anchorMin = Vector2.zero;
            haRt.anchorMax = Vector2.one;
            haRt.offsetMin = Vector2.zero;
            haRt.offsetMax = Vector2.zero;

            GameObject handleGo = new GameObject("Handle");
            handleGo.transform.SetParent(haRt, false);
            RectTransform hRt = handleGo.AddComponent<RectTransform>();
            hRt.sizeDelta = new Vector2(8f, 16f);
            Image hImg = handleGo.AddComponent<Image>();
            hImg.color = AccentRed;

            // Invisible hit graphic on root for effortless dragging
            Image hit = slGo.AddComponent<Image>();
            hit.color = new Color(0f, 0f, 0f, 0f);

            Slider sl = slGo.AddComponent<Slider>();
            sl.minValue = min;
            sl.maxValue = max;
            sl.value = initial;
            sl.fillRect = fRt;
            sl.handleRect = hRt;
            sl.targetGraphic = hImg;
            sl.direction = Slider.Direction.LeftToRight;
            sl.onValueChanged.AddListener(v => onChanged?.Invoke(v));

            // SyncSettingsUI formats values on open. Invoking callbacks in
            // Awake could overwrite saved preferences before GameManager loads.
            return sl;
        }

        private Text CreateInlineAction(RectTransform parent, string label, Vector2 pos, Vector2 size,
            TextAnchor align, Font font, int fontSize, Color color, Action onClick)
        {
            GameObject go = new GameObject($"Action_{label}");
            go.transform.SetParent(parent, false);
            RectTransform rt = go.AddComponent<RectTransform>();
            rt.anchorMin = new Vector2(0f, 1f);
            rt.anchorMax = new Vector2(0f, 1f);
            rt.pivot = new Vector2(0f, 1f);
            rt.anchoredPosition = pos;
            rt.sizeDelta = size;

            Text txt = go.AddComponent<Text>();
            txt.font = font;
            txt.text = label;
            txt.fontSize = fontSize;
            txt.alignment = align;
            txt.color = color;
            txt.raycastTarget = true;

            Button btn = go.AddComponent<Button>();
            btn.transition = Selectable.Transition.None;
            btn.onClick.AddListener(() =>
            {
                PlayClick();
                onClick?.Invoke();
            });
            return txt;
        }

        private static string ExposureLabel(float value) => value.ToString("+0.0;-0.0;0.0") + " EV";

        private void SyncSettingsUI()
        {
            if (_sensSlider != null) _sensSlider.SetValueWithoutNotify(GameSettings.MouseSensitivity);
            if (_sensValueText != null) _sensValueText.text = GameSettings.MouseSensitivity.ToString("0.0");

            if (_volSlider != null) _volSlider.SetValueWithoutNotify(GameSettings.MasterVolume);
            if (_volValueText != null) _volValueText.text = $"{Mathf.RoundToInt(GameSettings.MasterVolume * 100f)}%";

            if (_exposureSlider != null) _exposureSlider.SetValueWithoutNotify(GameSettings.Exposure);
            if (_exposureValue != null) _exposureValue.text = ExposureLabel(GameSettings.Exposure);

            if (_fovSlider != null) _fovSlider.SetValueWithoutNotify(GameSettings.FieldOfView);
            if (_fovValueText != null) _fovValueText.text = $"{Mathf.RoundToInt(GameSettings.FieldOfView)}°";

            if (_screenModeText != null) _screenModeText.text = GameSettings.Fullscreen ? "ПОЛНЫЙ ЭКРАН" : "В ОКНЕ";
            if (_invertYText != null) _invertYText.text = GameSettings.InvertY ? "ВКЛ" : "ВЫКЛ";
        }

        private Text CreateText(RectTransform parent, string name, string content, Font font, int size,
            TextAnchor align, Vector2 anchor, Vector2 pos, Vector2 dims, Color color)
        {
            GameObject go = new GameObject(name);
            go.transform.SetParent(parent, false);
            RectTransform rt = go.AddComponent<RectTransform>();
            rt.anchorMin = anchor;
            rt.anchorMax = anchor;
            rt.pivot = new Vector2(0f, anchor.y < 0.1f ? 0f : 1f);
            rt.anchoredPosition = pos;
            rt.sizeDelta = dims;

            Text txt = go.AddComponent<Text>();
            txt.font = font;
            txt.text = content;
            txt.fontSize = size;
            txt.alignment = align;
            txt.color = color;
            txt.horizontalOverflow = HorizontalWrapMode.Overflow;
            txt.verticalOverflow = VerticalWrapMode.Overflow;
            txt.raycastTarget = false;
            return txt;
        }

        private void BuildClickAudio()
        {
            _uiAudioSource = gameObject.AddComponent<AudioSource>();
            _uiAudioSource.playOnAwake = false;
            _uiAudioSource.loop = false;
            _uiAudioSource.spatialBlend = 0f;
            _uiAudioSource.ignoreListenerPause = true;

            // Crisp dry mechanical relay click (18ms)
            const int sr = 22050;
            int samples = sr / 55;
            float[] data = new float[samples];
            for (int i = 0; i < samples; i++)
            {
                float t = i / (float)samples;
                float env = (1f - t) * (1f - t);
                data[i] = Mathf.Sin(2f * Mathf.PI * 620f * (i / (float)sr)) * env * 0.45f;
            }
            _clickClip = AudioClip.Create("UI_MechanicalClick", samples, 1, sr, false);
            _clickClip.SetData(data, 0);
        }

        private void PlayClick()
        {
            if (_uiAudioSource != null && _clickClip != null)
                _uiAudioSource.PlayOneShot(_clickClip, 0.14f);
        }

        private static void EnsureEventSystem()
        {
            if (FindObjectOfType<EventSystem>() != null)
                return;

            GameObject esGo = new GameObject("EventSystem");
            esGo.AddComponent<EventSystem>();
            esGo.AddComponent<StandaloneInputModule>();
        }

        private sealed class MenuRowHover : MonoBehaviour, IPointerEnterHandler
        {
            public Action onEnter;

            public void OnPointerEnter(PointerEventData eventData)
            {
                onEnter?.Invoke();
            }
        }
    }
}
