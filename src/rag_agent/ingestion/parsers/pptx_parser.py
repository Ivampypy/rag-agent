"""РџР°СЂСЃРµСЂ PPTX (python-pptx): С‚РµРєСЃС‚ СЃР»Р°Р№РґРѕРІ Рё Р·Р°РјРµС‚РѕРє."""

from __future__ import annotations

from pathlib import Path

from ...config import IngestionSettings
from .base import MissingDependencyError, ParseError


def parse_pptx(path: Path, settings: IngestionSettings) -> str:
    try:
        from pptx import Presentation
    except ImportError as exc:
        raise MissingDependencyError("python-pptx", path.suffix, "pip install python-pptx") from exc

    try:
        presentation = Presentation(str(path))
    except Exception as exc:  # noqa: BLE001
        raise ParseError(f"{path.name}: РЅРµ СѓРґР°Р»РѕСЃСЊ РѕС‚РєСЂС‹С‚СЊ PPTX ({exc})") from exc

    blocks: list[str] = []
    for number, slide in enumerate(presentation.slides, start=1):
        parts: list[str] = []
        for shape in slide.shapes:
            if getattr(shape, "has_text_frame", False) and shape.text_frame.text.strip():
                parts.append(shape.text_frame.text.strip())
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame is not None:
            notes = slide.notes_slide.notes_text_frame.text.strip()
            if notes:
                parts.append(f"Р—Р°РјРµС‚РєРё: {notes}")
        if parts:
            blocks.append(f"## РЎР»Р°Р№Рґ {number}\n" + "\n".join(parts))

    text = "\n\n".join(blocks).strip()
    if not text:
        raise ParseError(f"{path.name}: РїСЂРµР·РµРЅС‚Р°С†РёСЏ РЅРµ СЃРѕРґРµСЂР¶РёС‚ С‚РµРєСЃС‚Р°")
    return text
