r"""
Build a representative ATM (~30 DTE) option-chain summary CSV from local Schwab
`*_options_chain.json` files.

Usage:
    backend\.venv\Scripts\python.exe src\progs\option_summary.py
    backend\.venv\Scripts\python.exe src\progs\option_summary.py --target-dte 30
    backend\.venv\Scripts\python.exe src\progs\option_summary.py --out swings\option_summary.csv
    backend\.venv\Scripts\python.exe src\progs\option_summary.py --symbol SPCX
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from pydantic import BaseModel

OPTION_CSV_COLUMNS = [
    "Symbol",
    "Underlying Close",
    "Expiration",
    "DTE",
    "Strike",
    "Call Symbol",
    "Call Mark",
    "Call Volatility",
    "Call Delta",
    "Call Gamma",
    "Call Theta",
    "Call Open Interest",
    "Put Symbol",
    "Put Mark",
    "Put Volatility",
    "Put Delta",
    "Put Gamma",
    "Put Theta",
    "Put Open Interest",
]


class OptionContractSummary(BaseModel):
    """Representative fields for a single option contract (call or put)."""

    symbol: str = ""
    mark: Optional[float] = None
    volatility: Optional[float] = None
    delta: Optional[float] = None
    gamma: Optional[float] = None
    theta: Optional[float] = None
    open_interest: Optional[int] = None


class OptionChainSummary(BaseModel):
    """ATM representative call + put summary for one underlying symbol."""

    symbol: str
    underlying_close: Optional[float] = None
    expiration: str = ""
    dte: Optional[int] = None
    strike: Optional[float] = None
    call: Optional[OptionContractSummary] = None
    put: Optional[OptionContractSummary] = None


def _clean_float(value: Any, decimals: int = 4) -> Optional[float]:
    """Convert a Schwab numeric field to a finite rounded float, or None."""
    if value is None or isinstance(value, bool):
        return None
    try:
        val = float(value)
    except (TypeError, ValueError):
        return None
    # Schwab uses -999.0 as a sentinel for missing Greeks / IV
    if not math.isfinite(val) or val <= -999.0:
        return None
    return round(val, decimals)


def _clean_int(value: Any) -> Optional[int]:
    """Convert a Schwab integer field (e.g. openInterest) to int, or None."""
    if value is None or isinstance(value, bool):
        return None
    try:
        val = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(val):
        return None
    return int(round(val))


def _parse_exp_key(exp_key: str) -> Tuple[str, Optional[int]]:
    """Parse a Schwab expiration map key like '2027-01-15:28' -> ('2027-01-15', 28)."""
    parts = exp_key.split(":")
    exp_date = parts[0].strip()
    dte: Optional[int] = None
    if len(parts) >= 2:
        try:
            dte = int(parts[1].strip())
        except ValueError:
            dte = None
    return exp_date, dte


def _pick_expiration_key(
    call_map: Dict[str, Any],
    put_map: Dict[str, Any],
    target_dte: int = 30,
) -> Optional[str]:
    """
    Pick the expiration key whose DTE is closest to `target_dte` (default ~30 days).

    Prefers expirations present in both `call_map` and `put_map`. Ties break in
    favor of the slightly longer DTE.
    """
    common = set(call_map.keys()) & set(put_map.keys())
    candidates = common if common else (set(call_map.keys()) | set(put_map.keys()))
    if not candidates:
        return None

    scored: List[Tuple[int, int, str]] = []
    for key in candidates:
        _, dte = _parse_exp_key(key)
        if dte is None:
            continue
        scored.append((abs(dte - target_dte), -dte, key))

    if not scored:
        return sorted(candidates)[0]

    scored.sort()
    return scored[0][2]


def _pick_strike_key(
    call_strikes: Dict[str, Any],
    put_strikes: Dict[str, Any],
    underlying_close: float,
) -> Tuple[Optional[str], Optional[float]]:
    """
    Pick the strike key closest to `underlying_close`.

    Prefers strikes available on both the call and put sides.
    """
    common = set(call_strikes.keys()) & set(put_strikes.keys())
    candidates = (
        common if common else (set(call_strikes.keys()) | set(put_strikes.keys()))
    )
    if not candidates:
        return None, None

    best_key: Optional[str] = None
    best_strike: Optional[float] = None
    best_dist = float("inf")

    for key in candidates:
        try:
            strike_val = float(key)
        except (TypeError, ValueError):
            continue
        dist = abs(strike_val - underlying_close)
        if dist < best_dist or (
            dist == best_dist and (best_strike is None or strike_val > best_strike)
        ):
            best_dist = dist
            best_key = key
            best_strike = strike_val

    return best_key, best_strike


def _select_contract(contracts: Any) -> Optional[OptionContractSummary]:
    """Extract OptionContractSummary from a Schwab strike's list of contracts."""
    if not isinstance(contracts, list) or not contracts:
        return None

    # Prefer standard (non-mini/adjusted) contracts, then highest open interest
    valid = [c for c in contracts if isinstance(c, dict)]
    if not valid:
        return None

    valid.sort(
        key=lambda c: (
            bool(c.get("nonStandard", False)),
            -(_clean_int(c.get("openInterest")) or 0),
        )
    )
    c = valid[0]

    return OptionContractSummary(
        symbol=str(c.get("symbol") or "").strip(),
        mark=_clean_float(c.get("mark"), decimals=2),
        volatility=_clean_float(c.get("volatility"), decimals=3),
        delta=_clean_float(c.get("delta"), decimals=3),
        gamma=_clean_float(c.get("gamma"), decimals=4),
        theta=_clean_float(c.get("theta"), decimals=3),
        open_interest=_clean_int(c.get("openInterest")),
    )


def summarize_option_chain_dict(
    raw: Dict[str, Any],
    fallback_symbol: Optional[str] = None,
    target_dte: int = 30,
) -> OptionChainSummary:
    """Build an OptionChainSummary from a parsed Schwab options chain JSON dict."""
    underlying = (
        raw.get("underlying") if isinstance(raw.get("underlying"), dict) else {}
    )

    symbol = (
        str(underlying.get("symbol") or raw.get("symbol") or fallback_symbol or "")
        .strip()
        .upper()
    )

    underlying_close = _clean_float(underlying.get("close"), decimals=2)
    if underlying_close is None:
        underlying_close = _clean_float(raw.get("underlyingPrice"), decimals=2)
    if underlying_close is None:
        underlying_close = _clean_float(underlying.get("mark"), decimals=2)

    call_map = (
        raw.get("callExpDateMap") if isinstance(raw.get("callExpDateMap"), dict) else {}
    )
    put_map = (
        raw.get("putExpDateMap") if isinstance(raw.get("putExpDateMap"), dict) else {}
    )

    exp_key = _pick_expiration_key(call_map, put_map, target_dte=target_dte)
    if exp_key is None or underlying_close is None:
        return OptionChainSummary(symbol=symbol, underlying_close=underlying_close)

    exp_date, dte = _parse_exp_key(exp_key)
    call_strikes = (
        call_map.get(exp_key) if isinstance(call_map.get(exp_key), dict) else {}
    )
    put_strikes = put_map.get(exp_key) if isinstance(put_map.get(exp_key), dict) else {}

    strike_key, strike_val = _pick_strike_key(
        call_strikes, put_strikes, underlying_close
    )
    if strike_key is None:
        return OptionChainSummary(
            symbol=symbol,
            underlying_close=underlying_close,
            expiration=exp_date,
            dte=dte,
        )

    call_summary = _select_contract(call_strikes.get(strike_key))
    put_summary = _select_contract(put_strikes.get(strike_key))

    return OptionChainSummary(
        symbol=symbol,
        underlying_close=underlying_close,
        expiration=exp_date,
        dte=dte,
        strike=round(strike_val, 2) if strike_val is not None else None,
        call=call_summary,
        put=put_summary,
    )


def summarize_option_chain_file(
    json_path: str | Path,
    target_dte: int = 30,
) -> OptionChainSummary:
    """Load a Schwab `*_options_chain.json` file and return its ATM OptionChainSummary."""
    path = Path(json_path)
    raw = json.loads(path.read_text(encoding="utf-8"))
    name = path.name
    fallback = (
        name[: -len("_options_chain.json")].upper()
        if name.lower().endswith("_options_chain.json")
        else path.stem.upper()
    )
    return summarize_option_chain_dict(
        raw, fallback_symbol=fallback, target_dte=target_dte
    )


def build_all_option_summaries(
    stockdata_dir: str | Path,
    target_dte: int = 30,
) -> Dict[str, OptionChainSummary]:
    """Compute OptionChainSummary for every `*_options_chain.json` in `stockdata_dir`."""
    base = Path(stockdata_dir)
    if not base.exists():
        return {}

    summaries: Dict[str, OptionChainSummary] = {}
    for path in sorted(base.glob("*_options_chain.json")):
        try:
            summary = summarize_option_chain_file(path, target_dte=target_dte)
            if summary.symbol:
                summaries[summary.symbol] = summary
        except Exception:
            continue
    return summaries


def option_summary_row(summary: OptionChainSummary) -> List[str]:
    """Format an OptionChainSummary into CSV cells matching `OPTION_CSV_COLUMNS`."""

    def _fmt(val: Optional[float], decimals: int) -> str:
        return f"{val:.{decimals}f}" if val is not None else ""

    def _fmt_int(val: Optional[int]) -> str:
        return str(val) if val is not None else ""

    def _contract_cells(c: Optional[OptionContractSummary]) -> List[str]:
        if c is None:
            return ["", "", "", "", "", "", ""]
        return [
            c.symbol,
            _fmt(c.mark, 2),
            _fmt(c.volatility, 3),
            _fmt(c.delta, 3),
            _fmt(c.gamma, 4),
            _fmt(c.theta, 3),
            _fmt_int(c.open_interest),
        ]

    return [
        summary.symbol,
        _fmt(summary.underlying_close, 2),
        summary.expiration,
        _fmt_int(summary.dte),
        _fmt(summary.strike, 2),
        *_contract_cells(summary.call),
        *_contract_cells(summary.put),
    ]


def export_options_to_csv(
    stockdata_dir: str | Path,
    output_csv: str | Path,
    target_dte: int = 30,
) -> Tuple[Path, int]:
    """
    Read every `*_options_chain.json` in `stockdata_dir` and write the ATM
    call/put summary CSV to `output_csv`.

    Returns `(output_path, row_count)`.
    """
    src_dir = Path(stockdata_dir)
    out_path = Path(output_csv)
    if not src_dir.exists():
        raise FileNotFoundError(f"Options directory not found: {src_dir}")

    summaries = build_all_option_summaries(src_dir, target_dte=target_dte)
    rows = [option_summary_row(summaries[sym]) for sym in sorted(summaries.keys())]

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(OPTION_CSV_COLUMNS)
        writer.writerows(rows)

    return out_path, len(rows)


def main() -> None:
    root_dir = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(
        description="Build an ATM (~30 DTE) call & put option summary CSV from stockdata/."
    )
    parser.add_argument(
        "--stockdata",
        type=Path,
        default=root_dir / "stockdata",
        help="Folder containing *_options_chain.json files (default: stockdata/)",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=root_dir / "swings" / "option_summary.csv",
        help="Output CSV path (default: swings/option_summary.csv)",
    )
    parser.add_argument(
        "--target-dte",
        type=int,
        default=30,
        help="Target days to expiration for picking the representative expiry (default: 30)",
    )
    parser.add_argument(
        "--symbol",
        type=str,
        default=None,
        help="Optional single symbol to inspect (e.g., SPCX or $SPX)",
    )
    args = parser.parse_args()

    t0 = time.perf_counter()

    # args.symbol = "ANT"
    if args.symbol:
        sym = args.symbol.strip().upper()
        src_path = args.stockdata / f"{sym.lower()}_options_chain.json"
        if not src_path.exists():
            raise SystemExit(f"Option chain file not found: {src_path}")
        summary = summarize_option_chain_file(src_path, target_dte=args.target_dte)
        elapsed = time.perf_counter() - t0
        print(summary.model_dump_json(indent=2))
        print(f"\nProcessed {sym} in {elapsed:.3f}s.")
        return

    out_path, row_count = export_options_to_csv(
        stockdata_dir=args.stockdata,
        output_csv=args.out,
        target_dte=args.target_dte,
    )
    elapsed = time.perf_counter() - t0
    print(
        f"Exported {row_count} option chain summaries (~{args.target_dte} DTE) "
        f"from '{args.stockdata}' -> '{out_path}' ({elapsed:.3f}s)."
    )


if __name__ == "__main__":
    main()
