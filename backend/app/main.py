from __future__ import annotations

import os
from pathlib import Path
from typing import List

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.indicators import compute_ema, compute_sma, detect_swing_labels
from app.models import ChartIndicators, ChartResponse, SymbolListItem
from app.providers import SchwabLocalFileProvider

STOCKDATA_DIR = Path(
    os.environ.get("PTV_STOCKDATA_DIR", r"E:\Dev\PTV-Investing-main\stockdata")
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
