using UnityEngine;

namespace EchoOfFloor
{
    /// <summary>
    /// Interactable tape recorder / audio log pickup placed across Floor B4.
    /// Pulses a warm amber LED via MaterialPropertyBlock until collected, then dims
    /// to slate while remaining replayable on demand.
    /// </summary>
    public class AudioLogPickup : MonoBehaviour, IInteractable
    {
        private static readonly int EmissiveHintId = Shader.PropertyToID("_EmissiveHint");
        private static readonly int EmissiveStrengthId = Shader.PropertyToID("_EmissiveStrength");

        private static readonly Color UncollectedColor = new Color(1.0f, 0.68f, 0.16f, 1f);
        private static readonly Color CollectedColor = new Color(0.28f, 0.42f, 0.48f, 1f);

        [Header("Audio Log")]
        [SerializeField] private string storyLineId = "vo_03_morozova_log1";
        [SerializeField] private string logTitle = "Запись д-ра Морозовой #1";
        [SerializeField] private Renderer indicatorLed;
        [SerializeField] private HorrorAudioBank audioBank;
        [SerializeField] private float quietSoundRadius = 3.0f;

        public bool IsCollected => _collected;
        public string StoryLineId => storyLineId;
        public string LogTitle => logTitle;

        private bool _collected;
        private MaterialPropertyBlock _ledBlock;
        private string _promptPlay;
        private string _promptReplay;

        private void Awake()
        {
            RebuildPrompts();
            if (indicatorLed != null)
            {
                _ledBlock = new MaterialPropertyBlock();
                ApplyLed(UncollectedColor, 2.2f);
            }
        }

        private void Update()
        {
            if (indicatorLed == null || _collected)
                return;

            // Warm pulsing beacon so players notice uncollected tape recorders in the dark
            float pulse = 1.35f + 1.15f * (0.5f + 0.5f * Mathf.Sin(Time.time * 3.8f));
            ApplyLed(UncollectedColor, pulse);
        }

        public string GetPrompt()
        {
            return _collected ? _promptReplay : _promptPlay;
        }

        public bool CanInteract(PlayerController player)
        {
            return true;
        }

        public void Interact(PlayerController player)
        {
            if (StoryManager.Instance != null)
            {
                StoryManager.Instance.PlayLine(storyLineId, false);
                if (!_collected)
                {
                    _collected = true;
                    StoryManager.Instance.RegisterLogCollected();
                    ApplyLed(CollectedColor, 0.55f);
                }
            }
            else if (!_collected)
            {
                _collected = true;
                ApplyLed(CollectedColor, 0.55f);
            }

            // Soft quiet acoustic click (minimal monster risk)
            SoundManager.Emit(transform.position, quietSoundRadius, 0.22f, SoundSourceType.Locker, gameObject);

            if (audioBank != null && audioBank.lockerCreak != null)
            {
                HorrorAudioBank.Play3D(audioBank.lockerCreak, transform.position, 0.28f, 0.08f, 8f);
            }
        }

        private void RebuildPrompts()
        {
            _promptPlay = $"[E] {logTitle}";
            _promptReplay = $"[E] ПОВТОРИТЬ: {logTitle}";
        }

        private void ApplyLed(Color color, float strength)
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

        public void Setup(string lineId, string title, Renderer led, HorrorAudioBank bank)
        {
            storyLineId = lineId;
            logTitle = title;
            indicatorLed = led;
            audioBank = bank;
            RebuildPrompts();

            if (indicatorLed != null)
            {
                _ledBlock = new MaterialPropertyBlock();
                ApplyLed(_collected ? CollectedColor : UncollectedColor, _collected ? 0.55f : 2.2f);
            }
        }
    }
}
