"""Export readers: CSV and XLSX, used by the money regression.

The readers deliberately know nothing about pricing; they only turn a file back
into rows so the regression can compare file bytes against computed cents."""

from __future__ import annotations

import csv
import zipfile
from pathlib import Path
from typing import Any, Sequence
from xml.etree import ElementTree

MAIN_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


def _cell_text(cell: ElementTree.Element, shared: Sequence[str]) -> Any:
    """Return an int when the cell is numeric, else the string value."""
    kind = cell.get("t")
    if kind == "inlineStr":
        texts = [node.text or "" for node in cell.iter(f"{MAIN_NS}t")]
        return "".join(texts)
    value_node = cell.find(f"{MAIN_NS}v")
    if value_node is None:
        return ""
    raw = value_node.text or ""
    if kind == "s":
        return shared[int(raw)]
    if kind == "str":
        return raw
    try:
        number = float(raw)
    except ValueError:
        return raw
    return int(number) if number.is_integer() else number


def _column_index(ref: str) -> int:
    letters = "".join(ch for ch in ref if ch.isalpha())
    index = 0
    for ch in letters:
        index = index * 26 + (ord(ch.upper()) - 64)
    return index - 1


def _shared_strings(archive: zipfile.ZipFile) -> list[str]:
    try:
        data = archive.read("xl/sharedStrings.xml")
    except KeyError:
        return []
    root = ElementTree.fromstring(data)
    values: list[str] = []
    for node in root.findall(f"{MAIN_NS}si"):
        values.append("".join(t.text or "" for t in node.iter(f"{MAIN_NS}t")))
    return values


def read_xlsx(path: Path) -> dict[str, list[list[Any]]]:
    """Parse a workbook into {sheet name: rows}, preserving numeric cell types."""
    sheets: dict[str, list[list[Any]]] = {}
    with zipfile.ZipFile(path) as archive:
        shared = _shared_strings(archive)
        workbook = ElementTree.fromstring(archive.read("xl/workbook.xml"))
        rels_root = ElementTree.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        targets = {
            rel.get("Id"): rel.get("Target")
            for rel in rels_root
        }
        for sheet in workbook.find(f"{MAIN_NS}sheets"):
            name = sheet.get("name") or ""
            rel_id = sheet.get(f"{REL_NS}id")
            target = str(targets.get(rel_id, ""))
            if target.startswith("/"):
                member = target.lstrip("/")
            else:
                member = "xl/" + target.lstrip("/")
            root = ElementTree.fromstring(archive.read(member))
            rows: list[list[Any]] = []
            sheet_data = root.find(f"{MAIN_NS}sheetData")
            if sheet_data is None:
                sheets[name] = rows
                continue
            for row in sheet_data.findall(f"{MAIN_NS}row"):
                cells: dict[int, Any] = {}
                for cell in row.findall(f"{MAIN_NS}c"):
                    ref = cell.get("r") or "A1"
                    cells[_column_index(ref)] = _cell_text(cell, shared)
                width = max(cells) + 1 if cells else 0
                rows.append([cells.get(index, "") for index in range(width)])
            sheets[name] = rows
    return sheets


def read_quote_csv(path: Path) -> list[list[str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.reader(handle))
    return rows
