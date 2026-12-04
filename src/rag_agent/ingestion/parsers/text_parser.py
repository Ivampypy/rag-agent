"""РџР°СЂСЃРµСЂС‹ В«РїР»РѕСЃРєРёС…В» С‚РµРєСЃС‚РѕРІС‹С… С„РѕСЂРјР°С‚РѕРІ: txt, md, rst, csv, json, jsonl."""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path

from ...config import IngestionSettings
from .base import ParseError


def read_text(path: Path, settings: IngestionSettings) -> str:
    """РџСЂРѕС‡РёС‚Р°С‚СЊ С‚РµРєСЃС‚РѕРІС‹Р№ С„Р°Р№Р», РїРµСЂРµР±РёСЂР°СЏ РєРѕРґРёСЂРѕРІРєРё РёР· РєРѕРЅС„РёРіР°."""
    data = path.read_bytes()
    for encoding in settings.encodings:
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ParseError(
        f"{path.name}: РЅРµ СѓРґР°Р»РѕСЃСЊ РѕРїСЂРµРґРµР»РёС‚СЊ РєРѕРґРёСЂРѕРІРєСѓ (РїСЂРѕР±РѕРІР°Р»Рё: {', '.join(settings.encodings)})"
    )


def parse_plain(path: Path, settings: IngestionSettings) -> str:
    """txt / md / rst вЂ” С‡РёС‚Р°РµРј РєР°Рє РµСЃС‚СЊ."""
    return read_text(path, settings)


def parse_json(path: Path, settings: IngestionSettings) -> str:
    """JSON вЂ” РїРµСЂРµС„РѕСЂРјР°С‚РёСЂСѓРµРј С†РµР»РёРєРѕРј, С‡С‚РѕР±С‹ СЃС‚СЂСѓРєС‚СѓСЂР° РЅРµ РїРѕС‚РµСЂСЏР»Р°СЃСЊ."""
    raw = read_text(path, settings)
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ParseError(f"{path.name}: Р±РёС‚С‹Р№ JSON ({exc.msg}, СЃС‚СЂРѕРєР° {exc.lineno})") from exc
    return json.dumps(payload, ensure_ascii=False, indent=2)


def parse_jsonl(path: Path, settings: IngestionSettings) -> str:
    """JSONL вЂ” РєР°Р¶РґР°СЏ СЃС‚СЂРѕРєР° РєР°Рє РѕС‚РґРµР»СЊРЅС‹Р№ РѕР±СЉРµРєС‚."""
    raw = read_text(path, settings)
    objects: list[str] = []
    for number, line in enumerate(raw.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            objects.append(json.dumps(json.loads(line), ensure_ascii=False, indent=2))
        except json.JSONDecodeError as exc:
            raise ParseError(f"{path.name}: Р±РёС‚С‹Р№ JSONL РІ СЃС‚СЂРѕРєРµ {number}") from exc
    return "\n\n".join(objects)


def parse_csv(path: Path, settings: IngestionSettings) -> str:
    """CSV вЂ” РєР°Р¶РґР°СЏ СЃС‚СЂРѕРєР° РїСЂРµРІСЂР°С‰Р°РµС‚СЃСЏ РІ В«СЏС‡РµР№РєР° | СЏС‡РµР№РєР° | ...В»."""
    raw = read_text(path, settings)
    buffer = io.StringIO(raw)
    try:
        dialect = csv.Sniffer().sniff(raw[:4096], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    rows: list[str] = []
    for row in csv.reader(buffer, dialect):
        cells = [cell.strip() for cell in row]
        if any(cells):
            rows.append(" | ".join(cells))
    return "\n".join(rows)
