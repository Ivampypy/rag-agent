"""ChromaDB: persistent-хранилище в ``data/index/chroma``.

Каталог создаётся автоматически, коллекция — тоже. Пакет chromadb ставится
отдельно (``pip install -e ".[vectorstore]"``); импорт ленивый, чтобы остальной
код и тесты работали без него.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Sequence

from .base import SearchHit, VectorRecord, VectorStoreError, sanitize_metadata

_DISTANCES = {"cosine", "l2", "ip"}


class ChromaVectorStore:
    def __init__(
        self,
        path: Path | str,
        collection: str = "rag_documents",
        distance: str = "cosine",
    ) -> None:
        try:
            import chromadb
        except ImportError as exc:  # pragma: no cover - зависит от окружения
            raise VectorStoreError(
                "Не установлен chromadb. Установи: pip install -e '.[vectorstore]'"
            ) from exc

        if distance not in _DISTANCES:
            raise VectorStoreError(
                f"Неизвестная метрика '{distance}'. Доступно: {', '.join(sorted(_DISTANCES))}"
            )

        self.path = Path(path)
        self.path.mkdir(parents=True, exist_ok=True)
        self.collection_name = collection
        self.distance = distance

        try:
            self._client = chromadb.PersistentClient(path=str(self.path))
            self._collection = self._client.get_or_create_collection(
                name=collection,
                metadata={"hnsw:space": distance},
            )
        except Exception as exc:  # noqa: BLE001
            raise VectorStoreError(f"Не удалось открыть ChromaDB в {self.path}: {exc}") from exc

    def upsert(self, records: Sequence[VectorRecord]) -> int:
        if not records:
            return 0
        try:
            self._collection.upsert(
                ids=[record.id for record in records],
                documents=[record.text for record in records],
                embeddings=[record.vector for record in records],
                metadatas=[sanitize_metadata(record.metadata) for record in records],
            )
        except Exception as exc:  # noqa: BLE001
            raise VectorStoreError(f"Ошибка записи в ChromaDB: {exc}") from exc
        return len(records)

    def query(
        self,
        vector: Sequence[float],
        *,
        top_k: int = 5,
        where: dict[str, Any] | None = None,
    ) -> list[SearchHit]:
        try:
            result = self._collection.query(
                query_embeddings=[list(vector)],
                n_results=top_k,
                where=where or None,
                include=["documents", "metadatas", "distances"],
            )
        except Exception as exc:  # noqa: BLE001
            raise VectorStoreError(f"Ошибка поиска в ChromaDB: {exc}") from exc

        ids = (result.get("ids") or [[]])[0]
        documents = (result.get("documents") or [[]])[0]
        metadatas = (result.get("metadatas") or [[]])[0]
        distances = (result.get("distances") or [[]])[0]

        hits: list[SearchHit] = []
        for position, chunk_id in enumerate(ids):
            distance = float(distances[position]) if position < len(distances) else 1.0
            # Для cosine Chroma возвращает расстояние = 1 - косинус.
            score = 1.0 - distance if self.distance == "cosine" else -distance
            hits.append(
                SearchHit(
                    id=chunk_id,
                    text=documents[position] if position < len(documents) else "",
                    score=score,
                    metadata=dict(metadatas[position] or {})
                    if position < len(metadatas)
                    else {},
                )
            )
        return hits

    def count(self) -> int:
        return int(self._collection.count())

    def reset(self) -> None:
        """Удалить коллекцию и создать заново (полная переиндексация)."""
        try:
            self._client.delete_collection(self.collection_name)
        except Exception:  # noqa: BLE001 - коллекции могло не быть
            pass
        self._collection = self._client.get_or_create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": self.distance},
        )

    def close(self) -> None:
        # PersistentClient не требует явного закрытия.
        return None
