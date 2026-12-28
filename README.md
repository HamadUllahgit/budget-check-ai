# Budget check with AI commentary

Checks a budget file, compares it with actuals, and writes the variance commentary. The AI only sees figures that passed the checks, and its comments are checked again before they reach the report.

![The summary sheet](docs/summary.png)

## Why

AI can write variance commentary in seconds. The risk is a confident sentence with a wrong number in it, or a correct sentence about a budget line that was wrong to begin with. This tool deals with both:

1. **Check the budget first.** Lines with errors are held back and listed.
2. **Compare what passed.** Spend that can't be compared is shown, not dropped.
3. **Let Claude write the comments,** using only those figures.
4. **Check every comment.** If it has a number that wasn't supplied, it is rejected and Claude gets one more try. After that, a plain template sentence is used.

## What it checks

| Error: line held back | Warning: line used, needs a look |
|---|---|
| Cost centre not in the list | Negative month |
| Same line twice | Month at least 5 times the usual amount |
| Blank month | Cost centre with no budget |
| Text where a number should be | |

It also compares the file with the approved total, and a reconciliation sheet shows that every amount is accounted for.

## Try it

Needs Python 3.10 or later. All sample data is made up.

```
pip install -r requirements.txt
python -m budget_check --budget sample_data/budget_2026.xlsx --actuals sample_data/actuals_2026.csv --cost-centres sample_data/cost_centres.csv --control-total 3976800 --through Sep
```

That runs without AI and uses template sentences, as in the [sample report](docs/sample_report.xlsx). To have Claude write the commentary, add one of these:

| Option | Set these first |
|---|---|
| `--ai claude` | `ANTHROPIC_API_KEY` |
| `--ai foundry` (Claude in Microsoft Foundry) | `ANTHROPIC_FOUNDRY_API_KEY`, `ANTHROPIC_FOUNDRY_RESOURCE` |

Set `BUDGET_CHECK_MODEL` to use a different model or your own Foundry deployment name.

## Different file layouts

Column names live in a small file in `layouts/`, not in the code. `client_b.json` reads a budget with different headings and two title rows, and gives the same result:

```
python -m budget_check --budget sample_data/budget_2026_client_b.xlsx --layout layouts/client_b.json --actuals sample_data/actuals_2026.csv --cost-centres sample_data/cost_centres.csv --control-total 3976800 --through Sep
```

## Limits

- The comment check covers numbers, and over or under when all the figures point the same way. It can't tell whether a stated reason is true, so Claude is told not to give one. A person should still read the commentary.
- It handles costs only, not income.
- With `--ai`, cost centre names, owner names and the figures for material variances are sent to the AI service. Check that is allowed before using real data.

## Tests

`python -m pytest` runs without an API key. The AI is replaced with prepared replies, including wrong ones, to prove they are rejected.
