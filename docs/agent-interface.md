# Интерфейс агента: где живёт LLM и как персонаж ходит

Документ отвечает на два вопроса: **где код, который общается с моделью**, и
**где логика движения по экрану** — чтобы, когда появится видео с анимацией,
подключить его в одном месте, а не переписывать проект.

## Карта слоёв

```
src/rag_agent/
├── llm/                # ОТВЕТЫ: клиент локальной модели (Ollama)
│   ├── base.py         # LLMClient: chat(messages) -> str
│   └── ollama_client.py
├── indexing/           # ПОИСК: чанки -> векторы -> Chroma, Retriever
├── agent/              # ПОВЕДЕНИЕ: как персонаж двигается и что говорит
│   ├── state.py        # AgentState, Point, Pose
│   ├── motion.py       # MotionController, LinearMotion — «как ходит»
│   ├── renderer.py     # Renderer, RenderFrame — «как рисуется»
│   └── presence.py     # AgentPresence — связка движения и отрисовки
└── assets/             # ВНЕШНОСТЬ: пользовательские картинки
    └── avatar.py       # AvatarStore: импорт PNG/JPG/WEBP, meta.json
```

Ключевая идея: **движение — чистая математика, отрисовка — отдельный протокол**.
`LinearMotion` не знает ни про Qt, ни про окна; `Renderer` не знает ни про RAG,
ни про модели. Видео с движением подключается реализацией `Renderer` и, если
нужно, заменой `MotionController`.

## Как это выглядит в коде

```python
from rag_agent.config import get_settings
from rag_agent.agent import AgentPresence
from rag_agent.indexing import Retriever
from rag_agent.llm import build_llm

settings = get_settings()
presence = AgentPresence(settings)          # движение + отрисовка
retriever = Retriever(settings)             # поиск по документам
llm = build_llm(settings.llm)               # локальная модель

presence.move_to(640, 720)                  # пошёл к центру экрана
presence.say("Сейчас найду в твоих документах…")

chunks = retriever.search("сколько стоит ноутбук", top_k=5)
answer = llm.chat([
    {"role": "system", "content": "Отвечай только по фрагментам документов."},
    {"role": "user", "content": f"Контекст:\n{chunks}\nВопрос: сколько стоит ноутбук?"},
])
presence.say(answer)
```

Цикл кадров (его будет дёргать UI):

```python
frame = presence.tick(1 / 30)   # dt в секундах
# frame.pose.position, frame.pose.state, frame.bob, frame.bubble
```

## Что описывает кадр

`RenderFrame` — всё, что нужно отрисовщику:

| Поле | Смысл |
|---|---|
| `avatar` | имя набора в `data/assets/avatars` |
| `image` | путь к картинке (`None`, если аватара нет) |
| `pose.position` | координаты на экране, пиксели |
| `pose.facing` | `+1` вправо, `-1` влево (отзеркалить спрайт) |
| `pose.state` | `idle` / `walk` / `talk` / `think` / `sleep` |
| `pose.frame` | индекс кадра анимации (0–3 для ходьбы) |
| `pose.bob` | вертикальное покачивание, px (шаг ±3, дыхание ±1.5) |
| `bubble` | текст реплики над головой |

## Куда встроится видео с движением

Когда пришлёшь видео, нужно будет решить три вещи — и все три уже изолированы:

1. **Чем рисуем.** Подменить `HeadlessRenderer` на реальный: PySide6-окно с
   прозрачным фоном и `WindowStaysOnTopHint`, либо QML-оверлей, либо Electron.
   Контракт не меняется: `draw(frame)`.
2. **Нарезка видео на кадры.** Видео → спрайт-лист (PNG-последовательность или
   атлас). Имя кадра и фаза уже есть в `pose.frame`/`pose.phase`; маппинг
   «фаза → файл» задаётся в реализации отрисовщика.
3. **Поведение.** Если движение в видео сложнее «дойти до точки» (прыжки, эмоции,
   реакции на курсор), добавляется новый `MotionController` с тем же интерфейсом:
   `move_to`, `stop`, `set_state`, `update(dt)`, `pose`.

## Сценарий работы пса

Поведение собрано в `src/rag_agent/agent/desktop.py` — класс `DesktopAgent`.
Он не знает про Qt: двигает персонажа через `AgentPresence` и отдаёт кадры
отрисовщику, а всё «экранное» приходит снаружи.

| Что происходит | Метод | Анимация |
|---|---|---|
| Спит, пока не позовут | `sleep()` | `sleep` (цикл) |
| Даёшь команду — просыпается | `wake()` | `wake` (один раз) → `idle` |
| «Найди файл X» — идёт к файлу | `go_to_file(ref)` | `walk`, по прибытии `paw` |
| «Исправь файл X» — ходит вдоль файла | `edit_file(ref, steps=3)` | `walk` + `paw` на каждой остановке |
| Клик по псу — окно с командой | `click(point)` | `wake` при необходимости |

Команды разбирает `agent/commands.py`:

| Фраза | Intent | Что делает |
|---|---|---|
| «проснись», «вставай», «wake up» | `WAKE` | проигрывает пробуждение |
| «спи», «усни», «отдыхай» | `SLEEP` | ложится спать |
| «найди файл отчёт.docx», «invoice.pdf» | `FIND_FILE` | идёт к файлу, поднимает лапу |
| «исправь файл notes.md», «правь notes.md» | `EDIT_FILE` | ходит вдоль файла, лапа на каждом шаге |
| всё остальное | `ASK` | вопрос к RAG (`RagAgent.answer`) |

Полный цикл в коде:

```python
from rag_agent.agent import AgentPresence, DesktopAgent, SimpleFileLocator

presence = AgentPresence(settings)
presence.load_motions()                      # sleep / walk / paw / wake

agent = DesktopAgent(
    presence,
    locator=SimpleFileLocator(root, {"отчёт.md": (700, 300)}),  # от GUI
    ask=lambda q: rag.answer(q).text,                          # RAG
)

agent.sleep()
agent.tick(1 / 30)            # кадр: sleep
agent.run_command("проснись") # wake (один раз) → idle
agent.run_command("найди файл отчёт.md")   # walk → paw
agent.run_command("исправь файл отчёт.md") # walk вдоль файла + paw
agent.click((500, 400))       # окно команд → разбор → действие
```

Кадр приходит в отрисовщик:

```python
frame = agent.tick(1 / 30)
frame.pose.state      # idle / walk / talk / sleep / wake / paw
frame.pose.position   # координаты на экране
frame.pose.facing     # +1 вправо, -1 влево
frame.frames          # какие кадры играет
frame.frame_index     # какой именно кадр рисовать
frame.bubble          # реплика над головой
```

Два места подключаются из GUI и пока не реализованы:

1. **`FileLocator`** — где иконка файла на экране (`locate(query) -> FileRef`).
   Пока есть `SimpleFileLocator` для тестов и сценариев.
2. **`CommandWindow`** — само окно ввода. Пока `HeadlessCommandWindow`
   с заранее заданными ответами; настоящий диалог появится вместе с окном Qt.

## Своя картинка: человек, собака, кто угодно

Есть два разных хранилища — не путать:

| Хранилище | Что это | Где |
|---|---|---|
| **аватар** | готовая картинка персонажа, показывается как есть | `data/assets/avatars/<id>/` |
| **фотография** | снимок пользователя, из которого делается анимация | `data/assets/photos/<id>/` |
| **набор движения** | видео или кадры движения (walk, idle, ...) | `data/assets/motion/<id>/` |

### Фотография пользователя (для «оживления»)

```powershell
python scripts/add_photo.py C:\Pictures\me.jpg --kind person
python scripts/add_photo.py dog.png --kind dog --name rex
python scripts/add_photo.py --list
python scripts/add_photo.py --show rex
python scripts/add_photo.py --remove rex
```

Раскладка на диске:

```
data/assets/photos/<photo_id>/
├── original.png     # нетронутый исходник, не перезаписывается
├── photo.json       # метаданные + блок animation
├── previews/        # будущие производные: кроп, квадрат, прозрачный фон
├── frames/          # кадры анимации (пусто, пока нет движка)
└── cache/           # кэш рендера, можно удалять
```

`photo.json`:

```json
{
  "schema_version": 1,
  "photo_id": "me",
  "kind": "person",
  "format": "jpeg",
  "width": 1920,
  "height": 1080,
  "size_bytes": 843213,
  "sha256": "…",
  "animation": { "status": "pending", "engine": null, "frame_count": 0, "fps": null, "updated_at": null }
}
```

Каталоги `previews/`, `frames/`, `cache/` создаются сразу при импорте:
движку анимации не придётся проверять их существование.

### Анимация движения (наборы)

Куда класть исходники:

```
data/assets/motion/_inbox/      <- видеофайлы (.mp4/.webm/.mov/.gif/.avi/.mkv)
                                <- и/или папки с кадрами (.png/.webp/.jpg)
```

Забрать всё из inbox:

```powershell
python scripts/add_motion.py --where           # показать папку
python scripts/add_motion.py --import-inbox    # перенести всё в наборы
python scripts/add_motion.py --list
```

Один источник можно импортировать напрямую, из любого места на диске:

```powershell
python scripts/add_motion.py C:\Users\user\Videos\walk.mp4 --name walk --states walk
python scripts/add_motion.py .\inbox\idle_frames --name idle --fps 12 --states idle
python scripts/add_motion.py --remove walk
```

Раскладка набора:

```
data/assets/motion/<clip_id>/
├── source.mp4      # если загружали видео
├── frames/         # если загружали папку кадров (frame_0000.png, ...)
└── motion.json     # fps, frame_count, width, height, loop, states, sha256
```

`states` — к какому состоянию персонажа относится набор: `idle`, `walk`,
`talk`, `think`, `sleep`. Один набор может закрывать несколько состояний.

**GIF разбирается без внешних библиотек.** При импорте `assets/gif.py`
декодирует кадры (LZW, прозрачность, disposal) и раскладывает их в
`frames/frame_0000.png`, а `assets/png.py` пишет PNG. Поэтому отрисовщику
не нужен ни Pillow, ни ffmpeg — только пути к PNG. Задержки кадров дают
реальный fps (у `wake` он 13, у остальных 20).

### Библиотека движений: состояние -> кадры

```python
presence = AgentPresence(settings)
library = presence.load_motions()     # читает data/assets/motion
frame = presence.tick(1 / 30)
frame.frames, frame.frame_index       # какие кадры и какой рисовать
```

`MotionLibrary` раскладывает наборы по состояниям, `frame_at(frames, phase)`
выбирает кадр по фазе. Приоритет источников кадров в тике:

1. набор движения для текущего состояния (`walk`, `sleep`, `talk`, ...);
2. кадры анимации фотографии (если движок их сгенерировал);
3. статичная картинка (`image`).

Текущая привязка наборов из `_inbox`:

| Состояние | Набор | Кадров | fps |
|---|---|---|---|
| `idle` | `wake` | 36 | 13 |
| `walk` | `walk` | 24 | 20 |
| `talk` | `paw` | 44 | 20 |
| `sleep` | `sleep` | 48 | 20 |

Проверки при импорте: контейнер по первым байтам (`ftyp` у MP4/MOV,
`1A45DFA3` у WebM, `GIF8` у GIF), лимит 500 МБ, у папки кадров — одинаковая
ширина и высота у всех кадров, порядок — по имени файла.

### Контракт для движка анимации фотографии

Движок (появится по видео) делает три вещи:

1. читает `original.*` — единственный источник правды;
2. пишет кадры в `frames/` (PNG/WebP, порядок — по имени файла);
3. вызывает `PhotoStore.set_animation(id, status="ready", engine="...", frame_count=N, fps=24)`,
   чтобы состояние попало в `photo.json`.

Дальше персонаж подхватывает кадры:

```python
presence = AgentPresence(settings)
presence.set_photo("me")          # персонаж = фотография пользователя
presence.tick(1 / 30)             # кадр: image=original, frames=()
# ... движок сгенерировал кадры ...
presence.reload_frames()          # кадры подхвачены
frame = presence.tick(1 / 30)     # frame.frames = (frame_000.png, ...)
```

`RenderFrame.frames` — кортеж путей. Пусто → отрисовщик берёт `image`.
Заполнено → рисуется кадр по `pose.phase`/`pose.frame`, `image` остаётся
запасным вариантом.

### Определение размеров без Pillow

`assets/imageinfo.py` читает заголовки PNG (IHDR), JPEG (SOF-маркеры) и
WebP (VP8/VP8L/VP8X) вручную. Это даёт размеры кадра и защиту от
переименованных файлов: «.png», внутри которого JPEG, не пройдёт.

## Что уже реализовано и покрыто тестами

- `LinearMotion` — равномерное движение, разворот по направлению, фаза шага,
  покачивание, состояния `idle/walk/talk/sleep`;
- `AgentPresence` — тик, реплики с таймером, подмена аватара;
- `AvatarStore` — импорт, валидация, список, замена;
- `Retriever` — запрос → чанки с оценками.

Тесты: `tests/unit/test_agent_assets.py` (движение, кадры, аватары).
