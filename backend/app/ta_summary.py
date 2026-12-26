from __future__ import annotations

import json
import logging
import math
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR))
sys.path.insert(0, str(ROOT_DIR / "src"))
sys.path.insert(0, str(ROOT_DIR / "backend"))


from app.models import Candle
from app.providers import SchwabLocalFileProvider
import numpy as np
import talib
from pydantic import BaseModel
import gen_logging

TA_CSV_COLUMNS = [
    "ADX14",
    "Di+14",
    "Di-14",
    "ROC20",
    "StdDev20",
    "ATR20",
    "EMA21",
]

logger = (
    gen_logging.setup_logging(logger_name="TA_Summary")
    if gen_logging is not None
    else logging.getLogger("TA_Summary")
)


class TASummary(BaseModel):
    """Latest technical analysis indicator snapshot for a symbol."""

    adx14: Optional[float] = None
    di_plus14: Optional[float] = None
    di_minus14: Optional[float] = None
    roc20: Optional[float] = None
    stddev20: Optional[float] = None
    atr20: Optional[float] = None
    ema21: Optional[float] = None


def _last_valid(arr: np.ndarray, decimals: int = 2) -> Optional[float]:
    """Return the final value of a TA-Lib output array if finite, else None."""
    if arr.size == 0:
        return None
    val = float(arr[-1])
    if not math.isfinite(val):
        return None
    return round(val, decimals)


def compute_ta_summary(candles: Sequence[Candle]) -> TASummary:
    """
    Compute the latest TA-Lib indicator values from chronologically sorted candles.

    Indicators:
      - ADX14:    14-period Average Directional Index (Wilder)
      - Di+14:    14-period Plus Directional Indicator (+DI)
      - Di-14:    14-period Minus Directional Indicator (-DI)
      - ROC20:    20-period Rate of Change (%)
      - StdDev20: 20-period Standard Deviation of closing price
      - ATR20:    20-period Average True Range (Wilder)
      - EMA21:    21-peroid EMA
    """

    if not candles:
        return TASummary()

    high = np.array([c.high for c in candles], dtype=np.float64)
    low = np.array([c.low for c in candles], dtype=np.float64)
    close = np.array([c.close for c in candles], dtype=np.float64)

    return TASummary(
        adx14=_last_valid(talib.ADX(high, low, close, timeperiod=14)),
        di_plus14=_last_valid(talib.PLUS_DI(high, low, close, timeperiod=14)),
        di_minus14=_last_valid(talib.MINUS_DI(high, low, close, timeperiod=14)),
        roc20=_last_valid(talib.ROC(close, timeperiod=20)),
        stddev20=_last_valid(talib.STDDEV(close, timeperiod=20, nbdev=1.0)),
        atr20=_last_valid(talib.ATR(high, low, close, timeperiod=20)),
        ema21=_last_valid(talib.EMA(close, timeperiod=21)),
    )


def compute_ta_summary_from_file(json_path: str | Path) -> TASummary:
    """Load a Schwab *_price_history.json file and compute its latest TASummary."""
    path = Path(json_path)
    raw = json.loads(path.read_text(encoding="utf-8"))
    raw_candles = raw if isinstance(raw, list) else raw.get("candles", [])
    candles = SchwabLocalFileProvider._parse_candles(raw_candles)
    return compute_ta_summary(candles)


def build_all_ta_summaries(stockdata_dir: str | Path) -> Dict[str, TASummary]:
    """
    Compute TASummary for every *_price_history.json file in `stockdata_dir`.

    Returns a dict keyed by uppercase symbol (e.g. {'$SPX': TASummary(...), 'AAPL': ...}).
    """
    base = Path(stockdata_dir)
    if not base.exists():
        return {}

    summaries: Dict[str, TASummary] = {}
    for path in sorted(base.glob("*_price_history.json")):
        sym = path.name[: -len("_price_history.json")].upper()
        try:
            summaries[sym] = compute_ta_summary_from_file(path)
        except Exception:
            continue
    return summaries


def ta_summary_row(ta: Optional[TASummary]) -> List[str]:
    """Format a TASummary as CSV string cells matching `TA_CSV_COLUMNS`."""
    if ta is None:
        return [""] * len(TA_CSV_COLUMNS)

    def _fmt(val: Optional[float]) -> str:
        return f"{val:.2f}" if val is not None else ""

    return [
        _fmt(ta.adx14),
        _fmt(ta.di_plus14),
        _fmt(ta.di_minus14),
        _fmt(ta.roc20),
        _fmt(ta.stddev20),
        _fmt(ta.atr20),
        _fmt(ta.ema21),
    ]
