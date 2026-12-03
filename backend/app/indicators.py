from __future__ import annotations

from typing import List, Optional
from app.models import Candle, SeriesPoint, SwingLabel


def compute_sma(candles: List[Candle], period: int, field: str = "close") -> List[SeriesPoint]:
    """Simple Moving Average computed on the full candle history."""
    if period <= 0 or len(candles) < period:
        return []
    values = [float(getattr(c, field)) for c in candles]
    out: List[SeriesPoint] = []
    window_sum = sum(values[:period])
    out.append(SeriesPoint(time=candles[period - 1].time, value=round(window_sum / period, 4)))
    for i in range(period, len(values)):
        window_sum += values[i] - values[i - period]
        out.append(SeriesPoint(time=candles[i].time, value=round(window_sum / period, 4)))
    return out


def compute_ema(candles: List[Candle], period: int, field: str = "close") -> List[SeriesPoint]:
    """Exponential Moving Average seeded with the initial SMA(period)."""
    if period <= 0 or len(candles) < period:
        return []
    values = [float(getattr(c, field)) for c in candles]
    k = 2.0 / (period + 1.0)
    ema_val = sum(values[:period]) / period
    out: List[SeriesPoint] = [SeriesPoint(time=candles[period - 1].time, value=round(ema_val, 4))]
    for i in range(period, len(values)):
        ema_val = (values[i] - ema_val) * k + ema_val
        out.append(SeriesPoint(time=candles[i].time, value=round(ema_val, 4)))
    return out


def detect_swing_labels(candles: List[Candle], lookback: int = 5) -> List[SwingLabel]:
    """Detect local swing highs and swing lows similar to StockCharts price labels."""
    n = len(candles)
    if n < lookback * 2 + 1:
        return []
    labels: List[SwingLabel] = []
    for i in range(lookback, n - lookback):
        c = candles[i]
        left = candles[i - lookback : i]
        right = candles[i + 1 : i + lookback + 1]
        if all(c.high > x.high for x in left) and all(c.high >= x.high for x in right):
            labels.append(SwingLabel(time=c.time, price=round(c.high, 2), kind="high"))
        if all(c.low < x.low for x in left) and all(c.low <= x.low for x in right):
            labels.append(SwingLabel(time=c.time, price=round(c.low, 2), kind="low"))
    return labels
