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


class OverlayTogglesModel(BaseModel):
    ema21: bool = False
    sma50: bool = False
    sma150: bool = False
    volMa65: bool = True
    priceLabels: bool = False
    zigzag: bool = False


class OctaveBoxConfig(BaseModel):
    start_date: str  # YYYY-MM-DD (left edge of initial box)
    end_date: str  # YYYY-MM-DD (right edge of initial box)
    low_price: float  # bottom edge of box
    high_price: float  # top edge of box
    divisions: int = 8  # 8 equal sections (7 interior lines)
    duplicate_right: bool = True
    show_diagonals: bool = True
    grid_color: str = "#000000"
    grid_width: float = 1.0
    diagonal_color: str = "#9ca3af"
    diagonal_width: float = 1.0


class WaveLabel(BaseModel):
    label: str  # "1", "2", "3", "4", "5", "A", "B", "C"
    date: str  # YYYY-MM-DD
    price: float


class SavedChartState(BaseModel):
    version: int = 1
    symbol: str
    updated_at: Optional[str] = None
    range: str = "90D"
    toggles: OverlayTogglesModel = OverlayTogglesModel()
    zigzag_pct: float = 5.0
    octave_box: Optional[OctaveBoxConfig] = None
    wave_labels: List[WaveLabel] = []
    notes: str = ""


class SavedChartStateResponse(BaseModel):
    exists: bool
    filename: str
    path: str
    state: Optional[SavedChartState] = None
