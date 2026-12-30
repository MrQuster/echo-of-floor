#!/usr/bin/env bash
set -Eeuo pipefail

REPO_URL="https://github.com/MrQuster/echo-of-floor.git"
DEFAULT_DIR="${HOME}/Games/EchoOfFloor"
INSTALL_DIR=""
INSTALL_DESKTOP=1
RUN_BUILD_LINUX=0

usage() {
    cat <<'EOF'
Установщик «Эхо Этажа: Протокол B4» (Echo of Floor) для Linux

Использование:
  ./install-linux.sh [опции]
  curl -fsSL https://raw.githubusercontent.com/MrQuster/echo-of-floor/main/install-linux.sh | bash

Опции:
  --dir <путь>      Куда установить проект (по умолчанию: ~/Games/EchoOfFloor)
  --no-desktop      Не создавать ярлык в меню приложений (.desktop)
  --build-linux     Сразу собрать нативный Linux билд через установленный Unity Editor
  -h, --help        Показать эту справку
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --dir)
            [[ $# -ge 2 ]] || { echo "[ERROR] Для --dir нужен путь" >&2; exit 1; }
            INSTALL_DIR="$2"
            shift 2
            ;;
        --no-desktop)
            INSTALL_DESKTOP=0
            shift
            ;;
        --build-linux)
            RUN_BUILD_LINUX=1
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            echo "[ERROR] Неизвестный аргумент: $1" >&2
            usage >&2
            exit 1
            ;;
    esac
done

SCRIPT_SOURCE="${BASH_SOURCE[0]:-}"
SCRIPT_DIR=""
if [[ -n "$SCRIPT_SOURCE" && -f "$SCRIPT_SOURCE" ]]; then
    SCRIPT_DIR="$(cd "$(dirname "$SCRIPT_SOURCE")" && pwd)"
fi

if [[ -z "$INSTALL_DIR" ]]; then
    if [[ -n "$SCRIPT_DIR" && -f "$SCRIPT_DIR/Assets/Data/StoryScript.json" && -f "$SCRIPT_DIR/Packages/manifest.json" ]]; then
        INSTALL_DIR="$SCRIPT_DIR"
    else
        INSTALL_DIR="$DEFAULT_DIR"
    fi
fi

# Resolve absolute path without failing if directory doesn't exist yet
mkdir -p "$(dirname "$INSTALL_DIR")"
INSTALL_DIR="$(cd "$(dirname "$INSTALL_DIR")" && pwd)/$(basename "$INSTALL_DIR")"

echo "=== Установка «Эхо Этажа: Протокол B4» ==="
echo "Целевая папка: ${INSTALL_DIR}"

if [[ -d "${INSTALL_DIR}/.git" ]]; then
    if git -C "${INSTALL_DIR}" remote get-url origin >/dev/null 2>&1; then
        echo "[1/4] Обновление существующего репозитория..."
        git -C "${INSTALL_DIR}" pull --ff-only || echo "[WARN] Не удалось сделать fast-forward pull; использую локальную копию."
    else
        echo "[1/4] Найден локальный проект без remote origin — использую текущие файлы."
    fi
elif [[ -f "${INSTALL_DIR}/Assets/Data/StoryScript.json" ]]; then
    echo "[1/4] Найдена локальная копия проекта — использую её."
else
    command -v git >/dev/null 2>&1 || { echo "[ERROR] Требуется git. Установите git и повторите попытку." >&2; exit 1; }
    echo "[1/4] Клонирование ${REPO_URL}..."
    git clone --depth 1 "${REPO_URL}" "${INSTALL_DIR}"
fi

chmod +x "${INSTALL_DIR}/install-linux.sh" "${INSTALL_DIR}/scripts/build_linux.sh" 2>/dev/null || true

if command -v python3 >/dev/null 2>&1 && [[ -f "${INSTALL_DIR}/tools/verify_project.py" ]]; then
    echo "[2/4] Проверка целостности проекта..."
    python3 "${INSTALL_DIR}/tools/verify_project.py" | tail -n 8
else
    echo "[2/4] Пропуск проверки Python (python3 не найден)."
fi

# Install CLI launcher
BIN_DIR="${HOME}/.local/bin"
LAUNCHER="${BIN_DIR}/echo-of-floor"
mkdir -p "${BIN_DIR}"

echo "[3/4] Установка лаунчера ${LAUNCHER}..."
cat > "${LAUNCHER}" <<EOF
#!/usr/bin/env bash
set -Eeuo pipefail

PROJECT_DIR="${INSTALL_DIR}"
LINUX_BIN="\${PROJECT_DIR}/Build/Linux/EchoOfFloor.x86_64"

open_in_unity_hub() {
    local appimage=""
    for candidate in "\${HOME}"/Applications/UnityHub*.AppImage "\${HOME}"/Downloads/UnityHub*.AppImage; do
        if [[ -x "\${candidate}" ]]; then
            appimage="\${candidate}"
            break
        fi
    done

    if command -v unityhub >/dev/null 2>&1; then
        nohup unityhub --openProject "\${PROJECT_DIR}" >/dev/null 2>&1 &
        echo "Открываю проект в Unity Hub: \${PROJECT_DIR}"
        return 0
    elif [[ -x "/opt/unityhub/unityhub" ]]; then
        nohup /opt/unityhub/unityhub --openProject "\${PROJECT_DIR}" >/dev/null 2>&1 &
        echo "Открываю проект в Unity Hub (/opt/unityhub): \${PROJECT_DIR}"
        return 0
    elif command -v flatpak >/dev/null 2>&1 && flatpak info com.unity.UnityHub >/dev/null 2>&1; then
        nohup flatpak run com.unity.UnityHub --openProject "\${PROJECT_DIR}" >/dev/null 2>&1 &
        echo "Открываю проект в Unity Hub (Flatpak): \${PROJECT_DIR}"
        return 0
    elif [[ -n "\${appimage}" ]]; then
        nohup "\${appimage}" --openProject "\${PROJECT_DIR}" >/dev/null 2>&1 &
        echo "Открываю проект в Unity Hub (AppImage): \${appimage}"
        return 0
    fi
    return 1
}

show_install_help() {
    cat <<HELP
Unity Hub и собранный бинарник EchoOfFloor.x86_64 пока не найдены.

Чтобы собрать и запустить нативную Unity-версию игры:
  • Arch Linux:     yay -S unityhub
  • Flatpak:        flatpak install flathub com.unity.UnityHub
  • Debian/Ubuntu:  https://docs.unity3d.com/hub/manual/InstallHub.html#install-hub-linux
  • Fedora:         https://docs.unity3d.com/hub/manual/InstallHub.html#install-hub-linux

Дальше:
  1. Установите Unity 2022.3 LTS (или Unity 6) с модулем Linux Build Support.
  2. Выполните: echo-of-floor --build-linux
     (или откройте \${PROJECT_DIR} в Unity Hub -> Tools -> Echo of Floor -> Build Floor B4 Scene)
HELP
}

open_blender_scene() {
    local blend="\${PROJECT_DIR}/Blender/EchoOfFloor_CompleteScene.blend"
    if command -v blender >/dev/null 2>&1; then
        nohup blender "\${blend}" >/dev/null 2>&1 &
        echo "Открываю сцену в Blender: \${blend}"
    else
        echo "[ERROR] Blender не найден. Установите Blender 5.x (или 4.x)." >&2
        if [[ ! -t 1 ]] && command -v zenity >/dev/null 2>&1; then
            zenity --error --title="Эхо Этажа: Протокол B4" --text="Blender не найден в системе." 2>/dev/null || true
        fi
        exit 1
    fi
}

show_missing_build_gui() {
    if command -v zenity >/dev/null 2>&1; then
        local choice=""
        choice="\$(zenity --list \\
            --title="Эхо Этажа: Протокол B4 — требуется сборка" \\
            --width=600 --height=330 \\
            --text="Игра ещё не скомпилирована в Linux-бинарник:\n\${LINUX_BIN}\n\nUnity Hub / Unity Editor не найдены на этом ПК.\nВыберите действие:" \\
            --column="Действие" --column="Описание" \\
            "blender" "Открыть полную 3D-сцену и риг Слухача в Blender" \\
            "folder"  "Открыть папку проекта (\${PROJECT_DIR})" \\
            "verify"  "Запустить QA-проверку всех ассетов и скриптов" \\
            "help"    "Показать инструкцию установки Unity Hub (Arch / Flatpak)" \\
            2>/dev/null || true)"
        case "\${choice}" in
            blender)
                open_blender_scene
                ;;
            folder)
                xdg-open "\${PROJECT_DIR}" >/dev/null 2>&1 &
                ;;
            verify)
                if command -v python3 >/dev/null 2>&1; then
                    python3 "\${PROJECT_DIR}/tools/verify_project.py" | \\
                        zenity --text-info --title="Echo of Floor — QA проверка" --width=760 --height=520 --font="monospace 10" 2>/dev/null || true
                else
                    zenity --error --title="Эхо Этажа" --text="python3 не найден." 2>/dev/null || true
                fi
                ;;
            help)
                show_install_help | zenity --text-info --title="Как установить Unity Hub и собрать игру" --width=680 --height=340 --font="monospace 10" 2>/dev/null || true
                ;;
        esac
    elif command -v kdialog >/dev/null 2>&1; then
        kdialog --title "Эхо Этажа: Протокол B4" --msgbox "\$(show_install_help)" 2>/dev/null || true
    elif command -v notify-send >/dev/null 2>&1; then
        notify-send "Эхо Этажа: Протокол B4" "Нужен Unity Hub для сборки EchoOfFloor.x86_64. Запустите echo-of-floor в терминале для справки." 2>/dev/null || true
    fi
}

case "\${1:---play}" in
    --play)
        if [[ -x "\${LINUX_BIN}" ]]; then
            exec "\${LINUX_BIN}" "\${@:2}"
        fi
        echo "Собранный Linux билд пока отсутствует (\${LINUX_BIN})."
        echo "Совет: echo-of-floor --build-linux (если установлен Unity Editor)"
        if ! open_in_unity_hub; then
            show_install_help
            if [[ ! -t 1 && -n "\${DISPLAY:-}\${WAYLAND_DISPLAY:-}" ]]; then
                show_missing_build_gui
            fi
        fi
        ;;
    --unity)
        if ! open_in_unity_hub; then
            show_install_help
            if [[ ! -t 1 && -n "\${DISPLAY:-}\${WAYLAND_DISPLAY:-}" ]]; then
                show_missing_build_gui
            fi
            exit 1
        fi
        ;;
    --blender)
        open_blender_scene
        ;;
    --build-linux)
        exec "\${PROJECT_DIR}/scripts/build_linux.sh"
        ;;
    --verify)
        if command -v python3 >/dev/null 2>&1; then
            exec python3 "\${PROJECT_DIR}/tools/verify_project.py"
        else
            echo "[ERROR] python3 не найден." >&2
            exit 1
        fi
        ;;
    --update)
        git -C "\${PROJECT_DIR}" pull --ff-only
        echo "[OK] Проект обновлён."
        ;;
    -h|--help)
        cat <<'USAGE'
echo-of-floor — лаунчер «Эхо Этажа: Протокол B4»

Команды:
  echo-of-floor                 Запустить игру (или открыть в Unity Hub, если билд не собран)
  echo-of-floor --play          То же самое
  echo-of-floor --unity         Открыть проект в Unity Hub
  echo-of-floor --blender       Открыть полную 3D-сцену в Blender
  echo-of-floor --build-linux   Собрать нативный Linux x86_64 билд (нужен Unity Editor)
  echo-of-floor --verify        Запустить QA-проверку проекта
  echo-of-floor --update        Обновить проект из GitHub
USAGE
        ;;
    *)
        echo "[ERROR] Неизвестная команда: \$1" >&2
        echo "Справка: echo-of-floor --help" >&2
        exit 1
        ;;
esac
EOF
chmod +x "${LAUNCHER}"

# Install desktop entry
if [[ "${INSTALL_DESKTOP}" -eq 1 ]]; then
    APPS_DIR="${HOME}/.local/share/applications"
    DESKTOP_FILE="${APPS_DIR}/echo-of-floor.desktop"
    mkdir -p "${APPS_DIR}"
    echo "[4/4] Создание ярлыка ${DESKTOP_FILE}..."
    cat > "${DESKTOP_FILE}" <<EOF
[Desktop Entry]
Type=Application
Version=1.0
Name=Эхо Этажа: Протокол B4
GenericName=Horror Stealth Game
Comment=Акустический хоррор от первого лица на Unity URP (Blender 5.3.1 + ElevenLabs VO)
Exec=${LAUNCHER} --play
Icon=${INSTALL_DIR}/Renders/final_corridor_sonar_preview.png
Terminal=false
Categories=Game;ActionGame;
Keywords=horror;unity;sonar;blender;echo-of-floor;
EOF
    chmod 644 "${DESKTOP_FILE}"
else
    echo "[4/4] Создание .desktop ярлыка пропущено (--no-desktop)."
fi

if [[ "${RUN_BUILD_LINUX}" -eq 1 ]]; then
    "${INSTALL_DIR}/scripts/build_linux.sh"
fi

echo ""
echo "=== Установка завершена! ==="
if [[ ":${PATH}:" != *":${BIN_DIR}:"* ]]; then
    echo "[NOTE] Добавьте ${BIN_DIR} в PATH (например, в ~/.bashrc или ~/.zshrc):"
    echo "  export PATH=\"\$HOME/.local/bin:\$PATH\""
fi
echo "Доступные команды:"
echo "  echo-of-floor --play         # запустить игру / открыть в Unity Hub"
echo "  echo-of-floor --unity        # открыть проект в Unity Hub"
echo "  echo-of-floor --blender      # открыть сцену в Blender"
echo "  echo-of-floor --build-linux  # собрать Linux x86_64 билд"
echo "  echo-of-floor --verify       # запустить QA-проверку"
echo "  echo-of-floor --update       # обновить из GitHub"
