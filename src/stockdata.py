from pathlib import Path

import pandas as pd

from process_ta_data import calculate_indicators, load_price_history
import common
import talib
import gen_logging


class StockData:
    """
    Holds price history and calculated TA-Lib indicators for a single ticker.

    Created to provide a common interface to access to technical indicators used throughout the project.

    Inputs: JSON files containing price and option chain data for tickers downloaded from the
    Schwab developer interface.

    Internals: Uses pandas DataFrames to store price history and calculated indicators.

    TA-Lib is used to calculate the indicators. Uses process_ta_data.calculate_indicators() to load
    and process the data stored in a pandas DataFrame.

    Outputs: Provides methods to access the latest values of price and indicators,
    as well as the underlying DataFrame for further analysis.
    """

    def __init__(
        self,
        ticker: str,
        data_dir: str | Path = "data",
        logger: gen_logging.Logger | None = None,
    ) -> None:
        """Load price history for `ticker` and compute technical indicators."""
        cleaned = ticker.strip()
        if not cleaned:
            raise ValueError("Ticker symbol cannot be empty.")

        self.ticker: str = cleaned.upper()
        self.data_path: Path = (
            Path(data_dir) / f"{self.ticker.lower()}_price_history.json"
        )

        self.logger = logger
        self.logger.info(
            f"Loading price history for {self.ticker} from {self.data_path}..."
        )

        if not self.data_path.exists():
            raise FileNotFoundError(
                f"Price history file not found for {self.ticker}: {self.data_path}"
            )

        raw_df = load_price_history(self.data_path)
        self.df: pd.DataFrame = raw_df

        self.open_p = self.df["open"].to_numpy(dtype=float)
        self.high = self.df["high"].to_numpy(dtype=float)
        self.low = self.df["low"].to_numpy(dtype=float)
        self.close = self.df["close"].to_numpy(dtype=float)
        self.volume = self.df["volume"].to_numpy(dtype=float)

        self.ta_data = {}
        self.update()

    def _latest_value(self, column: str) -> float | None:
        """Return the latest non-NaN float value for `column`, or None if unavailable."""
        if self.df.empty or column not in self.df.columns:
            return None
        value = self.df[column].iloc[-1]
        if pd.isna(value):
            return None
        return float(value)

    def find_di_trend(self):
        if self.ta_data["DIP_14"] > self.ta_data["DIM_14"]:
            return "UP"
        return "DOWN"

    def update(self):

        self.df["sma_50"] = talib.SMA(self.close, timeperiod=50)
        self.df["sma_150"] = talib.SMA(self.close, timeperiod=150)
        self.df["ema_21"] = talib.EMA(self.close, timeperiod=21)
        self.df["roc_22"] = talib.ROC(self.close, timeperiod=22)
        self.df["adx_14"] = talib.ADX(self.high, self.low, self.close, timeperiod=14)
        self.df["dip_14"] = talib.PLUS_DI(
            self.high, self.low, self.close, timeperiod=14
        )
        self.df["dim_14"] = talib.MINUS_DI(
            self.high, self.low, self.close, timeperiod=14
        )
        self.df["rsi_14"] = talib.RSI(self.close, timeperiod=14)
        self.df["atr_14"] = talib.ATR(self.high, self.low, self.close, timeperiod=14)
        self.df["stdev_22"] = talib.STDDEV(self.close, timeperiod=22)
        self.df["vol_65"] = talib.SMA(self.volume, timeperiod=65)

        self.ta_data["TICKER"] = self.ticker
        self.ta_data["PRICE"] = self._latest_value("close")

        self.ta_data["SMA_50"] = self._latest_value("sma_50")
        self.ta_data["SMA_50R"] = self.ta_data["PRICE"] / self.ta_data["SMA_50"]
        self.ta_data["SMA_150"] = self._latest_value("sma_150")
        self.ta_data["SMA_150R"] = self.ta_data["PRICE"] / self.ta_data["SMA_150"]
        self.ta_data["EMA_21"] = self._latest_value("ema_21")
        self.ta_data["ROC_22"] = self._latest_value("roc_22")
        self.ta_data["ADX_14"] = self._latest_value("adx_14")
        self.ta_data["DIP_14"] = self._latest_value("dip_14")
        self.ta_data["DIM_14"] = self._latest_value("dim_14")
        self.ta_data["DI_TREND"] = self.find_di_trend()
        self.ta_data["RSI_14"] = self._latest_value("rsi_14")
        self.ta_data["ATR_14"] = self._latest_value("atr_14")
        self.ta_data["STDEV_22"] = self._latest_value("stdev_22")
        self.ta_data["VOL_65"] = self._latest_value("vol_65")
        self.ta_data["VOL_R"] = self._latest_value("volume") / self.ta_data["VOL_65"]


if __name__ == "__main__":
    """
    Example usage of the StockData class.
    A simple test for updates to the price history and TA-Lib indicators for a given ticker.
    """

    logger = gen_logging.setup_logging(logger_name="STOCKDATA")

    spy = StockData("SPY", data_dir=common.stockdata_path, logger=logger)
    gen_logging.log_dict(logger, spy.ta_data, "data")
