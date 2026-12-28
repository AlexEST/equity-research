"""The cells of one sheet of an .xlsx file, which is a zip of XML files."""

from __future__ import annotations

import io
import posixpath
import zipfile
from xml.etree import ElementTree as ET

_MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_RELATION_ID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
_SHARED_STRINGS = "xl/sharedStrings.xml"


def read_sheet(content: bytes, sheet: str) -> list[dict[str, str]]:
    """Every row as ``{column letter: cell text}``, empty cells left out.

    Numbers and dates come as the file stores them: a date is the number
    of days since 1899-12-30.
    """
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        cells = ET.fromstring(archive.read(_sheet_path(archive, sheet)))
        strings = (
            ["".join(item.itertext()) for item in ET.fromstring(archive.read(_SHARED_STRINGS))]
            if _SHARED_STRINGS in archive.namelist()
            else []
        )
    return [_row(row, strings) for row in cells.iter(f"{_MAIN}row")]


def _sheet_path(archive: zipfile.ZipFile, sheet: str) -> str:
    sheets = ET.fromstring(archive.read("xl/workbook.xml")).iter(f"{_MAIN}sheet")
    relation_ids = {entry.get("name"): entry.get(_RELATION_ID) for entry in sheets}
    if sheet not in relation_ids:
        raise ValueError(f"no sheet {sheet!r} in the workbook, only {list(relation_ids)}")
    for relation in ET.fromstring(archive.read("xl/_rels/workbook.xml.rels")):
        if relation.get("Id") == relation_ids[sheet]:
            # A target is relative to xl/ or, with a leading slash, to the archive.
            return posixpath.join("/xl", relation.get("Target", "")).removeprefix("/")
    raise ValueError(f"the workbook does not say where sheet {sheet!r} is")


def _row(row: ET.Element, strings: list[str]) -> dict[str, str]:
    texts = {}
    for cell in row:
        value = cell.findtext(f"{_MAIN}v")
        if value is None:
            continue
        column = cell.get("r", "").rstrip("0123456789")
        texts[column] = strings[int(value)] if cell.get("t") == "s" else value
    return texts


__all__ = ["read_sheet"]
