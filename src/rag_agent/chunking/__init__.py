"""Нарезка документов на чанки."""

from __future__ import annotations

from .splitter import Chunk, TextSplitter, chunk_document, chunk_documents

__all__ = ["Chunk", "TextSplitter", "chunk_document", "chunk_documents"]
