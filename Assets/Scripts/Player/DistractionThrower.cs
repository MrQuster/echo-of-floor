using UnityEngine;

namespace EchoOfFloor
{
    /// <summary>
    /// Allows throwing steel distraction nuts (RMB or G) with recharging ammo
    /// (4 max, 12s recharge per nut) using a 6-slot reusable object pool
    /// so throwing causes zero runtime Instantiate/Destroy spikes.
    /// </summary>
    public class DistractionThrower : MonoBehaviour
    {
        private const int NutPoolSize = 6;

        [Header("Ammo & Throw")]
        [SerializeField] private int maxNuts = 4;
        [SerializeField] private float rechargeSeconds = 12f;
        [SerializeField] private float throwForce = 12.5f;
        [SerializeField] private float upwardArc = 2.6f;
        [SerializeField] private float nutWaveRadius = 18f;
        [SerializeField] private float nutLifetime = 16f;

        [Header("References")]
        [SerializeField] private GameObject nutPrefab;
        [SerializeField] private Transform throwOrigin;
        [SerializeField] private HorrorAudioBank audioBank;

        public int CurrentNuts { get; private set; }
        public int MaxNuts => maxNuts;
        public float RechargeProgress01 => CurrentNuts >= maxNuts || rechargeSeconds <= 0f ? 1f : Mathf.Clamp01(_rechargeTimer / rechargeSeconds);

        private float _rechargeTimer;
        private PlayerController _player;
        private Transform _poolRoot;
        private ThrownNut[] _pool;
        private Rigidbody[] _poolBodies;
        private int _poolCursor;

        private void Awake()
        {
            CurrentNuts = maxNuts;
            _player = GetComponent<PlayerController>();
            WarmPool();
        }

        private void Update()
        {
            if (GameManager.Instance != null && GameManager.Instance.CurrentState != GameState.Playing)
                return;

            if (CurrentNuts < maxNuts)
            {
                _rechargeTimer += Time.deltaTime;
                if (_rechargeTimer >= rechargeSeconds)
                {
                    _rechargeTimer -= rechargeSeconds;
                    CurrentNuts = Mathf.Min(maxNuts, CurrentNuts + 1);
                }
            }
            else
            {
                _rechargeTimer = 0f;
            }

            if (_player != null && (_player.IsHiding || _player.IsCutsceneLocked))
                return;

            if ((Input.GetMouseButtonDown(1) || Input.GetKeyDown(KeyCode.G)) && CurrentNuts > 0)
            {
                ThrowNut();
            }
        }

        private void WarmPool()
        {
            if (_pool != null)
                return;

            GameObject rootObj = new GameObject("NutPool_Runtime");
            _poolRoot = rootObj.transform;
            _pool = new ThrownNut[NutPoolSize];
            _poolBodies = new Rigidbody[NutPoolSize];

            for (int i = 0; i < NutPoolSize; i++)
            {
                GameObject nutObj = CreateNutInstance(i);
                nutObj.transform.SetParent(_poolRoot, false);
                nutObj.SetActive(false);
                _poolBodies[i] = nutObj.GetComponent<Rigidbody>();
                _pool[i] = nutObj.GetComponent<ThrownNut>();
            }
        }

        private GameObject CreateNutInstance(int index)
        {
            GameObject nutObj;
            if (nutPrefab != null)
            {
                nutObj = Instantiate(nutPrefab);
                nutObj.name = $"ThrownNut_{index:00}";
            }
            else
            {
                nutObj = GameObject.CreatePrimitive(PrimitiveType.Cylinder);
                nutObj.name = $"ThrownNut_Fallback_{index:00}";
                nutObj.transform.localScale = new Vector3(0.085f, 0.032f, 0.085f);
            }

            Rigidbody rb = nutObj.GetComponent<Rigidbody>();
            if (rb == null)
                rb = nutObj.AddComponent<Rigidbody>();
            rb.mass = 0.18f;
            rb.collisionDetectionMode = CollisionDetectionMode.Continuous;

            if (nutObj.GetComponent<Collider>() == null)
            {
                SphereCollider sc = nutObj.AddComponent<SphereCollider>();
                sc.radius = 0.045f;
            }

            if (nutObj.GetComponent<ThrownNut>() == null)
                nutObj.AddComponent<ThrownNut>();

            return nutObj;
        }

        private int AcquireNutIndex()
        {
            WarmPool();

            for (int i = 0; i < NutPoolSize; i++)
            {
                int idx = (_poolCursor + i) % NutPoolSize;
                if (_pool[idx] != null && !_pool[idx].gameObject.activeSelf)
                {
                    _poolCursor = (idx + 1) % NutPoolSize;
                    return idx;
                }
            }

            // All 6 in flight: recycle oldest slot cleanly
            int stolen = _poolCursor;
            _poolCursor = (_poolCursor + 1) % NutPoolSize;
            return stolen;
        }

        private void ReturnToPool(ThrownNut nut)
        {
            if (nut == null)
                return;

            Rigidbody rb = nut.GetComponent<Rigidbody>();
            if (rb != null)
            {
                rb.velocity = Vector3.zero;
                rb.angularVelocity = Vector3.zero;
            }
        }

        private void ThrowNut()
        {
            CurrentNuts--;

            Transform origin = throwOrigin != null ? throwOrigin : (Camera.main != null ? Camera.main.transform : transform);
            Vector3 spawnPos = origin.position + origin.forward * 0.48f - origin.up * 0.08f;

            int idx = AcquireNutIndex();
            ThrownNut thrown = _pool[idx];
            Rigidbody rb = _poolBodies[idx];

            thrown.transform.SetPositionAndRotation(spawnPos, Random.rotation);
            thrown.ActivatePooled(audioBank, nutWaveRadius, nutLifetime, ReturnToPool);

            rb.velocity = Vector3.zero;
            rb.angularVelocity = Vector3.zero;
            Vector3 impulse = origin.forward * throwForce + Vector3.up * upwardArc;
            rb.AddForce(impulse, ForceMode.VelocityChange);
            rb.angularVelocity = Random.insideUnitSphere * 12f;
        }

        public void SetReferences(GameObject prefab, Transform origin, HorrorAudioBank bank)
        {
            nutPrefab = prefab;
            throwOrigin = origin;
            audioBank = bank;
        }
    }
}
