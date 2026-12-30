using UnityEngine;

namespace EchoOfFloor
{
    /// <summary>
    /// Subscribes to SoundManager events, drives up to 8 concurrent expanding
    /// acoustic waves in the URP sonar shaders, and handles the player's manual
    /// handheld sonar ping (LMB / Space).
    /// </summary>
    public class SonarWaveManager : MonoBehaviour
    {
        public const int MaxWaves = 8;

        private static readonly int SonarOriginsId = Shader.PropertyToID("_SonarOrigins");
        private static readonly int SonarParamsId = Shader.PropertyToID("_SonarParams");
        private static readonly int SonarCountId = Shader.PropertyToID("_SonarCount");
        private static readonly int PlayerPosId = Shader.PropertyToID("_PlayerPos");
        private static readonly int EmissiveStrengthId = Shader.PropertyToID("_EmissiveStrength");

        [Header("Manual Sonar Ping")]
        [SerializeField] private float pingCooldown = 1.6f;
        [SerializeField] private float pingRadius = 26f;
        [SerializeField] private float pingDuration = 2.8f;
        [SerializeField] private float pingSpeed = 14f;
        [SerializeField] private float pingLoudness = 0.85f;

        [Header("References")]
        [SerializeField] private Transform playerTransform;
        [SerializeField] private Transform viewmodelPivot;
        [SerializeField] private Renderer pulseRingLedRenderer;
        [SerializeField] private HorrorAudioBank audioBank;

        [SerializeField] private PlayerController player;
        [SerializeField] private Transform chargeNeedle;
        [SerializeField] private Light projector;
        private Quaternion _needleRest;
        private float _baseLight, _stride, _motion;
        private Vector2 _lag;
        private Vector3 _previousPosition;

        public void BindInstrument(PlayerController controller, Transform needle, Light lamp)
        {
            player = controller;
            chargeNeedle = needle;
            projector = lamp;
        }

        [Header("Viewmodel Pulse Feedback")]
        [SerializeField] private float recoilDistance = 0.055f;
        [SerializeField] private float recoilPitch = -7f;
        [SerializeField] private float ledBaseEmission = 0.45f;
        [SerializeField] private float ledFlashEmission = 3.8f;

        public float CooldownNormalized => pingCooldown <= 0f ? 1f : Mathf.Clamp01(1f - (_cooldownTimer / pingCooldown));
        public bool CanPing => _cooldownTimer <= 0f && (player == null || !player.IsCutsceneLocked) && (GameManager.Instance == null || GameManager.Instance.CurrentState == GameState.Playing);

        private struct ActiveWave
        {
            public bool Active;
            public Vector3 Origin;
            public float Radius;
            public float MaxRadius;
            public float Speed;
            public float Age;
            public float Duration;
            public float WaveWidth;
            public float IntensityScale;
            public int TypeIndex; // 0=Cyan, 1=Amber, 2=Crimson, 3=Gold
        }

        private readonly ActiveWave[] _waves = new ActiveWave[MaxWaves];
        private readonly Vector4[] _shaderOrigins = new Vector4[MaxWaves];
        private readonly Vector4[] _shaderParams = new Vector4[MaxWaves];
        private int _nextSlot;
        private float _cooldownTimer;
        private float _inputBlockTimer;
        private bool _wasPlaying;

        private Vector3 _vmRestPos;
        private Quaternion _vmRestRot;
        private bool _vmCached;
        private float _pulseFeedback;
        private MaterialPropertyBlock _ledBlock;

        private void OnEnable()
        {
            SoundManager.OnSoundEmitted += HandleSoundEvent;
        }

        private void OnDisable()
        {
            SoundManager.OnSoundEmitted -= HandleSoundEvent;
            ClearGlobalShaderState();
        }

        private void Start()
        {
            if (playerTransform == null)
            {
                PlayerController pc = FindObjectOfType<PlayerController>();
                if (pc != null)
                    playerTransform = pc.transform;
            }

            if (viewmodelPivot != null)
            {
                _vmRestPos = viewmodelPivot.localPosition;
                _vmRestRot = viewmodelPivot.localRotation;
                _vmCached = true;
            }

            if (pulseRingLedRenderer != null)
                _ledBlock = new MaterialPropertyBlock();

            if (chargeNeedle != null) _needleRest = chargeNeedle.localRotation;
            if (projector != null) _baseLight = projector.intensity;
            if (player != null) _previousPosition = player.transform.position;
            PushWavesToShaders();
        }

        private void Update()
        {
            if (GameManager.Instance != null && GameManager.Instance.CurrentState == GameState.MainMenu)
            {
                _wasPlaying = false;
                UpdateWaves(Time.deltaTime);
                PushWavesToShaders();
                return;
            }

            if (GameManager.Instance != null && GameManager.Instance.CurrentState != GameState.Playing)
            {
                _wasPlaying = false;
                PushWavesToShaders();
                return;
            }

            // Guard against LMB click that dismissed MainMenu / Pause firing a sonar ping on frame 1
            if (!_wasPlaying)
            {
                _wasPlaying = true;
                _inputBlockTimer = 0.25f;
            }

            if (_inputBlockTimer > 0f)
                _inputBlockTimer = Mathf.Max(0f, _inputBlockTimer - Time.unscaledDeltaTime);

            if (_cooldownTimer > 0f)
                _cooldownTimer = Mathf.Max(0f, _cooldownTimer - Time.deltaTime);

            // Manual Sonar Ping (LMB or Space)
            if (_inputBlockTimer <= 0f && (Input.GetMouseButtonDown(0) || Input.GetKeyDown(KeyCode.Space)) && CanPing)
            {
                TriggerManualPing();
            }

            UpdateWaves(Time.deltaTime);
            UpdateViewmodelFeedback(Time.deltaTime);
            PushWavesToShaders();
        }

        public void TriggerManualPing()
        {
            _cooldownTimer = pingCooldown;
            _pulseFeedback = 1f;

            Vector3 origin = playerTransform != null
                ? playerTransform.position + Vector3.up * 1.25f
                : transform.position;

            if (Camera.main != null)
                origin = Camera.main.transform.position + Camera.main.transform.forward * 0.45f;

            // Emit through SoundManager so both the shader AND the monster hear the ping
            SoundManager.Emit(origin, pingRadius, pingLoudness, SoundSourceType.PlayerSonar, playerTransform != null ? playerTransform.gameObject : gameObject);

            if (audioBank != null && audioBank.sonarPing != null)
            {
                HorrorAudioBank.Play3D(audioBank.sonarPing, origin, 0.92f, 0.04f, 34f);
            }
        }

        private void HandleSoundEvent(SoundEvent evt)
        {
            int waveType = 0;
            float speed = 11f;
            float duration = 2.0f;
            float width = 2.4f;
            float intensity = Mathf.Lerp(0.45f, 1.0f, evt.Loudness);

            switch (evt.SourceType)
            {
                case SoundSourceType.PlayerSonar:
                    waveType = 0; // Cyan
                    speed = pingSpeed;
                    duration = pingDuration;
                    width = 3.2f;
                    intensity = Mathf.Lerp(0.28f, 1f, Mathf.InverseLerp(0.55f, pingLoudness, evt.Loudness));
                    break;
                case SoundSourceType.PlayerStep:
                    waveType = 0; // Subtle cyan footstep ripple
                    speed = 7.5f;
                    duration = 1.35f;
                    width = 1.6f;
                    intensity = Mathf.Lerp(0.32f, 0.72f, evt.Loudness);
                    break;
                case SoundSourceType.PlayerSprint:
                    waveType = 0; // Bright cyan sprint ripple
                    speed = 10.5f;
                    duration = 1.9f;
                    width = 2.4f;
                    intensity = 0.88f;
                    break;
                case SoundSourceType.DistractionNut:
                    waveType = 1; // Amber
                    speed = 12.5f;
                    duration = 2.6f;
                    width = 2.6f;
                    intensity = 1.0f;
                    break;
                case SoundSourceType.MonsterStep:
                    waveType = 2; // Crimson
                    speed = 9.0f;
                    duration = 2.1f;
                    width = 2.5f;
                    intensity = Mathf.Lerp(0.68f, 1.0f, evt.Loudness);
                    break;
                case SoundSourceType.MonsterScreech:
                    waveType = 2; // Fierce crimson scream wave
                    speed = 18.0f;
                    duration = 3.1f;
                    width = 4.2f;
                    intensity = 1.0f;
                    break;
                case SoundSourceType.Breaker:
                    waveType = 3; // Gold
                    speed = 13.5f;
                    duration = 3.0f;
                    width = 3.4f;
                    intensity = 1.0f;
                    break;
                case SoundSourceType.Locker:
                    waveType = 1; // Amber soft clank
                    speed = 7.5f;
                    duration = 1.5f;
                    width = 1.8f;
                    intensity = 0.65f;
                    break;
                case SoundSourceType.Elevator:
                    waveType = 3; // Gold
                    speed = 14.5f;
                    duration = 3.4f;
                    width = 4.0f;
                    intensity = 1.0f;
                    break;
                case SoundSourceType.Alarm:
                    waveType = 3; // Global facility surge gold
                    speed = 20.0f;
                    duration = 4.2f;
                    width = 5.5f;
                    intensity = 1.0f;
                    break;
            }

            SpawnWave(evt.Position, evt.Radius, speed, duration, width, intensity, waveType);
        }

        private void SpawnWave(Vector3 origin, float maxRadius, float speed, float duration, float width, float intensity, int typeIndex)
        {
            int slot = _nextSlot;
            _nextSlot = (_nextSlot + 1) % MaxWaves;

            _waves[slot] = new ActiveWave
            {
                Active = true,
                Origin = origin,
                Radius = 0.25f,
                MaxRadius = Mathf.Max(1.0f, maxRadius),
                Speed = Mathf.Max(2.0f, speed),
                Age = 0f,
                Duration = Mathf.Max(0.4f, duration),
                WaveWidth = Mathf.Max(0.5f, width),
                IntensityScale = Mathf.Clamp01(intensity),
                TypeIndex = typeIndex
            };
        }

        private void UpdateWaves(float dt)
        {
            for (int i = 0; i < MaxWaves; i++)
            {
                if (!_waves[i].Active)
                    continue;

                ActiveWave w = _waves[i];
                w.Age += dt;
                w.Radius = Mathf.Min(w.MaxRadius, w.Radius + w.Speed * dt);

                if (w.Age >= w.Duration)
                {
                    w.Active = false;
                }

                _waves[i] = w;
            }
        }

        private void UpdateViewmodelFeedback(float dt)
        {
            if (_pulseFeedback > 0f)
                _pulseFeedback = Mathf.Max(0f, _pulseFeedback - dt * 2.8f);

            if (_vmCached && viewmodelPivot != null)
            {
                float distance = 0f;
                if (player != null)
                {
                    Vector3 offset = player.transform.position - _previousPosition;
                    _previousPosition = player.transform.position;
                    offset.y = 0;
                    if (!player.IsHiding && !player.IsCutsceneLocked)
                        distance = Mathf.Min(offset.magnitude, dt * 6.2f);
                }
                _stride = Mathf.Repeat(_stride + 3.05f * distance, 2f * Mathf.PI);
                float speed = Mathf.Clamp01(distance / Mathf.Max(dt * 5.7f, 0.001f));
                float settle = 1f - Mathf.Exp(-10f * dt);
                _motion = Mathf.Lerp(_motion, speed, settle);
                Vector2 input = new Vector2(Input.GetAxisRaw("Mouse X"), Input.GetAxisRaw("Mouse Y"));
                if (player != null && player.IsCutsceneLocked) input = Vector2.zero;
                _lag = Vector2.Lerp(_lag, Vector2.ClampMagnitude(input, 4f), settle);
                float breath = Mathf.Sin(Time.time * 1.7f);
                float roll = Mathf.Sin(_stride) * _motion;
                float kick = _pulseFeedback * _pulseFeedback;
                float stow = player != null && (player.IsHiding || player.IsCutsceneLocked) ? 1f : 0f;
                Vector3 targetPos = _vmRestPos + new Vector3(roll * 0.014f - _lag.x * 0.003f,
                    0.0035f * breath + 0.009f * Mathf.Cos(2f * _stride) * _motion - 0.22f * stow,
                    -recoilDistance * kick);
                Quaternion targetRot = _vmRestRot * Quaternion.Euler(recoilPitch * kick + _lag.y + stow * 27f,
                    -_lag.x * 0.9f, -3.2f * roll - 3f * kick + 0.45f * breath);
                float follow = 1f - Mathf.Exp(-18f * dt);
                viewmodelPivot.localPosition = Vector3.Lerp(viewmodelPivot.localPosition, targetPos, follow);
                viewmodelPivot.localRotation = Quaternion.Slerp(viewmodelPivot.localRotation, targetRot, follow);
            }

            if (chargeNeedle != null)
            {
                float angle = Mathf.Lerp(64f, -64f, CooldownNormalized) + 9f * _pulseFeedback;
                chargeNeedle.localRotation = Quaternion.Slerp(chargeNeedle.localRotation,
                    Quaternion.AngleAxis(angle, Vector3.forward) * _needleRest, 1f - Mathf.Exp(-26f * dt));
            }
            if (projector != null)
                projector.intensity = _baseLight * (1f + 1.65f * _pulseFeedback * _pulseFeedback);

            if (pulseRingLedRenderer != null && _ledBlock != null)
            {
                float readyGlow = CanPing ? 1.0f : Mathf.Lerp(0.2f, 0.8f, CooldownNormalized);
                float emission = Mathf.Lerp(ledBaseEmission * readyGlow, ledFlashEmission, _pulseFeedback);
                pulseRingLedRenderer.GetPropertyBlock(_ledBlock);
                _ledBlock.SetFloat(EmissiveStrengthId, emission);
                pulseRingLedRenderer.SetPropertyBlock(_ledBlock);
            }
        }

        private void PushWavesToShaders()
        {
            int activeCount = 0;

            for (int i = 0; i < MaxWaves; i++)
            {
                if (!_waves[i].Active)
                    continue;

                ActiveWave w = _waves[i];
                float t = Mathf.Clamp01(w.Age / w.Duration);
                float fade = (1f - t) * (1f - t) * w.IntensityScale;

                _shaderOrigins[activeCount] = new Vector4(w.Origin.x, w.Origin.y, w.Origin.z, w.Radius);
                _shaderParams[activeCount] = new Vector4(w.MaxRadius, fade, w.WaveWidth, w.TypeIndex);
                activeCount++;
            }

            for (int i = activeCount; i < MaxWaves; i++)
            {
                _shaderOrigins[i] = Vector4.zero;
                _shaderParams[i] = Vector4.zero;
            }

            Shader.SetGlobalVectorArray(SonarOriginsId, _shaderOrigins);
            Shader.SetGlobalVectorArray(SonarParamsId, _shaderParams);
            Shader.SetGlobalInt(SonarCountId, activeCount);

            if (playerTransform != null)
            {
                Shader.SetGlobalVector(PlayerPosId, playerTransform.position + Vector3.up * 0.9f);
            }
        }

        private void ClearGlobalShaderState()
        {
            for (int i = 0; i < MaxWaves; i++)
            {
                _shaderOrigins[i] = Vector4.zero;
                _shaderParams[i] = Vector4.zero;
            }

            Shader.SetGlobalVectorArray(SonarOriginsId, _shaderOrigins);
            Shader.SetGlobalVectorArray(SonarParamsId, _shaderParams);
            Shader.SetGlobalInt(SonarCountId, 0);
        }

        public void SetReferences(Transform player, Transform vmPivot, Renderer ledRenderer, HorrorAudioBank bank)
        {
            playerTransform = player;
            viewmodelPivot = vmPivot;
            pulseRingLedRenderer = ledRenderer;
            audioBank = bank;

            if (viewmodelPivot != null)
            {
                _vmRestPos = viewmodelPivot.localPosition;
                _vmRestRot = viewmodelPivot.localRotation;
                _vmCached = true;
            }

            if (pulseRingLedRenderer != null && _ledBlock == null)
                _ledBlock = new MaterialPropertyBlock();
        }
    }
}
