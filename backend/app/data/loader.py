from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

DATASETS_DIR = Path(__file__).resolve().parents[3] / "data" / "datasets"

EXPECTED_HEADER = ("date", "open", "high", "low", "close", "volume")


class DatasetError(ValueError):
    """Raised when a dataset is missing, unreadable, or malformed."""


@dataclass(frozen=True)
class Bar:
    date: date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int


def resolve_dataset_path(dataset: str) -> Path:
    name = dataset.strip()
    if not name or Path(name).name != name or name.startswith("."):
        raise DatasetError(f"invalid dataset name {dataset!r}: expected a plain CSV file name")
    path = DATASETS_DIR / name
    if not path.is_file():
        raise DatasetError(f"dataset not found: {path}")
    return path


def _parse_price(raw: str, *, row: int, column: str) -> Decimal:
    try:
        value = Decimal(raw)
    except InvalidOperation as exc:
        raise DatasetError(f"row {row}: invalid {column} value {raw!r}") from exc
    if not value.is_finite() or value <= 0:
        raise DatasetError(f"row {row}: {column} must be a positive finite price, got {raw!r}")
    return value


def _parse_volume(raw: str, *, row: int) -> int:
    try:
        volume = int(raw)
    except ValueError as exc:
        raise DatasetError(f"row {row}: invalid volume value {raw!r}") from exc
    if volume < 0:
        raise DatasetError(f"row {row}: volume must be non-negative, got {volume}")
    return volume


def load_bars(
    dataset: str,
    start_date: date | None = None,
    end_date: date | None = None,
) -> list[Bar]:
    path = resolve_dataset_path(dataset)
    bars: list[Bar] = []
    seen_dates: set[date] = set()
    previous_date: date | None = None
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.reader(handle)
        header = next(reader, None)
        if header is None:
            raise DatasetError(f"dataset is empty: {path}")
        if tuple(cell.strip().lower() for cell in header) != EXPECTED_HEADER:
            raise DatasetError(f"unexpected header {header!r}: expected {list(EXPECTED_HEADER)!r}")
        for row_number, row in enumerate(reader, start=2):
            if len(row) != len(EXPECTED_HEADER):
                raise DatasetError(
                    f"row {row_number}: expected {len(EXPECTED_HEADER)} columns, got {len(row)}"
                )
            raw_date, raw_open, raw_high, raw_low, raw_close, raw_volume = (
                cell.strip() for cell in row
            )
            try:
                bar_date = date.fromisoformat(raw_date)
            except ValueError as exc:
                raise DatasetError(f"row {row_number}: invalid date {raw_date!r}") from exc
            if bar_date in seen_dates:
                raise DatasetError(f"row {row_number}: duplicate date {bar_date.isoformat()}")
            if previous_date is not None and bar_date <= previous_date:
                raise DatasetError(
                    f"row {row_number}: dates must be strictly increasing "
                    f"({bar_date.isoformat()} after {previous_date.isoformat()})"
                )
            seen_dates.add(bar_date)
            previous_date = bar_date
            open_price = _parse_price(raw_open, row=row_number, column="open")
            high = _parse_price(raw_high, row=row_number, column="high")
            low = _parse_price(raw_low, row=row_number, column="low")
            close = _parse_price(raw_close, row=row_number, column="close")
            volume = _parse_volume(raw_volume, row=row_number)
            if high < max(open_price, close, low):
                raise DatasetError(f"row {row_number}: high {high} is below open/close/low")
            if low > min(open_price, close, high):
                raise DatasetError(f"row {row_number}: low {low} is above open/close/high")
            if start_date is not None and bar_date < start_date:
                continue
            if end_date is not None and bar_date > end_date:
                continue
            bars.append(
                Bar(date=bar_date, open=open_price, high=high, low=low, close=close, volume=volume)
            )
    return bars
