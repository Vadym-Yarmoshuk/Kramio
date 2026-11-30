"""Reading and writing CSV files for imports and exports.

- Export: UTF-8 with a BOM (Excel then reads the Polish letters), comma or semicolon. With
  a semicolon the decimal separator is a comma, as Excel expects in Polish settings.
- Import: UTF-8 (with or without a BOM) or Windows-1250 (Excel "CSV" in Polish Windows);
  the separator (comma, semicolon, tab) comes from the header line; decimals with a dot
  or a comma.
- Text cells that a spreadsheet would run as a formula (=, +, -, @) get a leading
  apostrophe on export (CSV injection); the import removes it again.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from django.http import StreamingHttpResponse

MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 5000
MAX_ERRORS = 200
FORMULA_START = ("=", "+", "-", "@", "\t", "\r")
DELIMITERS = {"comma": ",", "semicolon": ";"}


class CsvError(Exception):
    """The file as a whole cannot be read (size, encoding, header)."""


@dataclass
class Table:
    columns: list[str]
    # (row number as a spreadsheet shows it, the header being row 1; values by column)
    rows: list[tuple[int, dict[str, str]]]


@dataclass
class Report:
    """The result of a checked or applied import, shown to the user row by row."""

    rows: int = 0
    totals: dict[str, int] = field(default_factory=dict)
    errors: list[dict] = field(default_factory=list)
    error_count: int = 0

    def error(self, row: int, column: str, message: str) -> None:
        self.error_count += 1
        if len(self.errors) < MAX_ERRORS:
            self.errors.append({"row": row, "column": column, "message": message})

    def count(self, key: str) -> None:
        self.totals[key] = self.totals.get(key, 0) + 1

    def data(self, *, applied: bool) -> dict:
        return {
            "applied": applied,
            "rows": self.rows,
            "totals": self.totals,
            "error_count": self.error_count,
            "errors": self.errors,
        }


def _decode(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            return data.decode("cp1250")
        except UnicodeDecodeError:
            raise CsvError("Save the file as CSV in UTF-8.") from None


def _delimiter(header_line: str) -> str:
    counts = {delimiter: header_line.count(delimiter) for delimiter in (",", ";", "\t")}
    best = max(counts, key=lambda delimiter: counts[delimiter])
    return best if counts[best] else ","


def unescape(value: str) -> str:
    value = value.strip()
    if len(value) > 1 and value[0] == "'" and value[1].startswith(FORMULA_START):
        return value[1:]
    return value


def read_table(upload, *, required: Iterable[str] = ()) -> Table:
    data = upload.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise CsvError(f"The file is larger than {MAX_BYTES // (1024 * 1024)} MB. Split it.")
    text = _decode(data)
    if not text.strip():
        raise CsvError("The file is empty.")
    delimiter = _delimiter(text.splitlines()[0])
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
    try:
        columns = [cell.strip() for cell in next(reader)]
        if any(not column for column in columns):
            raise CsvError("A column in the first row has no name.")
        repeated = sorted({column for column in columns if columns.count(column) > 1})
        if repeated:
            raise CsvError(f"Columns appear more than once: {', '.join(repeated)}.")
        missing = [column for column in required if column not in columns]
        if missing:
            raise CsvError(f"Required columns are missing: {', '.join(missing)}.")
        rows: list[tuple[int, dict[str, str]]] = []
        for number, record in enumerate(reader, start=2):
            if not any(cell.strip() for cell in record):
                continue
            if len(record) > len(columns) and any(cell.strip() for cell in record[len(columns) :]):
                raise CsvError(f"Row {number} has more cells than the first row has columns.")
            if len(rows) >= MAX_ROWS:
                raise CsvError(f"The file has more than {MAX_ROWS} rows. Split it.")
            cells = list(record) + [""] * (len(columns) - len(record))
            rows.append((number, {column: unescape(cells[i]) for i, column in enumerate(columns)}))
    except csv.Error as exc:
        raise CsvError(f"The file is not valid CSV: {exc}.") from None
    return Table(columns=columns, rows=rows)


def parse_decimal(value: str) -> Decimal:
    """'12.50', '12,50' or '1 234,50' (a space between thousands)."""
    text = value.replace(" ", "").replace("\xa0", "")
    if "," in text and "." in text:
        raise ValueError(value)
    try:
        number = Decimal(text.replace(",", "."))
    except InvalidOperation:
        raise ValueError(value) from None
    if not number.is_finite():
        raise ValueError(value)
    return number


def delimiter_from(value: str | None) -> str:
    return DELIMITERS.get(value or "comma", ",")


def _cell(value, delimiter: str) -> str:
    if value is None:
        return ""
    if isinstance(value, Decimal):
        text = f"{value:f}"
        return text.replace(".", ",") if delimiter == ";" else text
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, int):
        return str(value)
    text = str(value)
    return f"'{text}" if text.startswith(FORMULA_START) else text


class _Echo:
    def write(self, value: str) -> str:
        return value


def csv_response(
    filename: str, columns: list[str], rows: Iterable[list], delimiter: str
) -> StreamingHttpResponse:
    writer = csv.writer(_Echo(), delimiter=delimiter, lineterminator="\r\n")

    def lines() -> Iterator[str]:
        yield "﻿" + writer.writerow(columns)
        for row in rows:
            yield writer.writerow([_cell(value, delimiter) for value in row])

    response = StreamingHttpResponse(lines(), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response["Cache-Control"] = "no-store"
    return response
