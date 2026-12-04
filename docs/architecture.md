# Архитектура rag-agent

Локальный RAG-агент: работает **только** с документами пользователя, без выхода в интернет.
Всё состояние лежит на диске в каталоге проекта. Модели — локальные (Ollama).

Обоснование выбора моделей — в [decisions.md](decisions.md).
Где живёт движение персонажа и как подключить видео — в [agent-interface.md](agent-interface.md).

## Где живут данные

| Что | Где | В Git |
|-----|-----|-------|
| Исходные документы пользователя | `data/raw/` | нет (`.gitignore`) |
| Нормализованный текст | `data/processed/documents.jsonl` | нет |
| Векторная БД ChromaDB | `data/index/chroma/` | нет |
| Аватары пользователя | `data/assets/avatars/<имя>/` | нет |
| Веса моделей (эмбеддинги, LLM) | `models/` | нет |
| Логи | `logs/` | нет |
| Код, конфиги, тесты, доки | `src/`, `config/`, `tests/`, `scripts/`, `docs/` | да |

Все каталоги закреплены в `config/settings.toml` (секции `[paths]`, `[assets]`)
и доступны из кода как `settings.paths.chroma`, `settings.paths.avatars` и т.д.

## Путь документа

```
data/raw/  ──►  ingestion (парсеры)  ──►  data/processed/documents.jsonl
                                              │
                                              ▼
                                    chunking (chunk_size/overlap)
                                              │
                                              ▼
                              embeddings (bge-m3 через локальный Ollama)
                                              │
                                              ▼
                                 ChromaDB — data/index/chroma/
                                              │
                                              ▼
                            Retriever ──► LLM (GigaChat 4) ──► ответ
                                              │
                                              ▼
                                     AgentPresence (персонаж на экране)
```

### 1. Ingestion — `src/rag_agent/ingestion/`

- `parsers/` — по модулю на формат, реестр `PARSERS` (расширение → парсер).
- Без зависимостей: `txt`, `md`, `rst`, `csv`, `json`, `jsonl`, `html`, `xml`.
- С зависимостями (`pip install -e ".[parsers]"`): `pdf`, `docx`, `xlsx`, `pptx`.
- `loader.py` обходит `data/raw`, нормализует текст, считает `doc_id`
  (sha256 относительного пути) и `content_sha256` (sha256 текста).

### 2. Chunking — `src/rag_agent/chunking/`

- `TextSplitter` режет по иерархии разделителей (`\n\n` → `\n` → `. ` → пробел),
  склеивает мелкие куски, добавляет перекрытие `chunk_overlap`.
- Каждый чанк — подстрока исходника: `text[start_char:end_char]`, смещения сохраняются.
- `chunk_id = doc_id:index`, детерминированный — повторная индексация обновляет,
  а не дублирует.

### 3. Embeddings — `src/rag_agent/embeddings/`

- `provider = "ollama"` → `bge-m3` (1024 измерения), локальный HTTP на 127.0.0.1;
- `provider = "sentence-transformers"` → FRIDA или любая модель из кэша HF;
- `provider = "hash"` → детерминированный оффлайн-эмбеддер только для тестов.

### 4. Векторная БД — `src/rag_agent/vectorstore/`

- `provider = "chroma"` → `chromadb.PersistentClient(path=data/index/chroma)`,
  коллекция `rag_documents`, метрика — косинус;
- `provider = "memory"` → in-memory реализация для тестов и сухого прогона;
- метаданные чанка санитизируются (Chroma принимает только скаляры).

### 5. Поиск и ответ — `src/rag_agent/indexing/`, `src/rag_agent/llm/`, `src/rag_agent/rag.py`

- `Retriever.search(query, top_k)` — вектор запроса → ближайшие чанки с оценками;
- `LLMClient.chat(messages)` — локальная модель: GigaChat 4 через `llama-server`
  (протокол OpenAI) или Ollama для лёгкого профиля. Никакой сети наружу;
- `RagAgent.answer(question)` — связка: найти фрагменты → собрать промпт
  (`prompts/rag.py`) → вызвать модель → вернуть `Answer(text, sources)`.
  Если ничего не найдено, модель **не вызывается** — вместо выдумок сразу
  «В документах этого нет».

### 6. Персонаж — `src/rag_agent/agent/`, `src/rag_agent/assets/`

- `LinearMotion` — движение по экрану, фаза шага, покачивание, разворот;
- `Renderer`/`RenderFrame` — контракт отрисовки (реализация появится после видео);
- `AgentPresence` — связка «идти + говорить», тик на кадр;
- `AvatarStore` — своя картинка пользователя (человек, собака, что угодно).

## Запуск

```powershell
# 0. проверить, что готово
python scripts/check_env.py

# 1. разобрать документы
python scripts/parse_documents.py

# 2. собрать индекс (нужны chromadb и bge-m3)
python scripts/build_index.py
python scripts/build_index.py --rebuild     # полная пересборка

# 3. спросить
python scripts/ask.py "о чём мои документы?"
python scripts/ask.py "..." --config config/settings.ollama.toml   # лёгкий профиль

# 4. поднять GigaChat 4 (после скачивания GGUF и сборки llama.cpp)
.\scripts\serve_llm.ps1 -Context 2048 -GpuLayers 20

# 5. добавить свой аватар
python scripts/add_avatar.py C:\Pictures\my-dog.png --kind dog
```

## Тесты

```powershell
python -m unittest discover -s tests -t .
```

53 теста, сети и GPU не требуют: эмбеддинги — `hash`, хранилище — `memory`.
