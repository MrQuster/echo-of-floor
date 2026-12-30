using UnityEditor;
using UnityEngine;

namespace EchoOfFloor.Editor
{
    /// <summary>
    /// Shows a one-time non-blocking prompt on first project open offering to run
    /// the automated Floor B4 scene builder.
    /// </summary>
    [InitializeOnLoad]
    public static class EchoOfFloorAutoSetup
    {
        private const string PrefKey = "EchoOfFloor_AutoPromptShown";

        static EchoOfFloorAutoSetup()
        {
            if (Application.isBatchMode)
                return;

            if (EditorPrefs.GetBool(PrefKey, false))
                return;

            EditorApplication.delayCall += PromptOnce;
        }

        private static void PromptOnce()
        {
            if (EditorPrefs.GetBool(PrefKey, false))
                return;

            EditorPrefs.SetBool(PrefKey, true);

            bool buildNow = EditorUtility.DisplayDialog(
                "Эхо Этажа: Протокол B4",
                "Проект «Эхо Этажа» успешно открыт!\n\n" +
                "Запустить автоматическую сборку полной сцены этажа B4?\n" +
                "(URP, сонар-шейдеры, 16 пропсов, «Слухач» с 6 анимациями, 10 реплик ElevenLabs, NavMesh, AudioReverbZone, Post-FX)",
                "Собрать сцену сейчас",
                "Позже (через Tools → Echo of Floor)"
            );

            if (buildNow)
            {
                EchoOfFloorSceneBuilder.BuildFloorB4Scene();
            }
        }

        [MenuItem("Tools/Echo of Floor/Reset First-Open Prompt", false, 50)]
        public static void ResetPrompt()
        {
            EditorPrefs.DeleteKey(PrefKey);
            Debug.Log("[EchoOfFloor] First-open auto-setup prompt reset.");
        }
    }
}
