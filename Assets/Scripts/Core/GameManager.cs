using System;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace EchoOfFloor
{
    public enum GameState
    {
        MainMenu,
        Playing,
        Paused,
        Caught,
        Victory
    }

    /// <summary>
    /// Singleton coordinating Floor B4 progression (5 breakers -> elevator powered),
    /// pause/restart/death/victory states, cursor locking, and global alarm wave.
    /// </summary>
    public class GameManager : MonoBehaviour
    {
        public static GameManager Instance { get; private set; }

        [Header("Objective Settings")]
        [SerializeField] private int breakersRequired = 5;
        [SerializeField] private Transform alarmOrigin;
        [SerializeField] private float powerSurgeWaveRadius = 48f;
        [SerializeField] private bool startInMainMenu = true;

        [Header("References")]
        [SerializeField] private HorrorAudioBank audioBank;
        [SerializeField] private PlayerController player;

        public static bool SkipMenuOnNextLoad;

        public int BreakersActive { get; private set; }
        public int BreakersRequired => breakersRequired;
        public bool ElevatorPowered { get; private set; }
        public GameState CurrentState { get; private set; } = GameState.Playing;

        public event Action<int, int> OnBreakersChanged;
        public event Action OnElevatorPowered;
        public event Action<GameState> OnGameStateChanged;

        private void Awake()
        {
            if (Instance != null && Instance != this)
            {
                Destroy(gameObject);
                return;
            }

            Instance = this;
            GameSettings.Load();
            Time.timeScale = 1f;
            bool openMenu = startInMainMenu && !SkipMenuOnNextLoad;
            SkipMenuOnNextLoad = false;
            CurrentState = openMenu ? GameState.MainMenu : GameState.Playing;
            SetCursorLocked(!openMenu);
        }

        private void Start()
        {
            if (player == null)
                player = FindObjectOfType<PlayerController>();

            GameSettings.Apply(player, Camera.main, CutsceneDirector.Instance);
            OnBreakersChanged?.Invoke(BreakersActive, breakersRequired);
            OnGameStateChanged?.Invoke(CurrentState);
        }

        private void OnDestroy()
        {
            if (Instance == this)
                Instance = null;
        }

        private void Update()
        {
            if (Input.GetKeyDown(KeyCode.R))
            {
                if (CurrentState == GameState.Caught || CurrentState == GameState.Victory)
                {
                    RestartScene();
                    return;
                }
            }

            if (Input.GetKeyDown(KeyCode.Escape))
            {
                if (GameMenuController.Instance != null && GameMenuController.Instance.ConsumeEscape())
                    return;

                if (CurrentState == GameState.Playing)
                    SetPaused(true);
                else if (CurrentState == GameState.Paused)
                    SetPaused(false);
            }
        }

        public void StartGame()
        {
            if (CurrentState != GameState.MainMenu)
                return;

            CurrentState = GameState.Playing;
            Time.timeScale = 1f;
            SetCursorLocked(true);
            OnGameStateChanged?.Invoke(GameState.Playing);

            if (StoryManager.Instance != null)
                StoryManager.Instance.BeginIntroSequence();
            if (CutsceneDirector.Instance != null)
                CutsceneDirector.Instance.PlayIntroSequence();
        }

        public void ReturnToMainMenu()
        {
            SkipMenuOnNextLoad = false;
            Time.timeScale = 1f;
            HorrorAudioBank.StopAll();
            SoundManager.ClearListeners();
            Scene active = SceneManager.GetActiveScene();
            SceneManager.LoadScene(active.buildIndex);
        }

        public void RegisterBreaker(Vector3 breakerPosition)
        {
            if (CurrentState != GameState.Playing)
                return;

            BreakersActive = Mathf.Clamp(BreakersActive + 1, 0, breakersRequired);
            OnBreakersChanged?.Invoke(BreakersActive, breakersRequired);

            if (!ElevatorPowered && BreakersActive >= breakersRequired)
            {
                ElevatorPowered = true;
                OnElevatorPowered?.Invoke();

                Vector3 surgePos = alarmOrigin != null ? alarmOrigin.position : breakerPosition;
                SoundManager.Emit(surgePos, powerSurgeWaveRadius, 1.0f, SoundSourceType.Alarm, gameObject);

                if (audioBank != null && audioBank.powerSurgeAlarm != null)
                {
                    HorrorAudioBank.Play2D(audioBank.powerSurgeAlarm, 0.85f);
                }
            }
        }

        public void RegisterBreaker()
        {
            Vector3 fallbackPos = alarmOrigin != null ? alarmOrigin.position : transform.position;
            RegisterBreaker(fallbackPos);
        }

        public void TriggerPlayerCaught()
        {
            if (CurrentState != GameState.Playing)
                return;

            CurrentState = GameState.Caught;
            SetCursorLocked(false);

            if (StoryManager.Instance != null)
                StoryManager.Instance.NotifyCaught();

            if (CutsceneDirector.Instance != null)
            {
                CutsceneDirector.Instance.PlayKillGrabCutscene();
            }
            else
            {
                FinalizePlayerCaught();
            }
        }

        public void FinalizePlayerCaught()
        {
            Time.timeScale = 0.25f;
            OnGameStateChanged?.Invoke(GameState.Caught);
        }

        public void TriggerVictory()
        {
            if (CurrentState != GameState.Playing)
                return;

            CurrentState = GameState.Victory;
            SetCursorLocked(false);

            if (StoryManager.Instance != null)
                StoryManager.Instance.NotifyVictory();

            if (CutsceneDirector.Instance != null)
            {
                CutsceneDirector.Instance.PlayVictoryEscapeCutscene();
            }
            else
            {
                FinalizeVictory();
            }
        }

        public void FinalizeVictory()
        {
            Time.timeScale = 0.0f;
            OnGameStateChanged?.Invoke(GameState.Victory);
        }

        public void SetPaused(bool paused)
        {
            if (CurrentState == GameState.MainMenu || CurrentState == GameState.Caught || CurrentState == GameState.Victory)
                return;

            CurrentState = paused ? GameState.Paused : GameState.Playing;
            Time.timeScale = paused ? 0f : 1f;
            SetCursorLocked(!paused);
            OnGameStateChanged?.Invoke(CurrentState);
        }

        public void RestartScene()
        {
            SkipMenuOnNextLoad = true;
            Time.timeScale = 1f;
            HorrorAudioBank.StopAll();
            SoundManager.ClearListeners();
            Scene active = SceneManager.GetActiveScene();
            SceneManager.LoadScene(active.buildIndex);
        }

        public void QuitGame()
        {
            Time.timeScale = 1f;
#if UNITY_EDITOR
            UnityEditor.EditorApplication.isPlaying = false;
#else
            Application.Quit();
#endif
        }

        private static void SetCursorLocked(bool locked)
        {
            Cursor.lockState = locked ? CursorLockMode.Locked : CursorLockMode.None;
            Cursor.visible = !locked;
        }
    }
}
