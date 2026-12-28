"""Compare actuals with the budget lines that passed the checks."""
import pandas as pd

from .loader import MONTHS, to_number


def compare(clean, held, actuals, cost_centres, through_month, min_amount=5000.0, min_percent=10.0):
    """Year to date comparison. These are costs, so a positive variance is an overspend."""
    months = MONTHS[: MONTHS.index(through_month) + 1]
    issues = []

    acts = actuals.copy()
    acts["value"] = [to_number(a) for a in acts["amount"]]
    for _, r in acts[acts["value"].isna() | ~acts["month"].isin(MONTHS)].iterrows():
        issues.append(dict(level="ERROR", check="Actual not usable", row=r["row"], cost_centre=r["cost_centre"],
                           account=r["account"], detail=f"month '{r['month']}', amount '{r['amount']}'"))
    acts = acts[acts["value"].notna() & acts["month"].isin(months)]
    acts = acts.groupby(["cost_centre", "account"], as_index=False)["value"].sum()

    lines = clean[["cost_centre", "account"]].copy()
    lines["budget"] = clean[months].sum(axis=1).round(2)
    merged = lines.merge(acts, on=["cost_centre", "account"], how="outer", indicator=True)

    # Actuals with no usable budget are listed, never dropped.
    held_keys = set(zip(held["cost_centre"], held["account"]))
    not_compared = merged[merged["_merge"] == "right_only"][["cost_centre", "account", "value"]].copy()
    not_compared = not_compared.rename(columns={"value": "actual"}).round(2)
    not_compared["reason"] = ["Budget line held back" if k in held_keys else "No budget line"
                              for k in zip(not_compared["cost_centre"], not_compared["account"])]

    lines = merged[merged["_merge"] != "right_only"].drop(columns="_merge").rename(columns={"value": "actual"})
    lines["actual"] = lines["actual"].astype(float).fillna(0.0).round(2)
    names = cost_centres.set_index("code")
    lines["name"] = lines["cost_centre"].map(names["name"])
    lines["owner"] = lines["cost_centre"].map(names["owner"])
    lines = _add_variance(lines, min_amount, min_percent)

    centres = lines.groupby(["cost_centre", "name", "owner"], as_index=False)[["budget", "actual"]].sum().round(2)
    centres = _add_variance(centres, min_amount, min_percent)

    totals = dict(
        actual_total=round(acts["value"].sum(), 2),
        actual_compared=round(lines["actual"].sum(), 2),
        actual_not_compared=round(not_compared["actual"].sum(), 2),
    )
    return lines, centres, not_compared, issues, totals


def _add_variance(df, min_amount, min_percent):
    df = df.copy()
    df["variance"] = (df["actual"] - df["budget"]).round(2)
    df["percent"] = [round(v / b * 100, 1) if b else None for v, b in zip(df["variance"], df["budget"])]
    df["material"] = [abs(v) >= min_amount and (pd.isna(p) or abs(p) >= min_percent)
                      for v, p in zip(df["variance"], df["percent"])]
    return df
