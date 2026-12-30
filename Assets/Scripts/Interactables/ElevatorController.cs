using UnityEngine;

namespace EchoOfFloor
{
    /// <summary>
    /// Freight elevator extraction door. Locked until 5/5 breakers are active.
    /// Calling triggers a loud 35m acoustic bell wave and a tense 5-second arrival
    /// countdown before sliding DoorLeft and DoorRight open.
    /// </summary>
    public class ElevatorController : MonoBehaviour, IInteractable
    {
        private static readonly int EmissiveHintId = Shader.PropertyToID("_EmissiveHint");
        private static readonly int EmissiveStrengthId = Shader.PropertyToID("_EmissiveStrength");

        [Header("Door Meshes")]
        [SerializeField] private Transform doorLeft;
        [SerializeField] private Transform doorRight;
        [SerializeField] private Vector3 leftOpenOffset = new Vector3(-1.05f, 0f, 0f);
        [SerializeField] private Vector3 rightOpenOffset = new Vector3(1.05f, 0f, 0f);
        [SerializeField] private float doorSlideSpeed = 1.6f;

        [Header("Arrival Timing")]
        [SerializeField] private float arrivalDelay = 5.0f;
        [SerializeField] private float callSoundRadius = 35f;

        [Header("Optional Status Indicator")]
        [SerializeField] private Renderer statusIndicator;
        [SerializeField] private HorrorAudioBank audioBank;

        public bool IsPowered => GameManager.Instance != null && GameManager.Instance.ElevatorPowered;
        public bool IsCalled { get; private set; }
        public bool IsOpen { get; private set; }
        public float ArrivalRemaining => IsCalled && !IsOpen ? _arrivalTimer : 0f;

        private Vector3 _leftClosedPos;
        private Vector3 _rightClosedPos;
        private float _arrivalTimer;
        private float _opening;
        private bool _cleared;
        private MaterialPropertyBlock _indicatorBlock;

        private void Awake()
        {
            if (doorLeft != null)
                _leftClosedPos = doorLeft.localPosition;
            if (doorRight != null)
                _rightClosedPos = doorRight.localPosition;

            UpdateIndicatorColor(new Color(1f, 0.14f, 0.12f), 2.2f);
        }

        private void Start()
        {
            if (GameManager.Instance != null)
                GameManager.Instance.OnElevatorPowered += HandleElevatorPowered;
        }

        private void OnDestroy()
        {
            if (GameManager.Instance != null)
                GameManager.Instance.OnElevatorPowered -= HandleElevatorPowered;
        }

        private void Update()
        {
            if (IsCalled && !IsOpen)
            {
                _arrivalTimer -= Time.deltaTime;
                if (_arrivalTimer <= 0f)
                {
                    OpenDoors();
                }
            }

            if (IsOpen && _opening < 1f)
            {
                _opening = Mathf.MoveTowards(_opening, 1f, doorSlideSpeed * Time.deltaTime);
                float travel = Mathf.SmoothStep(0f, 1f, _opening);
                if (doorLeft != null)
                    doorLeft.localPosition = _leftClosedPos + leftOpenOffset * travel;
                if (doorRight != null)
                    doorRight.localPosition = _rightClosedPos + rightOpenOffset * travel;
            }
        }

        // The capsule enters before its centre crosses the threshold. Recheck while
        // inside, including when a player waited against the closing plane.
        private void OnTriggerStay(Collider other)
        {
            if (!IsOpen || _opening < 0.8f || _cleared || GameManager.Instance == null || GameManager.Instance.CurrentState != GameState.Playing)
                return;

            if (other.CompareTag("Player") || other.GetComponentInParent<PlayerController>() != null)
            {
                // Require the player to actually step past the open door threshold into the cabin
                if (transform.InverseTransformPoint(other.transform.position).z < 0.15f)
                {
                    _cleared = true;
                    GameManager.Instance.TriggerVictory();
                }
            }
        }

        public string GetPrompt()
        {
            if (!IsPowered)
            {
                int active = GameManager.Instance != null ? GameManager.Instance.BreakersActive : 0;
                int req = GameManager.Instance != null ? GameManager.Instance.BreakersRequired : 5;
                return $"НЕТ ПИТАНИЯ ({active}/{req})";
            }

            if (IsOpen)
                return "ВОЙДИТЕ В ЛИФТ";

            if (IsCalled)
                return $"ЛИФТ ПРИБЫВАЕТ... {_arrivalTimer:0.0}с";

            return "[E] ВЫЗВАТЬ ЛИФТ";
        }

        public bool CanInteract(PlayerController player)
        {
            return IsPowered && !IsCalled && !IsOpen;
        }

        public void Interact(PlayerController player)
        {
            if (!CanInteract(player))
                return;

            IsCalled = true;
            _arrivalTimer = arrivalDelay;
            UpdateIndicatorColor(new Color(1f, 0.78f, 0.16f), 3.0f);

            if (audioBank != null && audioBank.elevatorBell != null)
                HorrorAudioBank.Play3D(audioBank.elevatorBell, transform.position, 1.0f, 0.02f, 40f);

            SoundManager.Emit(transform.position, callSoundRadius, 1.0f, SoundSourceType.Elevator, gameObject);
        }

        private void HandleElevatorPowered()
        {
            UpdateIndicatorColor(new Color(0.18f, 1f, 0.36f), 2.8f);
        }

        private void OpenDoors()
        {
            IsOpen = true;
            UpdateIndicatorColor(new Color(0.2f, 1f, 0.65f), 3.2f);

            if (audioBank != null && audioBank.elevatorDoors != null)
                HorrorAudioBank.Play3D(audioBank.elevatorDoors, transform.position, 0.95f, 0.03f, 32f);

            SoundManager.Emit(transform.position, 24f, 0.85f, SoundSourceType.Elevator, gameObject);
        }

        private void UpdateIndicatorColor(Color col, float strength)
        {
            if (statusIndicator == null)
                return;

            if (_indicatorBlock == null)
                _indicatorBlock = new MaterialPropertyBlock();

            statusIndicator.GetPropertyBlock(_indicatorBlock);
            _indicatorBlock.SetColor(EmissiveHintId, col);
            _indicatorBlock.SetFloat(EmissiveStrengthId, strength);
            statusIndicator.SetPropertyBlock(_indicatorBlock);
        }

        public void Setup(Transform left, Transform right, Renderer indicator, HorrorAudioBank bank)
        {
            doorLeft = left;
            doorRight = right;
            statusIndicator = indicator;
            audioBank = bank;

            if (doorLeft != null)
                _leftClosedPos = doorLeft.localPosition;
            if (doorRight != null)
                _rightClosedPos = doorRight.localPosition;

            UpdateIndicatorColor(new Color(1f, 0.14f, 0.12f), 2.2f);
        }
    }
}
