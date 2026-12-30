# Эхо Этажа: Протокол B4 (Echo of Floor)

**Жанр:** Хоррор от первого лица / стелс с акустическим сонаром  
**Движок:** Unity 2022.3.40f1 LTS, URP 14, Linux x86_64<br>
**Сеттинг:** Заброшенный подземный сектор акустических исследований и сдерживания **НИИ «Резонанс»**, этаж **B4**

## v2.2.0 · Свет и эхо

![Северный коридор в Linux-версии](Renders/menu_linux.png)

На табличках с янтарной меткой ищите входы в помещения с рубильниками. Каждый из пяти запусков переводит часть ламп с аварийного питания на основное. Под криком «Слухача» ближайшие лампы тускнеют, а импульс сонара ненадолго усиливает их свет.

Стрелка на приборе показывает заряд. За первой волной проходит более слабое эхо. В затопленных переходах рябь искажает отражения. Если в коридорах слишком темно, откройте «Настройки» и поднимите «Яркость сцены». Шаги существа по-прежнему видны по алым кольцам.

[Скачать сборку для Linux](https://github.com/MrQuster/echo-of-floor/releases/download/v2.2.0/EchoOfFloor-Linux-x86_64.tar.gz) · [Посмотреть анимации в Blender](Renders/stalker_motion.mp4)

![Сонар в стартовом помещении](Renders/sonar_linux.png)

| Обзор этажа B4 (22 комнаты) | Камера содержания №4 | «Слухач» (57 костей, 13 анимаций) |
|---|---|---|
| ![Обзор этажа B4](Renders/final_overview_populated.png) | ![Камера содержания №4](Renders/final_containment_bay.png) | ![Слухач](Renders/stalker_cutscene_anims.png) |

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

## Главное меню и настройки

Индустриальное меню ([GameMenuController.cs](Assets/Scripts/UI/GameMenuController.cs) + [GameSettings.cs](Assets/Scripts/Core/GameSettings.cs)):
- **Живой 3D-фон:** камера в 44-метровом северном коридоре деконтаминации со «Слухачом» вдали, лёгким дыханием камеры и мягким периодическим сонар-импульсом.
- **Типографика:** встроенные кириллические шрифты `AdwaitaSans` и `AdwaitaMono` (`Assets/Fonts/`), левый горизонтальный карбоновый скрам и тонкий алый маркер `#C9382E` при наведении / выборе с клавиатуры (`W/S`, `↑/↓`, `Enter`, `Esc`).
- **Настройки (`PlayerPrefs`):** чувствительность мыши (`0.5–5.0`), громкость звука (`0–100%`), поле зрения FOV (`60°–95°`), яркость сцены (от −1 до +2 EV), режим экрана, инверсия оси Y и сброс.
- **Единые экраны:** главное меню, пауза, «ПОТЕРЯ СИГНАЛА» (поражение), «ЭВАКУАЦИЯ ЗАВЕРШЕНА» (победа) и таблица управления.

---

## Сюжет и кат-сцены

Ночной инженер-акустик **Артём Соколов** оказывается заперт на обесточенном этаже **B4** площадью **4 836 м²** (`78м × 62м`, **22 помещения**, сектора **A, B, C1 и C2**) после прорыва камеры содержания №4. Слепой акустический хищник **«Слухач» (Объект-04)** полностью лишён зрения, но его слуховые пластины улавливают малейшие звуки — и он даже научился ловить отражения ручного сонара. **Однако импульс сонара в упор (`≤ 5.2 м`) оглушает его на 2 секунды**, давая шанс вырваться из тупика.

Чтобы разблокировать грузовой лифт и подняться на поверхность, Артёму необходимо запустить **пять силовых рубильников**:
1. **Генераторная** (сектор A, северо-запад)
2. **Безэховая акустическая камера** (сектор A, север)
3. **Затопленный коллектор** (сектор A, юго-восток)
4. **Вспомогательная подстанция** (сектор B, север)
5. **Глубокий затопленный коллектор (Sump)** (сектор C2, восток)

По пути можно найти и прослушать **пять аудиодневников д-ра Елены Морозовой** (пост охраны, безэховая лаборатория, камера содержания, криохранилище, медотсек), раскрывающих природу «Слухача» и механику оглушения сонаром.

### Сюжетные кат-сцены в реальном времени (`CutsceneDirector.cs`)
- **Интро-пробуждение:** плавный фокус камеры, стартовый сонар-импульс, вводные реплики комплекса и Артёма.
- **Прорыв капсулы №4 (`Cutscene_PodBreakout`):** скриптовый триггер у камеры сдерживания.
- **Силуэт в конце коридора (`Cutscene_CorridorStalk`):** 44-метровый северный коридор деконтаминации.
- **Захват «Слухачом» (`Cutscene_KillGrab`):** кинематографический финал при поимке.
- **Побег на лифте:** подъём камеры с леттербоксом и затемнением.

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
| `R` | Перезапуск сцены (при поражении / после победы) |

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

В проект встроены **16 озвученных реплик** (`Assets/Audio/VO/vo_01..vo_16.mp3`) и автоматическая система субтитров (`StoryManager` + `HorrorHUD`):

| Персонаж | Голос (ElevenLabs) | Роль / Реплики |
|---|---|---|
| **Комплекс «Кварц-4»** | MQ Launcher Voice 1 (`ru synthetic`) | Система оповещения (`vo_01`, `vo_08`, `vo_16`) |
| **Артём Соколов** | Dmitrii – Deep, Warm & Charismatic (`ru`) | Главный герой (`vo_02`, `vo_04`, `vo_06`, `vo_09`, `vo_10`, `vo_11`, `vo_12`, `vo_15`) |
| **Д-р Елена Морозова** | Nataliya Mikhaleva (`ru`) | 5 аудиодневников (`vo_03`, `vo_05`, `vo_07`, `vo_13`, `vo_14`) |

Плюс **17 процедурных SFX WAV** (`44.1 kHz`, 16-bit mono PCM) в `Assets/Audio/SFX/` (`sonar_ping`, `footstep_*`, `nut_clink`, `breaker_pull`, `power_surge_alarm`, `locker_creak`, `elevator_*`, `monster_stomp`, `monster_screech`, `monster_breath_loop`, `monster_echolocate_click`, `monster_claw_scrape`, `monster_attack_slash`, `ambient_drone`).

---

## Ассеты Blender 5.3.1

Все модели созданы процедурно на Python (`bpy`/`bmesh`), проверены и экспортированы в `Assets/Models/`:

- **Карта этажа B4 (`Assets/Models/Map/`):** `78м × 62м` (**4 836 м²**, в 3× больше v1.0!), **22 полностью связные комнаты** (все 73 проёма `>= 1.8м × 2.5м` проверены рейкастом), **176 536 tris** геометрии, **4 260 tris** упрощённых коллайдеров (`FloorB4_Colliders.fbx`), **8 водных зон** (`FloorB4_WaterZones.fbx`), **205 встроенных Empty-якорей** (`Anchor_*`: 5 рубильников, 16 шкафчиков, 28 точек патруля, 5 аудиодневников, 2 якоря кат-сцен, 138 пропсов).
- **17 промышленных пропсов (`Assets/Models/Props/`):** всего **94 660 tris**, единая система пивотов (фронт `-Y` в Blender → `+Z` в Unity), интерактивные дочерние узлы (`LeverPivot`/`IndicatorLED`, `DoorPivot`, `DoorLeft`/`DoorRight`, `PulseRingLED`, `ChargeNeedle`).
- **«Слухач» (`Assets/Models/Creatures/BlindStalker.fbx`):** **24 492 tris**, **57-костный скелет** (56 deform + `Root`), **0 неназначенных вершин**, максимум **4 веса на вершину**, аналитический IK для дигитиградных ног и **13 анимаций @ 30fps**:
  - `Listen_Triangulate` (2,20 с, прислушивание)
  - `Track_Low` (1,40 с, поиск на ходу)
  - `Idle_Listen` (3.00 с, цикл)
  - `Walk_Stalk` (1.60 с, цикл)
  - `Run_Chase` (0.80 с, цикл)
  - `Attack_Lunge` (1.20 с)
  - `Scream_Alert` (1.60 с)
  - `Investigate_Sniff` (2.40 с, цикл)
  - `Search_Sweep` (2.00 с, цикл)
  - `Cutscene_PodBreakout` (3.00 с, кат-сцена прорыва капсулы)
  - `Cutscene_CorridorStalk` (2.40 с, цикл, силуэт в коридоре)
  - `Cutscene_KillGrab` (1.60 с, кат-сцена захвата)
  - `Stun_SonarRecoil` (1.40 с, оглушение сонаром в упор)
- **Финальная сборка в Blender:** `Blender/EchoOfFloor_CompleteScene.blend` (178 предметов, включая 18 подвесных светильников, а также указатели и «Слухач» с 13 анимациями) и рендеры в `Renders/`.

---

Скрипт `Blender/build_wayfinding.py` строит указатели по координатам из `Assets/Data/MapLayoutSpec.json`. Запускайте его после изменения карты, до `Blender/assemble_showcase.py`. Координаты ламп общие для Blender и Unity, они хранятся в `Assets/Data/StripLayout.json`. Задайте `EOF_SKIP_PROOFS=1` для пересборки моделей и сцены без витринных рендеров.

## Графика, PBR-текстуры, свет, тени и отражения

В режиме Forward+ источники света распределяются по участкам экрана. Объём света под лампами обрезается по глубине сцены. У стекла и воды отдельные шейдеры, у стекла нет водяной ряби.

- **8 бесшовных PBR-наборов (24 текстуры 512×512 в `Assets/Textures/PBR/`):** `ConcreteWall`, `ConcreteFloor`, `IndustrialMetal`, `RustyPipe`, `AcousticFoam`, `GrateMetal`, `WarningStripe`, `StalkerSkin` (`_BaseMap` sRGB + tangent-space `_BumpMap` + `_MaskMap` `R=Metallic / G=AO / B=Height / A=Smoothness`).
- **Полноценный URP 14 PBR + 8 акустических волн (`SonarURP.shader`):** расчёт `UniversalFragmentPBR` с реальными `Point`/`Spot`-источниками, мягкими тенями (`Soft Shadows`, 2048/1024 shadow maps) и наложением многоволнового сонара с нормальной/детализированной модуляцией.
- **Отражения в реальном времени:** **9 `ReflectionProbe` с `boxProjection = true`** (`Main Spine`, `Containment Bay`, `Anechoic Lab`, `Central Atrium`, `Flooded Tunnel`, `North Decon Corridor`, `Cold Storage`, `West Transit Spine`, `Deep Flooded Sump`) + `GlossyEnvironmentReflection` и спекуляр-блики от динамических источников света в `SonarWaterURP.shader`.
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
   - соберёт `HorrorAudioBank.asset` (17 SFX) и `BlindStalker.controller` (все 13 клипов);
   - расставит карту, коллайдеры, водные триггеры, игрока с ручным сонаром, «Слухача», 5 рубильников, 16 шкафчиков, лифт и реквизит по 205 якорям;
   - подключит `StoryManager` со всеми 16 репликами и разместит 5 диктофонов д-ра Морозовой;
   - создаст 7 акустических `AudioReverbZone` (включая «мёртвую» безэховую камеру);
   - запечёт `NavMesh`, сохранит `Assets/Scenes/Floor01_ResearchWing.unity` и добавит её в `Build Settings`.
5. Нажмите **Play**!

---

## Автоматическая проверка (QA)

Запуск полного набора проверок:
```bash
python3 /home/honey/EchoOfFloor/tools/verify_project.py
```

Скрипт проверяет 22 FBX, 17 звуковых эффектов, 16 реплик, соответствие сцены исходным данным, привязку ламп и стрелки, сохранение постобработки, параметры URP, шейдеры и настройки ввода.

Для проверки в режиме Play после сборки запустите Unity с параметрами `-batchmode -nographics -projectPath "$PWD" -executeMethod EchoOfFloor.Editor.FloorPlayCheck.Run`. Не добавляйте `-quit`, редактор сам завершит процесс. Тест проходит меню, вступление, паузу, импульс сонара и оглушение. Затем он отключает противника, проверяет маршруты и прямую видимость всех пяти рубильников и пяти диктофонов с дистанции взаимодействия, программно включает питание и проверяет все 18 ламп, открытие дверей и переход к победе при пересечении порога лифта.
