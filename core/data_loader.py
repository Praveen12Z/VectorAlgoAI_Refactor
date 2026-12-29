# core/data_loader.py
# VectorAlgoAI Market Data Loader
# MVP version: Yahoo Finance primary data source
#
# Research instruments are defined in core.market_catalog.
# Supported timeframes:
#   5m, 15m, 1h, 4h, 1d
#
# Notes:
#   - 4h candles are built by resampling 1h candles.
#   - Yahoo Finance has lookback limits for intraday data.
#   - This file removes Polygon/Massive dependency to avoid 429 rate-limit failures.

from __future__ import annotations

import os
import time
from core.history_store import extend_intraday, requested_window, archive_path, read_archive, validate, atomic_csv, fingerprint
from datetime import datetime, timedelta
from typing import Tuple

import pandas as pd


DATA_DIR = os.getenv("VA_CACHE_DIR") or os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")


# -----------------------------------------------------------
# Yahoo Finance symbol mapper
# -----------------------------------------------------------
from core.market_catalog import SYMBOLS as YF_SYMBOL_MAP


# -----------------------------------------------------------
# Timeframe helpers
# -----------------------------------------------------------
def _normalize_timeframe(timeframe: str) -> str:
    tf = (timeframe or "1h").strip().lower()

    aliases = {
        "5min": "5m",
        "15min": "15m",
        "15": "15m",
        "1hr": "1h",
        "60m": "1h",
        "60min": "1h",
        "4hr": "4h",
        "240m": "4h",
        "1day": "1d",
        "d": "1d",
        "day": "1d",
    }

    return aliases.get(tf, tf)


def _yf_interval_for_timeframe(timeframe: str) -> str:
    """
    Yahoo does not provide native 4h candles.
    We download 1h and resample to 4h.
    """
    timeframe = _normalize_timeframe(timeframe)

    if timeframe in ("5m", "15m"):
        return timeframe
    if timeframe == "1h":
        return "1h"
    if timeframe == "4h":
        return "1h"
    if timeframe == "1d":
        return "1d"

    raise ValueError(f"Unsupported timeframe: {timeframe}. This data source supports 5m, 15m, 1h, 4h and 1d; no substitute will be used.")


def history_year_limit(timeframe: str) -> int:
    timeframe = _normalize_timeframe(timeframe)
    _yf_interval_for_timeframe(timeframe)
    return {"5m": 1, "15m": 1, "1h": 2, "4h": 2, "1d": 15}[timeframe]


def _safe_period(timeframe: str, years: int) -> str:
    """
    Yahoo Finance has stricter limits for intraday data.
    We keep periods conservative so the MVP remains reliable.
    """
    timeframe = _normalize_timeframe(timeframe)
    _yf_interval_for_timeframe(timeframe)
    years = max(1, int(years or 1))

    if timeframe in ("5m", "15m"):
        return "60d"

    if timeframe in ("1h", "4h"):
        # Usually supports up to about 730 days for hourly.
        if years <= 1:
            return "1y"
        return "2y"

    if timeframe == "1d":
        return f"{years}y"

    return "1y"


def get_symbol(symbol: str) -> str:
    """
    Convert user-facing symbols to Yahoo Finance symbols.
    Unknown symbols pass through directly, so stocks like AAPL/NVDA/TSLA still work.
    """
    raw = (symbol or "").strip().upper()
    return YF_SYMBOL_MAP.get(raw, raw)


# -----------------------------------------------------------
# Data cleanup
# -----------------------------------------------------------
def _flatten_yfinance_columns(df: pd.DataFrame) -> pd.DataFrame:
    """
    yfinance sometimes returns MultiIndex columns.
    Flatten them safely.
    """
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = [str(c[0]).lower().replace(" ", "_") for c in df.columns]
    else:
        df.columns = [str(c).lower().replace(" ", "_") for c in df.columns]
    return df


def _standardize_ohlcv(df: pd.DataFrame) -> pd.DataFrame:
    """
    Ensure output columns:
    open, high, low, close, volume
    """
    if df is None or df.empty:
        return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])

    df = df.copy()
    df = _flatten_yfinance_columns(df)

    # Some downloads may include adj_close but not adjusted close. We use close.
    required = ["open", "high", "low", "close"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"Downloaded data missing OHLC columns: {missing}")

    if "volume" not in df.columns:
        df["volume"] = 0

    df = df[["open", "high", "low", "close", "volume"]].copy()

    # Ensure datetime index, sorted and clean
    df.index = pd.to_datetime(df.index)
    df = df.sort_index()
    if df[required].isna().any().any():
        raise ValueError("Missing price in historical candles")
    if df.index.has_duplicates:
        raise ValueError("Duplicate market timestamps")
    df.index.name = "timestamp"

    return df


def _resample_4h(df_1h: pd.DataFrame) -> pd.DataFrame:
    if df_1h is None or df_1h.empty:
        return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])

    df_4h = df_1h.resample("4h").agg(
        {
            "open": "first",
            "high": "max",
            "low": "min",
            "close": "last",
            "volume": "sum",
        }
    )

    df_4h = df_4h.dropna(subset=["open", "high", "low", "close"])
    df_4h.index.name = "timestamp"
    return df_4h


# -----------------------------------------------------------
# Cache helpers
# -----------------------------------------------------------
def _cache_path(symbol: str, timeframe: str, period: str) -> str:
    safe_symbol = (symbol or "UNKNOWN").upper().replace("/", "_").replace("=", "_eq_")
    safe_tf = _normalize_timeframe(timeframe)
    return os.path.join(DATA_DIR, f"{safe_symbol}_{safe_tf}_{period}_closed_v2_yf.csv")


def _read_cache(path: str) -> pd.DataFrame:
    if not os.path.exists(path):
        return pd.DataFrame()

    try:
        df = pd.read_csv(path, float_precision="round_trip")
        timestamps = df.pop("timestamp")
        aware = timestamps.astype(str).str.contains(r"(?:Z|[+-]\d\d:\d\d)$")
        if aware.any() and not aware.all():
            raise ValueError("Mixed timestamp types")
        df.index = pd.to_datetime(timestamps, utc=bool(aware.all()))
        df = validate(_standardize_ohlcv(df))
        return df
    except Exception:
        return pd.DataFrame()


def _write_cache(path: str, df: pd.DataFrame) -> None:
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        atomic_csv(path, df)
    except OSError:
        import logging
        logging.getLogger(__name__).warning("Could not persist price cache")


# -----------------------------------------------------------
# Main Yahoo fetcher
# -----------------------------------------------------------
def _fetch_yfinance(symbol: str, timeframe: str, years: int = 2) -> pd.DataFrame:
    import yfinance as yf

    yf_symbol = get_symbol(symbol)
    timeframe = _normalize_timeframe(timeframe)
    interval = _yf_interval_for_timeframe(timeframe)
    period = _safe_period(timeframe, years)

    raw = yf.download(
        yf_symbol,
        period=period,
        interval=interval,
        auto_adjust=False,
        progress=False,
        threads=False,
    )

    df = _standardize_ohlcv(raw)

    if timeframe == "4h":
        df = _resample_4h(df)

    return df


# -----------------------------------------------------------
# Public API used by MVP dashboard
# -----------------------------------------------------------
EUR_DAILY_SOURCE = ("Yahoo Finance EURUSD=X · London calendar days aggregated from "
                    "observed hourly bars. Short sessions and missing hours are possible.")


def hourly_daily(symbol, timeframe, years):
    return symbol == "EURUSD" and timeframe == "1d" and years in (1, 2)


def _eur_days(hours, now):
    """Use one series throughout. Never repair malformed OHLC by moving its extremes."""
    validate(hours)
    if hours.index.tz is None or not hours.index.equals(hours.index.floor("h")):
        raise ValueError("Expected timestamped hourly prices")
    local = hours.tz_convert("Europe/London")
    today = now.tz_convert("Europe/London").normalize()
    start = local.index[0].normalize()
    if local.index[0] != start:
        start += pd.DateOffset(days=1)
    complete = local.loc[(local.index >= start) & (local.index < today)]
    grouped = complete.resample("1D")
    days = grouped.agg(dict(open="first", high="max", low="min", close="last", volume="sum"))
    counts = grouped.size()
    days = days.loc[counts > 0].copy()
    days.index = days.index.tz_localize(None)
    days.index.name = "timestamp"
    days.attrs["price_source"] = (EUR_DAILY_SOURCE +
        f" {int(((counts > 0) & (counts < 24)).sum())} dates with fewer than 24 bars.")
    return validate(days)


def load_ohlcv(symbol: str, timeframe: str, years: int = 2) -> pd.DataFrame:
    """
    Load OHLCV candles for the selected market and timeframe.

    Prefer configured archives, then unexpired provider cache. Expired data
    requires a successful refresh. Only overlapping intraday downloads accumulate.
    """
    timeframe = _normalize_timeframe(timeframe)
    period = _safe_period(timeframe, years)
    path = _cache_path(symbol, timeframe, period)

    archive = archive_path(symbol,timeframe)
    if archive:
        return read_archive(archive,timeframe,years)
    if hourly_daily(symbol, timeframe, years):
        # Yahoo daily quotes can have closes outside their high/low. Use
        # reviewed hourly aggregation, never a server archive of another interval.
        if archive_path(symbol, "1h"):
            raise ValueError("Configure a matching daily archive for this instrument.")
        return _eur_days(load_ohlcv(symbol, "1h", years), pd.Timestamp.now(tz="UTC"))
    ttl = min(3600,int(pd.Timedelta(timeframe).total_seconds()))
    cached = _read_cache(path)
    if not cached.empty and 0 <= time.time()-os.path.getmtime(path) < ttl:
        cached.attrs["price_source"] = "Local Yahoo Finance cache"
        return requested_window(cached,timeframe,years)

    try:
        df = _fetch_yfinance(symbol, timeframe, years)
    except Exception as e:
        raise RuntimeError(
            f"Yahoo Finance data fetch failed for symbol={symbol}, timeframe={timeframe}. "
            f"Original error: {e}"
        )

    if df is None or df.empty:
        yf_symbol = get_symbol(symbol)
        raise RuntimeError(
            f"No Yahoo Finance data returned for symbol={symbol} mapped_to={yf_symbol}, timeframe={timeframe}. "
            "Try another market or timeframe."
        )

    # Do not let an unfinished candle become a historical signal or terminal fill.
    if timeframe == "1d":
        df = df[df.index.date < pd.Timestamp.now(tz="UTC").date()]
    else:
        if df.index.tz is None:
            raise ValueError("Unknown intraday timezone")
        df.index = df.index.tz_convert("UTC")
        df = df[df.index + pd.Timedelta(timeframe) <= pd.Timestamp.now(tz="UTC")]
    validate(df)
    if timeframe in ("5m","15m"):
        df = extend_intraday(cached,df)
    _write_cache(path, df)
    df.attrs["price_source"] = "Yahoo Finance download"
    return requested_window(df,timeframe,years)


def supported_markets() -> Tuple[str, ...]:
    """
    Optional helper for future UI dropdowns.
    """
    return tuple(YF_SYMBOL_MAP.keys())


def describe_coverage(df: pd.DataFrame, symbol: str, timeframe: str, years: int) -> dict:
    """Describe the loaded bars without assuming an exchange calendar."""
    index = df.index
    timeframe = _normalize_timeframe(timeframe)
    interval = pd.Timedelta(timeframe)
    gaps = index.to_series().diff().dropna()
    monthly = pd.Series(1, index=index.strftime("%Y-%m")).groupby(level=0).sum()
    by_month = {month: int(count) for month, count in monthly.items()}
    if len(index):
        months = pd.period_range(index[0].strftime("%Y-%m"), index[-1].strftime("%Y-%m"), freq="M")
        by_month = {str(month): by_month.get(str(month), 0) for month in months}
    return {
        "source": df.attrs.get("price_source", "Unknown"),
        "symbol": get_symbol(symbol),
        "requested_years": years,
        "configured_download_period": (f"{years}y archive" if df.attrs.get("price_source","").startswith("Historical archive") else _safe_period(timeframe, years)),
        "history_sha256": fingerprint(df),
        "requested_start_reached": bool(len(index) and index[0] <= index[-1]-pd.DateOffset(years=years)+interval),
        "bar_interval": timeframe,
        "timezone": str(index.tz) if index.tz is not None else "Unknown",
        "first_bar": index[0].isoformat() if len(index) else None,
        "last_bar": index[-1].isoformat() if len(index) else None,
        "bars_loaded": len(index),
        "bars_by_month": by_month,
        "intervals_longer_than_bar": int((gaps > interval).sum()),
        "largest_interval": str(gaps.max()) if not gaps.empty else None,
    }
