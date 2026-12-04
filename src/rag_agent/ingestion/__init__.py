"""Разбор документов пользователя: raw -> нормализованный текст."""

from __future__ import annotations

from .loader import DocumentLoader, ParsedDocument
from .parsers import PARSERS, parse_file, parser_for

__all__ = ["PARSERS", "DocumentLoader", "ParsedDocument", "parse_file", "parser_for"]
