using System;
using UnityEngine;

namespace EchoOfFloor
{
    /// <summary>
    /// Thrown hexagonal steel nut distraction. Emits an amber 18m acoustic wave
    /// and metallic clink SFX on its first 2 surface impacts. Supports zero-GC pooling.
    /// </summary>
    [RequireComponent(typeof(Rigidbody))]
    public class ThrownNut : MonoBehaviour
    {
        [SerializeField] private float soundRadius = 18f;
        [SerializeField] private int maxLoudImpacts = 2;
        [SerializeField] private float lifetime = 16f;
        [SerializeField] private HorrorAudioBank audioBank;

        private int _impactCount;
        private float _lastImpactTime = -10f;
        private float _expireTime;
        private bool _pooled;
        private Action<ThrownNut> _returnCallback;

        private void OnEnable()
        {
            _expireTime = Time.time + lifetime;
        }

        private void Update()
        {
            if (Time.time < _expireTime)
                return;

            if (_pooled)
            {
                _returnCallback?.Invoke(this);
                gameObject.SetActive(false);
            }
            else
            {
                Destroy(gameObject);
            }
        }

        private void OnCollisionEnter(Collision collision)
        {
            if (_impactCount >= maxLoudImpacts)
                return;

            if (Time.time - _lastImpactTime < 0.08f)
                return;

            float speed = collision.relativeVelocity.magnitude;
            if (speed < 0.8f)
                return;

            _lastImpactTime = Time.time;
            _impactCount++;

            Vector3 contact = collision.contactCount > 0 ? collision.GetContact(0).point : transform.position;
            float loudness = _impactCount == 1 ? 0.92f : 0.58f;
            float radius = _impactCount == 1 ? soundRadius : soundRadius * 0.65f;

            SoundManager.Emit(contact, radius, loudness, SoundSourceType.DistractionNut, gameObject);

            if (audioBank != null && audioBank.nutClink != null)
            {
                HorrorAudioBank.Play3D(audioBank.nutClink, contact, loudness * 0.9f, 0.14f, 26f);
            }
        }

        public void Init(HorrorAudioBank bank, float radius = 18f)
        {
            audioBank = bank;
            soundRadius = radius;
            _impactCount = 0;
            _lastImpactTime = -10f;
            _expireTime = Time.time + lifetime;
        }

        public void ActivatePooled(HorrorAudioBank bank, float radius, float lifeSeconds, Action<ThrownNut> onReturn)
        {
            _pooled = true;
            _returnCallback = onReturn;
            lifetime = Mathf.Max(1f, lifeSeconds);
            Init(bank, radius);
            gameObject.SetActive(true);
        }
    }
}
