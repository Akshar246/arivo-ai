"""
Checked UK immigration rules for the coach.

The coach must take every figure, date and rule from this list instead of from what the
model remembers, because model memory is out of date (the baseline evaluation on
21 Dec 2026 found it quoting a £26,200 salary minimum that no longer applies).

Each rule carries its source and the date it was last checked. When a rule changes, update
it here and re-run evals/run_eval.py. Salary figures come from visa_rules.py, so the job
cards and the coach always agree.

General information only, not immigration advice.
"""
import re
from datetime import date

import visa_rules as vr

CHECKED_ON = "2026-12-21"

# Settlement (indefinite leave to remain), Statement of Changes HC 791, laid 10 Dec 2026.
# Confirmed from legal summaries of HC 791 (Lewis Silkin, Macfarlanes). Check the HC 791
# text on GOV.UK and update this if it differs. Mirrored in frontend/src/constants/settlement.js.
SETTLEMENT_STARTS = "27 January 2027"
SETTLEMENT_FIVE_YEAR_SALARY = 50271

_money = vr._money

GRADUATE = "https://www.gov.uk/graduate-visa"
SW = "https://www.gov.uk/skilled-worker-visa"
SW_SWITCH = "https://www.gov.uk/tier-2-general/switch-to-this-visa"
SETTLEMENT = "https://www.gov.uk/government/consultations/earned-settlement/outcome/a-fairer-pathway-to-settlement-government-response-to-the-consultation"
REGISTER = "https://www.gov.uk/government/publications/register-of-licensed-sponsors-workers"
NEW_ENTRANT_YEARS = "https://studenthub.citystgeorges.ac.uk/student-support-services/visa-and-immigration-advice/working-in-the-uk/skilled-worker"

RULES = [
    {
        "id": "graduate_length",
        "text": "Graduate visa length: 18 months for bachelor's and master's graduates who apply on or after 1 January 2027 "
                "(2 years if they applied on or before 31 December 2026). PhD and other doctoral graduates get 3 years.",
        "source": GRADUATE, "checked": CHECKED_ON,
    },
    {
        "id": "graduate_when_to_apply",
        "text": "You can only apply for a Graduate visa after you have successfully completed your course AND your university "
                "has told the Home Office so. You must hold a Student visa and be in the UK. Someone still studying cannot "
                "apply yet, so they cannot apply early to beat the 1 January 2027 change. You give the CAS number from "
                "your Student visa; no new CAS is needed.",
        "source": GRADUATE, "checked": "2026-12-23",
    },
    {
        "id": "graduate_no_extension",
        "text": "A Graduate visa cannot be extended. To stay longer you must switch to another route you qualify for, "
                "such as Skilled Worker, before it expires. You must be in the UK when you apply for the Graduate visa.",
        "source": GRADUATE, "checked": CHECKED_ON,
    },
    {
        "id": "skilled_worker_standard_salary",
        "text": f"Standard Skilled Worker salary: at least {_money(vr.GENERAL_MINIMUM)} a year or the job's going rate, "
                "whichever is higher.",
        "source": vr.SOURCES["paid_less"], "checked": vr.RULES_CHECKED_ON,
    },
    {
        "id": "skilled_worker_new_entrant",
        "text": f"New entrant salary (for example someone switching from a Student or Graduate visa, or under 26): "
                f"the higher of {_money(vr.REDUCED_FLOOR)} or {vr.REDUCED_PERCENT}% of the job's going rate. "
                "The new entrant rate can be used for up to 4 years in total, including time on the Graduate visa.",
        "source": vr.SOURCES["paid_less"], "also": NEW_ENTRANT_YEARS, "checked": CHECKED_ON,
    },
    {
        "id": "switch_inside_uk",
        "text": "You can switch from a Student or Graduate visa to a Skilled Worker visa from inside the UK. "
                "The application must be made before your current visa expires.",
        "source": SW_SWITCH, "checked": CHECKED_ON,
    },
    {
        "id": "certificate_of_sponsorship",
        "text": "A Skilled Worker visa needs a job offer from an employer with a sponsor licence, who assigns you a "
                "Certificate of Sponsorship. A Certificate of Sponsorship cannot be bought: only the licensed employer "
                "can assign one. Anyone selling one is not legitimate.",
        "source": SW, "checked": CHECKED_ON,
    },
    {
        "id": "settlement_ten_years",
        "text": f"From {SETTLEMENT_STARTS}, the standard qualifying period for settlement (indefinite leave to remain) on the "
                "Skilled Worker route is 10 years instead of 5 (Statement of Changes HC 791, laid 10 December 2026).",
        "source": SETTLEMENT, "checked": CHECKED_ON,
    },
    {
        "id": "settlement_five_year_salary",
        "text": f"A Skilled Worker paid at least {_money(SETTLEMENT_FIVE_YEAR_SALARY)} a year by their sponsor "
                "(and at least the going rate for the job) can still qualify for settlement after 5 years.",
        "source": SETTLEMENT, "checked": CHECKED_ON,
    },
    {
        "id": "sponsor_register",
        "text": "The Home Office register of licensed sponsors lists employers that hold a sponsor licence. Being listed "
                "does not mean a particular role will be sponsored. The legal name on the register can differ from the "
                "brand name (for example Deliveroo is listed as Roofoods Ltd t/a Deliveroo), so a missing match is not "
                "proof that an employer cannot sponsor.",
        "source": REGISTER, "checked": CHECKED_ON,
    },
]

_RULE_WORDS = re.compile(
    r"\b(visa|sponsor\w*|ilr|indefinite leave|settle\w*|graduate route|skilled worker|salary threshold|"
    r"minimum salary|going rate|new entrant|certificate of sponsorship|cos|switch\w*|right to work|"
    r"home office|immigration|brp|evisa|extend\w*)\b",
    re.I,
)


def is_rules_question(message):
    """True when a general-mode message is about visas or settlement, so the rules are added."""
    return bool(_RULE_WORDS.search(message or ""))


def rules_context(today=None):
    """The block added to the coach's system prompt: today's date, the numbered rules, and how to use them."""
    today = today or date.today()
    lines = [f"[{i}] {r['text']} (Source: {r['source']}, checked {r['checked']})" for i, r in enumerate(RULES, 1)]
    return (
        f"\n\nTODAY'S DATE: {today.strftime('%d %B %Y')}.\n\n"
        "CHECKED UK RULES (these override anything you remember):\n"
        + "\n".join(lines)
        + "\n\nHOW TO USE THE CHECKED RULES:\n"
        "- Take every salary figure, date and rule from the CHECKED UK RULES above. Figures you may remember, such as "
        "£26,200, £38,700 or £20,480, are out of date: never state them.\n"
        "- When you use a rule, cite its number like [3], and end with a short 'Sources:' line listing the links you used.\n"
        "- If the question needs a figure or rule that is not in the list, say you don't have a checked figure for it "
        "and point to GOV.UK. Do not guess.\n"
        "- Work out dates from TODAY'S DATE (for example whether an application falls before or after 1 January 2027).\n"
        "- This is general information, not immigration advice. For personal decisions, suggest GOV.UK and the "
        "university's international student advice team."
    )


# ── Answer check ────────────────────────────────────────────────
# Salary figures from older versions of the rules that models still remember. An answer that
# states one of them is wrong today, whatever the model says. Add to this list when rules change.
STALE_FIGURES = ["£26,200", "£25,600", "£20,480", "£38,700", "£30,960", "£23,040", "£20,960", "£10.10"]

_MONEY_OR_PERIOD = re.compile(r"£\s?\d|\b\d+\s?(years?|months?)\b", re.I)
_CITATION = re.compile(r"\[\d{1,2}\]")


def _norm(text):
    return re.sub(r"£\s+", "£", text or "")


def find_stale_figures(text):
    """Out-of-date salary figures stated in an answer."""
    t = _norm(text)
    return [f for f in STALE_FIGURES if f in t]


# On 23 Dec 2026 the coach told a student halfway through a course to apply for a Graduate visa before
# 1 January 2027. That application would be refused and the fee is at risk, so any answer that urges it
# without saying the course must be finished first is rejected.
_RUSH = re.compile(
    r"\b(?:apply|application|submit|secure|lock in|get)\b[^.\n]{0,120}\b(?:before|by|until|on or before)\b[^.\n]{0,30}"
    r"(?:1(?:st)? jan(?:uary)?|jan(?:uary)? 1(?:st)?|31(?:st)? dec(?:ember)?|dec(?:ember)? 31(?:st)?|(?:the )?(?:new year|cut.?off))",
    re.I,
)
_COURSE_DONE = re.compile(r"\b(?:complet\w+|finish\w*)\b[^.\n]{0,60}\b(?:course|degree|studies|programme|msc|bsc|ma)\b"
                          r"|\b(?:course|degree|studies|programme)\b[^.\n]{0,60}\b(?:complet\w+|finish\w*)\b", re.I)


def harmful_advice(text):
    """Advice that could cost a student their visa or their money. Checked on every coach answer."""
    text = re.sub(r"[\u2010-\u2015\u202f\u00a0]", " ", text or "")
    if not re.search(r"graduate\s+(?:visa|route)", text, re.I):
        return []
    # Line by line, so finishing the course mentioned elsewhere doesn't excuse it. "2 years if you applied
    # by 31 December" states the rule rather than urging anyone, so lines with an "if" are fine.
    lines = [ln for ln in text.split("\n") if _RUSH.search(ln)]
    if any(not _COURSE_DONE.search(ln) and not re.search(r"\bif\b", ln, re.I) for ln in lines):
        return ["tells the student to apply for a Graduate visa by a date without saying they must first have "
                "completed their course and their university must have told the Home Office"]
    return []


def answer_problems(text, known_periods=(), listings=""):
    """Problems with a rules answer: stale figures, or figures and periods with no citation.

    known_periods are the student's own ("13 months" left on their visa), which no rule can source.
    listings is the job listings text, if any: salaries and contract lengths in it come from the employers,
    so an answer that quotes jobs needs no citation, only no out-of-date figure of its own.
    """
    if listings:
        stale = [f"states the out-of-date figure {f}" for f in find_stale_figures(text) if f not in _norm(listings)]
        return stale + harmful_advice(text)
    problems = [f"states the out-of-date figure {f}" for f in find_stale_figures(text)] + harmful_advice(text)
    unsourced = text or ""
    for period in sorted(known_periods, key=len, reverse=True):
        unsourced = re.sub(rf"\b{re.escape(period)}\b", "", unsourced, flags=re.I)
    if _MONEY_OR_PERIOD.search(unsourced) and not _CITATION.search(text or ""):
        problems.append("gives figures or time periods without citing a checked rule")
    return problems


def correction_note(problems):
    """Added to the prompt when an answer is regenerated."""
    return (
        "\n\nYOUR PREVIOUS DRAFT WAS REJECTED because it "
        + "; ".join(problems)
        + ". Write the answer again using only figures, dates and rules from CHECKED UK RULES, "
        "cite each one like [3], and end with a 'Sources:' line."
    )


def safe_answer(today=None):
    """Shown instead of a model answer that still fails the check: the checked rules themselves."""
    today = today or date.today()
    items = "\n".join(f"- {r['text']} ([source]({r['source']}), checked {r['checked']})" for r in RULES)
    return (
        "I couldn't put together an answer I'm confident is accurate just now, so here are the checked UK rules "
        "that usually apply to questions like yours:\n\n"
        + items
        + "\n\nThis is general information, not immigration advice. For your own situation, check GOV.UK and talk "
        "to your university's international student advice team."
    )
