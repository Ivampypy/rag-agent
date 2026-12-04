"""РџР°СЂСЃРµСЂ DOCX (python-docx): Р°Р±Р·Р°С†С‹ Рё С‚Р°Р±Р»РёС†С‹."""

from __future__ import annotations

from pathlib import Path

from ...config import IngestionSettings
from .base import MissingDependencyError, ParseError


def parse_docx(path: Path, settings: IngestionSettings) -> str:
    try:
        import docx
    except ImportError as exc:
        raise MissingDependencyError("python-docx", path.suffix, "pip install python-docx") from exc

    try:
        document = docx.Document(str(path))
    except Exception as exc:  # noqa: BLE001
        raise ParseError(f"{path.name}: РЅРµ СѓРґР°Р»РѕСЃСЊ РѕС‚РєСЂС‹С‚СЊ DOCX ({exc})") from exc

    blocks: list[str] = [paragraph.text.strip() for paragraph in document.paragraphs if paragraph.text.strip()]

    for table in document.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells]
            if any(cells):
                blocks.append(" | ".join(cells))

    text = "\n".join(blocks).strip()
    if not text:
        raise ParseError(f"{path.name}: РґРѕРєСѓРјРµРЅС‚ РЅРµ СЃРѕРґРµСЂР¶РёС‚ С‚РµРєСЃС‚Р°")
    return text
