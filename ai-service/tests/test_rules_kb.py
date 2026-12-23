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
