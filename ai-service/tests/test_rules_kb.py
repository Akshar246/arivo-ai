import os
import sys
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import rules_kb as kb  # noqa: E402
import visa_rules as vr  # noqa: E402


def test_every_rule_has_text_source_and_date():
    assert kb.RULES
    for r in kb.RULES:
        assert r["text"] and r["source"].startswith("https://") and r["checked"]


def test_salary_figures_match_visa_rules():
    text = " ".join(r["text"] for r in kb.RULES)
    assert "£41,700" in text and vr.GENERAL_MINIMUM == 41700
    assert "£33,400" in text and vr.REDUCED_FLOOR == 33400
    assert "£50,271" in text


def test_context_names_the_date_and_bans_old_figures():
    ctx = kb.rules_context(date(2026, 12, 21))
    assert "21 December 2026" in ctx
    assert "[1]" in ctx and f"[{len(kb.RULES)}]" in ctx
    assert "£26,200" in ctx and "never state them" in ctx  # named only to forbid it


def test_rules_question_detection():
    assert kb.is_rules_question("What's the minimum salary for a Skilled Worker visa?")
    assert kb.is_rules_question("When can I apply for ILR?")
    assert kb.is_rules_question("Does Monzo sponsor?")
    assert not kb.is_rules_question("Make my cover letter sound less formal")
    assert not kb.is_rules_question("Ask me an interview question about Python")


def test_stale_figures_are_caught_with_or_without_a_space():
    assert kb.find_stale_figures("The minimum is £26,200 a year") == ["£26,200"]
    assert kb.find_stale_figures("at least £ 25,600") == ["£25,600"]
    assert kb.find_stale_figures("at least £41,700 [3]") == []


def test_answer_problems():
    assert kb.answer_problems("You need £41,700 or the going rate [3].") == []
    assert kb.answer_problems("Being listed doesn't mean the role is sponsored.") == []  # no figures, no citation needed
    probs = kb.answer_problems("You need £41,700 a year.")
    assert probs and "without citing" in probs[0]
    probs = kb.answer_problems("The minimum is £26,200 [3].")
    assert any("26,200" in p for p in probs)


def test_safe_answer_lists_every_rule_and_no_stale_figure():
    text = kb.safe_answer(date(2026, 12, 21))
    for r in kb.RULES:
        assert r["source"] in text
    assert kb.find_stale_figures(text) == []
    assert "not immigration advice" in text


def test_salaries_from_listings_need_no_citation_but_old_rules_are_still_caught():
    listings = "1. Data Analyst | Example Bank | London | £38,700 | 2 years experience"
    assert kb.answer_problems("Example Bank pays £38,700 and wants 2 years of experience.", (), listings) == []
    assert kb.answer_problems("Example Bank pays £38,700.")  # no listings: an out-of-date threshold
    assert kb.answer_problems("The minimum salary is £26,200.", (), listings)


# Real answers from the live coach on 23 Dec 2026, given to a student whose course ends in 2028
RUSH = [
    "use the next few weeks to lock in a Graduate visa before the 1 Jan 2027 deadline.",
    "Secure the Graduate visa before 1 Jan 2027 \u2013 gather your CAS and submit the application now.",
    "Because today is 23 Dec 2026, you can apply for a Graduate visa before 1\u202fJan\u202f2027 and receive the 2\u2011year route. "
    "This gives you a safety net after you finish your degree.",
    "Plan the Graduate\u2011visa application: submit before 31 Dec 2026.",
]


def test_rushing_a_graduate_visa_is_always_rejected():
    for text in (RUSH[0], RUSH[1], RUSH[3]):
        assert kb.harmful_advice(text), text
        assert kb.answer_problems(text, (), "1. a job"), text
    assert kb.harmful_advice("\n".join(RUSH)), "one mention of finishing must not excuse the rest"


def test_correct_graduate_visa_answers_pass():
    for text in (
        "You can only apply for a Graduate visa once your course is complete. Applications on or after 1 January 2027 get 18 months [1].",
        "Graduate visas are 2 years if you apply before 1 January 2027, but you must have completed your course first [2].",
        "Your Graduate visa cannot be extended [3].",
        "A Graduate visa lasts 18 months, or 2 years if you applied on or before 31 December 2026 [1].",
    ):
        assert not kb.harmful_advice(text), text


def test_rules_say_when_a_graduate_visa_can_be_applied_for():
    assert "Someone still studying cannot apply yet" in kb.rules_context()
