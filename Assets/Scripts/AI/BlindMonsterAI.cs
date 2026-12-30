using System.Collections.Generic;
using UnityEngine;
using UnityEngine.AI;

namespace EchoOfFloor
{
    public enum MonsterState
    {
        Patrol,
        Investigate,
        Listen,
        Chase,
        Search,
        Attack,
        Stunned,
        Cutscene
    }

    /// <summary>
    /// Blind acoustic horror stalker FSM using NavMeshAgent.
    /// Listens to SoundManager events with wall-occlusion penalties, tracks suspicion,
    /// respects HidingLocker concealment, emits crimson footsteps so the player can
    /// read it through the sonar dark, and safely drives the BlindStalker Animator.
    /// </summary>
    [RequireComponent(typeof(NavMeshAgent))]
    public class BlindMonsterAI : MonoBehaviour
    {
        [Header("Navigation & Speeds")]
        [SerializeField] private Transform[] patrolWaypoints;
        [SerializeField] private float patrolSpeed = 2.1f;
        [SerializeField] private float investigateSpeed = 3.2f;
        [SerializeField] private float chaseSpeed = 5.4f;
        [SerializeField] private float arrivalThreshold = 1.2f;

        [Header("Acoustic Hearing & Suspicion")]
        [SerializeField] private float hearingMultiplier = 1.15f;
        [SerializeField] private float wallOcclusionMultiplier = 0.42f;
        [SerializeField] private float suspicionDecayRate = 10f;
        [SerializeField] private float chaseSuspicionThreshold = 68f;
        [SerializeField] private float closeDetectionRadius = 3.5f;
        [SerializeField] private float attackRange = 1.75f;
        [SerializeField] private LayerMask occlusionMask = ~0;

        [Header("Footstep Sonar Waves")]
        [SerializeField] private float walkStepInterval = 0.606f;
        [SerializeField] private float chaseStepInterval = 0.328f;
        [SerializeField] private float walkStepWaveRadius = 7f;
        [SerializeField] private float chaseStepWaveRadius = 12f;

        [Header("State Timers")]
        [SerializeField] private float listenDuration = 2.2f;
        [SerializeField] private float searchDuration = 5.5f;
        [SerializeField] private float chaseRepathInterval = 0.18f;

        [Header("Point-Blank Sonar Stun")]
        [SerializeField] private float stunDistance = 5.2f;
        [SerializeField] private float stunDuration = 2.0f;
        [SerializeField] private float stunCooldown = 12f;

        [Header("References")]
        [SerializeField] private PlayerController player;
        [SerializeField] private Animator animator;
        [SerializeField] private HorrorAudioBank audioBank;
        [SerializeField] private StalkerEffectsController effects;

        public MonsterState CurrentState { get; private set; } = MonsterState.Patrol;
        public float Suspicion01 => Mathf.Clamp01(_suspicion / 100f);

        private NavMeshAgent _agent;
        private int _waypointIndex;
        private float _suspicion;
        private Vector3 _targetSoundPos;
        private Vector3 _lastSentDestination;
        private float _stateTimer;
        private float _stepTimer;
        private float _repathTimer;
        private bool _attackTriggered;
        private float _lastScreamTime = -10f;
        private float _stunTimer;
        private float _lastStunTime = -99f;
        private float _cutsceneTimer;
        private Vector3 _savedPosBeforeCutscene;
        private Quaternion _savedRotBeforeCutscene;
        private bool _hasSavedCutsceneTransform;
        private AnimatorUpdateMode _savedAnimUpdateMode = AnimatorUpdateMode.Normal;
        private Vector3 _spawnPos;
        private Quaternion _spawnRot;
        private bool _inMenuShowcase;
        private int _acousticObstacleLayer;

        // Pre-allocated raycast buffer (zero per-sound GC)
        private readonly RaycastHit[] _hitBuffer = new RaycastHit[16];

        private readonly HashSet<int> _animParams = new HashSet<int>();
        private static readonly int SpeedHash = Animator.StringToHash("Speed");
        private static readonly int IsChasingHash = Animator.StringToHash("IsChasing");
        private static readonly int IsInvestigatingHash = Animator.StringToHash("IsInvestigating");
        private static readonly int IsSearchingHash = Animator.StringToHash("IsSearching");
        private static readonly int ListenHash = Animator.StringToHash("Listen");
        private static readonly int AttackHash = Animator.StringToHash("Attack");
        private static readonly int ScreamHash = Animator.StringToHash("Scream");
        private static readonly int StunHash = Animator.StringToHash("Stun");
        private static readonly int CutsceneBreakoutHash = Animator.StringToHash("CutsceneBreakout");
        private static readonly int CutsceneStalkHash = Animator.StringToHash("CutsceneStalk");
        private static readonly int KillGrabHash = Animator.StringToHash("KillGrab");

        private void Awake()
        {
            _agent = GetComponent<NavMeshAgent>();
            if (animator == null)
                animator = GetComponentInChildren<Animator>();
            if (effects == null)
                effects = GetComponent<StalkerEffectsController>();

            _spawnPos = transform.position;
            _spawnRot = transform.rotation;
            _acousticObstacleLayer = LayerMask.NameToLayer("AcousticObstacle");
            CacheAnimatorParameters();
        }

        private void OnEnable()
        {
            SoundManager.OnSoundEmitted += HandleSoundHeard;
        }

        private void OnDisable()
        {
            SoundManager.OnSoundEmitted -= HandleSoundHeard;
        }

        private void Start()
        {
            if (player == null)
                player = FindObjectOfType<PlayerController>();

            if (GameManager.Instance != null && GameManager.Instance.CurrentState == GameState.MainMenu)
            {
                bool valid = NavMesh.SamplePosition(_spawnPos, out _, 6f, NavMesh.AllAreas);
                Debug.Log($"[EchoOfFloor] BlindStalker NavMesh verified at spawn: valid={valid}, waypoints={(patrolWaypoints != null ? patrolWaypoints.Length : 0)}");
                return;
            }

            EnableAgentAndStartPatrol();
        }

        public void EnterMenuShowcase(Vector3 pos, Quaternion rot)
        {
            _inMenuShowcase = true;
            if (_agent != null && _agent.enabled)
            {
                if (_agent.isOnNavMesh)
                    _agent.isStopped = true;
                _agent.enabled = false;
            }

            transform.SetPositionAndRotation(pos, rot);
            if (animator != null)
            {
                if (_animParams.Contains(ListenHash))
                    animator.SetBool(ListenHash, true);
                if (_animParams.Contains(SpeedHash))
                    animator.SetFloat(SpeedHash, 0f);
                if (_animParams.Contains(IsChasingHash))
                    animator.SetBool(IsChasingHash, false);
                if (_animParams.Contains(IsInvestigatingHash))
                    animator.SetBool(IsInvestigatingHash, false);
                if (_animParams.Contains(IsSearchingHash))
                    animator.SetBool(IsSearchingHash, false);
            }
        }

        public void ExitMenuShowcaseAndStart()
        {
            _inMenuShowcase = false;
            if (animator != null && _animParams.Contains(ListenHash))
                animator.SetBool(ListenHash, false);
            transform.SetPositionAndRotation(_spawnPos, _spawnRot);
            EnableAgentAndStartPatrol();
        }

        private void EnableAgentAndStartPatrol()
        {
            if (_agent != null && !_agent.enabled)
            {
                if (NavMesh.SamplePosition(transform.position, out NavMeshHit hit, 6f, NavMesh.AllAreas))
                    transform.position = hit.position;
                _agent.enabled = true;
            }
            Debug.Log($"[EchoOfFloor] BlindStalker ready: isOnNavMesh={(_agent != null && _agent.isOnNavMesh)}, waypoints={(patrolWaypoints != null ? patrolWaypoints.Length : 0)}");

            _agent.speed = patrolSpeed;
            GoToNextWaypoint();
        }

        private void Update()
        {
            if (_inMenuShowcase)
                return;

            if (CurrentState == MonsterState.Cutscene)
            {
                if (_cutsceneTimer > 0f)
                {
                    _cutsceneTimer -= Time.unscaledDeltaTime;
                }
                return;
            }

            if (GameManager.Instance != null && GameManager.Instance.CurrentState != GameState.Playing)
            {
                if (_agent.isOnNavMesh)
                    _agent.isStopped = true;
                return;
            }

            if (_agent.isOnNavMesh && _agent.isStopped && CurrentState != MonsterState.Listen && CurrentState != MonsterState.Attack && CurrentState != MonsterState.Stunned)
                _agent.isStopped = false;

            float dt = Time.deltaTime;
            _suspicion = Mathf.Max(0f, _suspicion - suspicionDecayRate * dt);

            UpdateCloseProximityCheck();
            UpdateStateMachine(dt);
            UpdateFootsteps(dt);
            UpdateAnimator();
        }

        private void HandleSoundHeard(SoundEvent evt)
        {
            if (_inMenuShowcase || CurrentState == MonsterState.Attack || CurrentState == MonsterState.Cutscene)
                return;

            // Ignore own footsteps and screeches
            if (evt.SourceType == SoundSourceType.MonsterStep || evt.SourceType == SoundSourceType.MonsterScreech)
                return;
            if (evt.Emitter == gameObject)
                return;

            Vector3 earPos = transform.position + Vector3.up * 1.9f;
            float dist = Vector3.Distance(earPos, evt.Position);

            // Point-blank player sonar pulse stuns the blind acoustic predator!
            if (evt.SourceType == SoundSourceType.PlayerSonar &&
                dist <= stunDistance &&
                CurrentState != MonsterState.Stunned &&
                Time.time - _lastStunTime >= stunCooldown)
            {
                TriggerSonarStun(evt.Position);
                return;
            }

            if (CurrentState == MonsterState.Stunned)
                return;

            float maxHearDist = evt.Radius * hearingMultiplier;

            if (dist > maxHearDist)
                return;

            float falloff = 1f - Mathf.Clamp01(dist / Mathf.Max(maxHearDist, 0.01f));
            float occlusion = ComputeOcclusionFactor(earPos, evt.Position);
            float perceived = evt.Loudness * falloff * occlusion;

            if (perceived < 0.08f)
                return;

            // Distraction nuts strongly lure the monster if player isn't right in front of it
            if (evt.SourceType == SoundSourceType.DistractionNut)
            {
                _targetSoundPos = evt.Position;
                _suspicion = Mathf.Max(_suspicion, 52f);
                TransitionTo(MonsterState.Investigate);
                return;
            }

            // Global facility alarm / elevator calls attract aggressively
            if (evt.SourceType == SoundSourceType.Alarm || evt.SourceType == SoundSourceType.Elevator || evt.SourceType == SoundSourceType.Breaker)
            {
                _targetSoundPos = evt.Position;
                _suspicion = Mathf.Min(100f, _suspicion + 55f * perceived);
                TransitionTo(MonsterState.Investigate);
                return;
            }

            // Player sounds (ping, sprint, footsteps)
            float gain = perceived * (evt.SourceType == SoundSourceType.PlayerSonar ? 78f : (evt.SourceType == SoundSourceType.PlayerSprint ? 72f : 42f));
            _suspicion = Mathf.Min(100f, _suspicion + gain);
            _targetSoundPos = evt.Position;

            if (_suspicion >= chaseSuspicionThreshold && (player == null || !player.IsHiding || evt.SourceType == SoundSourceType.PlayerSonar))
            {
                TransitionTo(MonsterState.Chase);
            }
            else if (CurrentState == MonsterState.Patrol || CurrentState == MonsterState.Search || CurrentState == MonsterState.Listen)
            {
                TransitionTo(MonsterState.Investigate);
            }
        }

        private float ComputeOcclusionFactor(Vector3 origin, Vector3 target)
        {
            Vector3 dir = target - origin;
            float dist = dir.magnitude;
            if (dist < 0.4f)
                return 1f;

            int hitCount = Physics.RaycastNonAlloc(origin, dir / dist, _hitBuffer, dist, occlusionMask, QueryTriggerInteraction.Ignore);
            int wallCount = 0;

            for (int i = 0; i < hitCount; i++)
            {
                Collider col = _hitBuffer[i].collider;
                if (col == null)
                    continue;
                if (col.transform.IsChildOf(transform))
                    continue;
                if (player != null && col.transform.IsChildOf(player.transform))
                    continue;

                int layer = col.gameObject.layer;
                if (layer == _acousticObstacleLayer || layer == 0 || col.CompareTag("AcousticObstacle"))
                    wallCount++;
            }

            if (wallCount <= 0)
                return 1f;

            return Mathf.Pow(wallOcclusionMultiplier, Mathf.Min(wallCount, 3));
        }

        private void UpdateCloseProximityCheck()
        {
            if (player == null || CurrentState == MonsterState.Attack || CurrentState == MonsterState.Stunned || CurrentState == MonsterState.Cutscene)
                return;

            // Respect HidingLocker unless suspicion is critically high from player making noise inside
            if (player.IsHiding)
                return;

            float dist = Vector3.Distance(transform.position, player.transform.position);

            // Keep melee and immediate proximity detection on the player's side
            // of a divider. Sounds behind the wall still use the normal hearing path.
            if (dist > closeDetectionRadius ||
                ComputeOcclusionFactor(transform.position + Vector3.up * 1.32f,
                    player.transform.position + Vector3.up * 0.95f) < 1f)
                return;

            if (dist <= attackRange)
            {
                TriggerAttack();
                return;
            }

            if (dist <= closeDetectionRadius && player.CurrentNoiseLevel > 0.08f)
            {
                _targetSoundPos = player.transform.position;
                _suspicion = 100f;
                TransitionTo(MonsterState.Chase);
            }
            else if (dist <= 2.15f)
            {
                _targetSoundPos = player.transform.position;
                _suspicion = 100f;
                TransitionTo(MonsterState.Chase);
            }
        }

        private void UpdateStateMachine(float dt)
        {
            switch (CurrentState)
            {
                case MonsterState.Patrol:
                    _agent.speed = patrolSpeed;
                    if (_agent.isOnNavMesh && !_agent.pathPending && _agent.remainingDistance <= arrivalThreshold)
                    {
                        GoToNextWaypoint();
                    }
                    break;

                case MonsterState.Investigate:
                    _agent.speed = investigateSpeed;
                    SetDestinationSafe(_targetSoundPos);
                    if (_agent.isOnNavMesh && !_agent.pathPending && _agent.remainingDistance <= arrivalThreshold)
                    {
                        TransitionTo(MonsterState.Listen);
                    }
                    break;

                case MonsterState.Listen:
                    _stateTimer -= dt;
                    if (_agent.isOnNavMesh)
                        _agent.isStopped = true;
                    if (_stateTimer <= 0f)
                    {
                        if (_agent.isOnNavMesh)
                            _agent.isStopped = false;
                        TransitionTo(MonsterState.Search);
                    }
                    break;

                case MonsterState.Chase:
                    _agent.speed = chaseSpeed;
                    _repathTimer -= dt;
                    if (player != null && !player.IsHiding && _suspicion > 35f)
                    {
                        _targetSoundPos = Vector3.Lerp(_targetSoundPos, player.transform.position, dt * 1.35f);
                    }

                    if (_repathTimer <= 0f)
                    {
                        _repathTimer = chaseRepathInterval;
                        SetDestinationSafe(_targetSoundPos);
                    }

                    if (_agent.isOnNavMesh && !_agent.pathPending && _agent.remainingDistance <= arrivalThreshold)
                    {
                        TransitionTo(MonsterState.Search);
                    }
                    break;

                case MonsterState.Search:
                    _agent.speed = investigateSpeed * 0.85f;
                    _stateTimer -= dt;
                    if (_agent.isOnNavMesh && !_agent.pathPending && _agent.remainingDistance <= arrivalThreshold)
                    {
                        Vector3 randOffset = Random.insideUnitSphere * 6.0f;
                        randOffset.y = 0f;
                        if (NavMesh.SamplePosition(_targetSoundPos + randOffset, out NavMeshHit hit, 5f, NavMesh.AllAreas))
                            SetDestinationSafe(hit.position);
                    }

                    if (_stateTimer <= 0f)
                    {
                        TransitionTo(MonsterState.Patrol);
                    }
                    break;

                case MonsterState.Attack:
                    if (_agent.isOnNavMesh)
                        _agent.isStopped = true;
                    break;

                case MonsterState.Stunned:
                    if (_agent.isOnNavMesh)
                        _agent.isStopped = true;
                    _stunTimer -= dt;
                    if (_stunTimer <= 0f)
                    {
                        if (_agent.isOnNavMesh)
                            _agent.isStopped = false;
                        TransitionTo(MonsterState.Search);
                    }
                    break;

                case MonsterState.Cutscene:
                    if (_agent.isOnNavMesh)
                        _agent.isStopped = true;
                    break;
            }
        }

        private void TransitionTo(MonsterState next)
        {
            if (CurrentState == next)
                return;

            MonsterState prev = CurrentState;
            CurrentState = next;

            if (_agent.isOnNavMesh && next != MonsterState.Listen && next != MonsterState.Attack && next != MonsterState.Stunned && next != MonsterState.Cutscene)
                _agent.isStopped = false;

            switch (next)
            {
                case MonsterState.Patrol:
                    GoToNextWaypoint();
                    break;
                case MonsterState.Investigate:
                    SetDestinationSafe(_targetSoundPos);
                    break;
                case MonsterState.Listen:
                    _stateTimer = listenDuration;
                    if (audioBank != null && audioBank.monsterEcholocateClick != null)
                        HorrorAudioBank.Play3D(audioBank.monsterEcholocateClick, transform.position + Vector3.up * 1.9f, 0.78f, 0.08f, 22f);
                    SoundManager.Emit(transform.position + Vector3.up * 1.9f, 11f, 0.55f, SoundSourceType.MonsterScreech, gameObject);
                    break;
                case MonsterState.Chase:
                    SetDestinationSafe(_targetSoundPos);
                    if (prev != MonsterState.Chase && Time.time - _lastScreamTime > 6f)
                    {
                        _lastScreamTime = Time.time;
                        TriggerAnim(ScreamHash);
                        EmitScreech();
                        if (effects != null)
                            effects.TriggerScreamBurst();
                    }
                    break;
                case MonsterState.Search:
                    _stateTimer = searchDuration;
                    if (audioBank != null && audioBank.monsterClawScrape != null)
                        HorrorAudioBank.Play3D(audioBank.monsterClawScrape, transform.position + Vector3.up * 0.6f, 0.72f, 0.1f, 20f);
                    break;
            }
        }

        private void TriggerSonarStun(Vector3 sonarOrigin)
        {
            _lastStunTime = Time.time;
            _stunTimer = stunDuration;
            _targetSoundPos = sonarOrigin;
            _suspicion = Mathf.Max(_suspicion, 70f);
            CurrentState = MonsterState.Stunned;

            if (_agent.isOnNavMesh)
                _agent.isStopped = true;

            TriggerAnim(StunHash);
            EmitScreech();
            if (effects != null)
                effects.TriggerScreamBurst();
            if (player != null)
                player.AddCameraShake(0.45f);
        }

        public void EnterCutscenePose(Vector3 pos, Quaternion rot, string animTrigger, float holdSeconds)
        {
            _savedPosBeforeCutscene = transform.position;
            _savedRotBeforeCutscene = transform.rotation;
            _hasSavedCutsceneTransform = true;

            CurrentState = MonsterState.Cutscene;
            _cutsceneTimer = holdSeconds;

            if (_agent != null && _agent.enabled)
            {
                if (_agent.isOnNavMesh)
                    _agent.isStopped = true;
                _agent.enabled = false;
            }

            transform.SetPositionAndRotation(pos, rot);

            if (animator != null)
            {
                _savedAnimUpdateMode = animator.updateMode;
                animator.updateMode = AnimatorUpdateMode.UnscaledTime;
                if (!string.IsNullOrEmpty(animTrigger))
                    TriggerAnim(Animator.StringToHash(animTrigger));
            }
        }

        public void ExitCutscenePose()
        {
            if (animator != null)
                animator.updateMode = _savedAnimUpdateMode;

            if (_hasSavedCutsceneTransform)
            {
                transform.SetPositionAndRotation(_savedPosBeforeCutscene, _savedRotBeforeCutscene);
                _hasSavedCutsceneTransform = false;
            }

            if (_agent != null && !_agent.enabled)
                _agent.enabled = true;

            CurrentState = MonsterState.Patrol;
            GoToNextWaypoint();
        }

        public void TriggerKillGrab(Transform cameraTarget)
        {
            _attackTriggered = true;
            CurrentState = MonsterState.Cutscene;

            if (_agent != null && _agent.enabled)
            {
                if (_agent.isOnNavMesh)
                    _agent.isStopped = true;
                _agent.enabled = false;
            }

            if (cameraTarget != null)
            {
                Vector3 fwd = cameraTarget.forward;
                fwd.y = 0f;
                if (fwd.sqrMagnitude < 0.001f) fwd = Vector3.forward;
                fwd.Normalize();
                Vector3 grabPos = new Vector3(cameraTarget.position.x, transform.position.y, cameraTarget.position.z) + fwd * 1.45f;
                transform.position = grabPos;
                transform.rotation = Quaternion.LookRotation(-fwd);
            }

            if (animator != null)
            {
                _savedAnimUpdateMode = animator.updateMode;
                animator.updateMode = AnimatorUpdateMode.UnscaledTime;
                TriggerAnim(KillGrabHash);
            }

            EmitScreech();
            if (audioBank != null && audioBank.monsterAttackSlash != null)
                HorrorAudioBank.Play3D(audioBank.monsterAttackSlash, transform.position + Vector3.up * 1.4f, 1.0f, 0.04f, 24f);
            if (effects != null)
                effects.TriggerAttackBurst();
        }

        private void TriggerAttack()
        {
            if (_attackTriggered)
                return;

            _attackTriggered = true;
            CurrentState = MonsterState.Attack;

            if (_agent.isOnNavMesh)
                _agent.isStopped = true;

            if (player != null)
            {
                Vector3 lookDir = player.transform.position - transform.position;
                lookDir.y = 0f;
                if (lookDir.sqrMagnitude > 0.001f)
                    transform.rotation = Quaternion.LookRotation(lookDir.normalized);

                player.AddCameraShake(1.25f);
            }

            // The scripted grab plays its own sound and burst. Do not trigger
            // a second lunge and a duplicate audio pair on the same frame.
            if (GameManager.Instance != null && CutsceneDirector.Instance != null)
            {
                GameManager.Instance.TriggerPlayerCaught();
                return;
            }
            TriggerAnim(AttackHash);
            EmitScreech();
            if (audioBank != null && audioBank.monsterAttackSlash != null)
                HorrorAudioBank.Play3D(audioBank.monsterAttackSlash, transform.position + Vector3.up * 1.4f, 1.0f, 0.04f, 24f);
            if (effects != null)
                effects.TriggerAttackBurst();

            if (GameManager.Instance != null)
                GameManager.Instance.TriggerPlayerCaught();
        }

        private void EmitScreech()
        {
            SoundManager.Emit(transform.position + Vector3.up * 1.9f, 24f, 1.0f, SoundSourceType.MonsterScreech, gameObject);
            if (audioBank != null && audioBank.monsterScreech != null)
                HorrorAudioBank.Play3D(audioBank.monsterScreech, transform.position + Vector3.up * 1.9f, 1.0f, 0.05f, 38f);
        }

        private void UpdateFootsteps(float dt)
        {
            if (!_agent.isOnNavMesh || _agent.isStopped || _agent.velocity.magnitude < 0.35f)
                return;

            bool chasing = CurrentState == MonsterState.Chase;
            float interval = chasing ? chaseStepInterval :
                CurrentState == MonsterState.Patrol ? walkStepInterval : 0.35f;
            _stepTimer -= dt;
            if (_stepTimer > 0f)
                return;

            _stepTimer = interval;

            float radius = chasing ? chaseStepWaveRadius : walkStepWaveRadius;
            float loudness = chasing ? 0.95f : 0.62f;

            // Crimson monster ripple so the player can track it in complete darkness
            SoundManager.Emit(transform.position + Vector3.up * 0.1f, radius, loudness, SoundSourceType.MonsterStep, gameObject);

            if (audioBank != null && audioBank.monsterStomp != null)
            {
                HorrorAudioBank.Play3D(audioBank.monsterStomp, transform.position + Vector3.up * 0.1f, chasing ? 0.92f : 0.58f, 0.1f, 26f);
            }
        }

        private void GoToNextWaypoint()
        {
            if (patrolWaypoints == null || patrolWaypoints.Length == 0)
                return;

            Transform wp = patrolWaypoints[_waypointIndex % patrolWaypoints.Length];
            _waypointIndex = (_waypointIndex + 1) % patrolWaypoints.Length;
            if (wp != null)
                SetDestinationSafe(wp.position);
        }

        private void SetDestinationSafe(Vector3 dest, bool force = false)
        {
            if (!_agent.isOnNavMesh)
                return;

            if (!force && (_lastSentDestination - dest).sqrMagnitude < 0.04f && _agent.hasPath)
                return;

            _lastSentDestination = dest;
            _agent.SetDestination(dest);
        }

        private void UpdateAnimator()
        {
            if (animator == null)
                return;

            float speed = _agent.isOnNavMesh ? _agent.velocity.magnitude : 0f;
            if (_animParams.Contains(SpeedHash))
                animator.SetFloat(SpeedHash, speed);
            if (_animParams.Contains(IsChasingHash))
                animator.SetBool(IsChasingHash, CurrentState == MonsterState.Chase);
            if (_animParams.Contains(IsInvestigatingHash))
                animator.SetBool(IsInvestigatingHash, CurrentState == MonsterState.Investigate);
            if (_animParams.Contains(IsSearchingHash))
                animator.SetBool(IsSearchingHash, CurrentState == MonsterState.Search);
            if (_animParams.Contains(ListenHash))
                animator.SetBool(ListenHash, CurrentState == MonsterState.Listen);
        }

        private void TriggerAnim(int hash)
        {
            if (animator != null && _animParams.Contains(hash))
                animator.SetTrigger(hash);
        }

        private void CacheAnimatorParameters()
        {
            _animParams.Clear();
            if (animator == null)
                return;

            AnimatorControllerParameter[] parameters = animator.parameters;
            for (int i = 0; i < parameters.Length; i++)
            {
                _animParams.Add(parameters[i].nameHash);
            }
        }

        public bool HasParameter(string paramName)
        {
            return _animParams.Contains(Animator.StringToHash(paramName));
        }

        public void SetReferences(Transform[] waypoints, PlayerController pc, Animator anim, HorrorAudioBank bank)
        {
            patrolWaypoints = waypoints;
            player = pc;
            animator = anim;
            audioBank = bank;
            if (effects == null)
                effects = GetComponent<StalkerEffectsController>();
            CacheAnimatorParameters();
        }

        public void SetEffects(StalkerEffectsController fx)
        {
            effects = fx;
        }
    }
}
