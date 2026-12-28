"""Read budget and actuals files into one standard shape, whatever the client calls the columns."""
import json
from pathlib import Path

import pandas as pd

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def load_layout(path):
    layout = json.loads(Path(path).read_text(encoding="utf-8"))
    if len(layout["months"]) != 12:
        raise ValueError(f"{path}: 'months' must list 12 column names")
    return layout


def _read(path, header_row=1):
    path = Path(path)
    # Everything is read as text so a bad value is reported, not silently turned into a blank.
    if path.suffix.lower() == ".csv":
        df = pd.read_csv(path, dtype=str, keep_default_na=False, header=header_row - 1)
    else:
        df = pd.read_excel(path, dtype=str, keep_default_na=False, header=header_row - 1)
    df.columns = [str(c).strip() for c in df.columns]
    df = df.apply(lambda col: col.str.strip())
    df["row"] = range(header_row + 1, header_row + 1 + len(df))
    return df


def _require(df, columns, path):
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise ValueError(f"{path}: missing columns {missing}. Found {list(df.columns)}")


def load_budget(path, layout):
    """One row per budget line, with month columns Jan to Dec still as text."""
    df = _read(path, layout.get("header_row", 1))
    names = {layout["cost_centre"]: "cost_centre", layout["account"]: "account"}
    names.update(dict(zip(layout["months"], MONTHS)))
    _require(df, names, path)
    df = df.rename(columns=names)[["row", "cost_centre", "account"] + MONTHS]
    return df[(df["cost_centre"] != "") | (df["account"] != "")].reset_index(drop=True)


def load_actuals(path):
    df = _read(path)
    _require(df, ["month", "cost_centre", "account", "amount"], path)
    return df


def load_cost_centres(path):
    df = _read(path)
    _require(df, ["code", "name", "owner"], path)
    return df


def to_number(text):
    """'1,250.00', '£1,250' and '(300)' are numbers. 'TBC' and '' are not, and return None."""
    s = str(text).replace(",", "").replace("£", "").replace("$", "").strip()
    if s.startswith("(") and s.endswith(")"):
        s = "-" + s[1:-1]
    try:
        value = float(s)
    except ValueError:
        return None
    return round(value, 2) if value == value and abs(value) != float("inf") else None
