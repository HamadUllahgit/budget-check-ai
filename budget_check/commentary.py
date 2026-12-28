"""Write the variance commentary with Claude, then check it before it reaches the report.

Claude only receives figures that passed the checks. Each comment that comes back is
compared with the figures for its own cost centre. A comment with a number we did not
supply, or with over and under the wrong way round, is rejected. After one retry, a plain
template sentence is used instead, and the report says which one it was.
"""
import json
import os
import re

DEFAULT_MODEL = "claude-sonnet-5-6"

SYSTEM = """You write short variance commentary for a management accounts pack.

Rules:
- Use only the figures provided. Copy amounts exactly as written, for example 12,400. Do not round, add up or calculate new ones.
- Write every quantity in digits, never in words.
- Say which accounts drive the variance. Do not guess at the business reason. If the cause matters, say what the budget owner should confirm.
- These are costs. A positive variance is an overspend, a negative variance is an underspend.
- One or two plain sentences for each cost centre.

Reply with JSON only: {"comments": [{"cost_centre": "...", "comment": "..."}]}"""


def money(x):
    return f"{abs(x):,.0f}"


def build_facts(lines, centres, through_month):
    """The only information the model ever sees."""
    facts = []
    for _, c in centres[centres["material"]].iterrows():
        own = lines[lines["cost_centre"] == c["cost_centre"]]
        own = own.reindex(own["variance"].abs().sort_values(ascending=False).index).head(3)
        facts.append(dict(
            cost_centre=c["cost_centre"], name=c["name"], owner=c["owner"], period=f"Jan to {through_month}",
            budget=money(c["budget"]), actual=money(c["actual"]), variance=money(c["variance"]),
            direction="overspend" if c["variance"] > 0 else "underspend",
            percent=None if c["percent"] != c["percent"] or c["percent"] is None else f"{abs(c['percent']):.1f}%",
            main_accounts=[dict(account=a["account"], budget=money(a["budget"]), actual=money(a["actual"]),
                                variance=money(a["variance"]),
                                direction="overspend" if a["variance"] > 0 else "underspend")
                           for _, a in own.iterrows() if a["variance"] != 0],
        ))
    return facts


def _numbers(text):
    """'41,200', '41.2k' and '12.5%' as (value, is it a percentage)."""
    found = set()
    for digits, suffix in re.findall(r"(\d[\d,]*(?:\.\d+)?)\s*(%|k\b|m\b)?", text, flags=re.I):
        value = float(digits.replace(",", ""))
        value *= {"k": 1_000, "m": 1_000_000}.get(suffix.lower(), 1)
        found.add((round(value, 2), suffix == "%"))
    return found


def problems(comment, fact):
    """Reasons to reject a comment. An empty list means it passed."""
    out = []
    # Codes and account names can contain digits, so take them out before looking for figures.
    text = comment
    for label in sorted([fact["cost_centre"], fact["name"]] + [a["account"] for a in fact["main_accounts"]],
                        key=len, reverse=True):
        text = text.replace(label, " ")
    allowed = set()
    for item in [fact] + fact["main_accounts"]:
        for field in ("budget", "actual", "variance", "percent"):
            if item.get(field):
                allowed |= _numbers(item[field])
    for value, is_percent in sorted(_numbers(text) - allowed):
        out.append(f"{value:,.10g}{'%' if is_percent else ''} is not in the figures supplied")

    directions = {fact["direction"]} | {a["direction"] for a in fact["main_accounts"]}
    if directions == {"overspend"} and re.search(r"\bunder(?:spen|\s+budget)|\bbelow\s+budget", text, re.I):
        out.append("says underspend, but every figure is an overspend")
    if directions == {"underspend"} and re.search(r"\bover(?:spen|\s+budget)|\babove\s+budget", text, re.I):
        out.append("says overspend, but every figure is an underspend")
    if not comment.strip():
        out.append("comment is empty")
    return out


def template(fact):
    pct = f" ({fact['percent']})" if fact["percent"] else ""
    text = (f"{fact['name']} shows an {fact['direction']} of {fact['variance']}{pct} for {fact['period']}, "
            f"with actuals of {fact['actual']} against a budget of {fact['budget']}.")
    if fact["main_accounts"]:
        top = fact["main_accounts"][0]
        text += f" The largest driver is {top['account']}, an {top['direction']} of {top['variance']}."
    return text + f" {fact['owner']} to confirm the cause."


def make_client(provider):
    import anthropic

    needed = {"claude": ["ANTHROPIC_API_KEY"],
              "foundry": ["ANTHROPIC_FOUNDRY_API_KEY", "ANTHROPIC_FOUNDRY_RESOURCE"]}
    missing = [name for name in needed.get(provider, []) if not os.environ.get(name)]
    if missing:
        raise ValueError(f"set {' and '.join(missing)} first, or leave out --ai")
    if provider == "claude":
        return anthropic.Anthropic()  # reads ANTHROPIC_API_KEY
    if provider == "foundry":
        # reads ANTHROPIC_FOUNDRY_API_KEY and ANTHROPIC_FOUNDRY_RESOURCE
        return anthropic.AnthropicFoundry()
    raise ValueError(f"Unknown provider: {provider}")


def _ask(client, facts, feedback=None):
    prompt = "Figures:\n" + json.dumps(facts, indent=2)
    if feedback:
        prompt += "\n\nYour last comments were rejected. Fix these problems:\n" + json.dumps(feedback, indent=2)
    reply = client.messages.create(
        model=os.environ.get("BUDGET_CHECK_MODEL", DEFAULT_MODEL), max_tokens=4000,
        system=SYSTEM, messages=[{"role": "user", "content": prompt}])
    text = "".join(b.text for b in reply.content if b.type == "text")
    try:
        items = json.loads(text[text.index("{"): text.rindex("}") + 1])["comments"]
        return {str(i["cost_centre"]): str(i["comment"]) for i in items}
    except (ValueError, KeyError, TypeError):
        return {}  # An unreadable reply is treated like a missing comment.


def write_commentary(facts, client=None):
    """Return one dict per cost centre: cost_centre, comment, source, rejected."""
    accepted, rejected = {}, {}
    if client is not None:
        waiting, feedback = facts, None
        for _ in range(2):
            if not waiting:
                break
            drafts = _ask(client, waiting, feedback)
            feedback = {}
            for f in waiting:
                draft = drafts.get(f["cost_centre"], "")
                found = problems(draft, f)
                if found:
                    feedback[f["cost_centre"]] = found
                    rejected.setdefault(f["cost_centre"], []).append(dict(comment=draft, problems=found))
                else:
                    accepted[f["cost_centre"]] = draft
            waiting = [f for f in waiting if f["cost_centre"] in feedback]
    return [dict(cost_centre=f["cost_centre"],
                 comment=accepted.get(f["cost_centre"]) or template(f),
                 source="Claude, figures checked" if f["cost_centre"] in accepted else "Template",
                 rejected=rejected.get(f["cost_centre"], [])) for f in facts]
