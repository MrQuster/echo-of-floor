using System;
using System.Collections;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.AI;
using Object = UnityEngine.Object;

namespace EchoOfFloor.Editor
{
    /// <summary>Opt-in batch play check. Never included in the standalone player.</summary>
    public static class FloorPlayCheck
    {
        private const string Pending = "EchoOfFloor.PlayCheck";

        public static void Run()
        {
            if (!Application.isBatchMode) throw new InvalidOperationException("Batch mode only");
            EditorSceneManager.OpenScene("Assets/Scenes/Floor01_ResearchWing.unity");
            SessionState.SetBool(Pending, true);
            EditorApplication.EnterPlaymode();
        }

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        private static void AfterLoad()
        {
            if (!Application.isBatchMode || !SessionState.GetBool(Pending, false)) return;
            SessionState.SetBool(Pending, false);
            GameManager.Instance.StartCoroutine(Check());
        }

        private static void Require(bool ok, string message)
        {
            if (!ok)
            {
                Debug.LogError("[PlayCheck] FAIL " + message);
                EditorApplication.Exit(1);
                throw new InvalidOperationException(message);
            }
            Debug.Log("[PlayCheck] PASS " + message);
        }

        // A connected route must end at standing height with an unobstructed
        // interaction ray. Sampling just the anchor could hit the far side of a wall.
        private static bool CanReach(Vector3 from, Component target)
        {
            Collider collider = target.GetComponent<Collider>();
            Vector3 centre = collider.bounds.center;
            var path = new NavMeshPath();
            for (int i = 0; i < 24; i++)
            {
                Vector3 offset = Quaternion.Euler(0, i * 30f, 0) * Vector3.forward * (i < 12 ? 1.4f : 2.2f);
                Vector3 point = new Vector3(centre.x, from.y, centre.z) + offset;
                if (!NavMesh.SamplePosition(point, out NavMeshHit hit, 0.85f, NavMesh.AllAreas))
                    continue;
                Vector3 eye = hit.position + Vector3.up * 1.62f;
                if (!Physics.Raycast(eye, centre - eye, out RaycastHit ray, 3f, ~0, QueryTriggerInteraction.Ignore)
                    || ray.collider != collider) continue;
                if (NavMesh.CalculatePath(from, hit.position, NavMesh.AllAreas, path)
                    && path.status == NavMeshPathStatus.PathComplete) return true;
            }
            Debug.LogError($"[Route] Unreachable {target.name} at {centre}");
            return false;
        }

        private static IEnumerator Check()
        {
            yield return new WaitForSeconds(0.8f);
            GameManager game = GameManager.Instance;
            var stalker = Object.FindObjectOfType<BlindMonsterAI>();
            var animator = stalker.GetComponent<Animator>();
            Require(game.CurrentState == GameState.MainMenu, "menu");
            var pose = animator.GetCurrentAnimatorStateInfo(0);
            Require(pose.shortNameHash == Animator.StringToHash("Listen_Triangulate"),
                $"listening pose (Listen={animator.GetBool("Listen")}, state={pose.shortNameHash}, time={pose.normalizedTime})");
            GameMenuController.Instance.SendMessage("BeginGameTransition");
            yield return new WaitForSeconds(4.4f);
            var player = Object.FindObjectOfType<PlayerController>();
            var sonar = Object.FindObjectOfType<SonarWaveManager>();
            Require(game.CurrentState == GameState.Playing && !player.IsCutsceneLocked, "intro ended");
            Require(stalker.GetComponent<NavMeshAgent>().isOnNavMesh, "agent on mesh");
            game.SetPaused(true);
            Require(!sonar.CanPing && Time.timeScale == 0, "paused");
            game.SetPaused(false);
            sonar.TriggerManualPing();
            yield return null;
            Require(!sonar.CanPing && Shader.GetGlobalInt("_SonarCount") > 0, "manual pulse");
            SoundManager.Emit(stalker.transform.position, 26, 1, SoundSourceType.PlayerSonar);
            Require(stalker.CurrentState == MonsterState.Stunned, "sonar stun");
            yield return new WaitForSeconds(2.25f);
            Require(sonar.CanPing && stalker.CurrentState != MonsterState.Stunned, "recovery");
            // Isolate the evacuation logic from combat. Only this test instance is affected.
            stalker.gameObject.SetActive(false);
            var lift = Object.FindObjectOfType<ElevatorController>();
            var switches = Object.FindObjectsOfType<BreakerSwitch>();
            var strips = Object.FindObjectsOfType<StripLight>();
            Require(strips.Length == 18 && switches.Length == 5 && !lift.IsPowered, "circuit setup");
            var logs = Object.FindObjectsOfType<AudioLogPickup>();
            Require(logs.Length == 5, "audio log count");
            Require(NavMesh.SamplePosition(player.transform.position, out NavMeshHit start, 1f, NavMesh.AllAreas),
                "walkable starting point");
            bool accessible = true;
            foreach (var breaker in switches) accessible &= CanReach(start.position, breaker);
            foreach (var log in logs) accessible &= CanReach(start.position, log);
            Require(accessible, "routes and interaction rays for five breakers and five recorders");
            foreach (var breaker in switches)
            {
                int initial = game.BreakersActive;
                breaker.Interact(player);
                breaker.Interact(player);
                Require(game.BreakersActive == initial + 1 && lift.IsPowered == (initial == 4), breaker.name);
            }
            lift.Interact(player);
            yield return new WaitForSeconds(6.1f);
            Require(lift.IsCalled && lift.IsOpen, "lift arrival");
            foreach (var strip in strips)
                Require(strip.GetComponentInChildren<Light>().intensity > 17f, strip.name + " online");
            var cc = player.GetComponent<CharacterController>();
            cc.enabled = false;
            player.transform.position = lift.transform.TransformPoint(0f, 0.04f, 1.3f);
            cc.enabled = true;
            Physics.SyncTransforms();
            for (int i = 0; i < 50 && game.CurrentState == GameState.Playing; i++)
            {
                cc.Move(-lift.transform.forward * 0.04f);
                yield return new WaitForFixedUpdate();
            }
            Require(game.CurrentState == GameState.Victory, "crossed the elevator threshold");
            Debug.Log("[PlayCheck] COMPLETE");
            EditorApplication.Exit(0);
        }
    }
}
