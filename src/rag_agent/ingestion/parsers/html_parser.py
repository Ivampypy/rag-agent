"""РџР°СЂСЃРµСЂ HTML/XML РЅР° СЃС‚Р°РЅРґР°СЂС‚РЅРѕР№ Р±РёР±Р»РёРѕС‚РµРєРµ (Р±РµР· РІРЅРµС€РЅРёС… Р·Р°РІРёСЃРёРјРѕСЃС‚РµР№)."""

from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path

from ...config import IngestionSettings
from .base import ParseError
from .text_parser import read_text

_SKIP_TAGS = {"script", "style", "head", "noscript", "template", "svg"}
_BLOCK_TAGS = {
    "p", "div", "br", "li", "tr", "td", "th", "section", "article",
    "header", "footer", "blockquote", "pre", "table", "ul", "ol",
    "h1", "h2", "h3", "h4", "h5", "h6",
}


class _TextExtractor(HTMLParser):
    """Р”РѕСЃС‚Р°С‘С‚ РІРёРґРёРјС‹Р№ С‚РµРєСЃС‚ Рё СЂР°СЃСЃС‚Р°РІР»СЏРµС‚ РїРµСЂРµРІРѕРґС‹ СЃС‚СЂРѕРє РїРѕ Р±Р»РѕС‡РЅС‹Рј С‚РµРіР°Рј."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _SKIP_TAGS:
            self._skip_depth += 1
        elif tag in _BLOCK_TAGS:
            self._parts.append("\n")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _BLOCK_TAGS:
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in _SKIP_TAGS:
            if self._skip_depth:
                self._skip_depth -= 1
        elif tag in _BLOCK_TAGS:
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip_depth:
            self._parts.append(data)

    @property
    def text(self) -> str:
        return "".join(self._parts)


def parse_html(path: Path, settings: IngestionSettings) -> str:
    """html / htm / xml вЂ” РІС‹С‚Р°СЃРєРёРІР°РµРј РІРёРґРёРјС‹Р№ С‚РµРєСЃС‚."""
    extractor = _TextExtractor()
    try:
        extractor.feed(read_text(path, settings))
        extractor.close()
    except Exception as exc:  # noqa: BLE001 - HTMLParser РєРёРґР°РµС‚ СЂР°Р·РЅС‹Рµ С‚РёРїС‹
        raise ParseError(f"{path.name}: РЅРµ СѓРґР°Р»РѕСЃСЊ СЂР°Р·РѕР±СЂР°С‚СЊ СЂР°Р·РјРµС‚РєСѓ ({exc})") from exc
    text = extractor.text.strip()
    if not text:
        raise ParseError(f"{path.name}: РІ СЂР°Р·РјРµС‚РєРµ РЅРµС‚ С‚РµРєСЃС‚Р°")
    return text
