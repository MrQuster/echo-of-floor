using UnityEngine;

namespace EchoOfFloor
{
    /// <summary>
    /// Industrial wall breaker switch. Throwing it rotates LeverPivot, switches IndicatorLED
    /// from red to green, emits a loud 22m gold acoustic wave, and notifies GameManager.
    /// </summary>
    public class BreakerSwitch : MonoBehaviour, IInteractable
    {
        private static readonly int EmissiveHintId = Shader.PropertyToID("_EmissiveHint");
        private static readonly int EmissiveStrengthId = Shader.PropertyToID("_EmissiveStrength");

        [Header("Visual Pivots")]
        [SerializeField] private Transform leverPivot;
        [SerializeField] private Renderer indicatorLed;
        [SerializeField] private Vector3 leverThrownLocalEuler = new Vector3(115f, 0f, 0f);
        [SerializeField] private float leverSpeed = 7.5f;

        [Header("Audio & Acoustic Wave")]
        [SerializeField] private float breakerSoundRadius = 22f;
        [SerializeField] private HorrorAudioBank audioBank;
        [SerializeField] private string promptLabel = "ВКЛЮЧИТЬ РУБИЛЬНИК";

        public bool IsActivated { get; private set; }

        private Quaternion _leverOffRot;
        private Quaternion _leverOnRot;
        private bool _hasLever;
        private MaterialPropertyBlock _ledBlock;

        private void Awake()
        {
            if (leverPivot != null)
            {
                _leverOffRot = leverPivot.localRotation;
                _leverOnRot = _leverOffRot * Quaternion.Euler(leverThrownLocalEuler);
                _hasLever = true;
            }

            if (indicatorLed != null)
            {
                _ledBlock = new MaterialPropertyBlock();
                ApplyLedColor(new Color(1f, 0.14f, 0.14f), 2.4f);
            }
        }

        private void Update()
        {
            if (!_hasLever || leverPivot == null)
                return;

            Quaternion target = IsActivated ? _leverOnRot : _leverOffRot;
            leverPivot.localRotation = Quaternion.Slerp(leverPivot.localRotation, target, Time.deltaTime * leverSpeed);
        }

        public string GetPrompt()
        {
            return IsActivated ? "РУБИЛЬНИК АКТИВЕН" : $"[E] {promptLabel}";
        }

        public bool CanInteract(PlayerController player)
        {
            return !IsActivated;
        }

        public void Interact(PlayerController player)
        {
            if (IsActivated)
                return;

            IsActivated = true;
            ApplyLedColor(new Color(0.18f, 1.0f, 0.36f), 3.0f);

            if (audioBank != null && audioBank.breakerPull != null)
                HorrorAudioBank.Play3D(audioBank.breakerPull, transform.position, 0.95f, 0.05f, 26f);

            SoundManager.Emit(transform.position, breakerSoundRadius, 0.95f, SoundSourceType.Breaker, gameObject);

            if (GameManager.Instance != null)
                GameManager.Instance.RegisterBreaker(transform.position);
        }

        private void ApplyLedColor(Color color, float strength)
        {
            if (indicatorLed == null)
                return;

            if (_ledBlock == null)
                _ledBlock = new MaterialPropertyBlock();

            indicatorLed.GetPropertyBlock(_ledBlock);
            _ledBlock.SetColor(EmissiveHintId, color);
            _ledBlock.SetFloat(EmissiveStrengthId, strength);
            indicatorLed.SetPropertyBlock(_ledBlock);
        }

        public void Setup(Transform lever, Renderer led, HorrorAudioBank bank)
        {
            leverPivot = lever;
            indicatorLed = led;
            audioBank = bank;

            if (leverPivot != null)
            {
                _leverOffRot = leverPivot.localRotation;
                _leverOnRot = _leverOffRot * Quaternion.Euler(leverThrownLocalEuler);
                _hasLever = true;
            }

            if (indicatorLed != null)
            {
                _ledBlock = new MaterialPropertyBlock();
                ApplyLedColor(IsActivated ? new Color(0.18f, 1.0f, 0.36f) : new Color(1f, 0.14f, 0.14f), 2.4f);
            }
        }
    }
}
