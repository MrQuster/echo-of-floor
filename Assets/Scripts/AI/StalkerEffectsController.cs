using UnityEngine;

namespace EchoOfFloor
{
    /// <summary>
    /// Real-time horror VFX & spatial audio controller for «Слухач» (BlindStalker):
    /// - Head-mounted pulsing crimson PointLight reacting to AI suspicion/state
    /// - Head-mounted 3D looping wet breathing AudioSource (scales pitch & volume)
    /// - Drifting dark acoustic spore particles + crimson scream/attack shockwave bursts
    /// - Subtle proximity camera micro-tremor when within 7.5m of the player
    /// Zero per-frame GC allocations.
    /// </summary>
    public class StalkerEffectsController : MonoBehaviour
    {
        [Header("Bindings")]
        [SerializeField] private Transform headBone;
        [SerializeField] private Light headCrimsonLight;
        [SerializeField] private AudioSource breathSource;
        [SerializeField] private ParticleSystem sporeParticles;
        [SerializeField] private ParticleSystem burstParticles;
        [SerializeField] private PlayerController player;
        [SerializeField] private HorrorAudioBank audioBank;

        [Header("Crimson Pulse Tuning")]
        [SerializeField] private float patrolIntensity = 0.7f;
        [SerializeField] private float alertIntensity = 1.9f;
        [SerializeField] private float chaseIntensity = 3.8f;
        [SerializeField] private float flareDecaySpeed = 4.5f;

        [Header("Proximity Tremor")]
        [SerializeField] private float tremorRadius = 7.5f;
        [SerializeField] private float tremorInterval = 0.35f;

        private BlindMonsterAI _ai;
        private float _flareBoost;
        private float _tremorTimer;
        private float _baseLightRange = 6.2f;

        private void Awake()
        {
            _ai = GetComponent<BlindMonsterAI>();
            if (player == null)
                player = FindObjectOfType<PlayerController>();

            if (headCrimsonLight != null)
                _baseLightRange = headCrimsonLight.range;

            if (breathSource != null && audioBank != null && audioBank.monsterBreathLoop != null)
            {
                breathSource.clip = audioBank.monsterBreathLoop;
                breathSource.loop = true;
                breathSource.spatialBlend = 1f;
                breathSource.maxDistance = 16f;
                if (!breathSource.isPlaying)
                    breathSource.Play();
            }
        }

        private void Update()
        {
            if (GameManager.Instance != null && GameManager.Instance.CurrentState != GameState.Playing)
            {
                if (breathSource != null && breathSource.isPlaying)
                    breathSource.volume = Mathf.MoveTowards(breathSource.volume, 0f, Time.unscaledDeltaTime * 2f);
                return;
            }

            float dt = Time.deltaTime;
            _flareBoost = Mathf.Max(0f, _flareBoost - flareDecaySpeed * dt);

            MonsterState state = _ai != null ? _ai.CurrentState : MonsterState.Patrol;
            float susp = _ai != null ? _ai.Suspicion01 : 0f;

            // 1. Dynamic crimson acoustic-core glow on the Stalker's head
            if (headCrimsonLight != null)
            {
                float target;
                float speed;
                switch (state)
                {
                    case MonsterState.Chase:
                    case MonsterState.Attack:
                        target = chaseIntensity;
                        speed = 11.5f;
                        break;
                    case MonsterState.Listen:
                    case MonsterState.Investigate:
                    case MonsterState.Search:
                        target = alertIntensity;
                        speed = 5.5f;
                        break;
                    default:
                        target = patrolIntensity;
                        speed = 2.2f;
                        break;
                }

                float pulse = 0.72f + 0.28f * Mathf.Sin(Time.time * speed);
                headCrimsonLight.intensity = target * pulse + _flareBoost;
                headCrimsonLight.range = _baseLightRange + (_flareBoost * 0.8f) + susp * 2.2f;
            }

            // 2. Dynamic spatial 3D wet breathing loop
            if (breathSource != null && breathSource.clip != null)
            {
                if (!breathSource.isPlaying)
                    breathSource.Play();

                bool chasing = state == MonsterState.Chase || state == MonsterState.Attack;
                float targetVol = chasing ? 0.92f : Mathf.Lerp(0.32f, 0.65f, susp);
                float targetPitch = chasing ? 1.32f : Mathf.Lerp(0.92f, 1.14f, susp);
                breathSource.volume = Mathf.MoveTowards(breathSource.volume, targetVol, dt * 1.8f);
                breathSource.pitch = Mathf.MoveTowards(breathSource.pitch, targetPitch, dt * 1.5f);
            }

            // 3. Proximity dread tremor (even when hiding inside a locker!)
            if (player != null)
            {
                _tremorTimer -= dt;
                if (_tremorTimer <= 0f)
                {
                    _tremorTimer = tremorInterval;
                    float dist = Vector3.Distance(transform.position, player.transform.position);
                    if (dist < tremorRadius)
                    {
                        float factor = 1f - Mathf.Clamp01(dist / tremorRadius);
                        float amp = factor * factor * (state == MonsterState.Chase ? 0.22f : 0.08f);
                        player.AddCameraShake(amp);
                    }
                }
            }
        }

        public void TriggerScreamBurst()
        {
            _flareBoost = 5.2f;
            if (burstParticles != null)
                burstParticles.Emit(28);
        }

        public void TriggerAttackBurst()
        {
            _flareBoost = 6.5f;
            if (burstParticles != null)
                burstParticles.Emit(36);
        }

        public void Setup(Transform head, Light crimsonLight, AudioSource breath, ParticleSystem spores,
            ParticleSystem burst, PlayerController pc, HorrorAudioBank bank)
        {
            headBone = head;
            headCrimsonLight = crimsonLight;
            breathSource = breath;
            sporeParticles = spores;
            burstParticles = burst;
            player = pc;
            audioBank = bank;
            if (headCrimsonLight != null)
                _baseLightRange = headCrimsonLight.range;
        }
    }
}
