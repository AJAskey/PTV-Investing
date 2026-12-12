from pathlib import Path

import pandas as pd

from process_ta_data import calculate_indicators, load_price_history
import common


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

    def __init__(self, ticker: str, data_dir: str | Path = "data") -> None:
        """Load price history for `ticker` and compute technical indicators."""
        cleaned = ticker.strip()
        if not cleaned:
            raise ValueError("Ticker symbol cannot be empty.")

        self.ticker: str = cleaned.upper()
        self.data_path: Path = (
            Path(data_dir) / f"{self.ticker.lower()}_price_history.json"
        )
        print(f"Loading price history for {self.ticker} from {self.data_path}...")

        if not self.data_path.exists():
            raise FileNotFoundError(
                f"Price history file not found for {self.ticker}: {self.data_path}"
            )

        raw_df = load_price_history(self.data_path)
        self.df: pd.DataFrame = calculate_indicators(raw_df)

    def _latest_value(self, column: str) -> float | None:
        """Return the latest non-NaN float value for `column`, or None if unavailable."""
        if self.df.empty or column not in self.df.columns:
            return None
        value = self.df[column].iloc[-1]
        if pd.isna(value):
            return None
        return float(value)

    def latest_price(self) -> float | None:
        """Return the most recent closing price."""
        return self._latest_value("close")

    def latest_sma_20(self) -> float | None:
        """Return the most recent 20-day simple moving average."""
        return self._latest_value("sma_20")

    def latest_sma_50(self) -> float | None:
        """Return the most recent 50-day simple moving average."""
        return self._latest_value("sma_50")

    def latest_sma_150(self) -> float | None:
        """Return the most recent 150-day simple moving average."""
        return self._latest_value("sma_150")

    def latest_rsi_14(self) -> float | None:
        """Return the most recent 14-period RSI."""
        return self._latest_value("rsi_14")

    def latest_adx_14(self) -> float | None:
        """Return the most recent 14-period ADX."""
        return self._latest_value("adx_14")

    def latest_roc_14(self) -> float | None:
        """Return the most recent 14-period Rate of change."""
        return self._latest_value("roc_14")

    def latest_di14_uptrend(self) -> bool | None:
        """Return the most recent 14-period DI-Plus > DI-Minus.
        Returns True if DI+ > DI-, False if DI+ < DI-, or None if either value is unavailable.
        """
        dip = self._latest_value("dip_14")
        dim = self._latest_value("dim_14")
        d = dip > dim if dip is not None and dim is not None else None
        return d


if __name__ == "__main__":
    """
    Example usage of the StockData class.
    A simple test for updates to the price history and TA-Lib indicators for a given ticker.
    """

    spy = StockData("SPY", data_dir=common.stockdata_path)
    print(f"Ticker: {spy.ticker}")
    print(f"Latest Price: {spy.latest_price():.2f}")
    print(f"Latest 20-Day SMA: {spy.latest_sma_20():.2f}")
    print(f"Latest RSI 14: {spy.latest_rsi_14():.2f}")
    print(f"Latest ADX 14: {spy.latest_adx_14():.2f}")
    print(f"Latest DI 14 Uptrend: {spy.latest_di14_uptrend()}")
    print(f"Latest ROC 14: {spy.latest_roc_14():.2f}")
