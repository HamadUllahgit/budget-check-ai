"""Write the Excel report. Variances are live formulas so finance can trace them."""
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

HEAD = PatternFill("solid", fgColor="1F3A4D")
FILLS = {"ERROR": PatternFill("solid", fgColor="F8D7DA"), "WARNING": PatternFill("solid", fgColor="FFF3CD")}
FLAG = PatternFill("solid", fgColor="FFF3CD")
MONEY = '#,##0;-#,##0;"-"'
# These are costs, so an overspend (positive) is the one shown in red.
VARIANCE, PERCENT = '[Red]#,##0;-#,##0;"-"', '[Red]0.0%;-0.0%;0.0%'
WRAP = Alignment(wrap_text=True, vertical="top")


def _header(ws, row, titles, widths=None):
    for i, t in enumerate(titles, 1):
        c = ws.cell(row, i, t)
        c.font, c.fill = Font(name="Calibri", bold=True, color="FFFFFF"), HEAD
        right = t.startswith(("Budget", "Actual", "Variance", "Amount"))
        c.alignment = Alignment(horizontal="right" if right else "center" if t in ("Material", "File row") else None,
                                vertical="center")
    for i, w in enumerate(widths or [], 1):
        ws.column_dimensions[get_column_letter(i)].width = w


def _title(ws, text, note):
    ws["A1"], ws["A2"] = text, note
    ws["A1"].font, ws["A2"].font = Font(name="Calibri", bold=True, size=14), Font(name="Calibri", italic=True, color="666666")
    ws.sheet_view.showGridLines = False


def _page(ws):
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True


def _variance_table(ws, df, keys, top):
    n = len(keys)
    b, a, v = (get_column_letter(n + i) for i in (1, 2, 3))
    first = top + 1
    for r, (_, line) in enumerate(df.iterrows(), first):
        for i, k in enumerate(keys, 1):
            ws.cell(r, i, line[k])
        ws.cell(r, n + 1, line["budget"])
        ws.cell(r, n + 2, line["actual"])
        ws.cell(r, n + 3, f"={a}{r}-{b}{r}")
        ws.cell(r, n + 4, f'=IF({b}{r}=0,"n/a",{v}{r}/{b}{r})')
        ws.cell(r, n + 5, "Yes" if line["material"] else "")
        if line["material"]:
            for i in range(1, n + 6):
                ws.cell(r, i).fill = FLAG
    last = first + len(df) - 1
    total = last + 1
    ws.cell(total, 1, "Total compared")
    for col in (b, a, v):
        ws[f"{col}{total}"] = f"=SUM({col}{first}:{col}{last})" if len(df) else 0
    ws.cell(total, n + 4, f'=IF({b}{total}=0,"n/a",{v}{total}/{b}{total})')
    for i in range(1, n + 6):
        ws.cell(total, i).font = Font(name="Calibri", bold=True)
    for r in range(first, total + 1):
        for i, fmt in enumerate((MONEY, MONEY, VARIANCE, PERCENT), 1):
            ws.cell(r, n + i).number_format = fmt
        ws.cell(r, n + 5).alignment = Alignment(horizontal="center")
    return total


def write_report(path, centres, lines, not_compared, held, issues, comments, recon, totals, through_month):
    wb = Workbook()
    errors = sum(i["level"] == "ERROR" for i in issues)
    warnings = len(issues) - errors

    ws = wb.active
    ws.title = "Summary"
    _title(ws, f"Budget against actuals, Jan to {through_month}",
           f"{errors} errors and {warnings} warnings found. {len(held)} budget lines held back, see Checks. "
           "Highlighted rows are material, overspends are red.")
    _header(ws, 4, ["Cost centre", "Name", "Owner", "Budget", "Actual", "Variance", "Variance %", "Material"],
            [16, 24, 20, 14, 14, 14, 12, 26])
    row = _variance_table(ws, centres, ["cost_centre", "name", "owner"], 4) + 1
    ws.cell(row, 1, f"Plus {totals['actual_not_compared']:,.0f} of actual spend that could not be compared, see Not compared.")
    ws.cell(row, 1).font = Font(name="Calibri", italic=True, color="666666")
    row += 2
    ws.cell(row, 1, "Commentary").font = Font(name="Calibri", bold=True, size=12)
    row += 1
    for i, t in ((1, "Cost centre"), (2, "Comment"), (8, "Written by")):
        ws.cell(row, i, t)
    for i in range(1, 9):
        ws.cell(row, i).font, ws.cell(row, i).fill = Font(name="Calibri", bold=True, color="FFFFFF"), HEAD
    ws.merge_cells(start_row=row, start_column=2, end_row=row, end_column=7)
    for c in comments:
        row += 1
        ws.cell(row, 1, c["cost_centre"]).alignment = WRAP
        ws.cell(row, 2, c["comment"]).alignment = WRAP
        ws.cell(row, 8, c["source"]).alignment = WRAP
        ws.merge_cells(start_row=row, start_column=2, end_row=row, end_column=7)
        ws.row_dimensions[row].height = 15 * (len(c["comment"]) // 110 + 1) + 6

    ws = wb.create_sheet("Checks")
    _title(ws, "Checks", "Lines with an error are held back from the comparison. Lines with a warning are used but need a look.")
    _header(ws, 4, ["Level", "Check", "File row", "Cost centre", "Account", "Detail"], [11, 22, 10, 13, 24, 78])
    for r, i in enumerate(sorted(issues, key=lambda x: x["level"]), 5):
        for col, k in enumerate(("level", "check", "row", "cost_centre", "account", "detail"), 1):
            ws.cell(r, col, i[k])
        ws.cell(r, 3).alignment = Alignment(horizontal="center")
        ws.cell(r, 1).fill = FILLS[i["level"]]

    ws = wb.create_sheet("Line detail")
    _title(ws, "Line detail", "Every budget line that passed the checks.")
    _header(ws, 4, ["Cost centre", "Name", "Account", "Budget", "Actual", "Variance", "Variance %", "Material"],
            [16, 24, 24, 14, 14, 14, 12, 10])
    _variance_table(ws, lines, ["cost_centre", "name", "account"], 4)

    ws = wb.create_sheet("Not compared")
    _title(ws, "Actuals that could not be compared", "Real spend with no usable budget line. Listed so nothing goes missing.")
    _header(ws, 4, ["Cost centre", "Account", "Actual", "", "Reason"], [13, 24, 14, 3, 28])
    for r, (_, line) in enumerate(not_compared.iterrows(), 5):
        for col, k in ((1, "cost_centre"), (2, "account"), (3, "actual"), (5, "reason")):
            ws.cell(r, col, line[k])
        ws.cell(r, 3).number_format = MONEY

    ws = wb.create_sheet("Reconciliation")
    _title(ws, "Reconciliation", "Proves every amount in the source files is accounted for.")
    _header(ws, 4, ["Full year budget", "Amount"], [44, 18])
    control = recon["control_total"]
    rows = [("Lines that passed", recon["clean_total"]), ("Lines held back", recon["held_total"]),
            ("Total of the two", "=B5+B6"), ("Total in the budget file", recon["file_total"]),
            ("Difference (should be zero)", "=B7-B8"),
            ("Approved total", "Not given" if control is None else control),
            ("File against approved total", "Not checked" if control is None else "=B8-B10"), None,
            ("Year to date actuals", "Amount"),
            ("Compared with budget", totals["actual_compared"]),
            ("Not compared", totals["actual_not_compared"]), ("Total of the two", "=B14+B15"),
            ("Total in the actuals file", totals["actual_total"]), ("Difference (should be zero)", "=B16-B17")]
    for r, pair in enumerate(rows, 5):
        if pair:
            ws.cell(r, 1, pair[0])
            ws.cell(r, 2, pair[1]).number_format = '#,##0.00;[Red]-#,##0.00;0.00'
    _header(ws, 13, ["Year to date actuals", "Amount"])

    for ws in wb:
        ws.freeze_panes = "A5"
        _page(ws)
    wb.save(path)
