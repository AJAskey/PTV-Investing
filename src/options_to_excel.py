"""Convert a Schwab options chain JSON file into a formatted Excel workbook."""

from __future__ import annotations

import argparse
import json
import os
from datetime import date, timedelta
from pathlib import Path
import re
import tempfile
import time
from typing import Any, TextIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo
from openpyxl.worksheet.worksheet import Worksheet

from options_bs_calculator import calculate_option_price
import stockdata
import common

import gen_logging

# import logging

SCENARIO_SPECS: list[tuple[int, float]] = [
    (30, 0.15),
    (90, 0.30),
    (180, 0.50),
]

COLUMNS: list[tuple[str, str, str]] = [
    ("Ticker", "ticker", "@"),
    ("Expiration", "expiration_date", "@"),
    ("DTE", "daysToExpiration", "#,##0"),
    ("Type", "putCall", "@"),
    ("Strike", "strikePrice", "$#,##0.00"),
    ("Contract Symbol", "symbol", "@"),
    ("Bid", "bid", "$#,##0.00"),
    ("Ask", "ask", "$#,##0.00"),
    ("Last", "last", "$#,##0.00"),
    ("Mark", "mark", "$#,##0.00"),
    ("Bid/Ask Size", "bidAskSize", "@"),
    ("Volume", "totalVolume", "#,##0"),
    ("Open Interest", "openInterest", "#,##0"),
    ("IV (%)", "volatility", "0.000"),
    ("Delta", "delta", "0.000"),
    ("Gamma", "gamma", "0.000"),
    ("Theta", "theta", "0.000"),
    ("Vega", "vega", "0.000"),
    ("Rho", "rho", "0.000"),
    ("ITM", "inTheMoney", "@"),
    ("Intrinsic", "intrinsicValue", "$#,##0.00"),
    ("Extrinsic", "extrinsicValue", "$#,##0.00"),
    ("Break Even", "breakEven", "$#,##0.00"),
    ("Net Change", "netChange", "+$#,##0.00;-$#,##0.00;$0.00"),
    ("Change (%)", "percentChange", "0.00"),
    ("High", "highPrice", "$#,##0.00"),
    ("Low", "lowPrice", "$#,##0.00"),
    ("52W High", "high52Week", "$#,##0.00"),
    ("52W Low", "low52Week", "$#,##0.00"),
    ("Exp Type", "expirationType", "@"),
]


def _flatten_exp_map(exp_map: dict[str, Any], ticker: str = "") -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for exp_key, strikes in exp_map.items():
        exp_date = exp_key.split(":", 1)[0]
        for contracts in strikes.values():
            for contract in contracts:
                rows.append(
                    {
                        **contract,
                        "ticker": ticker,
                        "expiration_date": exp_date,
                        "symbol": str(contract.get("symbol", "")).strip(),
                    }
                )
    return rows


def extract_contracts(
    payload: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return sorted (calls, puts) contract lists from a Schwab options chain payload."""
    underlying = payload.get("underlying") or {}
    ticker = (
        str(payload.get("symbol") or underlying.get("symbol") or "").strip().upper()
    )
    calls = _flatten_exp_map(payload.get("callExpDateMap", {}), ticker)
    puts = _flatten_exp_map(payload.get("putExpDateMap", {}), ticker)
    sort_key = lambda c: (
        c.get("expiration_date", ""),
        float(c.get("strikePrice") or 0.0),
        c.get("putCall", ""),
    )
    calls.sort(key=sort_key)
    puts.sort(key=sort_key)
    return calls, puts


def _write_summary_sheet(
    ws: Worksheet,
    payload: dict[str, Any],
    calls: list[dict[str, Any]],
    puts: list[dict[str, Any]],
    ta_data,
) -> None:
    underlying = payload.get("underlying") or {}

    ul_ticker = underlying.get("symbol", "")

    rows = [
        ("Symbol", payload.get("symbol", underlying.get("symbol", ""))),
        ("Description", underlying.get("description", "")),
        ("Exchange", underlying.get("exchangeName", "")),
        ("Underlying Price", payload.get("underlyingPrice", underlying.get("last"))),
        ("Bid / Ask", f"{underlying.get('bid')} / {underlying.get('ask')}"),
        ("Net Change", underlying.get("change")),
        ("Percent Change (%)", underlying.get("percentChange")),
        (
            "Day Low / High",
            f"{underlying.get('lowPrice')} - {underlying.get('highPrice')}",
        ),
        (
            "52W Low / High",
            f"{underlying.get('fiftyTwoWeekLow')} - {underlying.get('fiftyTwoWeekHigh')}",
        ),
        ("Total Volume", underlying.get("totalVolume")),
        ("Interest Rate (%)", payload.get("interestRate")),
        ("Dividend Yield (%)", payload.get("dividendYield")),
        ("Chain Volatility", payload.get("volatility")),
        ("Total Contracts", len(calls) + len(puts)),
        ("Call Contracts", len(calls)),
        ("Put Contracts", len(puts)),
        ("Status", payload.get("status", "")),
        ("Date", date.today()),
    ]

    ws.append(["Field", "Value"])
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill(
            start_color="1F4E78", end_color="1F4E78", fill_type="solid"
        )

    for label, value in rows:
        ws.append([label, value])

    for row in ws.iter_rows(min_row=2, max_row=ws.max_row):
        row[0].font = Font(bold=True)
        row[1].alignment = Alignment(horizontal="left")

    ws.column_dimensions["A"].width = 22
    ws.column_dimensions["B"].width = 36


TA_FIELD_FORMATS: dict[str, tuple[str, str]] = {
    "TICKER": ("Ticker", "@"),
    "DATE": ("Date", "@"),
    "PRICE-1s": ("Price - 1 StdDev", "$#,##0.00"),
    "PRICE": ("Last Price", "$#,##0.00"),
    "PRICE+1s": ("Price + 1 StdDev", "$#,##0.00"),
    "SMA_50": ("50 DMA", "$#,##0.00"),
    "SMA_50R": ("Price / 50 DMA", "0.000"),
    "SMA_150": ("150 DMA", "$#,##0.00"),
    "SMA_150R": ("Price / 150 DMA", "0.000"),
    "EMA_21": ("21 EMA", "$#,##0.00"),
    "EMA_21R": ("Price / 21 EMA", "0.000"),
    "ROC_14": ("ROC (14)", "0.00"),
    "ROC_22": ("ROC (22)", "0.00"),
    "ADX_14": ("ADX (14)", "0.00"),
    "DIP_14": ("DI+ (14)", "0.00"),
    "DIM_14": ("DI- (14)", "0.00"),
    "DI_TREND": ("DI Trend", "@"),
    "RSI_14": ("RSI (14)", "0.00"),
    "ATR_14": ("ATR (14)", "$#,##0.00"),
    "STDEV_22": ("StdDev (22)", "$#,##0.00"),
    "VOL_65": ("Volume SMA (65)", "#,##0"),
    "VOL_R": ("Volume Ratio", "0.00"),
}


def _write_ta_data_sheet(
    ws: Worksheet,
    ul_ticker: str,
    stock_data: stockdata.StockData | dict[str, Any],
) -> None:
    """Write technical analysis summary values from a `StockData` instance (or its `ta_data` dict)."""

    ta_dict = (
        stock_data.get_ta_data()
        if isinstance(stock_data, stockdata.StockData)
        else stock_data
    )

    ws.append(["Indicator", "Value"])
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill(
            start_color="1F4E78", end_color="1F4E78", fill_type="solid"
        )

    if "TICKER" not in ta_dict:
        ws.append(["Ticker", ul_ticker.strip().upper()])

    for key, value in ta_dict.items():
        label, num_fmt = TA_FIELD_FORMATS.get(key, (key, ""))
        ws.append([label, value])
        if num_fmt and num_fmt != "@" and value is not None:
            ws.cell(row=ws.max_row, column=2).number_format = num_fmt

    for row in ws.iter_rows(min_row=2, max_row=ws.max_row):
        row[0].font = Font(bold=True)
        row[1].alignment = Alignment(horizontal="left")

    ws.column_dimensions["A"].width = 22
    ws.column_dimensions["B"].width = 24


def _write_options_table(
    ws: Worksheet,
    table_name: str,
    contracts: list[dict[str, Any]],
    min_open_interest: int = 100,
    logger: gen_logging.Logger | None = None,
) -> None:
    headers = [col[0] for col in COLUMNS]
    ws.append(headers)

    if logger:
        logger.info(f"table_name : {table_name}")

    # Update filter to be for those contracts that are in the money. They'll be true for 'in the money'.
    eligible = [
        c
        for c in contracts
        if (c.get("openInterest") or 0) > min_open_interest
        and c.get("inTheMoney") is True
        and (c.get("daysToExpiration") or 0) > 14
    ]

    if logger:
        logger.info("row_values ==>")
    for contract in eligible:
        row_values: list[Any] = []
        for _, key, _ in COLUMNS:
            val = contract.get(key)
            if key == "inTheMoney" and isinstance(val, bool):
                val = "YES" if val else "NO"
            row_values.append(val)
        ws.append(row_values)
        if logger:
            logger.info(row_values)

    last_col = get_column_letter(len(COLUMNS))
    last_row = max(2, len(eligible) + 1)
    table = Table(displayName=table_name, ref=f"A1:{last_col}{last_row}")
    table.tableStyleInfo = TableStyleInfo(
        name="TableStyleMedium2",
        showFirstColumn=False,
        showLastColumn=False,
        showRowStripes=True,
        showColumnStripes=False,
    )
    ws.add_table(table)
    ws.freeze_panes = "J2"

    for col_idx, (header, _, num_fmt) in enumerate(COLUMNS, start=1):
        col_letter = get_column_letter(col_idx)
        max_len = len(header)
        for row_idx in range(2, len(eligible) + 2):
            cell = ws.cell(row=row_idx, column=col_idx)
            if num_fmt != "@":
                cell.number_format = num_fmt
            if cell.value is not None:
                max_len = max(max_len, len(str(cell.value)))
        ws.column_dimensions[col_letter].width = min(max_len + 4, 28)


def _get_contract_mark(contract: dict[str, Any]) -> float | None:
    """Return the contract's mark price, falling back to last price if mark is missing."""
    mark_val = (
        contract.get("mark")
        if contract.get("mark") is not None
        else contract.get("last")
    )
    return float(mark_val) if mark_val is not None else None


def _filter_scenario_contracts(
    contracts: list[dict[str, Any]],
    iv: float,
    min_dte: int = 14,
    min_open_interest: int = 100,
    max_iv=100,
) -> list[dict[str, Any]]:
    """Filter contracts meeting minimum DTE, open interest, and chain IV thresholds."""
    return [
        c
        for c in contracts
        if (c.get("daysToExpiration") or 0) >= min_dte
        and (c.get("openInterest") or 0) > min_open_interest
        and (iv < max_iv)
    ]


def _format_sheet_table(
    ws: Worksheet,
    table_name: str,
    headers: list[tuple[str, str]],
    row_count: int,
    freeze_panes: str = "I2",
) -> None:
    """Attach an Excel table, freeze panes, apply number formats, and size columns."""
    last_col = get_column_letter(len(headers))
    last_row = max(2, row_count + 1)
    table = Table(displayName=table_name, ref=f"A1:{last_col}{last_row}")
    table.tableStyleInfo = TableStyleInfo(
        name="TableStyleMedium2",
        showFirstColumn=False,
        showLastColumn=False,
        showRowStripes=True,
        showColumnStripes=False,
    )
    ws.add_table(table)
    ws.freeze_panes = freeze_panes

    for col_idx, (header, num_fmt) in enumerate(headers, start=1):
        col_letter = get_column_letter(col_idx)
        max_len = len(header)
        for row_idx in range(2, row_count + 2):
            cell = ws.cell(row=row_idx, column=col_idx)
            if num_fmt != "@":
                cell.number_format = num_fmt
            if cell.value is not None:
                max_len = max(max_len, len(str(cell.value)))
        ws.column_dimensions[col_letter].width = min(max_len + 4, 24)


def _find_short_call(
    long_call: dict[str, Any],
    calls_by_exp: dict[str, list[dict[str, Any]]],
    strike_mult: float = 1.2,
) -> dict[str, Any] | None:
    """Find the same-expiration call with strike > long_strike closest to strike_mult * long_strike."""
    exp_date = long_call.get("expiration_date", "")
    long_strike = float(long_call.get("strikePrice") or 0.0)
    target_strike = long_strike * strike_mult
    candidates = [
        c
        for c in calls_by_exp.get(exp_date, [])
        if float(c.get("strikePrice") or 0.0) > long_strike
        and _get_contract_mark(c) is not None
    ]
    if not candidates:
        return None
    return min(
        candidates,
        key=lambda c: (
            abs(float(c.get("strikePrice") or 0.0) - target_strike),
            float(c.get("strikePrice") or 0.0) < target_strike,
            float(c.get("strikePrice") or 0.0),
        ),
    )


def _write_bull_call_spreads_sheet(
    ws: Worksheet,
    table_name: str,
    calls: list[dict[str, Any]],
    payload: dict[str, Any],
    min_dte: int = 14,
    min_open_interest: int = 100,
    strike_mult: float = 1.2,
    logger: Any = None,
) -> None:
    """Write a Bull Call Spreads sheet pairing each eligible long call with a higher-strike short call."""
    ws.sheet_properties.tabColor = "92D050"

    underlying = payload.get("underlying") or {}
    ul_price = float(payload.get("underlyingPrice") or underlying.get("last") or 0.0)
    iv = float(payload.get("volatility") or 0.0)
    open_date = date.today()

    headers: list[tuple[str, str]] = [
        ("Open Date", "yyyy-mm-dd"),
        ("Expiration", "yyyy-mm-dd"),
        ("DTE", "#,##0"),
        ("Type", "@"),
        ("Break Even", "$#,##0.00"),
        ("UL Price", "$#,##0.00"),
        ("Strike", "$#,##0.00"),
        ("Call Mark (Buy Price)", "$#,##0.00"),
        ("IV (%)", "0.000"),
        ("Short Type", "@"),
        ("Short Call Mark (Sell Price)", "$#,##0.00"),
        ("Net Debit", "$#,##0.00"),
        ("Short Strike", "$#,##0.00"),
        ("Max Profit", "+$#,##0.00;-$#,##0.00;$0.00"),
        ("Max Loss", "$#,##0.00"),
    ]
    ws.append([h[0] for h in headers])

    eligible = _filter_scenario_contracts(
        calls, iv, min_dte, min_open_interest, max_iv=100
    )
    calls_by_exp: dict[str, list[dict[str, Any]]] = {}
    for c in calls:
        calls_by_exp.setdefault(c.get("expiration_date", ""), []).append(c)

    if logger:
        logger.info(
            f"Writing Bull Call Spreads sheet for {len(eligible)} eligible call contracts"
        )

    for long_call in eligible:
        exp_date = date.fromisoformat(long_call["expiration_date"])
        dte = long_call.get("daysToExpiration")
        break_even_val = long_call.get("breakEven")
        break_even = float(break_even_val) if break_even_val is not None else None
        long_strike = float(long_call.get("strikePrice") or 0.0)
        long_mark = _get_contract_mark(long_call)
        iv_pct = long_call.get("volatility")

        short_call = _find_short_call(long_call, calls_by_exp, strike_mult=strike_mult)
        if short_call is not None:
            short_type = short_call.get("putCall", "CALL")
            short_strike = float(short_call.get("strikePrice") or 0.0)
            short_mark = _get_contract_mark(short_call)
            if long_mark is not None and short_mark is not None:
                net_debit = long_mark - short_mark
                max_profit = (short_strike - long_strike) - net_debit
                max_loss = net_debit
            else:
                net_debit = None
                max_profit = None
                max_loss = None
        else:
            short_type = None
            short_strike = None
            short_mark = None
            net_debit = None
            max_profit = None
            max_loss = None

        ws.append(
            [
                open_date,
                exp_date,
                dte,
                long_call.get("putCall", "CALL"),
                break_even,
                ul_price,
                long_strike,
                long_mark,
                float(iv_pct) if iv_pct is not None else None,
                short_type,
                short_mark,
                net_debit,
                short_strike,
                max_profit,
                max_loss,
            ]
        )

    _format_sheet_table(ws, table_name, headers, len(eligible))


def _write_scenarios_sheet(
    ws: Worksheet,
    table_name: str,
    contracts: list[dict[str, Any]],
    payload: dict[str, Any],
    option_type: str,
    min_dte: int = 14,
    min_open_interest: int = 100,
    logger: Any = None,
    high_profit_file: Any = None,
    ta_data: stockdata.StockData | None = None,
    write_input_file: bool = False,
) -> None:
    """Write a Black-Scholes scenario projection sheet for contracts with DTE >= min_dte and openInterest > min_open_interest."""
    ws.sheet_properties.tabColor = "FFFF00"

    if logger:
        logger.info(
            f"\n466  Writing scenarios sheet for {option_type} contracts with DTE >= {min_dte} and openInterest > {min_open_interest}"
        )

    opt = option_type.lower()
    sign = "+" if opt == "call" else "-"
    underlying = payload.get("underlying") or {}
    ul_price = float(payload.get("underlyingPrice") or underlying.get("last") or 0.0)
    r = float(payload.get("interestRate") or 0.0) / 100.0
    q = float(payload.get("dividendYield") or 0.0) / 100.0
    iv = float(payload.get("volatility") or 0.0)
    ticksym = payload.get("symbol", underlying.get("symbol", ""))
    open_date = date.today()

    if logger:
        logger.info(
            f"480  Underlying price: {ul_price}, interest rate: {r:.4%}, dividend yield: {q:.4%}, volatility: {iv:.2f}%"
        )

    headers: list[tuple[str, str]] = [
        ("Open Date", "yyyy-mm-dd"),
        ("Expiration", "yyyy-mm-dd"),
        ("DTE", "#,##0"),
        ("Type", "@"),
        ("Break Even", "$#,##0.00"),
        ("UL Price", "$#,##0.00"),
        ("Strike", "$#,##0.00"),
        ("Mark (Buy Price)", "$#,##0.00"),
        ("IV (%)", "0.000"),
    ]
    for days_out, _ in SCENARIO_SPECS:
        headers.append((f"Sell Date {days_out}D", "yyyy-mm-dd"))
    for days_out, _ in SCENARIO_SPECS:
        headers.append((f"Sell DTE {days_out}D", "#,##0"))
    for days_out, move in SCENARIO_SPECS:
        headers.append((f"Sell UL {sign}{int(move * 100)}% {days_out}D", "$#,##0.00"))
    for days_out, move in SCENARIO_SPECS:
        headers.append(
            (f"Sell Price {sign}{int(move * 100)}% {days_out}D", "$#,##0.00")
        )
    for days_out, move in SCENARIO_SPECS:
        headers.append(
            (
                f"Profit {sign}{int(move * 100)}% {days_out}D",
                "+$#,##0.00;-$#,##0.00;$0.00",
            )
        )

    headers.append(("Chg 15p", "+0.00%;-0.00%;0.00%"))
    headers.append(("Chg 30p", "+0.00%;-0.00%;0.00%"))
    headers.append(("Chg 50p", "+0.00%;-0.00%;0.00%"))

    ws.append([h[0] for h in headers])

    eligible = _filter_scenario_contracts(
        contracts, iv, min_dte, min_open_interest, max_iv=100
    )
    if logger:
        logger.info(
            f"517 Found {len(eligible)} eligible {option_type} contracts with DTE >= {min_dte} and openInterest > {min_open_interest} and IV: {iv}"
        )

    for contract in eligible:
        exp_date = date.fromisoformat(contract["expiration_date"])
        dte = contract.get("daysToExpiration")
        break_even_val = contract.get("breakEven")
        break_even = float(break_even_val) if break_even_val is not None else None
        strike = float(contract.get("strikePrice") or 0.0)
        mark = _get_contract_mark(contract)
        iv_pct = contract.get("volatility")
        oi = contract.get("openInterest")
        chain_dte = contract.get("daysToExpiration")
        lng_name = contract.get("symbol", "")
        file_name = "_".join(filter(None, str(lng_name).split(" ")))

        sell_dates: list[date] = []
        sell_dtes: list[int | None] = []
        sell_uls: list[float] = []
        sell_prices: list[float | None] = []
        profits: list[float | None] = []
        profit_pcts: list[float | None] = []

        for days_out, move in SCENARIO_SPECS:
            sell_date = open_date + timedelta(days=days_out)
            sell_dte = (exp_date - sell_date).days
            mult = (1.0 + move) if opt == "call" else (1.0 - move)
            target_ul = ul_price * mult

            sell_dates.append(sell_date)
            sell_uls.append(target_ul)

            if (
                sell_dte > 0
                and ul_price > 0
                and strike > 0
                and iv_pct is not None
                and float(iv_pct) > 8.0
            ):
                ivm = iv_pct / 100.0
                """ Assume longer-dated options are going in the direction desired, 
                   and IV is increasing as time goes on. 
                """
                if sell_dte > 100:
                    ivm = ivm * 1.5
                elif sell_dte > 60:
                    ivm = ivm * 1.25

                proj_price = calculate_option_price(
                    ticker=ticksym,
                    S=ul_price,
                    K=strike,
                    DTE=sell_dte,
                    chain_dte=chain_dte,
                    r=r,
                    iv=ivm,
                    option_type=opt,
                    q=q,
                    symbol=file_name,
                    logger=logger,
                    write_input_file=write_input_file,
                )
                profit = (proj_price - mark) if mark is not None else None
                profit_pct = (
                    (profit / mark)
                    if (profit is not None and mark is not None and mark > 0)
                    else None
                )
                sell_dtes.append(sell_dte)
                sell_prices.append(proj_price)
                profits.append(profit)
                profit_pcts.append(profit_pct)

                if profit_pct is not None and profit_pct > 1.99 and ta_data is not None:
                    adx_14 = ta_data.latest_adx_14()
                    di_14 = ta_data.latest_di14_uptrend()
                    roc_14 = ta_data.latest_roc_14()
                    sma_150 = ta_data.latest_sma_150()
                    if logger:
                        logger.info(
                            f"570  ADX(14): {adx_14} : DI+>DI-: {di_14} : ROC(14): {roc_14} : UL: {target_ul} : 150ma: {sma_150} : Mark: {mark} : IVm: {ivm:.2%} : Profit%: {profit_pct:.2%}"
                        )
                    if (
                        adx_14 is not None
                        and adx_14 > 30.0
                        and mark < 10.0
                        and sma_150 is not None
                        and roc_14 is not None
                    ):

                        if (
                            di_14 is False
                            and opt == "put"
                            and target_ul < sma_150
                            and roc_14 < -3.0
                        ):
                            if logger:
                                logger.info(
                                    f"***582 High profit percentage for {contract.get('symbol')} : {exp_date} : {strike} : UL {target_ul} : 150ma {sma_150} : Mark {mark} : IVm {ivm:.2%} : {profit_pct:.2%}"
                                )
                            if high_profit_file:
                                high_profit_file.write(
                                    f"{contract.get('symbol')} : {exp_date} : {strike} : Mark {mark:.2f} : Sell UL {target_ul:.2f} : Sell IV@sell {ivm:.2%} : Sell Date {sell_date} : Price {proj_price:.2f} : {profit_pct:.2%}\n"
                                )

                        if (
                            di_14 is True
                            and opt == "call"
                            and target_ul > sma_150
                            and roc_14 > 3.0
                        ):
                            if logger:
                                logger.info(
                                    f"597 High profit percentage for {contract.get('symbol')} : {exp_date} : {strike} : UL {target_ul} : 150ma {sma_150} : Mark {mark} : IVm {ivm:.2%} : {profit_pct:.2%}"
                                )
                            if high_profit_file:
                                high_profit_file.write(
                                    f"{contract.get('symbol')} : {exp_date} : {strike} : Mark {mark:.2f} : Sell UL {target_ul:.2f} : IV@sell {ivm:.2%} : Sell Date {sell_date} : Price {proj_price:.2f} : {profit_pct:.2%}\n"
                                )

            else:
                sell_dtes.append(None)
                sell_prices.append(None)
                profits.append(None)
                profit_pcts.append(None)

        ws.append(
            [
                open_date,
                exp_date,
                dte,
                contract.get("putCall", opt.upper()),
                break_even,
                ul_price,
                strike,
                mark,
                float(iv_pct) if iv_pct is not None else None,
                *sell_dates,
                *sell_dtes,
                *sell_uls,
                *sell_prices,
                *profits,
                *profit_pcts,
            ]
        )

    _format_sheet_table(ws, table_name, headers, len(eligible))


def _save_workbook_safely(
    wb: Workbook,
    output_path: Path,
    logger: logging.Logger | None = None,
    max_attempts: int = 5,
    base_delay: float = 0.5,
) -> None:
    """Save an openpyxl workbook via a temp file with retry on transient Windows I/O errors."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    saved_tmp = False
    try:
        for attempt in range(1, max_attempts + 1):
            try:
                if not saved_tmp:
                    fd, raw_tmp = tempfile.mkstemp(
                        dir=output_path.parent,
                        prefix=f".{output_path.stem}_",
                        suffix=".tmp",
                    )
                    os.close(fd)
                    tmp_path = Path(raw_tmp)
                    wb.save(tmp_path)
                    saved_tmp = True
                assert tmp_path is not None
                os.replace(tmp_path, output_path)
                tmp_path = None
                return
            except OSError as exc:
                if not saved_tmp and tmp_path is not None:
                    try:
                        tmp_path.unlink(missing_ok=True)
                    except OSError:
                        pass
                    tmp_path = None
                if attempt == max_attempts:
                    raise
                delay = base_delay * (2 ** (attempt - 1))
                if logger:
                    logger.warning(
                        f"Transient error saving {output_path} (attempt {attempt}/{max_attempts}): "
                        f"{exc}. Retrying in {delay:.1f}s..."
                    )
                time.sleep(delay)
    finally:
        if tmp_path is not None:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass


def convert_options_to_excel_tab(
    logger: gen_logging.Logger | None = None,
    output_path: str | Path = Path(r"E:\Dev\PTV-Investing\data\option-chains.xlsx"),
) -> int:
    """Combine all Schwab options chain JSON files into a single-tab Excel workbook."""
    tickers = sorted(Path(common.stockdata_path).glob("*_options_chain.json"))
    all_contracts: list[dict[str, Any]] = []

    wb = Workbook()
    all_ws = wb.active
    all_ws.title = "All Options"

    ta_ws = wb.create_sheet("TA Data")

    for input_path in tickers:
        if logger:
            logger.info(f"Ticker : {input_path}")
        payload = json.loads(input_path.read_text(encoding="utf-8"))
        calls, puts = extract_contracts(payload)

        fallback_ticker = input_path.name.replace("_options_chain.json", "").upper()

        ta_data = stockdata.StockData(
            fallback_ticker, data_dir=common.stockdata_path, logger=logger
        )

        for contract in calls + puts:
            if not contract.get("ticker"):
                contract["ticker"] = fallback_ticker
            all_contracts.append(contract)

        _write_ta_data_sheet(ta_ws, fallback_ticker, ta_data.get_ta_data())

    all_contracts.sort(
        key=lambda c: (
            c.get("ticker", ""),
            c.get("expiration_date", ""),
            float(c.get("strikePrice") or 0.0),
            c.get("putCall", ""),
        )
    )
    _write_options_table(all_ws, "AllOptionsTable", all_contracts, logger=logger)

    _save_workbook_safely(wb, Path(output_path), logger=logger)
    return len(all_contracts)


def convert_options_json_to_excel(
    ul_ticker: str,
    input_path: str | Path,
    output_path: str | Path,
    logger: gen_logging.Logger | None = None,
    high_profit_file: TextIO | None = None,
    write_input_file: bool = False,
) -> tuple[int, int]:
    """Read a Schwab options chain JSON file and write a formatted Excel workbook."""
    input_path = Path(input_path)
    output_path = Path(output_path)

    logger.info(
        f"convert_options_json_to_excel() -- input_path : {input_path}  output_path : {output_path}\n  ul_ticker : {ul_ticker}"
    )

    payload = json.loads(input_path.read_text(encoding="utf-8"))
    calls, puts = extract_contracts(payload)
    all_contracts = sorted(
        calls + puts,
        key=lambda c: (
            c.get("expiration_date", ""),
            float(c.get("strikePrice") or 0.0),
            c.get("putCall", ""),
        ),
    )

    logger.info(f"payload   calls : {calls}  puts : {puts}")

    ta_data = stockdata.StockData(
        ul_ticker, data_dir=common.stockdata_path, logger=logger
    )

    wb = Workbook()
    summary_ws = wb.active
    summary_ws.title = "Summary"
    _write_summary_sheet(summary_ws, payload, calls, puts, ta_data)

    all_ws = wb.create_sheet("All Options")
    _write_options_table(all_ws, "AllOptionsTable", all_contracts, logger=logger)

    calls_ws = wb.create_sheet("Calls")
    _write_options_table(calls_ws, "CallsTable", calls, logger=logger)

    puts_ws = wb.create_sheet("Puts")
    _write_options_table(puts_ws, "PutsTable", puts, logger=logger)

    call_scenarios_ws = wb.create_sheet("Call Scenarios")
    _write_scenarios_sheet(
        call_scenarios_ws,
        "CallScenariosTable",
        calls,
        payload,
        "call",
        logger=logger,
        high_profit_file=high_profit_file,
        ta_data=ta_data,
        write_input_file=write_input_file,
    )

    put_scenarios_ws = wb.create_sheet("Put Scenarios")
    _write_scenarios_sheet(
        put_scenarios_ws,
        "PutScenariosTable",
        puts,
        payload,
        "put",
        logger=logger,
        high_profit_file=high_profit_file,
        ta_data=ta_data,
        write_input_file=write_input_file,
    )

    ta_ws = wb.create_sheet("TA Data")
    _write_ta_data_sheet(ta_ws, ul_ticker, ta_data)

    bull_call_ws = wb.create_sheet("Bull Call Spreads")
    _write_bull_call_spreads_sheet(
        bull_call_ws,
        "BullCallSpreadsTable",
        calls,
        payload,
        logger=logger,
    )

    _save_workbook_safely(wb, output_path, logger=logger)
    return len(calls), len(puts)


def main(
    logger: Any = None,
) -> None:

    logger.info("in main")

    parser = argparse.ArgumentParser(
        description="Convert a Schwab options chain JSON file to an Excel workbook."
    )
    parser.add_argument(
        "input_json",
        nargs="?",
        default=common.stockdata_path + "/spyi_options_chain.json",
        help="Path to the Schwab options chain JSON file (default: data/nvda_options_chain.json)",
    )
    parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="Output .xlsx path (default: same name as input with .xlsx extension)",
    )
    args = parser.parse_args()

    in_path = Path(args.input_json)
    if not in_path.exists():
        raise FileNotFoundError(f"Input JSON file not found: {in_path}")

    logger.info(args.output)

    out_path = Path(args.output) if args.output else in_path.with_suffix(".xlsx")
    ul_ticker = in_path.stem.split("_")[0].upper()
    call_count, put_count = convert_options_json_to_excel(
        ul_ticker, in_path, out_path, logger=logger
    )
    logger.info(
        f"Created {out_path} ({call_count} calls, {put_count} puts, {call_count + put_count} total contracts)."
    )


def main1(logger):
    convert_options_to_excel_tab(logger)


if __name__ == "__main__":
    logger = gen_logging.setup_logging(logger_name="Options_to_Excel")
    logger.info("test")
    main1(logger)
