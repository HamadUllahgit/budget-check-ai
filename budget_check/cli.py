"""Run it: python -m budget_check --help"""
import argparse
import sys

from .checks import check_budget
from .commentary import build_facts, make_client, write_commentary
from .loader import MONTHS, load_actuals, load_budget, load_cost_centres, load_layout
from .report import write_report
from .variance import compare


def run(budget, actuals, cost_centres, layout, through, control_total=None, client=None, out="report.xlsx",
        min_amount=5000.0, min_percent=10.0):
    centres_list = load_cost_centres(cost_centres)
    clean, held, issues, recon = check_budget(load_budget(budget, load_layout(layout)), centres_list, control_total)
    lines, centres, not_compared, more, totals = compare(
        clean, held, load_actuals(actuals), centres_list, through, min_amount, min_percent)
    issues += more
    comments = write_commentary(build_facts(lines, centres, through), client)
    write_report(out, centres, lines, not_compared, held, issues, comments, recon, totals, through)
    return dict(clean=clean, held=held, issues=issues, recon=recon, lines=lines, centres=centres,
                not_compared=not_compared, totals=totals, comments=comments)


def main(argv=None):
    p = argparse.ArgumentParser(prog="budget_check", description="Check a budget, compare it with actuals, "
                                                                "and write commentary that only uses checked figures.")
    p.add_argument("--budget", required=True, help="budget file, .xlsx or .csv")
    p.add_argument("--actuals", required=True, help="actuals file, .xlsx or .csv")
    p.add_argument("--cost-centres", required=True, help="list of valid cost centres")
    p.add_argument("--layout", default="layouts/standard.json", help="which column is which in the budget file")
    p.add_argument("--through", choices=MONTHS, required=True, help="last month to include")
    p.add_argument("--control-total", type=float, help="approved full year total the file should add up to")
    p.add_argument("--ai", choices=["none", "claude", "foundry"], default="none", help="who writes the commentary")
    p.add_argument("--min-amount", type=float, default=5000.0, help="smallest variance worth a comment")
    p.add_argument("--min-percent", type=float, default=10.0, help="smallest percentage worth a comment")
    p.add_argument("--out", default="report.xlsx")
    a = p.parse_args(argv)
    try:
        client = None if a.ai == "none" else make_client(a.ai)
        r = run(a.budget, a.actuals, a.cost_centres, a.layout, a.through, a.control_total, client, a.out,
                a.min_amount, a.min_percent)
    except (ValueError, OSError) as e:
        sys.exit(f"Could not run: {e}")

    errors = sum(i["level"] == "ERROR" for i in r["issues"])
    print(f"Budget lines     {len(r['clean'])} passed, {len(r['held'])} held back")
    print(f"Checks           {errors} errors, {len(r['issues']) - errors} warnings")
    print(f"Material         {int(r['centres']['material'].sum())} of {len(r['centres'])} cost centres")
    for c in r["comments"]:
        print(f"  {c['cost_centre']}  [{c['source']}] {c['comment']}")
        for x in c["rejected"]:
            print(f"        rejected draft: {'; '.join(x['problems'])}")
    print(f"Report           {a.out}")
