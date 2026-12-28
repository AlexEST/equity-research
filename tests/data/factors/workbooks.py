"""Small .xlsx files built in memory, for the loaders that read them."""

from __future__ import annotations

import io
import zipfile
from collections.abc import Sequence
from xml.sax.saxutils import escape

_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_RELATIONS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_PACKAGE = "http://schemas.openxmlformats.org/package/2006/relationships"

type Row = Sequence[str | float | None]


def workbook(sheets: dict[str, Sequence[Row]]) -> bytes:
    """Text goes to the shared strings and empty cells are left out, as
    Excel does. The sheets are stored in reverse, so only the workbook's
    own index says which file is which."""
    texts: list[str] = []
    file_numbers = {name: len(sheets) - i for i, name in enumerate(sheets)}
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, rows in sheets.items():
            archive.writestr(
                f"xl/worksheets/sheet{file_numbers[name]}.xml", _sheet_xml(rows, texts)
            )
        index = "".join(f'<sheet name="{n}" r:id="r{i}"/>' for n, i in file_numbers.items())
        archive.writestr(
            "xl/workbook.xml",
            f'<workbook xmlns="{_MAIN}" xmlns:r="{_RELATIONS}"><sheets>{index}</sheets></workbook>',
        )
        targets = "".join(
            f'<Relationship Id="r{i}" Target="worksheets/sheet{i}.xml"/>'
            for i in file_numbers.values()
        )
        archive.writestr(
            "xl/_rels/workbook.xml.rels",
            f'<Relationships xmlns="{_PACKAGE}">{targets}</Relationships>',
        )
        strings = "".join(f"<si><t>{escape(text)}</t></si>" for text in texts)
        archive.writestr("xl/sharedStrings.xml", f'<sst xmlns="{_MAIN}">{strings}</sst>')
    return buffer.getvalue()


def _sheet_xml(rows: Sequence[Row], texts: list[str]) -> str:
    lines = []
    for number, row in enumerate(rows, start=1):
        cells = []
        for column, value in zip("ABCDEFGHIJK", row, strict=False):
            if isinstance(value, str):
                texts.append(value)
                cells.append(f'<c r="{column}{number}" t="s"><v>{len(texts) - 1}</v></c>')
            elif value is not None:
                cells.append(f'<c r="{column}{number}"><v>{value}</v></c>')
        lines.append(f'<row r="{number}">{"".join(cells)}</row>')
    return f'<worksheet xmlns="{_MAIN}"><sheetData>{"".join(lines)}</sheetData></worksheet>'
