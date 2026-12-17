#!/usr/bin/env python3
"""Black-Scholes-Merton European option pricing and Greeks calculator."""

from dataclasses import dataclass
import json
import logging
import math
from pathlib import Path

import common


@dataclass(frozen=True)
class OptionMetrics:
    """Black-Scholes-Merton price and Greeks for a European option.

    Attributes:
        price: Theoretical option price per share.
        delta: Rate of change of option price per $1 move in underlying.
        theta: Calendar-day time decay (price change per 1-day drop in DTE).
    """

    price: float
    delta: float
    theta: float


def normal_cdf(x: float) -> float:
    """Cumulative distribution function for the standard normal distribution."""
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def normal_pdf(x: float) -> float:
    """Probability density function for the standard normal distribution."""
    return math.exp(-0.5 * x * x) / math.sqrt(2.0 * math.pi)


def calculate_option_metrics(
    ticker: str,
    S: float,
    K: float,
    DTE: float,
    chain_dte: float | None,
    r: float,
    iv: float,
    option_type: str = "call",
    q: float = 0.0,
    symbol: str = "",
    logger: logging.Logger | None = None,
    write_input_file: bool = False,
) -> OptionMetrics:
    """Calculate European option price, delta, and daily theta via Black-Scholes-Merton.

    Args:
        ticker: Stock symbol (used for logging and optional input file export).
        S: Stock price (> 0).
        K: Strike price (> 0).
        DTE: Calendar days to expiration.
        r: Annualized risk-free interest rate (e.g. 0.05 for 5%).
        iv: Annualized implied volatility (e.g. 0.20 for 20%).
        option_type: 'call' or 'put' (case-insensitive).
        q: Continuous dividend yield (e.g. 0.015 for 1.5%).
        logger: Optional logger for debug output.
        write_input_file: If True and 10 < DTE <= 60, write a JSON input file.

    Returns:
        OptionMetrics containing price, delta, and per-day theta.
    """
    if logger:
        logger.debug(
            f"Calculating option metrics: Ticker={ticker}, S/StockPrice={S}, "
            f"K/StrikePrice={K}, DTE={DTE}, iv={iv}, type={option_type}, r={r}, q={q}"
        )

    if write_input_file and 10 < DTE <= 60:
        build_input_file(
            ticker=ticker, S=S, K=K, DTE=chain_dte, r=r, iv=iv, q=q, symbol=symbol
        )

    opt = option_type.lower()
    if opt not in ("call", "put"):
        raise ValueError(
            f"Invalid option_type {option_type!r}; expected 'call' or 'put'."
        )
    if S <= 0 or K <= 0:
        raise ValueError("Stock price (S) and strike price (K) must be positive.")
    if iv < 0:
        raise ValueError("Implied volatility (iv) cannot be negative.")

    # Expiration boundary (DTE <= 0): intrinsic value only, zero time decay.
    if DTE <= 0:
        if opt == "call":
            price = max(0.0, S - K)
            delta = 1.0 if S > K else (0.5 if S == K else 0.0)
        else:
            price = max(0.0, K - S)
            delta = -1.0 if S < K else (-0.5 if S == K else 0.0)
        return OptionMetrics(price=price, delta=delta, theta=0.0)

    T = DTE / 365.0
    exp_qT = math.exp(-q * T)
    exp_rT = math.exp(-r * T)
    disc_S = S * exp_qT
    disc_K = K * exp_rT

    # Zero-volatility boundary: discounted intrinsic value.
    if iv == 0:
        if opt == "call":
            price = max(0.0, disc_S - disc_K)
            delta = (
                exp_qT
                if disc_S > disc_K
                else (0.5 * exp_qT if disc_S == disc_K else 0.0)
            )
        else:
            price = max(0.0, disc_K - disc_S)
            delta = (
                -exp_qT
                if disc_S < disc_K
                else (-0.5 * exp_qT if disc_S == disc_K else 0.0)
            )
        return OptionMetrics(price=price, delta=delta, theta=0.0)

    sqrt_t = math.sqrt(T)
    sigma_sqrt_t = iv * sqrt_t
    d1 = (math.log(S / K) + (r - q + 0.5 * (iv**2)) * T) / sigma_sqrt_t
    d2 = d1 - sigma_sqrt_t

    pdf_d1 = normal_pdf(d1)
    first_theta_term = -(disc_S * pdf_d1 * iv) / (2.0 * sqrt_t)

    if opt == "call":
        nd1 = normal_cdf(d1)
        nd2 = normal_cdf(d2)
        price = disc_S * nd1 - disc_K * nd2
        delta = exp_qT * nd1
        annual_theta = first_theta_term - r * disc_K * nd2 + q * disc_S * nd1
    else:
        n_neg_d1 = normal_cdf(-d1)
        n_neg_d2 = normal_cdf(-d2)
        price = disc_K * n_neg_d2 - disc_S * n_neg_d1
        delta = -exp_qT * n_neg_d1
        annual_theta = first_theta_term + r * disc_K * n_neg_d2 - q * disc_S * n_neg_d1

    # Convert annualized theta to per-calendar-day theta (matching T = DTE / 365).
    daily_theta = annual_theta / 365.0
    price = max(0.0, price)

    if logger:
        logger.debug(
            f"+++Calculated Option metrics: price={price:.2f}, "
            f"delta={delta:+.4f}, theta={daily_theta:+.4f}/day"
        )

    return OptionMetrics(price=price, delta=delta, theta=daily_theta)


def calculate_option_price(
    ticker: str,
    S: float,
    K: float,
    DTE: float,
    chain_dte: float | None,
    r: float,
    iv: float,
    option_type: str = "call",
    symbol: str = "",
    q: float = 0.0,
    logger: logging.Logger | None = None,
    write_input_file: bool = False,
) -> float:
    """Calculate European option price using Black-Scholes-Merton."""
    metrics = calculate_option_metrics(
        ticker=ticker,
        S=S,
        K=K,
        DTE=DTE,
        chain_dte=chain_dte,
        r=r,
        iv=iv,
        option_type=option_type,
        q=q,
        symbol=symbol,
        logger=logger,
        write_input_file=write_input_file,
    )
    return metrics.price


def build_input_file(
    ticker: str,
    S: float,
    K: float,
    DTE: float,
    r: float,
    iv: float,
    q: float,
    symbol: str = "",
) -> Path:
    """Write a JSON input file for `calc_gain_estimates.py` and return its path."""
    strike_label = str(int(K)) if float(K).is_integer() else str(K)
    output_path = Path(common.input_path) / f"{symbol}_option_input.json"
    payload = {
        "ticker": ticker,
        "symbol": symbol,
        "strike": K,
        "UL": S,
        "dte": DTE,
        "iv": iv,
        "rate": r,
        "q": q,
    }
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    return output_path


if __name__ == "__main__":
    ticker = "TEST"
    S = 149.53
    K = 110.0
    DTE = 30
    r = 0.05
    iv = 0.86152

    call = calculate_option_metrics(ticker, S, K, DTE, r, iv, option_type="call")
    put = calculate_option_metrics(ticker, S, K, DTE, r, iv, option_type="put")

    print(
        f"Call: price={call.price:.2f}, delta={call.delta:+.4f}, theta={call.theta:+.4f}/day"
    )
    print(
        f"Put:  price={put.price:.2f}, delta={put.delta:+.4f}, theta={put.theta:+.4f}/day"
    )
