import common


def get_tickers(input: str = f"{common.ptv_path}/Input/sc-input.csv") -> list:
    """
    Reads the tickers from the stocks.txt file and returns them as a list.
    """
    with open(f"{input}", "r") as file:
        lines = file.read().splitlines()
    t = []
    for line in lines:
        tickers = line.strip().split(",")
        ticker = tickers[0].strip()
        t.append(ticker.replace("_", "").replace('"', ""))
    return t


if __name__ == "__main__":
    tickers = get_tickers()
    print(f"{tickers}")
