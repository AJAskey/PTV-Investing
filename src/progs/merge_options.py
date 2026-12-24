from pathlib import Path
import sys
from pydantic import BaseModel

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR))
sys.path.insert(0, str(ROOT_DIR / "src"))
sys.path.insert(0, str(ROOT_DIR / "backend"))


import gen_logging


def main():
    logger = gen_logging.setup_logging(logger_name="Merge_Options")

    # Read TA output file.

    with open(r"E:\Dev\PTV-Investing\swings\ta_output.csv", "r") as file:
        lines = file.read().splitlines()
        header = lines[0]
    logger.info(f"{header}")
    outlines = []

    for i in range(1, len(lines)):
        out = ""
        col = lines[i].split(",")
        for j in range(0, len(col)):
            data = col[j].strip()
            out += f"{data},"
        outlines.append(out[:-1])  # Remove the trailing comma

    for ol in range(len(outlines)):
        logger.info(f"{outlines[ol]}")
        # logger.info(f"ticker : {get_ticker_from_line(outlines[ol])}")

    # Read swing output file.

    with open(r"E:\Dev\PTV-Investing\swings\option_summary.csv", "r") as file:
        sw_lines = file.read().splitlines()
        sw_header = sw_lines[0]
    logger.info(f"{sw_header}")
    sw_outlines = []

    for i in range(1, len(sw_lines)):
        sw_out = ""
        sw_col = sw_lines[i].split(",")
        for j in range(0, len(sw_col)):
            sw_data = sw_col[j].strip()
            sw_out += f"{sw_data},"
        sw_outlines.append(sw_out[:-1])  # Remove the trailing comma

    for ol in range(len(sw_outlines)):
        logger.info(f"{sw_outlines[ol]}")
        # logger.info(f"ticker : {get_ticker_from_line(sw_outlines[ol])}")


"""
Return ticker from line. 
"""


def get_ticker_from_line(line: str) -> str:
    parts = line.split(",")
    if len(parts) > 0:
        return parts[0].strip()
    return ""


if __name__ == "__main__":
    main()
