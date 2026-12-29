import time, os
from pathlib import Path
from schwab_client import SchwabAPIError, SchwabClient, download_ticker_data
import options_to_excel
import gen_logging
import common

"""
This module processes all *_options_chain.json files in the stockdata directory, converting them to Excel
files in the analysis directory.    
"""


def main():

    try:
        os.remove(f"{common.subdata_path}/analysis/HP_file.txt")
        logger.info(f"Removed {common.subdata_path}/analysis/HP_file.txt")
    except FileNotFoundError:
        pass

    with open(f"{common.subdata_path}/analysis/HP_file.txt", "a+") as high_profit_file:
        logger.info(f"Writing to {common.subdata_path}/analysis/HP_file.txt")
        high_profit_file.write("PTV-Investing.net \n")
        high_profit_file.write("High-performance option contracts (HP) \n")
        high_profit_file.write(
            "Stocks with ADX > 30 and DI- > DI+, will show only puts.\nStocks with ADX > 30 and DI- < DI+, will show only calls.\n"
        )
        high_profit_file.write("Only profits greater than 200% are shown. \n")

        tickers = sorted(Path(common.stockdata_path).glob("*_options_chain.json"))

        for ticker in tickers:

            in_path = ticker
            out_path = common.subdata_path + "/analysis/" + f"{in_path.stem}.xlsx"
            ticker_lc = in_path.name.removesuffix("_options_chain.json").lower()
            logger.info(f"Converting {in_path} to {out_path}...")
            call_count, put_count = options_to_excel.convert_options_json_to_excel(
                ticker_lc,
                in_path,
                out_path,
                logger,
                high_profit_file,
                write_input_file=True,
            )
            logger.info(
                f"Created {out_path} ({call_count} calls, {put_count} puts, {call_count + put_count} total contracts)."
            )


def main1():
    logger.info("main1")
    options_to_excel.convert_options_to_excel_tab(logger)


if __name__ == "__main__":

    logger = gen_logging.setup_logging(logger_name="Process_EXCEL_DATA")

    main()
