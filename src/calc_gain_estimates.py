import json
import math
from pathlib import Path

import talib

import process_ta_data
import common
import options_bs_calculator as oc
import gen_logging

if __name__ == "__main__":
    logger = gen_logging.setup_logging(logger_name="Calc_Gain_Estimates")

    config_path = Path(
        r"E:\Dev\PTV-Investing\Input\BUG_270416C00057000_option_input.json"
    )
    with config_path.open("r", encoding="utf-8") as f:
        config = json.load(f)

    logger.info(f"Loaded config from {config_path}: {config}")

    ticker = config["ticker"].strip()
    start_ul = config["UL"]

    strike = config["strike"]
    start_dte = int(config["dte"])
    end_dte = int(config.get("end_dte", 0))
    r = config["rate"]
    ivm = config["iv"]
    q = config["q"]
    roc_30 = config.get("roc_30", 0)

    roc_period = 30
    history_path = Path(common.stockdata_path) / f"{ticker.lower()}_price_history.json"
    history_df = process_ta_data.load_price_history(history_path, symbol=ticker)
    close = history_df["close"].to_numpy(dtype=float)

    if roc_30 == 0:
        roc_30_series = talib.ROC(close, timeperiod=roc_period)
        roc_30 = float(roc_30_series[-1])
        if math.isnan(roc_30):
            raise ValueError(
                f"Not enough closing prices in {history_path} to calculate {roc_period}-day ROC "
                f"(need at least {roc_period + 1}, got {len(close)})."
            )

    opt = "PUT" if roc_30 < 0 else "CALL"

    # talib.ROC returns the total percentage change over the full period,
    # so divide by roc_period to convert to an average daily move.
    daily_move = (roc_30 / 100.0) * 5.0 / 7.0 / roc_period * start_ul
    logger.info(
        f"{ticker.upper()} {roc_period}-day ROC: {roc_30:+.2f}% -> "
        f"auto-selected {opt}, daily move: {daily_move:+.4f}/day"
    )

    entry_price = None
    prev_price = None

    logger.info(
        f"Option Progression: {opt.upper()} K=${strike:.2f} | "
        f"Start UL=${start_ul:.2f} ({daily_move:+.2f}/day) | "
        f"DTE {start_dte} -> {end_dte} | IV={ivm:.0%}, r={r:.1%}, q={q:.1%}"
    )
    logger.info(
        f"{'Day':>3} | {'DTE':>3} | {'Underlying':>10} | {'Opt Price':>9} | "
        f"{'Day Chg':>8} | {'Total P/L':>9} | {'Total %':>8} | "
        f"{'Delta':>7} | {'Theta':>8}"
    )
    logger.info("-" * 88)

    for day, dte in enumerate(range(start_dte, end_dte - 1, -1)):
        target_ul = start_ul + (day * daily_move)

        if target_ul > 0:
            metrics = oc.calculate_option_metrics(
                ticker=ticker,
                S=target_ul,
                K=strike,
                DTE=dte,
                chain_dte=dte,
                r=r,
                iv=ivm,
                option_type=opt,
                q=q,
            )
            proj_price = metrics.price

            if entry_price is None:
                entry_price = proj_price

            day_chg = 0.0 if prev_price is None else proj_price - prev_price
            total_pl = proj_price - entry_price
            total_pct = (total_pl / entry_price * 100.0) if entry_price > 0 else 0.0

            logger.info(
                f"{day:>3} | {dte:>3} | ${target_ul:>9.2f} | ${proj_price:>8.2f} | "
                f"{day_chg:>+8.2f} | {total_pl:>+9.2f} | {total_pct:>+7.1f}% | "
                f"{metrics.delta:>+7.4f} | {metrics.theta:>+8.4f}"
            )

            prev_price = proj_price
