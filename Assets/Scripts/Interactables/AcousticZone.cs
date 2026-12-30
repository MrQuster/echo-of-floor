using UnityEngine;

namespace EchoOfFloor
{
    public enum AcousticSurfaceType
    {
        Concrete,
        Water,
        Grate
    }

    /// <summary>
    /// Trigger volume assigning an acoustic footstep surface multiplier to the player
    /// (Concrete 1.0x, Grate 1.6x, Water 2.2x).
    /// </summary>
    [RequireComponent(typeof(Collider))]
    public class AcousticZone : MonoBehaviour
    {
        [SerializeField] private AcousticSurfaceType surfaceType = AcousticSurfaceType.Water;

        public AcousticSurfaceType SurfaceType => surfaceType;

        private void Awake()
        {
            Collider col = GetComponent<Collider>();
            if (col != null)
                col.isTrigger = true;
        }

        private void OnTriggerEnter(Collider other)
        {
            PlayerController pc = other.GetComponentInParent<PlayerController>();
            if (pc != null)
                pc.EnterAcousticZone(this);
        }

        private void OnTriggerExit(Collider other)
        {
            PlayerController pc = other.GetComponentInParent<PlayerController>();
            if (pc != null)
                pc.ExitAcousticZone(this);
        }

        public void SetSurfaceType(AcousticSurfaceType type)
        {
            surfaceType = type;
        }
    }
}
