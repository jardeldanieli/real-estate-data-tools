"""Offline CSV normalization, validation, deduplication and market analysis."""

from __future__ import annotations

import csv
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP, localcontext
from pathlib import Path
from statistics import median
from typing import Iterable, Literal

NumberFormat = Literal["br", "decimal"]
REQUIRED_COLUMNS = ("city", "project", "unit", "price", "area_m2")
ISSUE_COLUMNS = ("row", "code", "message", "related_rows")
CLEAN_COLUMNS = (*REQUIRED_COLUMNS, "price_per_m2", "source", "input_row")
SUMMARY_COLUMNS = (
    "city", "unique_properties", "average_price", "average_area_m2",
    "median_price_per_m2", "weighted_price_per_m2",
)
CENT = Decimal("0.01")
# Deliberately reject ambiguous grouping and scientific notation.
BR_NUMBER = re.compile(r"(?:[0-9]+|[0-9]{1,3}(?:\.[0-9]{3})+)(?:,[0-9]+)?\Z")
DECIMAL_NUMBER = re.compile(r"[0-9]+(?:\.[0-9]+)?\Z")


class InputError(ValueError):
    """The input CSV could not be processed as a dataset."""


def clean_text(value: str) -> str:
    """Preserve display spelling while normalizing Unicode and whitespace."""
    return " ".join(unicodedata.normalize("NFC", value).split())


def identity_part(value: str) -> str:
    """Case- and accent-insensitive, without fuzzy matching or unit guessing."""
    text = unicodedata.normalize("NFKD", clean_text(value).casefold())
    return "".join(char for char in text if not unicodedata.combining(char))


def parse_positive_number(
    value: str, *, number_format: NumberFormat = "br", currency: bool = False
) -> Decimal:
    """Parse an explicitly selected number format; reject non-positive values."""
    raw = value.strip()
    if currency and raw.startswith("R$"):
        raw = raw[2:].strip()
    # Space and NBSP can separate the currency symbol, but not digits.
    if number_format == "br":
        if not BR_NUMBER.fullmatch(raw):
            raise ValueError("expected Brazilian decimal notation, e.g. 1.234,56")
        raw = raw.replace(".", "").replace(",", ".")
    elif number_format == "decimal":
        if not DECIMAL_NUMBER.fullmatch(raw):
            raise ValueError("expected ungrouped decimal notation, e.g. 1234.56")
    else:
        raise ValueError("unsupported number format")
    if len(raw.replace(".", "")) > 24:
        raise ValueError("number exceeds 24 digits")
    result = Decimal(raw)
    if result <= 0:
        raise ValueError("must be greater than zero")
    return result


@dataclass(frozen=True)
class Property:
    city: str
    project: str
    unit: str
    price: Decimal
    area_m2: Decimal
    source: str
    input_row: int

    @property
    def key(self) -> tuple[str, str, str]:
        return tuple(identity_part(value) for value in (self.city, self.project, self.unit))

    @property
    def price_per_m2(self) -> Decimal:
        with localcontext() as context:
            context.prec = 64
            return self.price / self.area_m2


@dataclass(frozen=True)
class Issue:
    row: int
    code: str
    message: str
    related_rows: tuple[int, ...] = ()


@dataclass(frozen=True)
class Analysis:
    clean: tuple[Property, ...]
    issues: tuple[Issue, ...]
    input_rows: int


def _parse_row(
    raw: dict[str, str | None], row_number: int, number_format: NumberFormat,
) -> Property:
    values = {}
    for field in REQUIRED_COLUMNS:
        value = raw.get(field)
        if value is None or not value.strip():
            raise ValueError(f"{field}: required value is missing")
        values[field] = clean_text(value)
    for field in ("city", "project", "unit"):
        if not identity_part(values[field]):
            raise ValueError(f"{field}: identifier is empty after normalization")
    try:
        price = parse_positive_number(values["price"], number_format=number_format, currency=True)
    except ValueError as error:
        raise ValueError(f"price: {error}") from error
    try:
        area = parse_positive_number(values["area_m2"], number_format=number_format)
    except ValueError as error:
        raise ValueError(f"area_m2: {error}") from error
    return Property(
        values["city"], values["project"], values["unit"], price, area,
        clean_text(raw.get("source") or ""), row_number,
    )


def analyze_csv(
    path: Path, *, number_format: NumberFormat = "br", delimiter: str = ";",
) -> Analysis:
    """Validate input records. Quarantine conflicting identities and de-duplicate exact matches.

    Identity is city + project + unit, independently of price or source. Records
    with missing/invalid fields are reported, never assigned invented values.
    CSV row numbers are logical record numbers (header = 1).
    """
    groups: dict[tuple[str, str, str], list[Property]] = defaultdict(list)
    issues: list[Issue] = []
    count = 0
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle, delimiter=delimiter, strict=True)
            headers = reader.fieldnames
            if not headers:
                raise InputError("CSV must contain a header")
            if len(headers) != len(set(headers)):
                raise InputError("header contains duplicate column names")
            missing = [name for name in REQUIRED_COLUMNS if name not in headers]
            if missing:
                raise InputError("missing required columns: " + ", ".join(missing))
            for row_number, raw in enumerate(reader, start=2):
                count += 1
                if None in raw or any(value is None for value in raw.values()):
                    issues.append(Issue(row_number, "invalid_row", "column count differs from header"))
                    continue
                try:
                    item = _parse_row(raw, row_number, number_format)
                except ValueError as error:
                    issues.append(Issue(row_number, "invalid_row", str(error)))
                    continue
                groups[item.key].append(item)
    except (OSError, UnicodeError, csv.Error) as error:
        raise InputError(f"could not read CSV: {error}") from error

    clean: list[Property] = []
    for group in groups.values():
        first = group[0]
        values = {(item.price, item.area_m2) for item in group}
        if len(values) > 1:
            for item in group:
                related = tuple(other.input_row for other in group if other is not item)
                issues.append(Issue(
                    item.input_row, "conflicting_identity",
                    "same normalized identity has different price or area; group excluded",
                    related,
                ))
            continue
        clean.append(first)
        for item in group[1:]:
            issues.append(Issue(
                item.input_row, "duplicate",
                "same normalized identity, price and area; first record retained",
                (first.input_row,),
            ))
    return Analysis(tuple(clean), tuple(sorted(issues, key=lambda i: i.row)), count)


def _round(value: Decimal) -> str:
    with localcontext() as context:
        context.prec = 64
        return format(value.quantize(CENT, rounding=ROUND_HALF_UP), "f")


def _plain(value: Decimal) -> str:
    return format(value, "f")


def _sheet_text(value: str) -> str:
    """Avoid interpreting untrusted text as a formula in spreadsheet applications."""
    if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n")):
        return "'" + value
    return value


def summarize(properties: Iterable[Property]) -> list[dict[str, str | int]]:
    """Compute statistics per normalized city, using only accepted distinct listings."""
    groups: dict[str, list[Property]] = defaultdict(list)
    for item in properties:
        groups[identity_part(item.city)].append(item)
    result: list[dict[str, str | int]] = []
    with localcontext() as context:
        context.prec = 64
        for key in sorted(groups):
            group = groups[key]
            n = len(group)
            total_price = sum((item.price for item in group), Decimal(0))
            total_area = sum((item.area_m2 for item in group), Decimal(0))
            ratios = [item.price_per_m2 for item in group]
            result.append({
                "city": _sheet_text(group[0].city),
                "unique_properties": n,
                "average_price": _round(total_price / n),
                "average_area_m2": _round(total_area / n),
                "median_price_per_m2": _round(median(ratios)),
                "weighted_price_per_m2": _round(total_price / total_area),
            })
    return result


def _write_csv(
    path: Path, columns: tuple[str, ...], rows: Iterable[dict[str, str | int]],
) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def export_analysis(analysis: Analysis, output_dir: Path, *, overwrite: bool = False) -> None:
    """Write spreadsheet-compatible CSV reports; refuse to overwrite by default."""
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = tuple(output_dir / filename for filename in (
        "clean_inventory.csv", "analysis_issues.csv", "city_summary.csv",
    ))
    if not overwrite and any(path.exists() for path in paths):
        raise InputError("output files already exist; choose another directory or use --overwrite")
    _write_csv(paths[0], CLEAN_COLUMNS, (
        {
            "city": _sheet_text(item.city),
            "project": _sheet_text(item.project),
            "unit": _sheet_text(item.unit),
            "price": _plain(item.price),
            "area_m2": _plain(item.area_m2),
            "price_per_m2": _round(item.price_per_m2),
            "source": _sheet_text(item.source),
            "input_row": item.input_row,
        }
        for item in analysis.clean
    ))
    _write_csv(paths[1], ISSUE_COLUMNS, (
        {
            "row": issue.row, "code": issue.code, "message": issue.message,
            "related_rows": ";".join(str(n) for n in issue.related_rows),
        }
        for issue in analysis.issues
    ))
    _write_csv(paths[2], SUMMARY_COLUMNS, summarize(analysis.clean))
