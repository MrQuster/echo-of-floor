using UnityEngine;

namespace EchoOfFloor
{
    /// <summary>
    /// Hollow industrial metal hiding locker. Smoothly swings DoorPivot open/closed,
    /// transitions player between interior hiding anchor and exterior exit anchor,
    /// and emits a subtle metallic creak wave.
    /// </summary>
    public class HidingLocker : MonoBehaviour, IInteractable
    {
        [Header("Pivots & Anchors")]
        [SerializeField] private Transform doorPivot;
        [SerializeField] private Transform insideAnchor;
        [SerializeField] private Transform exitAnchor;
        [SerializeField] private Vector3 openDoorLocalEuler = new Vector3(0f, -95f, 0f);
        [SerializeField] private float doorSpeed = 5.5f;

        [Header("Audio")]
        [SerializeField] private float creakSoundRadius = 9f;
        [SerializeField] private HorrorAudioBank audioBank;

        public bool IsOccupied { get; private set; }

        private Quaternion _closedRot;
        private Quaternion _openRot;
        private bool _hasDoor;
        private float _doorOpenTimer;
        private PlayerController _occupant;

        private void Awake()
        {
            if (doorPivot != null)
            {
                _closedRot = doorPivot.localRotation;
                _openRot = _closedRot * Quaternion.Euler(openDoorLocalEuler);
                _hasDoor = true;
            }

            EnsureAnchors();
        }

        private void Update()
        {
            if (_doorOpenTimer > 0f)
                _doorOpenTimer = Mathf.Max(0f, _doorOpenTimer - Time.deltaTime);

            if (_hasDoor && doorPivot != null)
            {
                Quaternion target = _doorOpenTimer > 0f ? _openRot : _closedRot;
                doorPivot.localRotation = Quaternion.Slerp(doorPivot.localRotation, target, Time.deltaTime * doorSpeed);
            }
        }

        public string GetPrompt()
        {
            return IsOccupied ? "[E] ВЫЙТИ ИЗ ШКАФЧИКА" : "[E] СПРЯТАТЬСЯ";
        }

        public bool CanInteract(PlayerController player)
        {
            return player != null && (!IsOccupied || _occupant == player);
        }

        public void Interact(PlayerController player)
        {
            if (player == null)
                return;

            EnsureAnchors();
            _doorOpenTimer = 0.65f;

            if (!IsOccupied)
            {
                IsOccupied = true;
                _occupant = player;
                player.SetHiding(true, insideAnchor, exitAnchor);
            }
            else if (_occupant == player)
            {
                IsOccupied = false;
                _occupant = null;
                player.SetHiding(false, insideAnchor, exitAnchor);
            }

            if (audioBank != null && audioBank.lockerCreak != null)
                HorrorAudioBank.Play3D(audioBank.lockerCreak, transform.position, 0.72f, 0.08f, 16f);

            SoundManager.Emit(transform.position, creakSoundRadius, 0.42f, SoundSourceType.Locker, gameObject);
        }

        private void EnsureAnchors()
        {
            if (insideAnchor == null)
            {
                GameObject inside = new GameObject("InsideAnchor");
                inside.transform.SetParent(transform, false);
                inside.transform.localPosition = new Vector3(0f, 0.05f, 0.02f);
                inside.transform.localRotation = Quaternion.identity;
                insideAnchor = inside.transform;
            }

            if (exitAnchor == null)
            {
                GameObject exit = new GameObject("ExitAnchor");
                exit.transform.SetParent(transform, false);
                exit.transform.localPosition = new Vector3(0f, 0.05f, 1.15f);
                exit.transform.localRotation = Quaternion.identity;
                exitAnchor = exit.transform;
            }
        }

        public void Setup(Transform door, Transform inside, Transform exit, HorrorAudioBank bank)
        {
            doorPivot = door;
            insideAnchor = inside;
            exitAnchor = exit;
            audioBank = bank;

            if (doorPivot != null)
            {
                _closedRot = doorPivot.localRotation;
                _openRot = _closedRot * Quaternion.Euler(openDoorLocalEuler);
                _hasDoor = true;
            }
        }
    }
}
