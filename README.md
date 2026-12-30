# Эхо Этажа: Протокол B4 (Echo of Floor)

**Жанр:** Хоррор от первого лица / стелс с акустическим сонаром  
**Движок:** Unity URP (совместимо с **Unity 2022.3 LTS** и **Unity 6**)  
**Сеттинг:** Заброшенный подземный сектор акустических исследований и сдерживания **НИИ «Резонанс»**, этаж **B4**

![Главный коридор с циановой сонар-волной и Слухачом](Renders/final_corridor_sonar_preview.png)

| Обзор этажа B4 (9 комнат, 60 пропсов) | Камера содержания №4 | «Слухач» (49 костей, 6 анимаций) |
|---|---|---|
| ![Обзор этажа B4](Renders/final_overview_populated.png) | ![Камера содержания №4](Renders/final_containment_bay.png) | ![Слухач](Renders/stalker_dramatic.png) |

---

## Быстрая установка на Linux (готовый билд, Unity НЕ требуется!)

Установка одной командой — скрипт автоматически скачает готовый нативный Linux-билд `EchoOfFloor-Linux-x86_64.tar.gz` из [GitHub Releases](https://github.com/MrQuster/echo-of-floor/releases/latest) в `~/Games/EchoOfFloor`, создаст CLI-лаунчер `~/.local/bin/echo-of-floor` и ярлык в меню приложений:

```bash
curl -fsSL https://raw.githubusercontent.com/MrQuster/echo-of-floor/main/install-linux.sh | bash
```

Для разработчиков (клонировать полный Unity/Blender проект вместо только готового билда):

```bash
curl -fsSL https://raw.githubusercontent.com/MrQuster/echo-of-floor/main/install-linux.sh | bash -s -- --source
```

### Команды лаунчера `echo-of-floor`

| Команда | Действие |
|---|---|
| `echo-of-floor` / `--play` | Запустить собранный `Build/Linux/EchoOfFloor.x86_64` (или открыть проект в Unity Hub) |
| `echo-of-floor --unity` | Открыть проект в Unity Hub |
| `echo-of-floor --blender` | Открыть полную 3D-сцену `Blender/EchoOfFloor_CompleteScene.blend` в Blender |
| `echo-of-floor --build-linux` | Headless-сборка сцены и нативного Linux `x86_64` билда через установленный Unity Editor |
| `echo-of-floor --verify` | Запустить QA-проверку (`tools/verify_project.py`) |
| `echo-of-floor --update` | Обновить проект с GitHub (`git pull --ff-only`) |

---

## Сюжет

Ночной инженер-акустик **Артём Соколов** оказывается заперт на обесточенном этаже **B4** после прорыва камеры содержания №4. Слепой акустический хищник **«Слухач» (Объект-04)** полностью лишён зрения, но его слуховые пластины улавливают малейшие звуки — и он даже научился ловить отражения ручного сонара.

Чтобы разблокировать грузовой лифт и подняться на поверхность, Артёму необходимо в абсолютной темноте запустить **три силовых рубильника**:
1. **Генераторная** (северо-западный блок)
2. **Безэховая акустическая камера** (север)
3. **Затопленный коллектор** (юго-восток)

По пути можно найти и прослушать **три аудиодневника д-ра Елены Морозовой** (пост охраны, безэховая лаборатория, камера сдерживания), раскрывающих природу «Слухача» и ключевую механику выживания.

---

## Управление

| Клавиша | Действие |
|---|---|
| `WASD` | Перемещение |
| `Мышь` | Обзор |
| `Shift` | Бег (тратит выносливость, создаёт громкую волну) |
| `Ctrl` / `C` | Приседание (тихие шаги, стелс) |
| `ЛКМ` / `Пробел` | Импульс ручного сонара (бирюзовая волна 26 м — подсвечивает стены, но слышен монстру!) |
| `ПКМ` / `G` | Бросок стальной гайки для отвлечения (янтарная волна 18 м, 4 шт., перезарядка 12 с) |
| `E` | Взаимодействие (рубильник, шкафчик, диктофон, вызов лифта) |
| `Esc` | Пауза |
| `R` | Перезапуск сцены (из паузы / при поражении / после победы) |

### Цвета акустических волн (SonarURP)
- **Бирюзовый (`Cyan`)** — ваш сонар и шаги
- **Янтарный (`Amber`)** — брошенные гайки и скрип шкафчиков
- **Алый (`Crimson`)** — шаги и крик «Слухача»
- **Золотой (`Gold`)** — силовые рубильники, тревога питания и звонок лифта

### Поверхности
- **Бетон:** базовый радиус шагов (`1.0×`)
- **Металлические решётки:** повышенный шум (`1.6×`)
- **Вода / затопленный коллектор:** критический шум (`2.2×`) — держитесь настила!

---

## Озвучка (ElevenLabs, русский язык, модель `eleven_v4`)

В проект встроены **10 озвученных реплик** (`Assets/Audio/VO/vo_01..vo_10.mp3`) и автоматическая система субтитров (`StoryManager` + `HorrorHUD`):

| Персонаж | Голос (ElevenLabs) | Роль / Реплики |
|---|---|---|
| **Комплекс «Кварц-4»** | MQ Launcher Voice 1 (`ru synthetic`) | Система оповещения (`vo_01`, `vo_08`) |
| **Артём Соколов** | Dmitrii – Deep, Warm & Charismatic (`ru`) | Главный герой (`vo_02`, `vo_04`, `vo_06`, `vo_09`, `vo_10`) |
| **Д-р Елена Морозова** | Nataliya Mikhaleva (`ru`) | 3 аудиодневника (`vo_03`, `vo_05`, `vo_07`) |

Плюс **13 процедурных SFX WAV** (`44.1 kHz`, 16-bit mono PCM) в `Assets/Audio/SFX/` (`sonar_ping`, `footstep_*`, `nut_clink`, `breaker_pull`, `power_surge_alarm`, `locker_creak`, `elevator_*`, `monster_*`, `ambient_drone`).

---

## Ассеты Blender 5.3.1

Все модели созданы процедурно на Python (`bpy`/`bmesh`), проверены и экспортированы в `Assets/Models/`:

- **Карта этажа B4 (`Assets/Models/Map/`):** `44м × 36м`, 9 комнат (+ западный проход) со стелс-петлями, **73 918 tris** геометрии, **1 644 tris** упрощённых коллайдеров (`FloorB4_Colliders.fbx`), 4 водные зоны (`FloorB4_WaterZones.fbx`), **78 встроенных Empty-якорей** (`Anchor_*`).
- **16 промышленных пропсов (`Assets/Models/Props/`):** всего **92 448 tris**, единая система пивотов (фронт `-Y` в Blender → `+Z` в Unity), интерактивные дочерние узлы (`LeverPivot`/`IndicatorLED`, `DoorPivot`, `DoorLeft`/`DoorRight`, `PulseRingLED`).
- **«Слухач» (`Assets/Models/Creatures/BlindStalker.fbx`):** **21 180 tris**, **49-костный скелет** (48 deform + `Root`), **0 неназначенных вершин**, максимум **4 веса на вершину**, аналитический IK для дигитиградных ног и **6 анимаций @ 30fps**:
  - `Idle_Listen` (3.0 с, цикл)
  - `Walk_Stalk` (1.6 с, цикл)
  - `Run_Chase` (0.8 с, цикл)
  - `Attack_Lunge` (1.2 с)
  - `Scream_Alert` (1.6 с)
  - `Investigate_Sniff` (2.4 с, цикл)
- **Финальная сборка в Blender:** `Blender/EchoOfFloor_CompleteScene.blend` (вся карта с расставленными пропсами и монстром) и рендеры в `Renders/`.

---

## Графика, PBR-текстуры, свет, тени и отражения

- **8 бесшовных PBR-наборов (24 текстуры 512×512 в `Assets/Textures/PBR/`):** `ConcreteWall`, `ConcreteFloor`, `IndustrialMetal`, `RustyPipe`, `AcousticFoam`, `GrateMetal`, `WarningStripe`, `StalkerSkin` (`_BaseMap` sRGB + tangent-space `_BumpMap` + `_MaskMap` `R=Metallic / G=AO / B=Height / A=Smoothness`).
- **Полноценный URP 14 PBR + 8 акустических волн (`SonarURP.shader`):** расчёт `UniversalFragmentPBR` с реальными `Point`/`Spot`-источниками, мягкими тенями (`Soft Shadows`, 2048/1024 shadow maps) и наложением многоволнового сонара с нормальной/детализированной модуляцией.
- **Отражения в реальном времени:** **5 `ReflectionProbe` с `boxProjection = true`** (`Main Spine`, `Containment Bay`, `Anechoic Lab`, `Central Atrium`, `Flooded Tunnel`) + `GlossyEnvironmentReflection` и спекуляр-блики от динамических источников света в `SonarWaterURP.shader`.
- **Атмосферное освещение:** аварийные светильники с миганием (`FlickeringLight.cs`, Perlin noise + редкие просадки питания), алый свет камеры №4, холодный циан безэховой камеры, тёплый янтарь у лифта и ручной `SpotLight` на сонаре игрока с мягкими тенями.

---

## Оптимизации (Zero-GC + SRP Batcher + GPU)

- **URP SRP Batcher & GPU Instancing:** оба шейдера (`SonarURP.shader`, `SonarWaterURP.shader`) содержат `#pragma multi_compile_instancing` и `CBUFFER_START(UnityPerMaterial)`, а глобальные массивы волн находятся вне буфера материала.
- **Раннее отсечение в цикле волн (Early-Out):** квадратичная проверка расстояния (`distSq`) пропускает `sqrt()` вне активного кольца волны.
- **Zero-GC C# рантайм:**
  - пул из **16 3D `AudioSource`** в `HorrorAudioBank.cs` (без `PlayClipAtPoint`);
  - пул из **6 `ThrownNut`** в `DistractionThrower.cs` (без runtime `Instantiate`/`Destroy`);
  - `Physics.RaycastNonAlloc` с буфером `[16]` в `BlindMonsterAI.cs`;
  - кэширование `Shader.PropertyToID`, `Animator.StringToHash`, `MaterialPropertyBlock` (без утечек `.material`);
  - троттлинг рейкаста интерактора (`20 Hz`) и пересчёта пути ИИ (`0.18 с`);
  - обновление текста `HorrorHUD` строго при изменении значений.
- **`EchoOfFloorAssetOptimizer.cs` (`AssetPostprocessor`):** автоматическая компрессия мешей (`Medium`), `Standard` (4 веса) для `BlindStalker.fbx`, `ADPCM DecompressOnLoad` для коротких SFX, `CompressedInMemory Vorbis` (с `loadInBackground = true`) для бесшовного `ambient_drone.wav` и `Streaming Vorbis` для ElevenLabs VO.
- **Статический батчинг и окклюзия:** архитектура помечена `BatchingStatic | OccluderStatic | OccludeeStatic`, для коллизий используется упрощённый `FloorB4_Colliders.fbx` (на слое `AcousticObstacle`).
- **Аудит официальным плагином Unity:** включён `renderPostProcessing = true`, `renderType = CameraRenderType.Base` и `volumeLayerMask = ~0` на `Main Camera`, назначение `PostProcessData` на URP Renderer, запекание `NavMeshSurface` строго по `PhysicsColliders` без слоёв игрока/монстра, безопасный триггер выхода в лифте (`CallButtonCollider` + `NavMeshObstacle carving` на дверях) и headless-точка сборки `BuildLinuxStandaloneCli`.

---

## Открытие и сборка в Unity

1. Откройте **Unity Hub** → **Add project from disk** → выберите `/home/honey/EchoOfFloor`.
2. Рекомендуемая версия: **Unity 2022.3.40f1 LTS** (также поддерживается Unity 6).
3. При первом запуске появится окно `Эхо Этажа: Протокол B4` с предложением собрать сцену автоматически. Вы также можете запустить сборку в любой момент через меню:  
   **`Tools → Echo of Floor → Build Floor B4 Scene`**
4. Билдер автоматически:
   - создаст и назначит URP Pipeline Asset (`useSRPBatcher = true`, HDR) и Post-FX (`Bloom`, `Vignette`, `FilmGrain`, `ChromaticAberration`, `ACES`);
   - соберёт `HorrorAudioBank.asset` (13 SFX) и `BlindStalker.controller` (все 6 клипов);
   - расставит карту, коллайдеры, водные триггеры, игрока с ручным сонаром, «Слухача», 3 рубильника, 8 шкафчиков, лифт, все пропсы по 78 якорям;
   - подключит `StoryManager` со всеми 10 репликами ElevenLabs и разместит 3 диктофона д-ра Морозовой;
   - создаст 5 акустических `AudioReverbZone` (включая «мёртвую» безэховую камеру);
   - запечёт `NavMesh`, сохранит `Assets/Scenes/Floor01_ResearchWing.unity` и добавит её в `Build Settings`.
5. Нажмите **Play**!

---

## Автоматическая проверка (QA)

Запуск полного набора проверок:
```bash
python3 /home/honey/EchoOfFloor/tools/verify_project.py
```

Проверяются: 20/20 бинарных FBX, 13/13 PCM WAV, 10/10 ElevenLabs MP3, синтаксис и балансировка скобок всех 20 C# скриптов (runtime + Editor), совпадение глобалов шейдеров, оптимизации zero-GC/SRP, соответствие `StoryScript.json` ↔ VO ↔ сцена, соответствие 78 якорей `MapLayoutSpec.json` ↔ пропсы, корректность `manifest.json`, сцены, `.blend`-файлов и финальных рендеров.
