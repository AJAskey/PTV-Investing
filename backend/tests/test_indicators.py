from pathlib import Path
from app.indicators import compute_ema, compute_sma, detect_swing_labels
from app.models import Candle
from app.providers import SchwabLocalFileProvider


def _make_candles(closes: list[float]) -> list[Candle]:
    return [
        Candle(
            time=f"2026-01-{i+1:02d}",
            open=v,
            high=v + 1.0,
            low=v - 1.0,
            close=v,
            volume=1000 * (i + 1),
        )
        for i, v in enumerate(closes)
    ]


def test_sma_basic():
    candles = _make_candles([10.0, 20.0, 30.0, 40.0, 50.0])
    res = compute_sma(candles, 3)
    assert [p.value for p in res] == [20.0, 30.0, 40.0]


def test_ema_basic():
    candles = _make_candles([10.0, 20.0, 30.0, 40.0])
    res = compute_ema(candles, 3)
    assert res[0].value == 20.0
    # k = 2/(3+1) = 0.5 -> next EMA = (40 - 20)*0.5 + 20 = 30.0
    assert res[1].value == 30.0


def test_local_schwab_aiq():
    stockdata = Path(__file__).resolve().parents[2] / "stockdata"
    if not (stockdata / "aiq_price_history.json").exists():
        return
    prov = SchwabLocalFileProvider(stockdata)
    summary, candles = prov.get_symbol_data("AIQ")
    assert summary.symbol == "AIQ"
    assert len(candles) > 150
    assert len(compute_sma(candles, 150)) == len(candles) - 149
    assert len(compute_sma(candles, 65, "volume")) == len(candles) - 64
    assert len(detect_swing_labels(candles)) > 0
