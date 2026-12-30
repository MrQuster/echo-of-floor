using System.Collections.Generic;
using UnityEngine;

namespace EchoOfFloor
{
    /// <summary>
    /// First-person CharacterController with stealth crouch, stamina sprint,
    /// subtle headbob, acoustic surface footstep emission, camera shake,
    /// and HidingLocker lock-in support.
    /// </summary>
    [RequireComponent(typeof(CharacterController))]
    public class PlayerController : MonoBehaviour
    {
        [Header("Movement Speeds")]
        [SerializeField] private float walkSpeed = 3.8f;
        [SerializeField] private float crouchSpeed = 2.0f;
        [SerializeField] private float sprintSpeed = 6.2f;
        [SerializeField] private float groundAcceleration = 20f;
        [SerializeField] private float groundDeceleration = 24f;
        [SerializeField] private float gravity = -16f;

        [Header("Stamina")]
        [SerializeField] private float maxStamina = 100f;
        [SerializeField] private float staminaDrainRate = 24f;
        [SerializeField] private float staminaRegenRate = 18f;

        [Header("Camera & Crouch")]
        [SerializeField] private Transform cameraPivot;
        [SerializeField] private float mouseSensitivity = 2.1f;
        [SerializeField] private float standingHeight = 1.82f;
        [SerializeField] private float crouchingHeight = 1.15f;
        [SerializeField] private float standingEyeY = 1.62f;
        [SerializeField] private float crouchingEyeY = 0.96f;
        [SerializeField] private float headbobAmount = 0.042f;
        [SerializeField] private float headbobFrequency = 9.5f;

        [Header("Acoustic Footsteps")]
        [SerializeField] private float walkFootstepInterval = 0.56f;
        [SerializeField] private float crouchFootstepInterval = 0.78f;
        [SerializeField] private float sprintFootstepInterval = 0.34f;
        [SerializeField] private float baseWalkRadius = 6.5f;
        [SerializeField] private float baseSprintRadius = 14.5f;
        [SerializeField] private float waterMultiplier = 2.2f;
        [SerializeField] private float grateMultiplier = 1.6f;
        [SerializeField] private float crouchMultiplier = 0.15f;

        [Header("Audio")]
        [SerializeField] private HorrorAudioBank audioBank;

        public float CurrentNoiseLevel { get; private set; }
        public bool IsHiding { get; private set; }
        public bool IsCrouching { get; private set; }
        public bool IsSprinting { get; private set; }
        public bool IsCutsceneLocked { get; private set; }
        public float MouseSensitivity => mouseSensitivity;
        public float Stamina01 => maxStamina <= 0f ? 1f : Mathf.Clamp01(_stamina / maxStamina);
        public AcousticSurfaceType CurrentSurface => _activeSurface;

        private CharacterController _cc;
        private Camera _playerCamera;
        private float _pitch;
        private float _verticalVelocity;
        private Vector3 _currentHorizontalVel;
        private float _stamina;
        private float _stepTimer;
        private float _bobTimer;
        private float _shakeIntensity;
        private bool _exhausted;
        private bool _crouchToggled;
        private bool _wasPlaying;
        private int _ignoreMouseFrames;
        private float _lockerBaseYaw;
        private float _lockerYawOffset;
        private Vector3 _camBaseLocalPos;
        private float _currentEyeY;

        private readonly List<AcousticZone> _zones = new List<AcousticZone>();
        private AcousticSurfaceType _activeSurface = AcousticSurfaceType.Concrete;

        private void Awake()
        {
            _cc = GetComponent<CharacterController>();
            _stamina = maxStamina;
            _currentEyeY = standingEyeY;

            if (cameraPivot == null && Camera.main != null)
                cameraPivot = Camera.main.transform;

            if (cameraPivot != null)
            {
                _camBaseLocalPos = cameraPivot.localPosition;
                _playerCamera = cameraPivot.GetComponent<Camera>();
            }
        }

        private void Update()
        {
            bool playing = GameManager.Instance == null || GameManager.Instance.CurrentState == GameState.Playing;

            // Prevent Linux X11/Wayland cursor-center warp spikes on resume/start
            if (playing && !_wasPlaying)
                _ignoreMouseFrames = 3;
            _wasPlaying = playing;

            // Smooth decay of UI noise meter
            CurrentNoiseLevel = Mathf.MoveTowards(CurrentNoiseLevel, 0f, Time.deltaTime * 0.9f);
            if (_shakeIntensity > 0f)
                _shakeIntensity = Mathf.MoveTowards(_shakeIntensity, 0f, Time.deltaTime * 2.4f);

            if (IsCutsceneLocked)
            {
                IsSprinting = false;
                _currentHorizontalVel = Vector3.zero;
                return;
            }

            if (!playing)
            {
                _currentHorizontalVel = Vector3.zero;
                ApplyCameraShakeOnly();
                return;
            }

            if (Cursor.lockState != CursorLockMode.Locked && Input.GetMouseButtonDown(0))
            {
                Cursor.lockState = CursorLockMode.Locked;
                Cursor.visible = false;
                _ignoreMouseFrames = 2;
            }

            UpdateLook();

            if (IsHiding)
            {
                IsSprinting = false;
                IsCrouching = true;
                _currentHorizontalVel = Vector3.zero;
                RegenStamina(Time.deltaTime * 1.25f);
                ApplyHeadbobAndShake(0f, Time.deltaTime);
                UpdateSprintFov(Time.deltaTime);
                return;
            }

            UpdateMovement(Time.deltaTime);
            UpdateSprintFov(Time.deltaTime);
        }

        private void UpdateLook()
        {
            if (_ignoreMouseFrames > 0)
            {
                _ignoreMouseFrames--;
                return;
            }

            float rawX = Mathf.Clamp(Input.GetAxisRaw("Mouse X"), -12f, 12f);
            float rawY = Mathf.Clamp(Input.GetAxisRaw("Mouse Y"), -12f, 12f);
            float mouseX = rawX * mouseSensitivity;
            float mouseY = rawY * mouseSensitivity * (GameSettings.InvertY ? -1f : 1f);

            if (IsHiding)
            {
                // Clamp yaw relative to locker front so player peeks realistically through vents
                _lockerYawOffset = Mathf.Clamp(_lockerYawOffset + mouseX * 0.55f, -42f, 42f);
                transform.rotation = Quaternion.Euler(0f, _lockerBaseYaw + _lockerYawOffset, 0f);
                _pitch = Mathf.Clamp(_pitch - mouseY * 0.5f, -35f, 35f);
            }
            else
            {
                transform.Rotate(Vector3.up * mouseX);
                _pitch = Mathf.Clamp(_pitch - mouseY, -82f, 82f);
            }

            if (cameraPivot != null)
            {
                cameraPivot.localRotation = Quaternion.Euler(_pitch, 0f, 0f);
            }
        }

        private void UpdateMovement(float dt)
        {
            float inputX = Input.GetAxisRaw("Horizontal");
            float inputZ = Input.GetAxisRaw("Vertical");
            Vector3 moveDir = (transform.right * inputX + transform.forward * inputZ);
            if (moveDir.sqrMagnitude > 1f)
                moveDir.Normalize();

            if (Input.GetKeyDown(KeyCode.C))
                _crouchToggled = !_crouchToggled;

            bool hasMoveInput = moveDir.sqrMagnitude > 0.01f;
            bool holdCrouch = Input.GetKey(KeyCode.LeftControl);
            if (Input.GetKey(KeyCode.LeftShift) && hasMoveInput && !holdCrouch && !_exhausted)
                _crouchToggled = false;

            bool wantsCrouch = holdCrouch || _crouchToggled;
            bool wantsSprint = Input.GetKey(KeyCode.LeftShift) && hasMoveInput && !wantsCrouch && !_exhausted;

            IsCrouching = wantsCrouch;
            IsSprinting = wantsSprint && _stamina > 1f;

            if (IsSprinting)
            {
                _stamina = Mathf.Max(0f, _stamina - staminaDrainRate * dt);
                if (_stamina <= 0.1f)
                    _exhausted = true;
            }
            else
            {
                RegenStamina(dt);
            }

            // Smooth crouch height interpolation
            float targetHeight = IsCrouching ? crouchingHeight : standingHeight;
            _cc.height = Mathf.Lerp(_cc.height, targetHeight, dt * 10f);
            Vector3 center = _cc.center;
            center.y = _cc.height * 0.5f;
            _cc.center = center;

            float targetEye = IsCrouching ? crouchingEyeY : standingEyeY;
            _currentEyeY = Mathf.Lerp(_currentEyeY, targetEye, dt * 10f);

            float speed = IsCrouching ? crouchSpeed : (IsSprinting ? sprintSpeed : walkSpeed);
            Vector3 targetHoriz = moveDir * speed;
            float rate = hasMoveInput ? groundAcceleration : groundDeceleration;
            _currentHorizontalVel = Vector3.MoveTowards(_currentHorizontalVel, targetHoriz, rate * dt);

            if (_cc.isGrounded && _verticalVelocity < 0f)
                _verticalVelocity = -2.2f;
            _verticalVelocity += gravity * dt;

            Vector3 velocity = _currentHorizontalVel + Vector3.up * _verticalVelocity;
            _cc.Move(velocity * dt);

            float horizSpeed = new Vector2(_cc.velocity.x, _cc.velocity.z).magnitude;
            UpdateFootsteps(horizSpeed, dt);
            ApplyHeadbobAndShake(horizSpeed, dt);
        }

        private void UpdateSprintFov(float dt)
        {
            if (_playerCamera == null || IsCutsceneLocked)
                return;

            float targetFov = GameSettings.FieldOfView + (IsSprinting ? 4f : 0f);
            _playerCamera.fieldOfView = Mathf.Lerp(_playerCamera.fieldOfView, targetFov, dt * 8f);
        }

        private void RegenStamina(float dt)
        {
            _stamina = Mathf.Min(maxStamina, _stamina + staminaRegenRate * dt);
            if (_exhausted && _stamina >= maxStamina * 0.28f)
                _exhausted = false;
        }

        private void UpdateFootsteps(float horizSpeed, float dt)
        {
            if (!_cc.isGrounded || horizSpeed < 0.35f)
            {
                _stepTimer = Mathf.Min(_stepTimer, 0.16f);
                return;
            }

            float interval = IsSprinting ? sprintFootstepInterval : (IsCrouching ? crouchFootstepInterval : walkFootstepInterval);
            _stepTimer -= dt;
            if (_stepTimer > 0f)
                return;

            _stepTimer = interval;

            float surfaceMult = 1.0f;
            AudioClip stepClip = audioBank != null ? audioBank.footstepConcrete : null;

            switch (_activeSurface)
            {
                case AcousticSurfaceType.Water:
                    surfaceMult = waterMultiplier;
                    if (audioBank != null && audioBank.footstepWater != null)
                        stepClip = audioBank.footstepWater;
                    break;
                case AcousticSurfaceType.Grate:
                    surfaceMult = grateMultiplier;
                    if (audioBank != null && audioBank.footstepGrate != null)
                        stepClip = audioBank.footstepGrate;
                    break;
            }

            float stanceMult = IsCrouching ? crouchMultiplier : 1.0f;
            float baseRadius = IsSprinting ? baseSprintRadius : baseWalkRadius;
            float emitRadius = baseRadius * surfaceMult * stanceMult;
            float loudness = Mathf.Clamp01((IsSprinting ? 0.85f : 0.42f) * surfaceMult * stanceMult);

            CurrentNoiseLevel = Mathf.Max(CurrentNoiseLevel, loudness);

            SoundSourceType type = IsSprinting ? SoundSourceType.PlayerSprint : SoundSourceType.PlayerStep;
            SoundManager.Emit(transform.position + Vector3.up * 0.08f, emitRadius, loudness, type, gameObject);

            if (stepClip != null)
            {
                float vol = Mathf.Clamp(loudness * 0.85f, 0.12f, 0.92f);
                HorrorAudioBank.Play3D(stepClip, transform.position + Vector3.up * 0.05f, vol, 0.12f, 18f);
            }
        }

        private void ApplyHeadbobAndShake(float horizSpeed, float dt)
        {
            if (cameraPivot == null)
                return;

            Vector3 bobOffset = Vector3.zero;
            if (horizSpeed > 0.35f && !IsHiding)
            {
                float freqMult = IsSprinting ? 1.32f : (IsCrouching ? 0.72f : 1.0f);
                float ampMult = IsSprinting ? 1.45f : (IsCrouching ? 0.52f : 1.0f);
                _bobTimer += dt * headbobFrequency * freqMult;
                bobOffset.x = Mathf.Cos(_bobTimer * 0.5f) * headbobAmount * ampMult * 0.55f;
                bobOffset.y = Mathf.Sin(_bobTimer) * headbobAmount * ampMult;
            }
            else
            {
                _bobTimer = 0f;
            }

            Vector3 shake = Random.insideUnitSphere * (_shakeIntensity * 0.09f);
            Vector3 targetPos = new Vector3(_camBaseLocalPos.x, _currentEyeY, _camBaseLocalPos.z) + bobOffset + shake;
            cameraPivot.localPosition = Vector3.Lerp(cameraPivot.localPosition, targetPos, dt * 16f);
        }

        private void ApplyCameraShakeOnly()
        {
            if (cameraPivot == null || _shakeIntensity <= 0.001f)
                return;

            Vector3 shake = Random.insideUnitSphere * (_shakeIntensity * 0.14f);
            cameraPivot.localPosition = new Vector3(_camBaseLocalPos.x, _currentEyeY, _camBaseLocalPos.z) + shake;
        }

        public void AddCameraShake(float amount)
        {
            _shakeIntensity = Mathf.Clamp(_shakeIntensity + amount, 0f, 1.5f);
        }

        public void SetCutsceneControl(bool locked)
        {
            IsCutsceneLocked = locked;
            if (locked)
            {
                IsSprinting = false;
                CurrentNoiseLevel = 0f;
                _currentHorizontalVel = Vector3.zero;
            }
            else
            {
                SyncPitchFromCamera();
                _ignoreMouseFrames = 3;
            }
        }

        public void SyncPitchFromCamera()
        {
            if (cameraPivot == null)
                return;
            float x = cameraPivot.localEulerAngles.x;
            if (x > 180f) x -= 360f;
            _pitch = Mathf.Clamp(x, -82f, 82f);
        }

        public void SetHiding(bool hiding, Transform insideAnchor, Transform exitAnchor)
        {
            IsHiding = hiding;
            _cc.enabled = false;
            _currentHorizontalVel = Vector3.zero;

            if (hiding && insideAnchor != null)
            {
                transform.position = insideAnchor.position;
                transform.rotation = insideAnchor.rotation;
                _lockerBaseYaw = insideAnchor.eulerAngles.y;
                _lockerYawOffset = 0f;
                _pitch = 0f;
                _crouchToggled = false;
            }
            else if (!hiding && exitAnchor != null)
            {
                transform.position = exitAnchor.position;
                transform.rotation = exitAnchor.rotation;
            }

            _cc.enabled = true;
            _verticalVelocity = 0f;
            _currentEyeY = hiding ? 1.42f : standingEyeY;
            _ignoreMouseFrames = 2;
        }

        public void EnterAcousticZone(AcousticZone zone)
        {
            if (zone != null && !_zones.Contains(zone))
                _zones.Add(zone);
            RefreshActiveSurface();
        }

        public void ExitAcousticZone(AcousticZone zone)
        {
            if (zone != null)
                _zones.Remove(zone);
            RefreshActiveSurface();
        }

        private void RefreshActiveSurface()
        {
            _activeSurface = AcousticSurfaceType.Concrete;
            for (int i = 0; i < _zones.Count; i++)
            {
                if (_zones[i] == null)
                    continue;
                if (_zones[i].SurfaceType == AcousticSurfaceType.Water)
                {
                    _activeSurface = AcousticSurfaceType.Water;
                    return;
                }
                if (_zones[i].SurfaceType == AcousticSurfaceType.Grate)
                    _activeSurface = AcousticSurfaceType.Grate;
            }
        }

        public void SetMouseSensitivity(float sens)
        {
            mouseSensitivity = Mathf.Clamp(sens, 0.3f, 6.0f);
        }

        public void SetReferences(Transform camPivot, HorrorAudioBank bank)
        {
            cameraPivot = camPivot;
            audioBank = bank;
            if (cameraPivot != null)
            {
                _camBaseLocalPos = cameraPivot.localPosition;
                _playerCamera = cameraPivot.GetComponent<Camera>();
            }
        }
    }
}
