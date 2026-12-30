using System.Collections;
using UnityEngine;

namespace EchoOfFloor
{
    /// <summary>
    /// Orchestrates real-time story cutscenes for «Эхо Этажа: Протокол B4» v2.0:
    /// Intro wake-up, Containment Pod Breach reveal, Corridor Stalker sighting,
    /// Kill Grab jumpscare, and Victory Elevator escape.
    /// Exposes zero-GC HUD properties (IsInCutscene, Letterbox01, FadeAlpha01).
    /// </summary>
    public class CutsceneDirector : MonoBehaviour
    {
        public static CutsceneDirector Instance { get; private set; }

        [Header("Scene References")]
        [SerializeField] private PlayerController player;
        [SerializeField] private Transform cameraPivot;
        [SerializeField] private Camera mainCamera;
        [SerializeField] private BlindMonsterAI monster;
        [SerializeField] private StoryManager storyManager;
        [SerializeField] private HorrorAudioBank audioBank;

        [Header("Cutscene Anchors")]
        [SerializeField] private Transform podBreachAnchor;
        [SerializeField] private Transform corridorSightingAnchor;
        [SerializeField] private Transform elevatorAnchor;

        [Header("Settings")]
        [SerializeField] private bool playIntroOnStart = true;
        [SerializeField] private float defaultFov = 68f;
        [SerializeField] private float cutsceneFov = 58f;

        private static float CutsceneDelta => GameManager.Instance != null &&
            GameManager.Instance.CurrentState == GameState.Paused ? 0f : Time.unscaledDeltaTime;

        public bool IsInCutscene { get; private set; }
        public float Letterbox01 { get; private set; }
        public float FadeAlpha01 { get; private set; }

        private float _targetLetterbox;
        private float _targetFade;
        private bool _podBreachPlayed;
        private bool _corridorSightingPlayed;
        private bool _introPlayed;
        private bool _endingPlaying;
        private Coroutine _activeRoutine;

        private Vector3 _savedCamLocalPos;
        private Quaternion _savedCamLocalRot;
        private float _savedFov;

        private void Awake()
        {
            if (Instance != null && Instance != this)
            {
                Destroy(gameObject);
                return;
            }

            Instance = this;
            bool inMenu = GameManager.Instance != null && GameManager.Instance.CurrentState == GameState.MainMenu;
            FadeAlpha01 = (!inMenu && playIntroOnStart) ? 1f : 0f;
            _targetFade = 0f;
        }

        private void Start()
        {
            ResolveReferences();
            if (mainCamera != null)
                defaultFov = mainCamera.fieldOfView;

            if (playIntroOnStart && (GameManager.Instance == null || GameManager.Instance.CurrentState == GameState.Playing))
                PlayIntroSequence();
        }

        public void SetDefaultFov(float fov)
        {
            defaultFov = Mathf.Clamp(fov, 55f, 100f);
            _savedFov = defaultFov;
            if (!IsInCutscene && mainCamera != null)
                mainCamera.fieldOfView = defaultFov;
        }

        private void OnDestroy()
        {
            if (Instance == this)
                Instance = null;
        }

        private void Update()
        {
            float dt = CutsceneDelta;
            Letterbox01 = Mathf.MoveTowards(Letterbox01, _targetLetterbox, dt * 2.8f);
            FadeAlpha01 = Mathf.MoveTowards(FadeAlpha01, _targetFade, dt * 1.4f);
        }

        public void SetReferences(
            PlayerController pc,
            Transform camPivot,
            Camera cam,
            BlindMonsterAI ai,
            StoryManager story,
            HorrorAudioBank bank,
            Transform podAnchor,
            Transform corridorAnchor,
            Transform elevAnchor)
        {
            player = pc;
            cameraPivot = camPivot;
            mainCamera = cam;
            monster = ai;
            storyManager = story;
            audioBank = bank;
            podBreachAnchor = podAnchor;
            corridorSightingAnchor = corridorAnchor;
            elevatorAnchor = elevAnchor;
        }

        public void PlayIntroSequence()
        {
            if (_introPlayed || IsInCutscene || _endingPlaying)
                return;

            _introPlayed = true;
            StartRoutine(IntroRoutine());
        }

        public void PlayPodBreachCutscene(Transform overrideAnchor = null)
        {
            if (_podBreachPlayed || IsInCutscene || _endingPlaying)
                return;

            _podBreachPlayed = true;
            Transform anchor = overrideAnchor != null ? overrideAnchor : podBreachAnchor;
            StartRoutine(PodBreachRoutine(anchor));
        }

        public void PlayCorridorSightingCutscene(Transform overrideAnchor = null, Transform lookTarget = null)
        {
            if (_corridorSightingPlayed || IsInCutscene || _endingPlaying)
                return;

            _corridorSightingPlayed = true;
            Transform anchor = overrideAnchor != null ? overrideAnchor : corridorSightingAnchor;
            StartRoutine(CorridorSightingRoutine(anchor, lookTarget));
        }

        public void PlayKillGrabCutscene()
        {
            if (_endingPlaying)
                return;

            _endingPlaying = true;
            StartRoutine(KillGrabRoutine());
        }

        public void PlayVictoryEscapeCutscene()
        {
            if (_endingPlaying)
                return;

            _endingPlaying = true;
            StartRoutine(VictoryEscapeRoutine());
        }

        private void StartRoutine(IEnumerator routine)
        {
            if (_activeRoutine != null)
                StopCoroutine(_activeRoutine);
            _activeRoutine = StartCoroutine(routine);
        }

        private void BeginCameraLock()
        {
            ResolveReferences();
            IsInCutscene = true;
            _targetLetterbox = 1f;

            if (player != null)
                player.SetCutsceneControl(true);

            if (cameraPivot != null)
            {
                _savedCamLocalPos = cameraPivot.localPosition;
                _savedCamLocalRot = cameraPivot.localRotation;
            }

            if (mainCamera != null)
                _savedFov = mainCamera.fieldOfView;
            else
                _savedFov = defaultFov;
        }

        private void EndCameraLock()
        {
            if (cameraPivot != null)
            {
                cameraPivot.localPosition = _savedCamLocalPos;
                cameraPivot.localRotation = _savedCamLocalRot;
            }

            if (mainCamera != null)
                mainCamera.fieldOfView = _savedFov > 10f ? _savedFov : defaultFov;

            if (player != null)
                player.SetCutsceneControl(false);

            _targetLetterbox = 0f;
            _targetFade = 0f;
            IsInCutscene = false;
            _activeRoutine = null;
        }

        private IEnumerator IntroRoutine()
        {
            BeginCameraLock();
            FadeAlpha01 = 1f;
            _targetFade = 0f;

            // Emit an opening ambient sonar pulse so the player sees the dark complex wake up
            if (player != null)
                SoundManager.Emit(player.transform.position + Vector3.up * 1.2f, 24f, 0.72f, SoundSourceType.PlayerSonar, player.gameObject);

            if (audioBank != null && audioBank.sonarPing != null && player != null)
                HorrorAudioBank.Play3D(audioBank.sonarPing, player.transform.position + Vector3.up * 1.2f, 0.7f, 0.04f, 30f);

            Quaternion startRot = cameraPivot != null
                ? _savedCamLocalRot * Quaternion.Euler(22f, -18f, -5f)
                : Quaternion.identity;
            Quaternion midRot = cameraPivot != null
                ? _savedCamLocalRot * Quaternion.Euler(4f, 14f, 0f)
                : Quaternion.identity;

            float duration = 2.8f;
            float t = 0f;
            while (t < duration)
            {
                t += CutsceneDelta;
                float u = Mathf.Clamp01(t / duration);
                float smooth = u * u * (3f - 2f * u);

                if (cameraPivot != null)
                {
                    if (u < 0.55f)
                        cameraPivot.localRotation = Quaternion.Slerp(startRot, midRot, Mathf.SmoothStep(0f, 1f, u / 0.55f));
                    else
                        cameraPivot.localRotation = Quaternion.Slerp(midRot, _savedCamLocalRot, Mathf.SmoothStep(0f, 1f, (u - 0.55f) / 0.45f));
                }

                if (mainCamera != null)
                    mainCamera.fieldOfView = Mathf.Lerp(cutsceneFov, _savedFov, smooth);

                yield return null;
            }

            EndCameraLock();
        }

        private IEnumerator PodBreachRoutine(Transform anchor)
        {
            BeginCameraLock();

            Vector3 camStartPos = cameraPivot != null ? cameraPivot.position : transform.position;
            Quaternion camStartRot = cameraPivot != null ? cameraPivot.rotation : Quaternion.identity;

            Vector3 focusPos = anchor != null
                ? anchor.position + Vector3.up * 1.5f
                : camStartPos + (cameraPivot != null ? cameraPivot.forward * 4f : Vector3.forward * 4f);

            Quaternion focusRot = Quaternion.LookRotation((focusPos - camStartPos).sqrMagnitude > 0.01f
                ? (focusPos - camStartPos).normalized
                : Vector3.forward);

            if (storyManager != null)
                storyManager.PlayLine("vo_11_artem_pod_breach", false);

            // Dramatically stage the Stalker breaking out of the pod if anchor is available
            bool stagedMonster = monster != null && anchor != null;
            if (stagedMonster)
            {
                monster.EnterCutscenePose(anchor.position, anchor.rotation, "CutsceneBreakout", 3.1f);
                SoundManager.Emit(anchor.position + Vector3.up * 1.6f, 22f, 1.0f, SoundSourceType.MonsterScreech, monster.gameObject);
                if (audioBank != null && audioBank.monsterScreech != null)
                    HorrorAudioBank.Play3D(audioBank.monsterScreech, anchor.position + Vector3.up * 1.6f, 0.9f, 0.05f, 32f);
            }

            if (player != null)
                player.AddCameraShake(0.55f);

            float duration = 3.2f;
            float t = 0f;
            while (t < duration)
            {
                t += CutsceneDelta;
                float u = Mathf.Clamp01(t / duration);

                if (cameraPivot != null)
                {
                    float weight = u < 0.25f ? (u / 0.25f) : (u > 0.80f ? (1f - (u - 0.80f) / 0.20f) : 1f);
                    float smooth = weight * weight * (3f - 2f * weight);
                    cameraPivot.rotation = Quaternion.Slerp(camStartRot, focusRot, smooth);
                }

                if (mainCamera != null)
                {
                    float fovW = u < 0.25f ? (u / 0.25f) : (u > 0.80f ? (1f - (u - 0.80f) / 0.20f) : 1f);
                    mainCamera.fieldOfView = Mathf.Lerp(_savedFov, cutsceneFov - 6f, fovW);
                }

                yield return null;
            }

            if (stagedMonster)
                monster.ExitCutscenePose();

            EndCameraLock();
        }

        private IEnumerator CorridorSightingRoutine(Transform anchor, Transform lookTarget)
        {
            BeginCameraLock();

            Vector3 camStartPos = cameraPivot != null ? cameraPivot.position : transform.position;
            Quaternion camStartRot = cameraPivot != null ? cameraPivot.rotation : Quaternion.identity;

            Vector3 monsterPos = anchor != null
                ? anchor.position
                : camStartPos + (cameraPivot != null ? cameraPivot.forward * 12f : Vector3.forward * 12f);
            Vector3 lookPos = (lookTarget != null ? lookTarget.position : monsterPos) + Vector3.up * 1.6f;

            Quaternion focusRot = Quaternion.LookRotation((lookPos - camStartPos).sqrMagnitude > 0.01f
                ? (lookPos - camStartPos).normalized
                : Vector3.forward);

            if (storyManager != null)
                storyManager.PlayLine("vo_12_artem_corridor_sighting", false);

            bool stagedMonster = monster != null && anchor != null;
            if (stagedMonster)
            {
                Vector3 toCam = camStartPos - anchor.position;
                toCam.y = 0f;
                Quaternion facing = toCam.sqrMagnitude > 0.01f ? Quaternion.LookRotation(toCam.normalized) : anchor.rotation;
                monster.EnterCutscenePose(anchor.position, facing, "CutsceneStalk", 2.5f);
                SoundManager.Emit(anchor.position + Vector3.up * 0.2f, 18f, 0.9f, SoundSourceType.MonsterStep, monster.gameObject);
                if (audioBank != null && audioBank.monsterStomp != null)
                    HorrorAudioBank.Play3D(audioBank.monsterStomp, anchor.position + Vector3.up * 0.2f, 0.85f, 0.08f, 28f);
            }

            float duration = 2.6f;
            float t = 0f;
            while (t < duration)
            {
                t += CutsceneDelta;
                float u = Mathf.Clamp01(t / duration);
                float weight = u < 0.22f ? (u / 0.22f) : (u > 0.78f ? (1f - (u - 0.78f) / 0.22f) : 1f);
                float smooth = weight * weight * (3f - 2f * weight);

                if (cameraPivot != null)
                    cameraPivot.rotation = Quaternion.Slerp(camStartRot, focusRot, smooth);
                if (mainCamera != null)
                    mainCamera.fieldOfView = Mathf.Lerp(_savedFov, 48f, smooth);

                yield return null;
            }

            if (stagedMonster)
                monster.ExitCutscenePose();

            EndCameraLock();
        }

        private IEnumerator KillGrabRoutine()
        {
            BeginCameraLock();
            _targetFade = 0f;

            if (monster != null && cameraPivot != null)
                monster.TriggerKillGrab(cameraPivot);

            Vector3 camStartPos = cameraPivot != null ? cameraPivot.position : transform.position;
            Quaternion camStartRot = cameraPivot != null ? cameraPivot.rotation : Quaternion.identity;

            Vector3 targetHeadPos = monster != null
                ? monster.transform.position + Vector3.up * 1.72f
                : camStartPos + Vector3.forward * 1.5f;
            Quaternion lookMonsterRot = Quaternion.LookRotation((targetHeadPos - camStartPos).sqrMagnitude > 0.001f
                ? (targetHeadPos - camStartPos).normalized
                : Vector3.forward);

            float duration = 1.6f;
            float t = 0f;
            while (t < duration)
            {
                t += CutsceneDelta;
                float u = Mathf.Clamp01(t / duration);

                if (cameraPivot != null)
                {
                    float jitterAmt = Mathf.Lerp(0.02f, 0.09f, u);
                    Vector3 shake = Random.insideUnitSphere * jitterAmt;
                    cameraPivot.rotation = Quaternion.Slerp(camStartRot, lookMonsterRot, Mathf.Clamp01(u * 4f))
                        * Quaternion.Euler(shake.x * 22f, shake.y * 22f, shake.z * 18f);
                }

                if (mainCamera != null)
                    mainCamera.fieldOfView = Mathf.Lerp(_savedFov, 50f, Mathf.Clamp01(u * 2.5f));

                if (u > 0.72f)
                    _targetFade = 1f;

                yield return null;
            }

            _targetFade = 1f;
            if (GameManager.Instance != null)
                GameManager.Instance.FinalizePlayerCaught();
            _activeRoutine = null;
        }

        private IEnumerator VictoryEscapeRoutine()
        {
            BeginCameraLock();

            Vector3 startPos = cameraPivot != null ? cameraPivot.position : transform.position;
            Quaternion startRot = cameraPivot != null ? cameraPivot.rotation : Quaternion.identity;

            Vector3 elevPos = elevatorAnchor != null
                ? elevatorAnchor.position + Vector3.up * 1.6f
                : startPos;
            Vector3 lookOut = elevatorAnchor != null
                ? elevatorAnchor.forward
                : (cameraPivot != null ? cameraPivot.forward : Vector3.forward);

            Quaternion endRot = Quaternion.LookRotation(lookOut.sqrMagnitude > 0.001f ? lookOut.normalized : Vector3.forward);

            float duration = 2.4f;
            float t = 0f;
            while (t < duration)
            {
                t += CutsceneDelta;
                float u = Mathf.Clamp01(t / duration);
                float smooth = u * u * (3f - 2f * u);

                if (cameraPivot != null)
                {
                    // Gentle elevator rise sensation
                    Vector3 pos = Vector3.Lerp(startPos, new Vector3(elevPos.x, elevPos.y + 0.35f, elevPos.z), smooth * 0.65f);
                    cameraPivot.position = pos;
                    cameraPivot.rotation = Quaternion.Slerp(startRot, endRot, smooth);
                }

                if (mainCamera != null)
                    mainCamera.fieldOfView = Mathf.Lerp(_savedFov, 62f, smooth);

                if (u > 0.55f)
                    _targetFade = 1f;

                yield return null;
            }

            _targetFade = 1f;
            if (GameManager.Instance != null)
                GameManager.Instance.FinalizeVictory();
            _activeRoutine = null;
        }

        private void ResolveReferences()
        {
            if (player == null) player = FindObjectOfType<PlayerController>();
            if (cameraPivot == null && Camera.main != null) cameraPivot = Camera.main.transform;
            if (mainCamera == null) mainCamera = Camera.main;
            if (monster == null) monster = FindObjectOfType<BlindMonsterAI>();
            if (storyManager == null) storyManager = StoryManager.Instance != null ? StoryManager.Instance : FindObjectOfType<StoryManager>();
        }
    }
}
