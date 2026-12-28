"""The checks a budget has to pass before anyone, or any AI, comments on it.

ERROR   the line is held back and left out of the comparison
WARNING the line is used, but a person should look at it
"""
import pandas as pd

from .loader import MONTHS, to_number


def check_budget(budget, cost_centres, control_total=None):
    """Return (clean lines, held lines, issues, reconciliation)."""
    issues = []

    def add(level, check, row, cost_centre, account, detail):
        issues.append(dict(level=level, check=check, row=row, cost_centre=cost_centre,
                           account=account, detail=detail))

    known = set(cost_centres["code"])
    repeated = budget.duplicated(["cost_centre", "account"], keep=False)
    held, parsed = [], []

    for i, line in budget.iterrows():
        key = (line["row"], line["cost_centre"], line["account"])
        bad = False

        if line["cost_centre"] not in known:
            add("ERROR", "Unknown cost centre", *key, f"'{line['cost_centre']}' is not in the cost centre list")
            bad = True
        if repeated[i]:
            add("ERROR", "Duplicate line", *key, "Same cost centre and account appears more than once")
            bad = True

        values = {m: to_number(line[m]) for m in MONTHS}
        for m in MONTHS:
            if line[m] == "":
                add("ERROR", "Missing month", *key, f"{m} is blank")
                bad = True
            elif values[m] is None:
                add("ERROR", "Not a number", *key, f"{m} contains '{line[m]}'")
                bad = True
            elif values[m] < 0:
                add("WARNING", "Negative budget", *key, f"{m} is {values[m]:,.2f}")

        numbers = [v for v in values.values() if v is not None]
        typical = pd.Series(numbers, dtype=float).median() if numbers else 0
        for m, v in values.items():
            if v is not None and typical > 0 and v >= 5 * typical:
                add("WARNING", "Unusual month", *key,
                    f"{m} is {v:,.2f}, against a typical month of {typical:,.2f}")

        parsed.append(values)
        held.append(bad)

    df = budget.drop(columns=MONTHS).join(pd.DataFrame(parsed, index=budget.index, columns=MONTHS, dtype=float))
    df["total"] = df[MONTHS].sum(axis=1).round(2)
    held = pd.Series(held, index=df.index, dtype=bool)

    for code in cost_centres["code"]:
        if code not in set(budget["cost_centre"]):
            add("WARNING", "No budget", None, code, "", "Cost centre has no budget lines")

    file_total = round(df["total"].sum(), 2)
    if control_total is not None and abs(file_total - control_total) >= 0.01:
        add("ERROR", "Control total", None, "", "",
            f"File adds up to {file_total:,.2f}, approved total is {control_total:,.2f}, "
            f"difference {file_total - control_total:,.2f}")

    reconciliation = dict(
        file_total=file_total,
        clean_total=round(df.loc[~held, "total"].sum(), 2),
        held_total=round(df.loc[held, "total"].sum(), 2),
        control_total=control_total,
    )
    return df[~held].copy(), df[held].copy(), issues, reconciliation
