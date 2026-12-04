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

## Своя картинка: человек, собака, кто угодно

Пользователь кладёт PNG/JPG/WEBP, а не спрайт-лист:

```powershell
python scripts/add_avatar.py C:\Pictures\my-dog.png --kind dog
python scripts/add_avatar.py photo.jpg --name me --kind person
python scripts/add_avatar.py --list
```

Что происходит:

- файл проверяется (расширение, магические байты, размер), копируется в
  `data/assets/avatars/<имя>/source.<ext>`, рядом пишется `meta.json`
  (тип, хэш, размер, дата);
- агент берёт картинку по имени: `presence.set_avatar("my-dog")`;
- покачивание и отзеркаливание применяются к цельной картинке, так что
  «ходит» любой статичный персонаж.

Ограничение сегодняшнего шага: нет удаления фона и нарезки на кадры — для этого
нужен Pillow/rembg (`pip install pillow`). Это отдельный шаг, картинки он не ломает:
`source.*` остаётся исходником.

## Что уже реализовано и покрыто тестами

- `LinearMotion` — равномерное движение, разворот по направлению, фаза шага,
  покачивание, состояния `idle/walk/talk/sleep`;
- `AgentPresence` — тик, реплики с таймером, подмена аватара;
- `AvatarStore` — импорт, валидация, список, замена;
- `Retriever` — запрос → чанки с оценками.

Тесты: `tests/unit/test_agent_assets.py` (движение, кадры, аватары).
