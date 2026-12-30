using UnityEngine;

namespace EchoOfFloor
{
    /// <summary>One circuit feeds the physical tubes, scattered light and floor pool.</summary>
    public sealed class StripLight : MonoBehaviour
    {
        [SerializeField] private Light pool;
        [SerializeField] private Renderer tubes;
        [SerializeField] private Renderer shaft;
        [SerializeField] private int circuit;

        private static readonly int Scatter = Shader.PropertyToID("_Scatter");
        private static readonly int Emission = Shader.PropertyToID("_EmissiveStrength");
        private static readonly int Tint = Shader.PropertyToID("_EmissiveHint");
        private MaterialPropertyBlock _block;
        private Color _cold;
        private float _level, _target, _delay, _response, _responseDelay, _noise;
        private bool _powered;

        public void Setup(Light source, Renderer phosphor, Renderer mist, int index)
        {
            pool = source;
            tubes = phosphor;
            shaft = mist;
            circuit = index;
        }

        private void Awake()
        {
            _block = new MaterialPropertyBlock();
            _cold = pool.color;
            _noise = transform.position.sqrMagnitude * 0.07f;
            _level = _target = 0.54f;
            Illuminate();
        }

        private void OnEnable() => SoundManager.OnSoundEmitted += OnSound;
        private void OnDisable() => SoundManager.OnSoundEmitted -= OnSound;

        private void OnSound(SoundEvent sound)
        {
            float distance = Vector3.Distance(transform.position, sound.Position);
            if (sound.SourceType == SoundSourceType.Breaker && GameManager.Instance != null)
            {
                // BreakerSwitch emits just before registering the new count.
                if (!_powered && circuit <= GameManager.Instance.BreakersActive + 1)
                {
                    _powered = true;
                    _delay = distance / 13.5f;
                    _target = 1f;
                }
            }
            if (distance > sound.Radius || _response > 0f) return;
            bool distress = sound.SourceType == SoundSourceType.MonsterScreech;
            if (distress || sound.SourceType == SoundSourceType.PlayerSonar)
            {
                _response = 1f;
                _responseDelay = distance / (distress ? 18f : 14f);
                _dim = distress;
            }
        }

        private bool _dim;

        private void Update()
        {
            float dt = Time.deltaTime;
            if (dt <= 0f) return;
            _delay -= dt;
            if (_delay <= 0f) _level = Mathf.MoveTowards(_level, _target, dt * 1.1f);
            if (_responseDelay > 0f) _responseDelay -= dt;
            else _response = Mathf.Max(0, _response - dt * 2.2f);
            Illuminate();
        }

        private void Illuminate()
        {
            float response = _responseDelay > 0f ? 0f : _response;
            float power = _level + 0.035f * (Mathf.PerlinNoise(_noise, Time.time * 3f) - 0.5f);
            power *= 1f + (_dim ? -0.72f : 0.45f) * response;
            Color tint = Color.Lerp(_cold, new Color(0.78f, 0.94f, 1f),
                Mathf.InverseLerp(0.54f, 1f, _level) * 0.48f);
            if (!_dim) tint = Color.Lerp(tint, new Color(0.18f, 0.87f, 1f), response * 0.58f);
            pool.intensity = 19f * power;
            pool.color = tint;
            _block.SetColor(Tint, tint);
            _block.SetFloat(Emission, 4.2f * power);
            tubes.SetPropertyBlock(_block);
            tint.a = 0.105f * power;
            _block.SetColor(Scatter, tint);
            shaft.SetPropertyBlock(_block);
        }
    }
}
