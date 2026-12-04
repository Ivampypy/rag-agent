# rag-agent

Локальный RAG-агент: отвечает по **вашим** документам, работает **офлайн**,
не отправляет данные в интернет. Персонаж на экране, свои аватары
(человек, собака, что угодно), векторный поиск в ChromaDB.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/)

## Что умеет

- **Парсит** `txt`, `md`, `rst`, `csv`, `json`, `jsonl`, `html`, `xml` без зависимостей;
  `pdf`, `docx`, `xlsx`, `pptx` — с опциональными пакетами.
- **Режет** текст на чанки с перекрытием, не разрывая слова и абзацы.
- **Индексирует** в ChromaDB (`data/index/chroma`), инкрементально:
  `chunk_id = doc_id:index`, повторный прогон обновляет, а не дублирует.
- **Отвечает** локальной моделью, строго по найденным фрагментам, со ссылками
  на источники.
- **Ходит по экрану**: движение, разворот, покачивание, реплики
  (отрисовка подключается отдельно — см. `docs/agent-interface.md`).
- **Принимает вашу картинку** как аватара персонажа.

Всё состояние — на диске, в каталоге проекта. Сеть нужна только для
первоначального скачивания пакетов и моделей.

## Быстро посмотреть в действии

Ничего доустанавливать не нужно — всё работает на том, что уже есть.

```bash
python scripts/run_dog.py            # окно с псом поверх всех окон
python scripts/run_dog.py --scenario # автопрогон: сон -> пробуждение -> ходьба -> лапа
python scripts/run_dog.py --selftest # проверка без интерактива (2 секунды и выход)
python scripts/demo_offline.py       # RAG-пайплайн без ChromaDB и без bge-m3
```

В окне с псом: **левый клик** — окно команд, **правый клик** — меню
(разбудить / усыпить / пойти к файлу / исправить файл / выход).

Команды в окне:

```
проснись
спи
найди файл notes.md
исправь файл notes.md
сколько стоит ноутбук        # вопрос к документам
```

`demo_offline.py` показывает весь путь документа: парсинг → чанки → эмбеддинги →
поиск → ответ локальной модели. Вместо ChromaDB используется память,
вместо bge-m3 — hash-эмбеддинги, поэтому качество поиска скромнее, но
запускается где угодно и без сети.

## Требования

| Компонент | Зачем | Обязателен |
|---|---|---|
| Python 3.11+ | всё | да |
| [Ollama](https://ollama.com) | локальные модели (чат + эмбеддинги) | да |
| `chromadb` | векторное хранилище | да |
| `llama.cpp` + GigaChat 4 | если нужна именно GigaChat 4 | нет |
| `pypdf`, `python-docx`, `openpyxl`, `python-pptx` | PDF и офисные форматы | нет |

Память: хватает 8 ГБ VRAM для Qwen2.5-7B и bge-m3.
GigaChat 4 37B требует ~24 ГБ RAM+VRAM, 708B — серверного железа.

## Быстрый старт

```bash
git clone https://github.com/Ivampypy/rag-agent.git
cd rag-agent

python -m pip install -e ".[parsers,vectorstore]"
ollama pull qwen2.5:7b
ollama pull bge-m3
```

Скопируйте свои документы в `data/raw/`, затем:

```bash
python scripts/parse_documents.py     # data/raw -> data/processed/documents.jsonl
python scripts/build_index.py         # чанки -> эмбеддинги -> ChromaDB
python scripts/ask.py "о чём мои документы?"
```

Проверить, что всё на месте:

```bash
python scripts/check_env.py
```

### Свой аватар персонажа

```bash
python scripts/add_avatar.py ~/Pictures/my-dog.png --kind dog
python scripts/add_avatar.py photo.jpg --name me --kind person
python scripts/add_avatar.py --list
```

### Своя фотография для анимации

Снимок пользователя (человек, собака, кто угодно) хранится отдельно от аватара —
из него будет строиться анимация:

```bash
python scripts/add_photo.py ~/Pictures/me.jpg --kind person
python scripts/add_photo.py --list
```

Раскладка: `data/assets/photos/<id>/original.*` + `photo.json` +
`previews/` + `frames/` + `cache/`. Каталоги под кадры создаются сразу,
движку анимации останется только заполнить их. Подробности —
[docs/agent-interface.md](docs/agent-interface.md).

### GigaChat 4 вместо модели по умолчанию

```bash
# профиль 708B (MIT, для коммерции) или 37B (личный, некоммерческий)
python scripts/ask.py "вопрос" --config config/settings.gigachat4-708b.toml
```

Перед запуском нужно скачать GGUF и собрать `llama-server`;
`scripts/serve_llm.ps1` печатает точные команды, если чего-то не хватает.
Подробности и лицензии — [docs/licensing.md](docs/licensing.md).

## Команды

| Команда | Что делает |
|---|---|
| `python scripts/check_env.py` | диагностика окружения |
| `python scripts/parse_documents.py` | разбор документов (`--raw`, `--out`, `--limit`) |
| `python scripts/build_index.py` | сборка индекса (`--rebuild`, `--limit`, `--batch-size`) |
| `python scripts/ask.py "..."` | вопрос по документам (`--top-k`, `--sources`, `--config`) |
| `python scripts/add_avatar.py` | добавить/показать аватары |
| `python scripts/add_photo.py` | добавить фотографию для анимации (`--kind`, `--list`, `--show`) |
| `python scripts/serve_llm.ps1` | поднять llama-server для GigaChat 4 |
| `python scripts/run_dog.py` | живое окно с псом (`--scenario`, `--selftest`) |
| `python scripts/demo_offline.py` | демо RAG без ChromaDB (`--no-llm` — только поиск) |
| `python -m unittest discover -s tests -t .` | тесты (71 шт., без сети и GPU) |

## Структура

```
config/       конфиги и профили моделей
data/         raw -> processed -> index/chroma (+ assets/avatars)
docs/         архитектура, решения, интерфейс персонажа, лицензии
models/       локальные веса (.gguf и т.п.), в Git не попадают
scripts/      CLI-утилиты
src/rag_agent/
  ingestion/  парсеры документов
  chunking/   нарезка на чанки
  embeddings/ локальные эмбеддинги
  vectorstore/ ChromaDB / memory
  indexing/   сборка индекса и поиск
  llm/        клиенты моделей (Ollama, OpenAI-совместимые)
  prompts/    промпты RAG
  agent/      движение и отрисовка персонажа
  assets/     пользовательские аватары
tests/        юнит-тесты
```

Подробнее: [docs/architecture.md](docs/architecture.md) ·
[docs/decisions.md](docs/decisions.md) ·
[docs/agent-interface.md](docs/agent-interface.md)

## Лицензия

Код — **MIT** ([LICENSE](LICENSE)). Модели — по своим лицензиям, см.
[docs/licensing.md](docs/licensing.md): по умолчанию Qwen2.5-7B (Apache 2.0),
коммерчески чистая. GigaChat 4 37B — только личное некоммерческое использование.

## Приватность

Никакой телеметрии и внешних API. Документы, индексы и логи остаются на машине
и исключены из Git через `.gitignore`.
