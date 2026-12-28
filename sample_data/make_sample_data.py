"""Creates the made-up sample files, including the mistakes the checks should find."""
import csv
import random
from pathlib import Path

from openpyxl import Workbook

HERE = Path(__file__).parent
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
CENTRES = [("CC100", "Finance", "Priya Shah"), ("CC200", "IT", "Tom Barker"), ("CC300", "Operations", "Elena Costa"),
           ("CC400", "Customer Services", "Marcus Reid"), ("CC500", "Property Repairs", "Joanne Doyle"),
           ("CC600", "Marketing", "Sam Okafor"), ("CC700", "Innovation Fund", "Priya Shah")]
BASE = {"CC100": {"Salaries": 42000, "Software": 3500, "Audit fees": 2500},
        "CC200": {"Salaries": 38000, "Software": 18000, "Hardware": 6000, "Contractors": 9000},
        "CC300": {"Salaries": 55000, "Travel": 3000, "Vehicle costs": 7500},
        "CC400": {"Salaries": 47000, "Telephony": 4200, "Training": 1500},
        "CC500": {"Materials": 26000, "Contractors": 31000, "Equipment hire": 5200},
        "CC600": {"Salaries": 21000, "Advertising": 8000, "Events": 3000}}
# What really happened, as a share of budget. Anything not listed lands close to 100%.
DRIFT = {("CC200", "Software"): 1.34, ("CC200", "Contractors"): 1.45, ("CC500", "Contractors"): 1.28,
         ("CC500", "Materials"): 1.09, ("CC600", "Advertising"): 0.52, ("CC600", "Events"): 0.40}


def main():
    rnd = random.Random(7)
    rows, approved = [], 0
    for cc, accounts in BASE.items():
        for account, base in accounts.items():
            rows.append([cc, account] + [base] * 12)
            approved += base * 12

    def line(cc, account):
        return next(r for r in rows if r[0] == cc and r[1] == account)

    line("CC300", "Travel")[2 + 4] = None                  # blank May
    line("CC400", "Training")[2 + 8] = "TBC"               # text instead of a number
    line("CC100", "Audit fees")[2 + 2] = 25000             # an extra zero in March
    rows.append(["CC250", "Software"] + [1200] * 12)       # cost centre that does not exist
    rows.append(list(line("CC400", "Telephony")))          # same line twice

    def save(name, headers, top_rows=()):
        wb = Workbook()
        ws = wb.active
        for r in top_rows:
            ws.append(r)
        ws.append(headers)
        for r in rows:
            ws.append(r)
        wb.save(HERE / name)

    save("budget_2026.xlsx", ["Cost Centre", "Account"] + MONTHS)
    save("budget_2026_client_b.xlsx", ["CC Code", "Nominal"] + [f"P{i:02d}" for i in range(1, 13)],
         [["Annual budget 2026"], ["Prepared by Finance"]])

    with open(HERE / "cost_centres.csv", "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows([("code", "name", "owner"), *CENTRES])
    with open(HERE / "actuals_2026.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["month", "cost_centre", "account", "amount"])
        for m in MONTHS[:9]:
            for cc, accounts in BASE.items():
                for account, base in accounts.items():
                    share = DRIFT.get((cc, account), 1.0) * rnd.uniform(0.97, 1.03)
                    w.writerow([m, cc, account, f"{base * share:.2f}"])
            w.writerow([m, "CC300", "Recruitment", f"{rnd.uniform(800, 1600):.2f}"])  # spend nobody budgeted
    print(f"Approved total: {approved}")


if __name__ == "__main__":
    main()
