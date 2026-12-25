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


def test_safe_answer_gives_only_the_rules_asked_about():
    text = kb.safe_answer("Can I extend my Graduate visa?")
    assert "cannot be extended" in text and "£" not in text and "settlement" not in text
    assert "£41,700" in kb.safe_answer("What salary do I need?")
    for q in ("Can I switch to a Skilled Worker visa, what salary, and when can I settle?", "sponsor", "hello", ""):
        text = kb.safe_answer(q)
        assert text.count("\n- ") <= 4 and not kb.find_stale_figures(text) and "GOV.UK" in text


def test_special_spaces_and_wordings_of_their_own_time_left_pass():
    # On 25 Dec 2026 a correct "19 months" was rejected because the model wrote it with a narrow space
    known = ["19 months", "1 year and 7 months", "1 year"]
    for text in ("about 19 months", "about 19\u202fmonths", "19\u00a0months", "1\u202fyear and 7\u202fmonths", "1 year, 7 months", "1 year 7 months"):
        assert not kb.answer_problems(text, known), repr(text)
    assert kb.answer_problems("about 18\u202fmonths", known)
    assert kb.answer_problems("at least \u00a3\u202f26,200 [3]")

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


def test_student_visa_holders_cannot_start_work_freely():
    # Written by the live coach on 25 Dec 2026 as an interview answer
    bad = "I am currently on a UK Student visa, which is valid until 31 July 2028, so I can start working immediately."
    assert kb.harmful_advice(bad, "Student visa")
    assert not kb.harmful_advice(bad.replace("Student", "Graduate"), "Graduate visa")
    good = "I'm on a Student visa, so I can work now up to 20 hours a week in term time."
    assert not kb.harmful_advice(good, "Student visa")
    assert "cannot fill a permanent full-time" in kb.rules_context()


def test_a_graduate_visa_is_never_described_as_sponsored():
    # Written by the live coach on 25 Dec 2026
    bad = "At that point I would need sponsorship for a Graduate visa (or a Skilled\u2011Worker visa) to continue."
    assert kb.harmful_advice(bad, "Student visa")
    for good in ("You don't need sponsorship for a Graduate visa.", "Can I get sponsorship while on a Graduate visa? Yes.",
                 "I could apply for a Graduate visa, then I'd need Skilled Worker sponsorship."):
        assert not kb.harmful_advice(good, "Student visa"), good
