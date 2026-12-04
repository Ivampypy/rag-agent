# Архитектура rag-agent

Локальный RAG-агент: работает **только** с документами пользователя, без выхода в интернет.
Всё состояние лежит на диске в каталоге проекта.

## Где живут данные

| Что | Где | В Git |
|-----|-----|-------|
| Исходные документы пользователя | `data/raw/` | нет (`.gitignore`) |
| Нормализованный текст | `data/processed/documents.jsonl` | нет |
| Векторная БД ChromaDB | `data/index/chroma/` | нет |
| Веса моделей (эмбеддинги, LLM) | `models/` | нет |
| Логи | `logs/` | нет |
| Код, конфиги, тесты | `src/`, `config/`, `tests/`, `scripts/` | да |

Все каталоги закреплены в `config/settings.toml` (секция `[paths]`) и доступны
из кода как `settings.paths.raw`, `settings.paths.chroma` и т.д.

## Путь документа

```
data/raw/  ──►  ingestion (парсеры)  ──►  data/processed/documents.jsonl
                                              │
                                              ▼
                                          chunking
                                              │
                                              ▼
                                     embeddings (локальная модель)
                                              │
                                              ▼
                                 ChromaDB — data/index/chroma/
                                              │
                                              ▼
                                    retrieval + LLM (ответ)
```

### 1. Ingestion — `src/rag_agent/ingestion/`

- `parsers/` — по одному модулю на формат; реестр `PARSERS` в `parsers/__init__.py`
  сопоставляет расширение и функцию.
- Поддержаны без сторонних библиотек: `txt`, `md`, `rst`, `csv`, `json`, `jsonl`, `html`, `xml`.
- Требуют установки (`pip install -e ".[parsers]"`): `pdf` (pypdf), `docx` (python-docx),
  `xlsx` (openpyxl), `pptx` (python-pptx). Если библиотеки нет — бросается
  `MissingDependencyError` с подсказкой, остальные файлы продолжают обрабатываться.
- `loader.py` обходит `data/raw` рекурсивно, нормализует текст (`utils/text.py`),
  считает `doc_id` (sha256 от относительного пути) и `content_sha256` (от текста),
  складывает результат в `data/processed/documents.jsonl`.

**Ограничение:** PDF/сканы без текстового слоя пока не поддерживаются — нужен OCR
(отдельный шаг, появится позже).

### 2. Chunking — `src/rag_agent/chunking/`

Режет нормализованный текст на чанки. Параметры уже в конфиге: `[chunking]`
(`chunk_size`, `chunk_overlap`, `separators`). Чанки существуют в памяти —
на диск в виде отдельных файлов не пишутся, сразу идут в индекс.

### 3. Векторная БД — ChromaDB

- Хранилище: `data/index/chroma/` (`settings.paths.chroma`), persistent-режим
  (`chromadb.PersistentClient(path=...)`).
- Одна коллекция на корпус, имя задаётся позже (`documents` по умолчанию).
- `chunk_id` = `f"{doc_id}:{chunk_index}"` — детерминированный, поэтому
  повторная индексация обновляет документ, а не плодит дубликаты.
- Каталог создаётся автоматически при первом обращении; в Git не попадает.

Почему отдельно от `data/raw`: исходники неизменяемы и их можно переиндексировать
с нуля (`rm -rf data/index/chroma`), а индекс — производное состояние, его дешевле
пересобрать, чем версионировать.

## Конфигурация

Единственный источник настроек — `config/settings.toml`. Код читает его через
`rag_agent.config.load_settings()`; относительные пути разрешаются от корня
репозитория (там, где `.git` и `config/`), абсолютные — остаются как есть.

## Запуск разбора документов

```powershell
python scripts/parse_documents.py                     # data/raw -> data/processed/documents.jsonl
python scripts/parse_documents.py --raw D:/Docs       # другой источник
python scripts/parse_documents.py --limit 10          # только первые 10 файлов
```

## Тесты

```powershell
python -m unittest discover -s tests -t .
```
