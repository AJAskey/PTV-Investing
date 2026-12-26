from __future__ import annotations

import csv
import datetime as dt
import json
import logging
import sys
from pathlib import Path
from typing import Dict, List, Literal, Optional, Sequence, Tuple

from pydantic import BaseModel, Field

_SRC_DIR = Path(__file__).resolve().parents[2] / "src"
if _SRC_DIR.is_dir() and str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

try:
    import gen_logging
except ImportError:
    gen_logging = None

from app.models import Candle
from app.providers import SchwabLocalFileProvider

SwingDirection = Literal["up", "down"]
PivotRelation = Literal["HH", "LH", "EH", "HL", "LL", "EL"]

logger = (
    gen_logging.setup_logging(logger_name="Swing_Chart")
    if gen_logging is not None
    else logging.getLogger("Swing_Chart")
)


class Swing(BaseModel):
    """A single directional leg (up or down) of a Gann N-bar swing chart."""

    swing_number: int = 1  # 1-based sequence number within the SwingChart
    direction: SwingDirection
    start_date: str  # YYYY-MM-DD
    end_date: str  # YYYY-MM-DD
    start_index: int
    end_index: int
    start_price: float
    end_price: float
    high: float
    low: float
    bars: int  # Number of bars from start_index to end_index (Optuma 'B')
    calendar_days: int  # Calendar days from start_date to end_date (Optuma 'C')
    price_change: float
    price_change_pct: float
    retracement_pct: Optional[float] = (
        None  # % of previous swing's price range retraced
    )
    pivot_relation: Optional[PivotRelation] = (
        None  # HH/LH/EH (up) or HL/LL/EL (down) vs prior same-dir swing
    )
    total_volume: int = 0
    avg_volume: float = 0.0
    is_complete: bool = True


class SwingExtreme(BaseModel):
    """Summary of the highest or lowest swing level on a SwingChart."""

    kind: Literal["high", "low"]
    price: float
    date: str  # YYYY-MM-DD
    bar_index: int
    swing_number: int
    days_since: (
        int  # Calendar days from `date` to reference date (`last_date` or `as_of_date`)
    )
    bars_since: int  # Trading bars from `bar_index` to the last bar in the chart
    pct_from_level: Optional[float] = None  # (current_price - price) / price * 100
    swing: Swing


class SwingChart(BaseModel):
    """
    Gann N-bar swing chart computed from a symbol's price history.

    Holds the ordered list of alternating up/down Swing legs so downstream
    analyzers can inspect highs, lows, start/stop date & index ranges, bar
    counts, calendar days, retracements, pivot structure (HH/HL/LH/LL),
    volume, and price moves.
    """

    symbol: str
    swing_count: int = 3
    break_prev_swing: bool = True
    bar_count: int = 0
    first_date: Optional[str] = None
    last_date: Optional[str] = None
    last_close: Optional[float] = None
    swings: List[Swing] = Field(default_factory=list)

    @property
    def up_swings(self) -> List[Swing]:
        """All upward swing legs (each ends at a swing high)."""
        return [s for s in self.swings if s.direction == "up"]

    @property
    def down_swings(self) -> List[Swing]:
        """All downward swing legs (each ends at a swing low)."""
        return [s for s in self.swings if s.direction == "down"]

    @property
    def swing_highs(self) -> List[Swing]:
        """Alias for up_swings: each entry's `high`/`end_price` is a swing high with its start/end range."""
        return self.up_swings

    @property
    def swing_lows(self) -> List[Swing]:
        """Alias for down_swings: each entry's `low`/`end_price` is a swing low with its start/end range."""
        return self.down_swings

    @property
    def latest_swing(self) -> Optional[Swing]:
        """The most recent (currently active) swing leg, if any."""
        return self.swings[-1] if self.swings else None

    @property
    def current_direction(self) -> Optional[SwingDirection]:
        """Direction ('up' or 'down') of the latest swing leg."""
        return self.swings[-1].direction if self.swings else None

    def most_recent_swing_direction(self) -> Optional[SwingDirection]:
        """Return 'up' or 'down' for the most recent swing leg (or None if no swings)."""
        return self.current_direction

    def _resolve_ref_date(self, as_of_date: Optional[str | dt.date] = None) -> str:
        if as_of_date is not None:
            return (
                as_of_date.isoformat()
                if isinstance(as_of_date, dt.date)
                else str(as_of_date)
            )
        if self.last_date:
            return self.last_date
        if self.swings:
            return self.swings[-1].end_date
        return dt.date.today().isoformat()

    def _resolve_current_price(
        self, current_price: Optional[float] = None
    ) -> Optional[float]:
        if current_price is not None:
            return float(current_price)
        if self.last_close is not None:
            return float(self.last_close)
        if self.swings:
            return float(self.swings[-1].end_price)
        return None

    def _find_extreme(
        self,
        kind: Literal["high", "low"],
        current_price: Optional[float] = None,
        as_of_date: Optional[str | dt.date] = None,
    ) -> Optional[SwingExtreme]:
        if not self.swings:
            return None

        best: Optional[tuple[float, int, bool, str, Swing]] = None
        for s in self.swings:
            if kind == "high":
                if s.direction == "up":
                    price, date_str, bar_idx, is_native = (
                        s.end_price,
                        s.end_date,
                        s.end_index,
                        True,
                    )
                else:
                    price, date_str, bar_idx, is_native = (
                        s.start_price,
                        s.start_date,
                        s.start_index,
                        False,
                    )
                score = (price, bar_idx, is_native)
                best_score = (best[0], best[1], best[2]) if best is not None else None
            else:
                if s.direction == "down":
                    price, date_str, bar_idx, is_native = (
                        s.end_price,
                        s.end_date,
                        s.end_index,
                        True,
                    )
                else:
                    price, date_str, bar_idx, is_native = (
                        s.start_price,
                        s.start_date,
                        s.start_index,
                        False,
                    )
                score = (-price, bar_idx, is_native)
                best_score = (-best[0], best[1], best[2]) if best is not None else None

            if best_score is None or score > best_score:
                best = (price, bar_idx, is_native, date_str, s)

        assert best is not None
        price, bar_idx, _, date_str, swing = best
        ref_date = self._resolve_ref_date(as_of_date)
        days_since = _calendar_days(date_str, ref_date)
        bars_since = max(0, (self.bar_count - 1) - bar_idx) if self.bar_count > 0 else 0

        cur_price = self._resolve_current_price(current_price)
        pct_from_level: Optional[float] = None
        if cur_price is not None and price != 0:
            pct_from_level = round((cur_price - price) / price * 100.0, 2)

        return SwingExtreme(
            kind=kind,
            price=price,
            date=date_str,
            bar_index=bar_idx,
            swing_number=swing.swing_number,
            days_since=days_since,
            bars_since=bars_since,
            pct_from_level=pct_from_level,
            swing=swing,
        )

    def highest_swing_info(
        self,
        current_price: Optional[float] = None,
        as_of_date: Optional[str | dt.date] = None,
    ) -> Optional[SwingExtreme]:
        """Return full details (price, date, days_since, pct_from_level, swing) for the highest swing."""
        return self._find_extreme(
            "high", current_price=current_price, as_of_date=as_of_date
        )

    def highest_swing_price(self) -> Optional[float]:
        """Return the price level of the highest swing."""
        info = self.highest_swing_info()
        return info.price if info else None

    def highest_swing_date(self) -> Optional[str]:
        """Return the YYYY-MM-DD date when the highest swing reached its high."""
        info = self.highest_swing_info()
        return info.date if info else None

    def days_since_highest_swing(
        self, as_of_date: Optional[str | dt.date] = None
    ) -> Optional[int]:
        """Return calendar days since the highest swing reached its high."""
        info = self.highest_swing_info(as_of_date=as_of_date)
        return info.days_since if info else None

    def pct_from_highest_swing(
        self, current_price: Optional[float] = None
    ) -> Optional[float]:
        """Return percentage difference of `current_price` (default: `last_close`) from the highest swing."""
        info = self.highest_swing_info(current_price=current_price)
        return info.pct_from_level if info else None

    def lowest_swing_info(
        self,
        current_price: Optional[float] = None,
        as_of_date: Optional[str | dt.date] = None,
    ) -> Optional[SwingExtreme]:
        """Return full details (price, date, days_since, pct_from_level, swing) for the lowest swing."""
        return self._find_extreme(
            "low", current_price=current_price, as_of_date=as_of_date
        )

    def lowest_swing_price(self) -> Optional[float]:
        """Return the price level of the lowest swing."""
        info = self.lowest_swing_info()
        return info.price if info else None

    def lowest_swing_date(self) -> Optional[str]:
        """Return the YYYY-MM-DD date when the lowest swing reached its low."""
        info = self.lowest_swing_info()
        return info.date if info else None

    def days_since_lowest_swing(
        self, as_of_date: Optional[str | dt.date] = None
    ) -> Optional[int]:
        """Return calendar days since the lowest swing reached its low."""
        info = self.lowest_swing_info(as_of_date=as_of_date)
        return info.days_since if info else None

    def pct_from_lowest_swing(
        self, current_price: Optional[float] = None
    ) -> Optional[float]:
        """Return percentage difference of `current_price` (default: `last_close`) from the lowest swing."""
        info = self.lowest_swing_info(current_price=current_price)
        return info.pct_from_level if info else None

    def save_json(self, output_path: str | Path) -> Path:
        """Write this SwingChart as pretty-printed JSON to `output_path`."""
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.model_dump_json(indent=2) + "\n", encoding="utf-8")
        return path

    @classmethod
    def load_json(cls, json_path: str | Path) -> "SwingChart":
        """Load a previously saved SwingChart JSON file back into a SwingChart object."""
        path = Path(json_path)
        return cls.model_validate_json(path.read_text(encoding="utf-8"))

    @classmethod
    def from_candles(
        cls,
        symbol: str,
        candles: Sequence[Candle],
        swing_count: int = 3,
        break_prev_swing: bool = True,
    ) -> "SwingChart":
        """Build a SwingChart from chronologically ordered Candle objects."""
        return compute_gann_swing_chart(
            symbol=symbol,
            candles=candles,
            swing_count=swing_count,
            break_prev_swing=break_prev_swing,
        )

    @classmethod
    def from_price_history_file(
        cls,
        json_path: str | Path,
        symbol: Optional[str] = None,
        swing_count: int = 3,
        break_prev_swing: bool = True,
    ) -> "SwingChart":
        """Load a Schwab *_price_history.json file and build its SwingChart."""
        path = Path(json_path)
        raw = json.loads(path.read_text(encoding="utf-8"))
        raw_candles = raw if isinstance(raw, list) else raw.get("candles", [])
        candles = SchwabLocalFileProvider._parse_candles(raw_candles)

        resolved_symbol = symbol
        if not resolved_symbol and isinstance(raw, dict) and raw.get("symbol"):
            resolved_symbol = str(raw["symbol"]).strip().upper()
        if not resolved_symbol:
            name = path.name
            if name.lower().endswith("_price_history.json"):
                resolved_symbol = name[: -len("_price_history.json")].upper()
            else:
                resolved_symbol = path.stem.upper()

        return cls.from_candles(
            symbol=resolved_symbol,
            candles=candles,
            swing_count=swing_count,
            break_prev_swing=break_prev_swing,
        )


def _calendar_days(start_iso: str, end_iso: str) -> int:
    start_d = dt.date.fromisoformat(start_iso)
    end_d = dt.date.fromisoformat(end_iso)
    return (end_d - start_d).days


def _pivot_relation(
    direction: SwingDirection,
    end_price: float,
    prior_same_dir_end: Optional[float],
) -> Optional[PivotRelation]:
    if prior_same_dir_end is None:
        return None
    if direction == "up":
        if end_price > prior_same_dir_end:
            return "HH"
        if end_price < prior_same_dir_end:
            return "LH"
        return "EH"
    else:
        if end_price > prior_same_dir_end:
            return "HL"
        if end_price < prior_same_dir_end:
            return "LL"
        return "EL"


def _make_swing(
    swing_number: int,
    direction: SwingDirection,
    candles: Sequence[Candle],
    start_idx: int,
    end_idx: int,
    start_price: float,
    end_price: float,
    is_complete: bool,
    prev_swing_range: Optional[float],
    prior_same_dir_end: Optional[float],
) -> Swing:
    start_date = candles[start_idx].time
    end_date = candles[end_idx].time
    change = round(end_price - start_price, 4)
    change_pct = round((change / start_price * 100.0) if start_price else 0.0, 4)

    retracement_pct: Optional[float] = None
    if prev_swing_range is not None and prev_swing_range > 0:
        retracement_pct = round(
            abs(end_price - start_price) / prev_swing_range * 100.0, 2
        )

    leg_candles = candles[start_idx : end_idx + 1]
    total_vol = sum(c.volume for c in leg_candles)
    avg_vol = round(total_vol / len(leg_candles), 2) if leg_candles else 0.0

    return Swing(
        swing_number=swing_number,
        direction=direction,
        start_date=start_date,
        end_date=end_date,
        start_index=start_idx,
        end_index=end_idx,
        start_price=round(start_price, 4),
        end_price=round(end_price, 4),
        high=round(max(start_price, end_price), 4),
        low=round(min(start_price, end_price), 4),
        bars=end_idx - start_idx,
        calendar_days=_calendar_days(start_date, end_date),
        price_change=change,
        price_change_pct=change_pct,
        retracement_pct=retracement_pct,
        pivot_relation=_pivot_relation(direction, end_price, prior_same_dir_end),
        total_volume=total_vol,
        avg_volume=avg_vol,
        is_complete=is_complete,
    )


def compute_gann_swing_chart(
    symbol: str,
    candles: Sequence[Candle],
    swing_count: int = 3,
    break_prev_swing: bool = True,
) -> SwingChart:
    """
    Compute a Gann N-bar swing chart (default 3-bar) from chronologically sorted candles.

    Rules (matching Optuma's Gann 3-Bar Swing):
      - Compare each bar's high/low against the last non-inside reference bar:
          * Up bar:      high > ref_high and low >= ref_low
          * Down bar:    low < ref_low  and high <= ref_high
          * Inside bar:  high <= ref_high and low >= ref_low (skipped; reference bar unchanged)
          * Outside bar: high > ref_high and low < ref_low
      - While in an UP swing:
          * Higher highs extend the swing high and reset the counter-trend down-bar count.
          * Consecutive down bars increment the down-bar count.
          * The swing reverses to DOWN when `down_count >= swing_count`, or (when
            `break_prev_swing=True`) when `bar.low < current_swing.start_price`.
      - While in a DOWN swing (symmetric):
          * Lower lows extend the swing low and reset the counter-trend up-bar count.
          * Consecutive up bars increment the up-bar count.
          * The swing reverses to UP when `up_count >= swing_count`, or (when
            `break_prev_swing=True`) when `bar.high > current_swing.start_price`.
    """
    if swing_count < 1:
        raise ValueError("swing_count must be >= 1")

    clean_symbol = symbol.strip().upper()
    n = len(candles)
    if n == 0:
        return SwingChart(
            symbol=clean_symbol,
            swing_count=swing_count,
            break_prev_swing=break_prev_swing,
            bar_count=0,
        )

    if n == 1:
        return SwingChart(
            symbol=clean_symbol,
            swing_count=swing_count,
            break_prev_swing=break_prev_swing,
            bar_count=1,
            first_date=candles[0].time,
            last_date=candles[0].time,
            last_close=round(candles[0].close, 4),
        )

    # Raw mutable swing records: [direction, start_idx, end_idx, start_price, end_price]
    raw_swings: List[list] = []
    direction: Optional[SwingDirection] = None
    ref_h = candles[0].high
    ref_l = candles[0].low
    up_count = 0
    down_count = 0

    for i in range(1, n):
        c = candles[i]
        h = c.high
        l = c.low
        is_higher_h = h > ref_h
        is_lower_l = l < ref_l

        # Inside bar: skip without altering ref_h/ref_l or consecutive counters
        if not is_higher_h and not is_lower_l:
            continue

        if direction is None:
            if is_higher_h and not is_lower_l:
                direction = "up"
                raw_swings.append(["up", 0, i, candles[0].low, h])
            elif is_lower_l and not is_higher_h:
                direction = "down"
                raw_swings.append(["down", 0, i, candles[0].high, l])
            else:
                # Initial outside bar: resolve direction by close vs open
                if c.close >= c.open:
                    direction = "up"
                    raw_swings.append(["up", 0, i, candles[0].low, h])
                else:
                    direction = "down"
                    raw_swings.append(["down", 0, i, candles[0].high, l])
            ref_h, ref_l = h, l
            continue

        cur = raw_swings[-1]

        if direction == "up":
            prev_swing_low = cur[3]
            if is_higher_h and not is_lower_l:
                down_count = 0
                if h >= cur[4]:
                    cur[2] = i
                    cur[4] = h
            elif is_lower_l and not is_higher_h:
                down_count += 1
                if down_count >= swing_count or (
                    break_prev_swing and l < prev_swing_low
                ):
                    direction = "down"
                    down_count = 0
                    up_count = 0
                    raw_swings.append(["down", cur[2], i, cur[4], l])
            else:
                # Outside bar during an up swing
                if h >= cur[4]:
                    cur[2] = i
                    cur[4] = h
                    down_count = 0
                else:
                    down_count += 1
                if down_count >= swing_count or (
                    break_prev_swing and l < prev_swing_low
                ):
                    direction = "down"
                    down_count = 0
                    up_count = 0
                    raw_swings.append(["down", cur[2], i, cur[4], l])
        else:
            prev_swing_high = cur[3]
            if is_lower_l and not is_higher_h:
                up_count = 0
                if l <= cur[4]:
                    cur[2] = i
                    cur[4] = l
            elif is_higher_h and not is_lower_l:
                up_count += 1
                if up_count >= swing_count or (
                    break_prev_swing and h > prev_swing_high
                ):
                    direction = "up"
                    up_count = 0
                    down_count = 0
                    raw_swings.append(["up", cur[2], i, cur[4], h])
            else:
                # Outside bar during a down swing
                if l <= cur[4]:
                    cur[2] = i
                    cur[4] = l
                    up_count = 0
                else:
                    up_count += 1
                if up_count >= swing_count or (
                    break_prev_swing and h > prev_swing_high
                ):
                    direction = "up"
                    up_count = 0
                    down_count = 0
                    raw_swings.append(["up", cur[2], i, cur[4], h])

        ref_h, ref_l = h, l

    swings: List[Swing] = []
    for idx, rec in enumerate(raw_swings):
        prev_range = (
            abs(raw_swings[idx - 1][4] - raw_swings[idx - 1][3]) if idx >= 1 else None
        )
        prior_same_end = raw_swings[idx - 2][4] if idx >= 2 else None
        swings.append(
            _make_swing(
                swing_number=idx + 1,
                direction=rec[0],
                candles=candles,
                start_idx=rec[1],
                end_idx=rec[2],
                start_price=rec[3],
                end_price=rec[4],
                is_complete=(idx < len(raw_swings) - 1),
                prev_swing_range=prev_range,
                prior_same_dir_end=prior_same_end,
            )
        )

    return SwingChart(
        symbol=clean_symbol,
        swing_count=swing_count,
        break_prev_swing=break_prev_swing,
        bar_count=n,
        first_date=candles[0].time,
        last_date=candles[-1].time,
        last_close=round(candles[-1].close, 4),
        swings=swings,
    )


def build_all_swing_charts(
    stockdata_dir: str | Path,
    swing_count: int = 3,
    break_prev_swing: bool = True,
) -> Dict[str, SwingChart]:
    """
    Build SwingChart objects in memory for every *_price_history.json file in `stockdata_dir`.

    Returns a dict keyed by uppercase symbol (e.g. {'$SPX': SwingChart(...), 'AAPL': ...}).
    """
    base = Path(stockdata_dir)
    if not base.exists():
        return {}

    charts: Dict[str, SwingChart] = {}
    for path in sorted(base.glob("*_price_history.json")):
        sym = path.name[: -len("_price_history.json")].upper()
        try:
            chart = SwingChart.from_price_history_file(
                path,
                symbol=sym,
                swing_count=swing_count,
                break_prev_swing=break_prev_swing,
            )
            charts[chart.symbol] = chart
        except Exception:
            continue
    return charts


def save_all_swing_charts(
    stockdata_dir: str | Path,
    output_dir: str | Path,
    swing_count: int = 3,
    break_prev_swing: bool = True,
) -> Dict[str, Path]:
    """
    Build SwingCharts for every *_price_history.json in `stockdata_dir` and write
    one `<symbol>_swings.json` file per symbol into `output_dir`.
    """
    charts = build_all_swing_charts(
        stockdata_dir=stockdata_dir,
        swing_count=swing_count,
        break_prev_swing=break_prev_swing,
    )
    out_base = Path(output_dir)
    out_base.mkdir(parents=True, exist_ok=True)

    written: Dict[str, Path] = {}
    for sym, chart in charts.items():
        out_path = out_base / f"{sym.lower()}_swings.json"
        chart.save_json(out_path)
        written[sym] = out_path
    return written


def load_swing_chart(json_path: str | Path) -> SwingChart:
    """Load a saved `<symbol>_swings.json` file into a SwingChart object."""
    return SwingChart.load_json(json_path)


SWING_CSV_COLUMNS = [
    "Symbol",
    "current price",
    "date",
    "swing direction",
    "high",
    "high date",
    "off high",
    "low",
    "low date",
    "off low",
]


def swing_chart_summary_row(chart: SwingChart) -> List[str]:
    """Build a single CSV summary row for a SwingChart."""
    high = chart.highest_swing_info()
    low = chart.lowest_swing_info()
    direction = chart.most_recent_swing_direction() or ""

    current_price = f"{chart.last_close:.2f}" if chart.last_close is not None else ""
    last_date = chart.last_date or ""

    high_price = f"{high.price:.2f}" if high else ""
    high_date = high.date if high else ""
    off_high = (
        f"{high.pct_from_level:+.2f}%"
        if (high and high.pct_from_level is not None)
        else ""
    )

    low_price = f"{low.price:.2f}" if low else ""
    low_date = low.date if low else ""
    off_low = (
        f"{low.pct_from_level:+.2f}%"
        if (low and low.pct_from_level is not None)
        else ""
    )

    logger.info(
        f"swing_chart_summary_row 709\n{chart.symbol}: current={current_price}, last_date={last_date}, "
        f"direction={direction}, high={high_price} ({high_date}, {off_high}), "
        f"low={low_price} ({low_date}, {off_low})"
    )

    return [
        chart.symbol,
        current_price,
        last_date,
        direction,
        high_price,
        high_date,
        off_high,
        low_price,
        low_date,
        off_low,
    ]


def export_swings_to_csv(
    swings_dir: str | Path,
    output_csv: str | Path,
    stockdata_dir: Optional[str | Path] = None,
) -> Tuple[Path, int]:
    """
    Read every `*_swings.json` file in `swings_dir` and write a summary CSV to `output_csv`.

    When `stockdata_dir` is provided, also computes technical analysis indicators
    (ADX14, Di+14, Di-14, ROC20, StdDev20, ATR20) from matching `*_price_history.json`
    files and appends them as additional columns.

    Returns `(output_path, row_count)`.
    """
    from app.ta_summary import TA_CSV_COLUMNS, build_all_ta_summaries, ta_summary_row

    src_dir = Path(swings_dir)
    out_path = Path(output_csv)
    if not src_dir.exists():
        raise FileNotFoundError(f"Swings directory not found: {src_dir}")

    ta_by_symbol = build_all_ta_summaries(stockdata_dir) if stockdata_dir else {}
    include_ta = stockdata_dir is not None

    rows: List[List[str]] = []
    for path in sorted(src_dir.glob("*_swings.json")):
        try:
            chart = SwingChart.load_json(path)
        except Exception:
            continue
        row = swing_chart_summary_row(chart)
        if include_ta:
            row.extend(ta_summary_row(ta_by_symbol.get(chart.symbol.upper())))
        rows.append(row)

    rows.sort(key=lambda r: r[0])

    columns = SWING_CSV_COLUMNS + TA_CSV_COLUMNS if include_ta else SWING_CSV_COLUMNS
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(columns)
        writer.writerows(rows)

    return out_path, len(rows)
