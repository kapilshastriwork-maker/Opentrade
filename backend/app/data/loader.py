from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path
from typing import cast

import pandas as pd
import yfinance as yf

DATASETS_DIR = Path(__file__).resolve().parents[3] / "data" / "datasets"
CACHE_DIR = Path(__file__).resolve().parents[3] / "data" / "cache"

EXPECTED_HEADER = ("date", "open", "high", "low", "close", "volume")
PRICE_QUANTUM = Decimal("0.0001")
SYMBOL_CHARS = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-^=")
OHLC_COLUMNS = ("open", "high", "low", "close")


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


def _parse_bars_file(
    path: Path,
    start_date: date | None = None,
    end_date: date | None = None,
) -> list[Bar]:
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


def load_bars(
    dataset: str,
    start_date: date | None = None,
    end_date: date | None = None,
) -> list[Bar]:
    return _parse_bars_file(resolve_dataset_path(dataset), start_date, end_date)


def _sanitize_symbol(symbol: str) -> str:
    cleaned = symbol.strip().upper()
    if not cleaned or any(character not in SYMBOL_CHARS for character in cleaned):
        raise DatasetError(f"invalid yfinance symbol {symbol!r}")
    return cleaned


def _cache_path(
    symbol: str,
    interval: str,
    start_date: date | None,
    end_date: date | None,
) -> Path:
    start = start_date.isoformat() if start_date is not None else "min"
    end = end_date.isoformat() if end_date is not None else "max"
    safe_interval = interval.replace("/", "-")
    return CACHE_DIR / f"{symbol}_{safe_interval}_{start}_{end}.csv"


def _fetch_yfinance_frame(
    symbol: str,
    start_date: date | None,
    end_date: date | None,
    interval: str,
) -> pd.DataFrame:
    start = start_date.isoformat() if start_date is not None else None
    end = (end_date + timedelta(days=1)).isoformat() if end_date is not None else None
    frame: pd.DataFrame = yf.download(
        symbol,
        start=start,
        end=end,
        interval=interval,
        auto_adjust=False,
        actions=False,
        progress=False,
    )
    if frame is None:
        raise DatasetError(f"yfinance returned no data for {symbol!r}")
    return frame


def _normalize_frame(frame: pd.DataFrame) -> pd.DataFrame:
    normalized = frame.copy()
    if isinstance(normalized.columns, pd.MultiIndex):
        normalized.columns = normalized.columns.get_level_values(0)
    normalized.columns = [str(column).strip().lower() for column in normalized.columns]
    missing = [name for name in (*OHLC_COLUMNS, "volume") if name not in normalized.columns]
    if missing:
        raise DatasetError(f"yfinance data is missing columns {missing}")
    return normalized


def _decimal_price(value: object, *, column: str, day: date) -> Decimal:
    try:
        price = Decimal(str(value))
    except InvalidOperation as exc:
        raise DatasetError(
            f"yfinance row {day.isoformat()}: invalid {column} value {value!r}"
        ) from exc
    if not price.is_finite() or price <= 0:
        raise DatasetError(
            f"yfinance row {day.isoformat()}: {column} must be a positive finite price"
        )
    return price.quantize(PRICE_QUANTUM, rounding=ROUND_HALF_UP)


def _frame_to_bars(
    frame: pd.DataFrame,
    start_date: date | None,
    end_date: date | None,
) -> list[Bar]:
    normalized = _normalize_frame(frame)
    bars: list[Bar] = []
    previous_date: date | None = None
    for index, row in normalized.iterrows():
        timestamp = pd.Timestamp(str(index))
        if timestamp is pd.NaT:
            raise DatasetError("yfinance row has an invalid (NaT) date index")
        bar_date = cast(date, timestamp.date())
        raw_values = {column: row[column] for column in EXPECTED_HEADER[1:]}
        if all(pd.isna(value) for value in raw_values.values()):
            continue
        if any(pd.isna(value) for value in raw_values.values()):
            raise DatasetError(f"yfinance row {bar_date.isoformat()} has partial NaN OHLCV data")
        if previous_date is not None and bar_date <= previous_date:
            raise DatasetError(
                f"yfinance rows must be strictly increasing: {bar_date.isoformat()} after "
                f"{previous_date.isoformat()}"
            )
        previous_date = bar_date
        open_price = _decimal_price(raw_values["open"], column="open", day=bar_date)
        high = _decimal_price(raw_values["high"], column="high", day=bar_date)
        low = _decimal_price(raw_values["low"], column="low", day=bar_date)
        close = _decimal_price(raw_values["close"], column="close", day=bar_date)
        volume_raw = Decimal(str(raw_values["volume"]))
        if volume_raw < 0 or volume_raw != volume_raw.to_integral_value():
            raise DatasetError(
                f"yfinance row {bar_date.isoformat()}: invalid volume {raw_values['volume']!r}"
            )
        if high < max(open_price, close, low):
            raise DatasetError(f"yfinance row {bar_date.isoformat()}: high below open/close/low")
        if low > min(open_price, close, high):
            raise DatasetError(f"yfinance row {bar_date.isoformat()}: low above open/close/high")
        if start_date is not None and bar_date < start_date:
            continue
        if end_date is not None and bar_date > end_date:
            continue
        bars.append(
            Bar(
                date=bar_date,
                open=open_price,
                high=high,
                low=low,
                close=close,
                volume=int(volume_raw),
            )
        )
    return bars


def _write_cache(path: Path, bars: list[Bar]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(EXPECTED_HEADER)
        for bar in bars:
            writer.writerow(
                [
                    bar.date.isoformat(),
                    str(bar.open),
                    str(bar.high),
                    str(bar.low),
                    str(bar.close),
                    bar.volume,
                ]
            )


def _find_bundled_dataset(symbol: str) -> Path | None:
    if not DATASETS_DIR.is_dir():
        return None
    lowered = symbol.lower()
    matches = sorted(
        path for path in DATASETS_DIR.glob("*.csv") if path.name.lower().startswith(lowered)
    )
    return matches[0] if matches else None


def load_yfinance_ohlcv(
    symbol: str,
    start_date: date | None = None,
    end_date: date | None = None,
    interval: str = "1d",
) -> list[Bar]:
    clean_symbol = _sanitize_symbol(symbol)
    if start_date is not None and end_date is not None and end_date < start_date:
        raise DatasetError(
            f"invalid date range: end_date {end_date} is before start_date {start_date}"
        )
    cache_path = _cache_path(clean_symbol, interval, start_date, end_date)
    if cache_path.is_file():
        return _parse_bars_file(cache_path, start_date, end_date)
    try:
        frame = _fetch_yfinance_frame(clean_symbol, start_date, end_date, interval)
    except DatasetError:
        raise
    except Exception as exc:
        bundled = _find_bundled_dataset(clean_symbol)
        if bundled is None:
            raise DatasetError(
                f"yfinance fetch failed for {clean_symbol!r} and no bundled dataset matches: {exc}"
            ) from exc
        return _parse_bars_file(bundled, start_date, end_date)
    bars = _frame_to_bars(frame, start_date, end_date)
    if not bars:
        bundled = _find_bundled_dataset(clean_symbol)
        if bundled is not None:
            return _parse_bars_file(bundled, start_date, end_date)
        raise DatasetError(f"yfinance returned no usable bars for {clean_symbol!r}")
    _write_cache(cache_path, bars)
    return bars
