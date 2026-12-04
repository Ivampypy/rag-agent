"""Сборка векторного индекса: чанки -> эмбеддинги -> ChromaDB."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence

from ..chunking import Chunk, chunk_documents
from ..config import Settings
from ..embeddings import Embedder, build_embedder
from ..vectorstore import VectorRecord, VectorStore, build_vector_store

ProgressCallback = Callable[[str], None]


class IndexingError(RuntimeError):
    """Индекс собрать не удалось."""


@dataclass(frozen=True, slots=True)
class IndexStats:
    documents: int
    chunks: int
    vectors: int
    seconds: float
    collection: str
    store: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "documents": self.documents,
            "chunks": self.chunks,
            "vectors": self.vectors,
            "seconds": round(self.seconds, 3),
            "collection": self.collection,
            "store": self.store,
        }


def load_processed_documents(path: Path | str) -> list[dict[str, Any]]:
    """Прочитать ``documents.jsonl``, который оставил ingestion."""
    source = Path(path)
    if not source.exists():
        raise IndexingError(
            f"Нет файла {source}. Сначала разбери документы: python scripts/parse_documents.py"
        )

    documents: list[dict[str, Any]] = []
    with source.open("r", encoding="utf-8") as handle:
        for number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                documents.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise IndexingError(f"{source}: битая строка {number} ({exc.msg})") from exc
    return documents


class IndexBuilder:
    """Оркестратор: документы -> чанки -> векторы -> хранилище."""

    def __init__(
        self,
        settings: Settings,
        *,
        embedder: Embedder | None = None,
        store: VectorStore | None = None,
        progress: ProgressCallback | None = None,
    ) -> None:
        self.settings = settings
        self._embedder = embedder
        self._store = store
        self._progress = progress

    # ------------------------------------------------------------- ресурсы
    @property
    def embedder(self) -> Embedder:
        if self._embedder is None:
            self._embedder = build_embedder(self.settings.embeddings)
        return self._embedder

    @property
    def store(self) -> VectorStore:
        if self._store is None:
            self._store = build_vector_store(
                self.settings.vectorstore,
                self.settings.paths.chroma,
            )
        return self._store

    def _report(self, message: str) -> None:
        if self._progress is not None:
            self._progress(message)

    # -------------------------------------------------------------- сборка
    def build(
        self,
        documents: Sequence[Mapping[str, Any]] | None = None,
        *,
        rebuild: bool = False,
        limit: int | None = None,
        batch_size: int | None = None,
    ) -> IndexStats:
        started = time.perf_counter()
        payload = list(documents) if documents is not None else load_processed_documents(
            self.settings.paths.parsed_output
        )
        if limit is not None:
            payload = payload[:limit]
        if not payload:
            raise IndexingError("Нет документов для индексации: data/processed/documents.jsonl пуст")

        self._report(f"документов: {len(payload)}")
        chunks = chunk_documents(payload, self.settings.chunking)
        if not chunks:
            raise IndexingError("Чанки не получились: во всех документах пустой текст")

        batch = batch_size or self.settings.embeddings.batch_size
        if batch <= 0:
            raise IndexingError("batch_size должен быть больше нуля")
        self._report(f"чанков: {len(chunks)}, размер батча: {batch}")

        if rebuild:
            self._report("очищаю коллекцию перед пересборкой")
            self.store.reset()

        vectors = 0
        for offset in range(0, len(chunks), batch):
            portion = chunks[offset : offset + batch]
            records = self._embed_chunks(portion)
            vectors += self.store.upsert(records)
            self._report(f"записано {vectors}/{len(chunks)}")

        elapsed = time.perf_counter() - started
        return IndexStats(
            documents=len(payload),
            chunks=len(chunks),
            vectors=vectors,
            seconds=elapsed,
            collection=self.settings.vectorstore.collection,
            store=str(self.settings.paths.chroma),
        )

    def _embed_chunks(self, chunks: Sequence[Chunk]) -> list[VectorRecord]:
        vectors = self.embedder.embed([chunk.text for chunk in chunks])
        if len(vectors) != len(chunks):
            raise IndexingError(
                f"Модель вернула {len(vectors)} векторов на {len(chunks)} чанков"
            )

        records: list[VectorRecord] = []
        for chunk, vector in zip(chunks, vectors):
            metadata = dict(chunk.metadata)
            metadata.update(
                {
                    "chunk_id": chunk.chunk_id,
                    "doc_id": chunk.doc_id,
                    "chunk_index": chunk.index,
                }
            )
            records.append(
                VectorRecord(
                    id=chunk.chunk_id,
                    text=chunk.text,
                    vector=list(vector),
                    metadata=metadata,
                )
            )
        return records

    def close(self) -> None:
        if self._store is not None:
            self._store.close()


__all__ = ["IndexBuilder", "IndexStats", "IndexingError", "load_processed_documents"]
