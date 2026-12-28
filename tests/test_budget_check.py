import json
from types import SimpleNamespace

import pandas as pd
import pytest
from openpyxl import load_workbook

from budget_check.checks import check_budget
from budget_check.cli import run
from budget_check.commentary import build_facts, problems, template, write_commentary
from budget_check.loader import MONTHS, to_number

S = "sample_data/"
CENTRES = pd.DataFrame({"code": ["A", "B"], "name": ["Alpha", "Beta"], "owner": ["Ann", "Bob"]})


def sample(tmp_path, budget="budget_2026.xlsx", layout="standard", **kw):
    return run(S + budget, S + "actuals_2026.csv", S + "cost_centres.csv", f"layouts/{layout}.json", "Sep",
               3976800, out=tmp_path / "r.xlsx", **kw)


def budget(*lines):
    rows = [dict(row=i, cost_centre=cc, account=acc, **dict(zip(MONTHS, values)))
            for i, (cc, acc, values) in enumerate(lines, 2)]
    return pd.DataFrame(rows)


class FakeClaude:
    """Returns prepared replies and keeps the prompts, so no key or network is needed."""

    def __init__(self, *replies):
        self.replies, self.prompts = list(replies), []
        self.messages = SimpleNamespace(create=self.create)

    def create(self, **kw):
        self.prompts.append(kw["messages"][0]["content"])
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=self.replies.pop(0))])


FACT = dict(cost_centre="CC200", name="IT", owner="Tom", period="Jan to Sep", budget="100,000", actual="130,000",
            variance="30,000", direction="overspend", percent="30.0%",
            main_accounts=[dict(account="Software 365", budget="50,000", actual="75,000", variance="25,000",
                                direction="overspend")])


def reply(text):
    return json.dumps({"comments": [{"cost_centre": "CC200", "comment": text}]})


@pytest.mark.parametrize("text,value", [("1,250.50", 1250.5), ("£300", 300), ("(300)", -300), ("0", 0),
                                        ("TBC", None), ("", None), ("nan", None), ("inf", None)])
def test_to_number(text, value):
    assert to_number(text) == value


def test_every_planted_mistake_is_found(tmp_path):
    found = {(i["check"], i["cost_centre"]) for i in sample(tmp_path)["issues"]}
    assert found == {("Missing month", "CC300"), ("Not a number", "CC400"), ("Unusual month", "CC100"),
                     ("Unknown cost centre", "CC250"), ("Duplicate line", "CC400"), ("No budget", "CC700"),
                     ("Control total", "")}


def test_clean_budget_has_no_issues():
    b = budget(("A", "Pay", ["100"] * 12), ("B", "Pay", ["50"] * 12))
    clean, held, issues, recon = check_budget(b, CENTRES, 1800)
    assert (len(clean), len(held), issues, recon["file_total"]) == (2, 0, [], 1800)


def test_nothing_goes_missing(tmp_path):
    r = sample(tmp_path)
    assert r["recon"]["clean_total"] + r["recon"]["held_total"] == pytest.approx(r["recon"]["file_total"])
    t = r["totals"]
    assert t["actual_compared"] + t["actual_not_compared"] == pytest.approx(t["actual_total"])
    source = pd.read_csv(S + "actuals_2026.csv")["amount"].sum()
    assert t["actual_total"] == pytest.approx(source)


def test_other_client_layout_gives_the_same_answer(tmp_path):
    a, b = sample(tmp_path), sample(tmp_path, "budget_2026_client_b.xlsx", "client_b")
    pd.testing.assert_frame_equal(a["centres"], b["centres"])


def test_wrong_layout_is_a_clear_error(tmp_path):
    with pytest.raises(ValueError, match="missing columns"):
        sample(tmp_path, "budget_2026_client_b.xlsx", "standard")


def test_held_lines_never_reach_the_model(tmp_path):
    r = sample(tmp_path)
    facts = json.dumps(build_facts(r["lines"], r["centres"], "Sep"))
    assert "CC250" not in facts and "Telephony" not in facts


def test_good_comment_passes():
    assert problems("IT is 30,000 (30%) over budget, driven by Software 365 at 25,000.", FACT) == []
    assert problems("IT is 30k over budget.", FACT) == []


@pytest.mark.parametrize("text", ["IT is 31,000 over budget.", "IT is 25% over budget.", "IT is 30,000 under budget.",
                                  "IT is 3.2m over budget.", ""])
def test_bad_comment_is_rejected(text):
    assert problems(text, FACT)


def test_template_passes_its_own_check(tmp_path):
    r = sample(tmp_path)
    for f in build_facts(r["lines"], r["centres"], "Sep"):
        assert problems(template(f), f) == []


def test_retry_then_accept():
    ai = FakeClaude(reply("IT is 99,999 over budget."), reply("IT is 30,000 over budget."))
    out = write_commentary([FACT], ai)[0]
    assert out["source"].startswith("Claude") and out["comment"] == "IT is 30,000 over budget."
    assert "99,999" in ai.prompts[1]


def test_template_used_after_two_bad_replies():
    out = write_commentary([FACT], FakeClaude("not json", reply("IT is 99,999 over budget.")))[0]
    assert out["source"] == "Template" and len(out["rejected"]) == 2


def test_report_opens_with_all_sheets(tmp_path):
    sample(tmp_path)
    assert load_workbook(tmp_path / "r.xlsx").sheetnames == [
        "Summary", "Checks", "Line detail", "Not compared", "Reconciliation"]
