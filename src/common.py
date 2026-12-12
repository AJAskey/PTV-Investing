from pathlib import Path

"""
This module contains common constants, paths, and utility functions used throughout the project.
"""

ptv_path = str(Path(__file__).resolve().parent.parent)
stockdata_path = f"{ptv_path}/stockdata"
subdata_path = f"{ptv_path}/subs"
input_path = f"{ptv_path}/input"


def dict_to_str(dik, desc=""):
    out_str = desc + "\n"
    for key, value in dik.items():
        out_str += f"  {key} | {value}\n"
    return out_str
