using UnityEngine;

namespace EchoOfFloor
{
    public enum StoryEventType
    {
        PodBreachCutscene,
        CorridorSightingCutscene,
        SectorBreachAlert
    }

    /// <summary>
    /// One-shot trigger volume that launches real-time story cutscenes or
    /// ElevenLabs narrative alerts when the player enters a key Floor B4 wing.
    /// </summary>
    [RequireComponent(typeof(Collider))]
    public class StoryEventTrigger : MonoBehaviour
    {
        [SerializeField] private StoryEventType eventType = StoryEventType.PodBreachCutscene;
        [SerializeField] private Transform stageAnchor;
        [SerializeField] private Transform lookTarget;
        [SerializeField] private string voLineId = "vo_16_pa_sector_breach";

        private bool _triggered;

        private void Awake()
        {
            Collider col = GetComponent<Collider>();
            if (col != null)
                col.isTrigger = true;
        }

        private void OnTriggerEnter(Collider other)
        {
            if (_triggered)
                return;

            if (!other.CompareTag("Player"))
                return;

            _triggered = true;

            switch (eventType)
            {
                case StoryEventType.PodBreachCutscene:
                    if (CutsceneDirector.Instance != null)
                        CutsceneDirector.Instance.PlayPodBreachCutscene(stageAnchor);
                    break;

                case StoryEventType.CorridorSightingCutscene:
                    if (CutsceneDirector.Instance != null)
                        CutsceneDirector.Instance.PlayCorridorSightingCutscene(stageAnchor, lookTarget);
                    break;

                case StoryEventType.SectorBreachAlert:
                    if (StoryManager.Instance != null && !string.IsNullOrEmpty(voLineId))
                        StoryManager.Instance.PlayLine(voLineId, false);
                    SoundManager.Emit(transform.position, 28f, 0.9f, SoundSourceType.Alarm, gameObject);
                    break;
            }
        }

        public void Configure(StoryEventType type, Transform anchor, Transform target = null, string lineId = null)
        {
            eventType = type;
            stageAnchor = anchor;
            lookTarget = target;
            if (!string.IsNullOrEmpty(lineId))
                voLineId = lineId;
        }
    }
}
