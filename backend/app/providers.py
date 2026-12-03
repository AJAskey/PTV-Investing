from __future__ import annotations

import datetime as dt
import json
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from app.models import Candle, SymbolListItem, SymbolSummary


class MarketDataProvider(ABC):
    """Abstract market data provider interface (local Schwab files now, live Schwab API in Phase 2)."""

    @abstractmethod
    def list_symbols(self) -> List[SymbolListItem]:
        raise NotImplementedError

    @abstractmethod
    def get_symbol_data(self, symbol: str) -> Tuple[SymbolSummary, List[Candle]]:
        raise NotImplementedError


class SchwabLocalFileProvider(MarketDataProvider):
    """Reads Schwab *_price_history.json and optional *_quote.json files from a local folder."""

    def __init__(self, stockdata_dir: Path) -> None:
        self.stockdata_dir = stockdata_dir

    def _history_files(self) -> Dict[str, Path]:
        if not self.stockdata_dir.exists():
            return {}
        out: Dict[str, Path] = {}
        for p in sorted(self.stockdata_dir.glob("*_price_history.json")):
            sym = p.name[: -len("_price_history.json")].upper()
            out[sym] = p
        return out

    def _load_quote(self, symbol: str) -> Optional[dict]:
        q_path = self.stockdata_dir / f"{symbol.lower()}_quote.json"
        if not q_path.exists():
            return None
        try:
            raw = json.loads(q_path.read_text(encoding="utf-8"))
            if symbol.upper() in raw and isinstance(raw[symbol.upper()], dict):
                return raw[symbol.upper()]
            if raw and isinstance(raw, dict):
                first = next(iter(raw.values()))
                if isinstance(first, dict):
                    return first
        except Exception:
            return None
        return None

    @staticmethod
    def _parse_candles(raw_candles: list) -> List[Candle]:
        by_date: Dict[str, Candle] = {}
        for item in raw_candles:
            ts_ms = item.get("datetime")
            if ts_ms is None:
                continue
            # Convert epoch ms to US Eastern-aligned trading date (Schwab daily timestamps are midnight CST/UTC)
            d = dt.datetime.fromtimestamp(ts_ms / 1000.0, tz=dt.timezone.utc).date()
            date_str = d.isoformat()
            by_date[date_str] = Candle(
                time=date_str,
                open=round(float(item["open"]), 4),
                high=round(float(item["high"]), 4),
                low=round(float(item["low"]), 4),
                close=round(float(item["close"]), 4),
                volume=int(item.get("volume", 0)),
            )
        return [by_date[k] for k in sorted(by_date.keys())]

    def list_symbols(self) -> List[SymbolListItem]:
        items: List[SymbolListItem] = []
        for sym, path in self._history_files().items():
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                candles = self._parse_candles(raw.get("candles", []))
                if not candles:
                    continue
                last = candles[-1]
                prev = candles[-2] if len(candles) >= 2 else last
                chg_pct = ((last.close - prev.close) / prev.close * 100.0) if prev.close else 0.0
                quote = self._load_quote(sym)
                name = sym
                if quote and isinstance(quote.get("reference"), dict):
                    name = str(quote["reference"].get("description") or sym)
                items.append(
                    SymbolListItem(
                        symbol=sym,
                        name=name,
                        close=round(last.close, 2),
                        change_pct=round(chg_pct, 2),
                        last_date=last.time,
                        bar_count=len(candles),
                    )
                )
            except Exception:
                continue
        return items

    def get_symbol_data(self, symbol: str) -> Tuple[SymbolSummary, List[Candle]]:
        sym = symbol.upper().strip()
        files = self._history_files()
        if sym not in files:
            raise FileNotFoundError(f"No price history file found for symbol '{sym}'")

        raw = json.loads(files[sym].read_text(encoding="utf-8"))
        candles = self._parse_candles(raw.get("candles", []))
        if not candles:
            raise ValueError(f"Price history file for '{sym}' contains no candles")

        last = candles[-1]
        prev = candles[-2] if len(candles) >= 2 else last
        change = round(last.close - prev.close, 4)
        change_pct = round((change / prev.close * 100.0) if prev.close else 0.0, 2)

        quote = self._load_quote(sym) or {}
        ref = quote.get("reference") if isinstance(quote.get("reference"), dict) else {}
        fund = quote.get("fundamental") if isinstance(quote.get("fundamental"), dict) else {}
        q = quote.get("quote") if isinstance(quote.get("quote"), dict) else {}

        shares = fund.get("sharesOutstanding")
        market_cap = (float(shares) * last.close) if shares else None

        summary = SymbolSummary(
            symbol=sym,
            name=str(ref.get("description") or sym),
            exchange=str(ref.get("exchangeName") or ""),
            last_date=last.time,
            open=round(last.open, 2),
            high=round(last.high, 2),
            low=round(last.low, 2),
            close=round(last.close, 2),
            prev_close=round(prev.close, 2),
            change=round(change, 2),
            change_pct=change_pct,
            volume=last.volume,
            bar_count=len(candles),
            bid=q.get("bidPrice"),
            ask=q.get("askPrice"),
            market_cap=market_cap,
            pe_ratio=fund.get("peRatio"),
            eps=fund.get("eps"),
            div_amount=fund.get("divAmount"),
            div_yield=fund.get("divYield"),
            week52_high=q.get("52WeekHigh"),
            week52_low=q.get("52WeekLow"),
        )
        return summary, candles
