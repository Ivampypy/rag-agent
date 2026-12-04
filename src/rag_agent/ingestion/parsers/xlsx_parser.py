"""РџР°СЂСЃРµСЂ XLSX (openpyxl): Р»РёСЃС‚С‹ РїСЂРµРІСЂР°С‰Р°СЋС‚СЃСЏ РІ С‚РµРєСЃС‚РѕРІС‹Рµ Р±Р»РѕРєРё."""

from __future__ import annotations

from pathlib import Path

from ...config import IngestionSettings
from .base import MissingDependencyError, ParseError


def _cell_to_text(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


def parse_xlsx(path: Path, settings: IngestionSettings) -> str:
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise MissingDependencyError("openpyxl", path.suffix, "pip install openpyxl") from exc

    try:
        workbook = load_workbook(filename=str(path), read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001
        raise ParseError(f"{path.name}: РЅРµ СѓРґР°Р»РѕСЃСЊ РѕС‚РєСЂС‹С‚СЊ XLSX ({exc})") from exc

    blocks: list[str] = []
    try:
        for sheet in workbook.worksheets:
            rows: list[str] = []
            for row in sheet.iter_rows(values_only=True):
                cells = [_cell_to_text(value) for value in row]
                if any(cells):
                    rows.append(" | ".join(cells).rstrip(" |"))
            if rows:
                blocks.append(f"## Р›РёСЃС‚: {sheet.title}\n" + "\n".join(rows))
    finally:
        workbook.close()

    text = "\n\n".join(blocks).strip()
    if not text:
        raise ParseError(f"{path.name}: РєРЅРёРіР° РЅРµ СЃРѕРґРµСЂР¶РёС‚ РґР°РЅРЅС‹С…")
    return text
