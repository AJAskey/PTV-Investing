from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import List

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from app.indicators import compute_ema, compute_sma, detect_swing_labels
from app.models import (
    ChartIndicators,
    ChartResponse,
    SavedChartState,
    SavedChartStateResponse,
    SymbolListItem,
)
from app.providers import SchwabLocalFileProvider
from app.swing_chart import (
    SwingChart,
    build_all_swing_charts,
    compute_gann_swing_chart,
    load_swing_chart,
)

STOCKDATA_DIR = Path(
    os.environ.get(
        "PTV_STOCKDATA_DIR", str(Path(__file__).resolve().parents[2] / "stockdata")
    )
)
CHARTS_DIR = Path(
    os.environ.get(
        "PTV_CHARTS_DIR", str(Path(__file__).resolve().parents[2] / "charts")
    )
)
SWINGS_DIR = Path(
    os.environ.get(
        "PTV_SWINGS_DIR", str(Path(__file__).resolve().parents[2] / "swings")
    )
)

app = FastAPI(
    title="PTV Investing Charting API",
    version="0.1.0",
    description="Market data & technical indicator API for PTV Investing.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

provider = SchwabLocalFileProvider(STOCKDATA_DIR)


@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
        "stockdata_dir": str(STOCKDATA_DIR),
        "stockdata_exists": STOCKDATA_DIR.exists(),
        "charts_dir": str(CHARTS_DIR),
        "charts_dir_exists": CHARTS_DIR.exists(),
    }


@app.get("/api/symbols", response_model=List[SymbolListItem])
def list_symbols() -> List[SymbolListItem]:
    return provider.list_symbols()


@app.get("/api/chart/{symbol}", response_model=ChartResponse)
def get_chart(symbol: str) -> ChartResponse:
    try:
        summary, candles = provider.get_symbol_data(symbol)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    indicators = ChartIndicators(
        ema21=compute_ema(candles, 21, "close"),
        sma50=compute_sma(candles, 50, "close"),
        sma150=compute_sma(candles, 150, "close"),
        vol_ma65=compute_sma(candles, 65, "volume"),
        swing_labels=detect_swing_labels(candles, lookback=5),
    )
    return ChartResponse(summary=summary, candles=candles, indicators=indicators)


@app.get("/api/swings", response_model=List[SwingChart])
def list_swing_charts(
    swing_count: int = Query(default=3, ge=1, le=20),
    break_prev_swing: bool = Query(default=True),
) -> List[SwingChart]:
    charts = build_all_swing_charts(
        STOCKDATA_DIR,
        swing_count=swing_count,
        break_prev_swing=break_prev_swing,
    )
    return list(charts.values())


@app.get("/api/swings/{symbol}", response_model=SwingChart)
def get_swing_chart(
    symbol: str,
    swing_count: int = Query(default=3, ge=1, le=20),
    break_prev_swing: bool = Query(default=True),
) -> SwingChart:
    clean_sym = symbol.strip().upper()
    saved_path = SWINGS_DIR / f"{clean_sym.lower()}_swings.json"
    if saved_path.exists():
        try:
            loaded = load_swing_chart(saved_path)
            if (
                loaded.swing_count == swing_count
                and loaded.break_prev_swing == break_prev_swing
            ):
                return loaded
        except Exception:
            pass

    try:
        summary, candles = provider.get_symbol_data(symbol)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return compute_gann_swing_chart(
        symbol=summary.symbol,
        candles=candles,
        swing_count=swing_count,
        break_prev_swing=break_prev_swing,
    )


def _safe_chart_filename(symbol: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9._-]", "_", symbol.strip()).strip("._")
    if not clean:
        raise HTTPException(status_code=400, detail="Invalid symbol name.")
    return f"{clean.lower()}_chart.json"


def _resolve_chart_path(symbol: str) -> Path:
    filename = _safe_chart_filename(symbol)
    default_path = CHARTS_DIR / filename
    if default_path.exists():
        return default_path
    if CHARTS_DIR.exists():
        target_lower = filename.lower()
        for entry in CHARTS_DIR.iterdir():
            if entry.is_file() and entry.name.lower() == target_lower:
                return entry
    return default_path


@app.get("/api/charts/{symbol}/state", response_model=SavedChartStateResponse)
def get_chart_state(symbol: str) -> SavedChartStateResponse:
    path = _resolve_chart_path(symbol)
    if not path.exists():
        return SavedChartStateResponse(
            exists=False,
            filename=path.name,
            path=str(path),
            state=None,
        )
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        state = SavedChartState.model_validate(raw)
    except Exception as exc:
        raise HTTPException(
            status_code=422, detail=f"Invalid chart JSON in {path.name}: {exc}"
        ) from exc

    return SavedChartStateResponse(
        exists=True,
        filename=path.name,
        path=str(path),
        state=state,
    )


@app.put("/api/charts/{symbol}/state", response_model=SavedChartStateResponse)
def save_chart_state(symbol: str, payload: SavedChartState) -> SavedChartStateResponse:
    CHARTS_DIR.mkdir(parents=True, exist_ok=True)
    path = _resolve_chart_path(symbol)
    normalized = payload.model_copy(
        update={
            "symbol": symbol.upper(),
            "updated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        }
    )
    path.write_text(
        json.dumps(normalized.model_dump(), indent=2) + "\n",
        encoding="utf-8",
    )
    return SavedChartStateResponse(
        exists=True,
        filename=path.name,
        path=str(path),
        state=normalized,
    )


@app.delete("/api/charts/{symbol}/state", response_model=SavedChartStateResponse)
def delete_chart_state(symbol: str) -> SavedChartStateResponse:
    path = _resolve_chart_path(symbol)
    if path.exists():
        path.unlink()
    return SavedChartStateResponse(
        exists=False,
        filename=path.name,
        path=str(path),
        state=None,
    )
