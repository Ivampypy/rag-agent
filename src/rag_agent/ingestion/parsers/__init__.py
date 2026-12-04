"""Р РµРµСЃС‚СЂ РїР°СЂСЃРµСЂРѕРІ: СЂР°СЃС€РёСЂРµРЅРёРµ С„Р°Р№Р»Р° -> С„СѓРЅРєС†РёСЏ СЂР°Р·Р±РѕСЂР°."""

from __future__ import annotations

from pathlib import Path

from ...config import IngestionSettings
from ...utils.text import clean_text
from .base import (
    MissingDependencyError,
    ParseError,
    Parser,
    UnsupportedFormatError,
)
from .docx_parser import parse_docx
from .html_parser import parse_html
from .pdf_parser import parse_pdf
from .pptx_parser import parse_pptx
from .text_parser import (
    parse_csv,
    parse_json,
    parse_jsonl,
    parse_plain,
)
from .xlsx_parser import parse_xlsx

#: Р•РґРёРЅСЃС‚РІРµРЅРЅРѕРµ РјРµСЃС‚Рѕ, РіРґРµ РѕРїРёСЃР°РЅРѕ СЃРѕРѕС‚РІРµС‚СЃС‚РІРёРµ В«СЂР°СЃС€РёСЂРµРЅРёРµ -> РїР°СЂСЃРµСЂВ».
PARSERS: dict[str, Parser] = {
    ".txt": parse_plain,
    ".text": parse_plain,
    ".md": parse_plain,
    ".markdown": parse_plain,
    ".rst": parse_plain,
    ".csv": parse_csv,
    ".json": parse_json,
    ".jsonl": parse_jsonl,
    ".html": parse_html,
    ".htm": parse_html,
    ".xml": parse_html,
    ".pdf": parse_pdf,
    ".docx": parse_docx,
    ".xlsx": parse_xlsx,
    ".pptx": parse_pptx,
}


def parser_for(path: Path | str) -> Parser | None:
    """РџР°СЂСЃРµСЂ РґР»СЏ С„Р°Р№Р»Р° РёР»Рё ``None``, РµСЃР»Рё С„РѕСЂРјР°С‚ РЅРµ РїРѕРґРґРµСЂР¶Р°РЅ."""
    return PARSERS.get(Path(path).suffix.lower())


def parse_file(path: Path | str, settings: IngestionSettings) -> str:
    """Р Р°Р·РѕР±СЂР°С‚СЊ С„Р°Р№Р» Рё РІРµСЂРЅСѓС‚СЊ РЅРѕСЂРјР°Р»РёР·РѕРІР°РЅРЅС‹Р№ С‚РµРєСЃС‚.

    :raises UnsupportedFormatError: СЂР°СЃС€РёСЂРµРЅРёСЏ РЅРµС‚ РІ СЂРµРµСЃС‚СЂРµ.
    :raises MissingDependencyError: РЅРµ СѓСЃС‚Р°РЅРѕРІР»РµРЅР° Р±РёР±Р»РёРѕС‚РµРєР° РїРѕРґ С„РѕСЂРјР°С‚.
    :raises ParseError: С„Р°Р№Р» РїРѕРІСЂРµР¶РґС‘РЅ РёР»Рё РїСѓСЃС‚.
    """
    target = Path(path)
    parser = parser_for(target)
    if parser is None:
        supported = ", ".join(sorted(PARSERS))
        raise UnsupportedFormatError(
            f"{target.name}: С„РѕСЂРјР°С‚ {target.suffix or '<Р±РµР· СЂР°СЃС€РёСЂРµРЅРёСЏ>'} РЅРµ РїРѕРґРґРµСЂР¶Р°РЅ. "
            f"Р”РѕСЃС‚СѓРїРЅС‹Рµ: {supported}"
        )
    return clean_text(parser(target, settings))


__all__ = [
    "PARSERS",
    "MissingDependencyError",
    "ParseError",
    "Parser",
    "UnsupportedFormatError",
    "parse_file",
    "parser_for",
]
