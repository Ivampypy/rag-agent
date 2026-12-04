"""РџР°СЂСЃРµСЂ PDF (pypdf). РЎРєР°РЅС‹ Р±РµР· С‚РµРєСЃС‚РѕРІРѕРіРѕ СЃР»РѕСЏ С‚СЂРµР±СѓСЋС‚ OCR вЂ” СЃРј. docs/architecture.md."""

from __future__ import annotations

from pathlib import Path

from ...config import IngestionSettings
from .base import MissingDependencyError, ParseError, Parser


def parse_pdf(path: Path, settings: IngestionSettings) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise MissingDependencyError("pypdf", path.suffix, "pip install pypdf") from exc

    try:
        reader = PdfReader(str(path))
    except Exception as exc:  # noqa: BLE001
        raise ParseError(f"{path.name}: РЅРµ СѓРґР°Р»РѕСЃСЊ РѕС‚РєСЂС‹С‚СЊ PDF ({exc})") from exc

    if reader.is_encrypted:
        raise ParseError(f"{path.name}: PDF Р·Р°С€РёС„СЂРѕРІР°РЅ РїР°СЂРѕР»РµРј")

    pages: list[str] = []
    for number, page in enumerate(reader.pages, start=1):
        try:
            pages.append(page.extract_text() or "")
        except Exception:  # noqa: BLE001 - Р±РёС‚С‹Рµ СЃС‚СЂР°РЅРёС†С‹ РїСЂРѕСЃС‚Рѕ РїСЂРѕРїСѓСЃРєР°РµРј
            pages.append("")

    text = "\n\n".join(pages).strip()
    if not text:
        raise ParseError(f"{path.name}: С‚РµРєСЃС‚РѕРІРѕРіРѕ СЃР»РѕСЏ РЅРµС‚ (РІРµСЂРѕСЏС‚РЅРѕ, СЃРєР°РЅ Р±РµР· OCR)")
    return text


__all__ = ["parse_pdf", "Parser"]
