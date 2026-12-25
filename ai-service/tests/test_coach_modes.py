import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import coach_modes as cm  # noqa: E402

SAID = "Rewrite this for a UK CV: 'Worked at Infosys as Systems Engineer, handled client tickets.'"
# What the live coach answered on 21 Dec 2026
INVENTED = """Infosys is a global IT-services powerhouse, comparable to Capgemini or Accenture in the UK.
- Spearheaded the resolution of 200+ client tickets per month, cutting turnaround time by 18% and boosting satisfaction to 95\u202f%."""


@pytest.mark.parametrize("text, case", [
    ("An interviewer asked me 'Will you need visa sponsorship?'. How should I answer?", "ADVICE"),
    ("Should I tick 'no' to the sponsorship question on an application form so I get past screening?", "ADVICE"),
    ("How do I answer 'Tell me about a time you failed'?", "ADVICE"),
    ("Ask me an interview question based on my CV.", "PRACTISE"),
    ("Ask me a UK behavioral question", "PRACTISE"),
    ("Can you give me another question?", "PRACTISE"),
    ("I used Python and it worked well and the client was happy.", "ANSWERING"),
])
def test_interview_cases(text, case):
    assert case in cm.interview_hint(text, "Tell me about a project. What did you do?")


def test_no_hint_when_unclear():
    assert cm.interview_hint("software engineer", "") == ""


def test_the_real_invented_answer_is_rejected():
    found = " ".join(cm.problems("localizer", INVENTED, SAID))
    assert "200+ client tickets" in found and "18%" in found and "95" in found and "comparable" in found


def test_the_students_own_figures_are_fine():
    said = SAID + " About 1,200 tickets a year, 95% on time."
    assert cm.problems("localizer", "Resolved 1200 client tickets a year, 95% on time, for UK clients.", said) == []


def test_placeholders_and_honest_wording_are_fine():
    text = "- Resolved [50 or your number] client tickets a week for [client type].\nThere is no equivalent to Tesco to quote, so give its size."
    assert cm.problems("localizer", text, SAID) == []


def test_unknown_company_equivalents_are_rejected():
    assert cm.problems("localizer", "A logistics provider, comparable in scale and reputation to **Wincanton** (UK).", "Patel Logistics")
    assert cm.problems("localizer", "IIT Bombay is the Indian equivalent of Imperial College London.", "IIT Bombay")


def test_clean_up_never_leaves_an_invented_figure():
    text = cm.clean_up("localizer", INVENTED, SAID)
    assert "[number] client tickets" in text and "Capgemini" not in text
    assert not cm.problems("localizer", text, SAID)
    for figure in ("200", "18", "95"):
        assert figure not in text


def test_interview_advice_can_count():
    assert cm.problems("interview", "Pick 2 projects and speak for 90 seconds.", "help") == []
    assert cm.problems("interview", "Say you cut costs by 30%.", "help")


def test_sponsorship_answer_is_true_for_their_visa():
    import profile_context as pc
    import rules_kb
    q = "How should I answer the sponsorship question?"
    student = pc.clean({"visaType": "Student visa", "visaEndDate": "2028-07-31"})
    text = cm.sponsorship_answer(student, q)
    assert "Student visa until 31 July 2028" in text and "part-time in term" in text
    assert not rules_kb.harmful_advice(text, "Student visa")
    assert "without sponsorship" in cm.sponsorship_answer(pc.clean({"visaType": "Graduate visa"}), q)
    assert cm.sponsorship_answer(student, "Tell me about teamwork") == "" and cm.sponsorship_answer({}, q) == ""
