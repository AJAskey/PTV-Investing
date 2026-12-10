import options_bs_calculator as oc
import gen_logging

if __name__ == "__main__":
    logger = gen_logging.setup_logging(logger_name="Calc_Gain_Estimates")

    # 2026-12-09 18:30:29,188 - DEBUG - options_bs_calculator - Calculating option price:
    # S=56.5455, K=49.0, DTE=7, r=0.04243, iv=0.19631, type=call, q=0.14248

    start_ul = 56.5455
    daily_move = 0.250 * 5.0 / 7.0
    strike = 49.0
    start_dte = 5
    end_dte = 0
    r = 0.04243
    ivm = 0.19631
    opt = "call"
    q = 0.14248

    entry_price = None
    prev_price = None

    logger.info(
        f"Option Progression: {opt.upper()} K=${strike:.2f} | "
        f"Start UL=${start_ul:.2f} ({daily_move:+.2f}/day) | "
        f"DTE {start_dte} -> {end_dte} | IV={ivm:.0%}, r={r:.1%}, q={q:.1%}"
    )
    logger.info(
        f"{'Day':>3} | {'DTE':>3} | {'Underlying':>10} | {'Opt Price':>9} | "
        f"{'Day Chg':>8} | {'Total P/L':>9} | {'Total %':>8}"
    )
    logger.info("-" * 68)

    for day, dte in enumerate(range(start_dte, end_dte - 1, -1)):
        target_ul = start_ul + (day * daily_move)

        proj_price = oc.calculate_option_price(
            S=target_ul,
            K=strike,
            DTE=dte,
            r=r,
            iv=ivm,
            option_type=opt,
            q=q,
        )

        if entry_price is None:
            entry_price = proj_price

        day_chg = 0.0 if prev_price is None else proj_price - prev_price
        total_pl = proj_price - entry_price
        total_pct = (total_pl / entry_price * 100.0) if entry_price > 0 else 0.0

        logger.info(
            f"{day:>3} | {dte:>3} | ${target_ul:>9.2f} | ${proj_price:>8.2f} | "
            f"{day_chg:>+8.2f} | {total_pl:>+9.2f} | {total_pct:>+7.1f}%"
        )

        prev_price = proj_price
