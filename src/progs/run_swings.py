r"""
Generate Gann N-bar swing chart JSON files from local Schwab price histories.

Usage:
    backend\.venv\Scripts\python.exe src\progs\run_swings.py
    backend\.venv\Scripts\python.exe src\progs\run_swings.py --symbol $SPX
    backend\.venv\Scripts\python.exe src\progs\run_swings.py --swing-count 3 --out swings
    backend\.venv\Scripts\python.exe src\progs\run_swings.py --CSV_Data
    backend\.venv\Scripts\python.exe src\progs\run_swings.py --CSV_Data swings\my_summary.csv
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR))
sys.path.insert(0, str(ROOT_DIR / "src"))
sys.path.insert(0, str(ROOT_DIR / "backend"))

import gen_logging
from app.swing_chart import (
    SwingChart,
    export_swings_to_csv,
    save_all_swing_charts,
)


def main() -> None:

    logger.info("Starting run_swings.py...")

    parser = argparse.ArgumentParser(
        description="Build Gann N-bar swing charts from stockdata/ and save JSON files."
    )
    parser.add_argument(
        "--stockdata",
        type=Path,
        default=ROOT_DIR / "stockdata",
        help="Folder containing *_price_history.json files (default: stockdata/)",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=ROOT_DIR / "swings",
        help="Output folder for *_swings.json files (default: swings/)",
    )
    parser.add_argument(
        "--swing-count",
        type=int,
        default=3,
        help="Number of consecutive counter-trend bars to confirm a swing (default: 3)",
    )
    parser.add_argument(
        "--no-break-prev",
        action="store_true",
        help="Disable immediate reversal when price breaks the previous swing high/low",
    )
    parser.add_argument(
        "--symbol",
        type=str,
        default=None,
        help="Optional single symbol to process (e.g., $SPX or SPY)",
    )
    parser.add_argument(
        "--CSV_Data",
        "--csv-data",
        "--csv_data",
        dest="csv_data",
        nargs="?",
        const="__DEFAULT__",
        default=None,
        metavar="CSV_PATH",
        help=(
            "Create a summary CSV from all *_swings.json files in the swings directory "
            "(default output: <out>/CSV_Data.csv)"
        ),
    )
    logger.info(f"main 90\nParsed args: {sys.argv[1:]}")

    args = parser.parse_args()

    break_prev = not args.no_break_prev
    t0 = time.perf_counter()

    if args.csv_data is not None:
        csv_path = (
            args.out / "CSV_Data.csv"
            if args.csv_data == "__DEFAULT__"
            else Path(args.csv_data)
        )

        logger.info(
            f"main 94\nCreating summary CSV from swings in '{args.out}' -> '{csv_path}'..."
        )

        if not args.out.exists():
            raise SystemExit(f"Swings directory not found: {args.out}")
        out_path, row_count = export_swings_to_csv(
            args.out,
            csv_path,
            stockdata_dir=args.stockdata,
        )
        elapsed = time.perf_counter() - t0
        logger.info(
            f"main 106\nExported {row_count} swing + TA summaries from '{args.out}' + '{args.stockdata}' "
            f"-> '{out_path}' ({elapsed:.3f}s)."
        )
        return

    if args.symbol:
        sym = args.symbol.strip().upper()
        src_path = args.stockdata / f"{sym.lower()}_price_history.json"
        if not src_path.exists():
            raise SystemExit(f"Price history file not found: {src_path}")
        chart = SwingChart.from_price_history_file(
            src_path,
            symbol=sym,
            swing_count=args.swing_count,
            break_prev_swing=break_prev,
        )
        out_path = chart.save_json(args.out / f"{sym.lower()}_swings.json")
        elapsed = time.perf_counter() - t0
        logger.info(
            f"126\nSaved {chart.symbol}: {len(chart.swings)} swings "
            f"({chart.bar_count} bars) -> {out_path} in {elapsed:.3f}s"
        )
        _print_recent(chart)
        return

    written = save_all_swing_charts(
        stockdata_dir=args.stockdata,
        output_dir=args.out,
        swing_count=args.swing_count,
        break_prev_swing=break_prev,
    )
    elapsed = time.perf_counter() - t0
    logger.info(
        f"140\nGenerated {len(written)} swing JSON files in '{args.out}' ({elapsed:.3f}s)."
    )

    preview_sym = "$SPX" if "$SPX" in written else next(iter(written), None)
    if preview_sym:
        chart = SwingChart.load_json(written[preview_sym])
        _print_recent(chart)


def _print_recent(chart: SwingChart, count: int = 5) -> None:
    logger.info(
        f"_print_recent 149\nLatest {min(count, len(chart.swings))} swings for {chart.symbol} (total {len(chart.swings)}):"
    )
    for s in chart.swings[-count:]:
        rel = s.pivot_relation or "--"
        ret = (
            f"{s.retracement_pct:5.1f}%" if s.retracement_pct is not None else "   -- "
        )
        logger.info(
            f"_print_recent 159\n#{s.swing_number:2d} {s.direction:4s} {s.start_date} ({s.start_price:8.2f}) -> "
            f"{s.end_date} ({s.end_price:8.2f})  B{s.bars:<2d} C{s.calendar_days:<2d}  "
            f"{s.price_change_pct:+6.2f}%  ret={ret}  {rel}"
        )

    high = chart.highest_swing_info()
    low = chart.lowest_swing_info()
    direction = chart.most_recent_swing_direction()
    if high and low:
        high_pct = (
            f"{high.pct_from_level:+.2f}%" if high.pct_from_level is not None else "--"
        )
        low_pct = (
            f"{low.pct_from_level:+.2f}%" if low.pct_from_level is not None else "--"
        )
        logger.info(
            f"_print_recent 175\nSummary for {chart.symbol} (last close: {chart.last_close}, as of {chart.last_date}):\n"
            f"  Most recent swing: {direction}\n"
            f"  Highest swing:     {high.price:.2f} on {high.date} "
            f"({high.days_since} days ago, {high_pct} from high)\n"
            f"  Lowest swing:      {low.price:.2f} on {low.date} "
            f"({low.days_since} days ago, {low_pct} from low)"
        )


if __name__ == "__main__":
    logger = gen_logging.setup_logging(logger_name="Run_Swings")
    main()
