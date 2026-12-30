using UnityEngine;

namespace EchoOfFloor
{
    /// <summary>
    /// Zero-GC flickering industrial emergency light using Perlin noise and rare electrical dips.
    /// </summary>
    [RequireComponent(typeof(Light))]
    public class FlickeringLight : MonoBehaviour
    {
        [SerializeField] private float baseIntensity = 2.0f;
        [SerializeField] private float flickerAmount = 0.38f;
        [SerializeField] private float flickerSpeed = 7.5f;
        [SerializeField] private float outageChancePerSec = 0.12f;

        private Light _light;
        private float _noiseOffset;
        private float _outageTimer;

        private void Awake()
        {
            _light = GetComponent<Light>();
            if (baseIntensity <= 0.001f && _light != null)
                baseIntensity = _light.intensity;
            _noiseOffset = Random.Range(0f, 100f);
        }

        private void Update()
        {
            if (_light == null)
                return;

            float dt = Time.deltaTime;
            if (_outageTimer > 0f)
            {
                _outageTimer -= dt;
                _light.intensity = baseIntensity * 0.08f;
                return;
            }

            if (Random.value < outageChancePerSec * dt)
            {
                _outageTimer = Random.Range(0.06f, 0.24f);
                return;
            }

            float n = Mathf.PerlinNoise(_noiseOffset, Time.time * flickerSpeed);
            _light.intensity = baseIntensity * Mathf.Lerp(1f - flickerAmount, 1f + flickerAmount * 0.25f, n);
        }

        public void Configure(float intensity, float amount, float speed)
        {
            baseIntensity = intensity;
            flickerAmount = amount;
            flickerSpeed = speed;
            if (_light != null)
                _light.intensity = intensity;
        }
    }
}
