using System;
using UnityEngine;

namespace EchoOfFloor
{
    /// <summary>
    /// Categories of acoustic events propagated through the floor for both
    /// the sonar shader visualization and the blind monster AI hearing system.
    /// </summary>
    public enum SoundSourceType
    {
        PlayerSonar,
        PlayerStep,
        PlayerSprint,
        DistractionNut,
        MonsterStep,
        MonsterScreech,
        Breaker,
        Locker,
        Elevator,
        Alarm
    }

    /// <summary>
    /// Immutable payload broadcast whenever an audible event occurs in world space.
    /// </summary>
    public struct SoundEvent
    {
        public Vector3 Position;
        public float Radius;
        public float Loudness;
        public SoundSourceType SourceType;
        public GameObject Emitter;

        public SoundEvent(Vector3 position, float radius, float loudness, SoundSourceType sourceType, GameObject emitter = null)
        {
            Position = position;
            Radius = radius;
            Loudness = Mathf.Clamp01(loudness);
            SourceType = sourceType;
            Emitter = emitter;
        }
    }

    /// <summary>
    /// Central static acoustic event bus connecting player actions, props,
    /// monster footsteps, the SonarWaveManager, and BlindMonsterAI.
    /// </summary>
    public static class SoundManager
    {
        public static event Action<SoundEvent> OnSoundEmitted;

        public static void Emit(Vector3 position, float radius, float loudness, SoundSourceType sourceType, GameObject emitter = null)
        {
            if (radius <= 0.01f)
                return;

            SoundEvent evt = new SoundEvent(position, radius, loudness, sourceType, emitter);
            OnSoundEmitted?.Invoke(evt);
        }

        public static void Emit(SoundEvent evt)
        {
            if (evt.Radius <= 0.01f)
                return;

            OnSoundEmitted?.Invoke(evt);
        }

        public static void ClearListeners()
        {
            OnSoundEmitted = null;
        }
    }
}
