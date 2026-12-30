using UnityEngine;

namespace EchoOfFloor
{
    /// <summary>
    /// Center-screen raycast interactor detecting IInteractable targets within 3m.
    /// Raycasts are throttled to 20 Hz (0.05s) while [E] input stays instant every frame.
    /// </summary>
    public class PlayerInteractor : MonoBehaviour
    {
        [SerializeField] private float interactDistance = 3.0f;
        [SerializeField] private float raycastInterval = 0.05f;
        [SerializeField] private LayerMask interactMask = ~0;
        [SerializeField] private Camera playerCamera;

        public string CurrentPrompt { get; private set; } = string.Empty;
        public IInteractable CurrentTarget { get; private set; }

        private PlayerController _player;
        private float _rayTimer;
        private int _wallMask;
        private HidingLocker _cachedLocker;

        private void Awake()
        {
            _player = GetComponent<PlayerController>();
            _wallMask = LayerMask.GetMask("AcousticObstacle");
            if (playerCamera == null)
                playerCamera = GetComponentInChildren<Camera>();
        }

        private void Update()
        {
            if ((_player != null && _player.IsCutsceneLocked) || (GameManager.Instance != null && GameManager.Instance.CurrentState != GameState.Playing))
            {
                SetTarget(null, string.Empty);
                return;
            }

            if (playerCamera == null)
                playerCamera = Camera.main;

            if (playerCamera == null)
                return;

            _rayTimer -= Time.deltaTime;
            if (_rayTimer <= 0f)
            {
                _rayTimer = raycastInterval;
                PerformRaycast();
            }
            else if (CurrentTarget != null)
            {
                // Keep live countdown prompt fresh only if string changed
                SetPrompt(CurrentTarget.GetPrompt());
            }

            if (Input.GetKeyDown(KeyCode.E) && CurrentTarget != null && CurrentTarget.CanInteract(_player))
            {
                if (CurrentTarget is HidingLocker locker)
                    _cachedLocker = locker;

                CurrentTarget.Interact(_player);
                _rayTimer = 0f; // refresh immediately next frame
            }
        }

        private void PerformRaycast()
        {
            if (_player != null && _player.IsHiding)
            {
                if (_cachedLocker != null && _cachedLocker.IsOccupied)
                {
                    SetTarget(_cachedLocker, _cachedLocker.GetPrompt());
                    return;
                }

                // One-time fallback if hiding state was entered externally
                HidingLocker[] allLockers = FindObjectsOfType<HidingLocker>();
                for (int i = 0; i < allLockers.Length; i++)
                {
                    if (allLockers[i].IsOccupied)
                    {
                        _cachedLocker = allLockers[i];
                        SetTarget(_cachedLocker, _cachedLocker.GetPrompt());
                        return;
                    }
                }
            }
            else
            {
                _cachedLocker = null;
            }

            Ray ray = new Ray(playerCamera.transform.position, playerCamera.transform.forward);
            if (Physics.Raycast(ray, out RaycastHit hit, interactDistance, interactMask, QueryTriggerInteraction.Collide))
            {
                IInteractable interactable = hit.collider.GetComponentInParent<IInteractable>();
                if (interactable != null)
                {
                    SetTarget(interactable, interactable.GetPrompt());
                    return;
                }
            }

            // Forgiving SphereCast fallback on Interactable layer so switches/dictaphones/lockers feel crisp
            int interactableLayer = LayerMask.NameToLayer("Interactable");
            int sphereMask = interactableLayer >= 0 ? (1 << interactableLayer) : (int)interactMask;
            if (Physics.SphereCast(ray, 0.16f, out RaycastHit sphereHit, interactDistance, sphereMask, QueryTriggerInteraction.Collide))
            {
                IInteractable interactable = sphereHit.collider.GetComponentInParent<IInteractable>();
                if (interactable != null && !Physics.Linecast(ray.origin, sphereHit.point,
                    _wallMask, QueryTriggerInteraction.Ignore))
                {
                    SetTarget(interactable, interactable.GetPrompt());
                    return;
                }
            }

            SetTarget(null, string.Empty);
        }

        private void SetTarget(IInteractable target, string prompt)
        {
            CurrentTarget = target;
            SetPrompt(prompt);
        }

        private void SetPrompt(string prompt)
        {
            if (string.Equals(CurrentPrompt, prompt))
                return;

            CurrentPrompt = prompt;
        }

        public void SetCamera(Camera cam)
        {
            playerCamera = cam;
        }
    }
}
