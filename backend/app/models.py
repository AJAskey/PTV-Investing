from __future__ import annotations

from typing import List, Optional
from pydantic import BaseModel


class Candle(BaseModel):
    time: str  # YYYY-MM-DD (UTC trading date)
    open: float
    high: float
    low: float
    close: float
    volume: int


class SeriesPoint(BaseModel):
    time: str
    value: float


class SwingLabel(BaseModel):
    time: str
    price: float
    kind: str  # "high" or "low"


class SymbolSummary(BaseModel):
    symbol: str
    name: str
    exchange: str
    last_date: str
    open: float
    high: float
    low: float
    close: float
    prev_close: float
    change: float
    change_pct: float
    volume: int
    bar_count: int
    bid: Optional[float] = None
    ask: Optional[float] = None
    market_cap: Optional[float] = None
    pe_ratio: Optional[float] = None
    eps: Optional[float] = None
    div_amount: Optional[float] = None
    div_yield: Optional[float] = None
    week52_high: Optional[float] = None
    week52_low: Optional[float] = None


class SymbolListItem(BaseModel):
    symbol: str
    name: str
    close: float
    change_pct: float
    last_date: str
    bar_count: int


class ChartIndicators(BaseModel):
    ema21: List[SeriesPoint]
    sma50: List[SeriesPoint]
    sma150: List[SeriesPoint]
    vol_ma65: List[SeriesPoint]
    swing_labels: List[SwingLabel]


class ChartResponse(BaseModel):
    summary: SymbolSummary
    candles: List[Candle]
    indicators: ChartIndicators
