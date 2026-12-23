from __future__ import annotations

import datetime as dt
import time
from pathlib import Path
from typing import List, Tuple

import pytest
from fastapi import HTTPException

from app.main import get_swing_chart, list_swing_charts
from app.models import Candle
from app.providers import SchwabLocalFileProvider
from app.swing_chart import (
    SWING_CSV_COLUMNS,
    SwingChart,
    build_all_swing_charts,
    compute_gann_swing_chart,
    export_swings_to_csv,
    load_swing_chart,
    save_all_swing_charts,
)


def _candles_from_hl(hl_pairs: List[Tuple[float, float]]) -> List[Candle]:
    start = dt.date(2026, 1, 1)
    out: List[Candle] = []
    for idx, (h, l) in enumerate(hl_pairs):
        mid = round((h + l) / 2.0, 4)
        out.append(
            Candle(
                time=(start + dt.timedelta(days=idx)).isoformat(),
                open=mid,
                high=h,
                low=l,
                close=mid,
                volume=1000,
            )
        )
    return out


def test_empty_and_single_candle():
    empty = compute_gann_swing_chart("TEST", [])
    assert empty.symbol == "TEST"
    assert empty.bar_count == 0
    assert empty.swings == []
    assert empty.latest_swing is None
    assert empty.current_direction is None

    one = compute_gann_swing_chart("TEST", _candles_from_hl([(105.0, 95.0)]))
    assert one.bar_count == 1
    assert one.swings == []


def test_invalid_swing_count():
    with pytest.raises(ValueError):
        compute_gann_swing_chart("TEST", [], swing_count=0)


def test_basic_three_bar_reversal_and_inside_bar_skip():
    # Up leg -> 1st down -> inside bar (skipped) -> 2nd down -> 3rd down (reverses!)
    # Then 3 up bars reverse back to up.
    candles = _candles_from_hl(
        [
            (102.0, 98.0),   # 0: start
            (105.0, 100.0),  # 1: up
            (110.0, 104.0),  # 2: up (swing high = 110)
            (108.0, 103.0),  # 3: down #1
            (107.0, 104.0),  # 4: inside bar (ignored)
            (106.0, 101.0),  # 5: down #2
            (104.0, 99.0),   # 6: down #3 -> confirms DOWN swing (low = 99)
            (105.0, 100.0),  # 7: up #1
            (107.0, 102.0),  # 8: up #2
            (109.0, 105.0),  # 9: up #3 -> confirms UP swing (high = 109)
        ]
    )
    chart = compute_gann_swing_chart("SYN", candles, swing_count=3, break_prev_swing=False)
    assert len(chart.swings) == 3

    s0, s1, s2 = chart.swings
    assert s0.direction == "up"
    assert s0.start_index == 0 and s0.end_index == 2
    assert s0.start_price == 98.0 and s0.end_price == 110.0
    assert s0.high == 110.0 and s0.low == 98.0
    assert s0.bars == 2 and s0.calendar_days == 2
    assert s0.swing_number == 1
    assert s0.retracement_pct is None
    assert s0.pivot_relation is None
    assert s0.total_volume == 3000 and s0.avg_volume == 1000.0
    assert s0.is_complete is True

    assert s1.direction == "down"
    assert s1.swing_number == 2
    assert s1.start_index == 2 and s1.end_index == 6
    assert s1.start_price == 110.0 and s1.end_price == 99.0
    assert s1.bars == 4 and s1.calendar_days == 4
    assert s1.retracement_pct == round(11.0 / 12.0 * 100.0, 2)
    assert s1.pivot_relation is None
    assert s1.is_complete is True

    assert s2.direction == "up"
    assert s2.swing_number == 3
    assert s2.start_index == 6 and s2.end_index == 9
    assert s2.start_price == 99.0 and s2.end_price == 109.0
    assert s2.pivot_relation == "LH"  # 109.0 < prior up swing high 110.0
    assert s2.is_complete is False

    assert len(chart.swing_highs) == 2
    assert len(chart.swing_lows) == 1
    assert chart.current_direction == "up"


def test_break_previous_swing_triggers_immediate_reversal():
    # Up swing from 100 to 110, then a single sharp down bar breaks below 100 -> reverses when break_prev_swing=True
    candles = _candles_from_hl(
        [
            (102.0, 100.0),  # 0
            (110.0, 104.0),  # 1: up swing high = 110
            (105.0, 95.0),   # 2: single down bar breaks below 100
        ]
    )
    chart_break = compute_gann_swing_chart("BRK", candles, swing_count=3, break_prev_swing=True)
    assert len(chart_break.swings) == 2
    assert chart_break.swings[1].direction == "down"
    assert chart_break.swings[1].end_price == 95.0

    chart_no_break = compute_gann_swing_chart("BRK", candles, swing_count=3, break_prev_swing=False)
    assert len(chart_no_break.swings) == 1
    assert chart_no_break.swings[0].direction == "up"


def test_spx_matches_optuma_gann_3_bar_swing_chart():
    """
    Verify exact pivot prices, dates, bar counts (B), and calendar days (C)
    against the Optuma Gann 3-Bar Swing chart of SPX through 2026-03-06.
    """
    stockdata = Path(__file__).resolve().parents[2] / "stockdata"
    spx_file = stockdata / "$spx_price_history.json"
    if not spx_file.exists():
        pytest.skip("$spx_price_history.json not found")

    prov = SchwabLocalFileProvider(stockdata)
    _, all_candles = prov.get_symbol_data("$SPX")
    candles = [c for c in all_candles if c.time <= "2026-03-06"]

    chart = SwingChart.from_candles("$SPX", candles, swing_count=3, break_prev_swing=True)

    # Expected swings from Optuma chart (Dec 26, 2025 high through Mar 3, 2026 low)
    expected = [
        ("down", "2025-12-26", 6945.77, "2026-01-02", 6824.31, 4, 7),
        ("up", "2026-01-02", 6824.31, "2026-01-12", 6986.33, 6, 10),
        ("down", "2026-01-12", 6986.33, "2026-01-20", 6789.05, 5, 8),
        ("up", "2026-01-20", 6789.05, "2026-01-28", 7002.28, 6, 8),
        ("down", "2026-01-28", 7002.28, "2026-02-05", 6780.13, 6, 8),
        ("up", "2026-02-05", 6780.13, "2026-02-11", 6993.48, 4, 6),
        ("down", "2026-02-11", 6993.48, "2026-03-03", 6710.42, 13, 20),
    ]

    actual = [
        (
            s.direction,
            s.start_date,
            round(s.start_price, 2),
            s.end_date,
            round(s.end_price, 2),
            s.bars,
            s.calendar_days,
        )
        for s in chart.swings[1:]
    ]
    assert actual == expected


def test_build_all_swing_charts_performance_and_invariants():
    stockdata = Path(__file__).resolve().parents[2] / "stockdata"
    if not stockdata.exists():
        pytest.skip("stockdata directory not found")

    t0 = time.perf_counter()
    charts = build_all_swing_charts(stockdata, swing_count=3)
    elapsed = time.perf_counter() - t0

    assert len(charts) > 0
    # Must comfortably beat the 5-second on-the-fly rebuild target
    assert elapsed < 5.0, f"Rebuilding all swing charts took {elapsed:.3f}s (expected < 5s)"

    for sym, chart in charts.items():
        assert chart.symbol == sym
        for prev, curr in zip(chart.swings, chart.swings[1:]):
            assert prev.direction != curr.direction
            assert prev.end_index == curr.start_index
            assert prev.end_date == curr.start_date
            assert prev.is_complete is True
        if chart.swings:
            assert chart.swings[-1].is_complete is False


def test_swings_api_endpoints():
    spx = get_swing_chart("$SPX", swing_count=3, break_prev_swing=True)
    assert spx.symbol == "$SPX"
    assert spx.swing_count == 3
    assert len(spx.swings) > 0

    all_charts = list_swing_charts(swing_count=3, break_prev_swing=True)
    assert len(all_charts) > 0

    with pytest.raises(HTTPException) as exc_info:
        get_swing_chart("DOESNOTEXIST_ZZZ", swing_count=3, break_prev_swing=True)
    assert exc_info.value.status_code == 404


def test_save_and_load_swing_json_roundtrip(tmp_path: Path):
    candles = _candles_from_hl(
        [
            (102.0, 98.0),
            (110.0, 104.0),
            (105.0, 95.0),
        ]
    )
    chart = compute_gann_swing_chart("RND", candles, swing_count=3, break_prev_swing=True)
    saved_path = chart.save_json(tmp_path / "rnd_swings.json")
    assert saved_path.exists()

    loaded = load_swing_chart(saved_path)
    assert loaded == chart


def test_swing_high_low_and_direction_analytics():
    # Empty chart returns None for all analytics
    empty = compute_gann_swing_chart("EMPTY", [])
    assert empty.highest_swing_price() is None
    assert empty.highest_swing_date() is None
    assert empty.days_since_highest_swing() is None
    assert empty.pct_from_highest_swing() is None
    assert empty.lowest_swing_price() is None
    assert empty.lowest_swing_date() is None
    assert empty.days_since_lowest_swing() is None
    assert empty.pct_from_lowest_swing() is None
    assert empty.most_recent_swing_direction() is None

    # Candles:
    # 0: 2026-01-01 (102, 98)  -> starts up swing from 98.0 (overall lowest!)
    # 1: 2026-01-02 (105, 100)
    # 2: 2026-01-03 (110, 104) -> highest swing = 110.0 on 2026-01-03
    # 3: 2026-01-04 (108, 103)
    # 4: 2026-01-05 (106, 101)
    # 5: 2026-01-06 (104, 99)  -> down swing low = 99.0 on 2026-01-06
    # 6: 2026-01-07 (105, 100)
    # 7: 2026-01-08 (107, 102)
    # 8: 2026-01-09 (109, 105) -> up swing high = 109.0, close = 107.0
    candles = _candles_from_hl(
        [
            (102.0, 98.0),
            (105.0, 100.0),
            (110.0, 104.0),
            (108.0, 103.0),
            (106.0, 101.0),
            (104.0, 99.0),
            (105.0, 100.0),
            (107.0, 102.0),
            (109.0, 105.0),
        ]
    )
    chart = compute_gann_swing_chart("ANA", candles, swing_count=3, break_prev_swing=False)
    assert chart.last_date == "2026-01-09"
    assert chart.last_close == 107.0
    assert chart.most_recent_swing_direction() == "up"

    # Highest swing: 110.0 on 2026-01-03 (6 calendar days before 2026-01-09)
    assert chart.highest_swing_price() == 110.0
    assert chart.highest_swing_date() == "2026-01-03"
    assert chart.days_since_highest_swing() == 6
    assert chart.pct_from_highest_swing() == round((107.0 - 110.0) / 110.0 * 100.0, 2)

    high_info = chart.highest_swing_info()
    assert high_info is not None
    assert high_info.kind == "high"
    assert high_info.swing_number == 1
    assert high_info.bars_since == 6

    # Lowest swing: 98.0 on 2026-01-01 (start of swing #1, 8 calendar days before 2026-01-09)
    assert chart.lowest_swing_price() == 98.0
    assert chart.lowest_swing_date() == "2026-01-01"
    assert chart.days_since_lowest_swing() == 8
    assert chart.pct_from_lowest_swing() == round((107.0 - 98.0) / 98.0 * 100.0, 2)

    # Custom current_price and as_of_date overrides
    assert chart.days_since_highest_swing(as_of_date="2026-01-13") == 10
    assert chart.days_since_lowest_swing(as_of_date=dt.date(2026, 1, 11)) == 10
    assert chart.pct_from_highest_swing(current_price=99.0) == -10.0
    assert chart.pct_from_lowest_swing(current_price=147.0) == 50.0


def test_swing_analytics_when_down_swing_starts_at_highest():
    candles = _candles_from_hl(
        [
            (120.0, 115.0),  # 0: 2026-01-01 (initial high = 120.0)
            (114.0, 108.0),  # 1: 2026-01-02 (down)
            (110.0, 100.0),  # 2: 2026-01-03 (down low = 100.0, close = 105.0)
        ]
    )
    chart = compute_gann_swing_chart("DWN", candles, swing_count=3, break_prev_swing=True)
    assert chart.most_recent_swing_direction() == "down"
    assert chart.highest_swing_price() == 120.0
    assert chart.highest_swing_date() == "2026-01-01"
    assert chart.days_since_highest_swing() == 2
    assert chart.pct_from_highest_swing() == -12.5
    assert chart.lowest_swing_price() == 100.0
    assert chart.lowest_swing_date() == "2026-01-03"
    assert chart.days_since_lowest_swing() == 0
    assert chart.pct_from_lowest_swing() == 5.0


def test_export_swings_to_csv(tmp_path: Path):
    import csv

    swings_dir = tmp_path / "swings"
    swings_dir.mkdir()

    c1 = compute_gann_swing_chart(
        "AAA",
        _candles_from_hl(
            [
                (102.0, 98.0),
                (110.0, 104.0),
                (105.0, 95.0),
            ]
        ),
        swing_count=3,
        break_prev_swing=True,
    )
    c2 = compute_gann_swing_chart(
        "ZZZ",
        _candles_from_hl(
            [
                (102.0, 98.0),
                (105.0, 100.0),
                (110.0, 104.0),
            ]
        ),
        swing_count=3,
        break_prev_swing=True,
    )
    c1.save_json(swings_dir / "aaa_swings.json")
    c2.save_json(swings_dir / "zzz_swings.json")

    csv_out = tmp_path / "CSV_Data.csv"
    out_path, count = export_swings_to_csv(swings_dir, csv_out)
    assert out_path == csv_out
    assert count == 2

    with csv_out.open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.reader(f))

    assert rows[0] == SWING_CSV_COLUMNS
    assert len(rows) == 3
    assert rows[1] == [
        "AAA",
        "100.00",
        "2026-01-03",
        "down",
        "110.00",
        "2026-01-02",
        "-9.09%",
        "95.00",
        "2026-01-03",
        "+5.26%",
    ]
    assert rows[2][0] == "ZZZ"
    assert rows[2][3] == "up"
