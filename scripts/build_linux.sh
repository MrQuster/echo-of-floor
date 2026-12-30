#!/usr/bin/env bash
set -Eeuo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOG_FILE="${PROJECT_DIR}/build_linux.log"
OUTPUT_BIN="${PROJECT_DIR}/Build/Linux/EchoOfFloor.x86_64"

find_unity_bin() {
    if [[ -n "${UNITY_BIN:-}" && -x "${UNITY_BIN}" ]]; then
        echo "${UNITY_BIN}"
        return 0
    fi
    if command -v unity-editor >/dev/null 2>&1; then
        command -v unity-editor
        return 0
    fi
    local candidate
    for pattern in \
        "$HOME/Unity/Hub/Editor/*/Editor/Unity" \
        "/opt/unity/Editor/Unity" \
        "/opt/Unity/Hub/Editor/*/Editor/Unity" \
        "/usr/local/share/unity/Editor/Unity"; do
        for candidate in $pattern; do
            if [[ -x "$candidate" ]]; then
                echo "$candidate"
                return 0
            fi
        done
    done
    return 1
}

UNITY_EDITOR=""
if ! UNITY_EDITOR="$(find_unity_bin)"; then
    cat >&2 <<'EOF'
[ERROR] Unity Editor не найден на этой системе.
Установите Unity 2022.3 LTS (или Unity 6) через Unity Hub с модулем Linux Build Support:
  • Arch Linux:     yay -S unityhub
  • Debian/Ubuntu:  https://docs.unity3d.com/hub/manual/InstallHub.html#install-hub-linux
  • Flatpak:        flatpak install flathub com.unity.UnityHub

Либо укажите путь вручную:
  UNITY_BIN=/path/to/Unity ./scripts/build_linux.sh
EOF
    exit 1
fi

echo "[Echo of Floor] Найден Unity Editor: ${UNITY_EDITOR}"
echo "[Echo of Floor] Сборка сцены и Linux Standalone (x86_64)..."
echo "[Echo of Floor] Лог: ${LOG_FILE}"

mkdir -p "${PROJECT_DIR}/Build/Linux"

"${UNITY_EDITOR}" \
    -batchmode \
    -quit \
    -nographics \
    -projectPath "${PROJECT_DIR}" \
    -executeMethod EchoOfFloor.Editor.EchoOfFloorSceneBuilder.BuildLinuxStandaloneCli \
    -logFile "${LOG_FILE}"

if [[ ! -f "${OUTPUT_BIN}" ]]; then
    echo "[ERROR] Бинарник не найден после сборки: ${OUTPUT_BIN}" >&2
    echo "Проверьте последние строки лога: tail -n 80 '${LOG_FILE}'" >&2
    exit 1
fi

chmod +x "${OUTPUT_BIN}"
echo "[OK] Сборка завершена: ${OUTPUT_BIN}"
echo "Запуск: echo-of-floor --play"
