import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from coach_router import route  # noqa: E402


@pytest.mark.parametrize("mode, message, expected", [
    # Asked on the Interview practice tab on 25 Dec 2026
    ("interview", 'Rewrite this for a UK CV: "Worked at Infosys as Systems Engineer, handled client tickets."', "localizer"),
    ("interview", "Make me a plan for the next 4 weeks", "general"),
    ("interview", "How long do I have left on my visa?", "general"),
    ("visa", "Find me jobs that could sponsor me", "general"),
    ("general", "How do I explain my degree from IIT Bombay to UK recruiters?", "localizer"),
    ("general", "I worked at Patel Logistics in Ahmedabad. What's the UK equivalent?", "localizer"),
    ("general", 'An interviewer asked me "Will you need visa sponsorship?". How should I answer?', "interview"),
    # Stays put
    ("interview", "Ask me a question for data analyst roles", "interview"),
    ("interview", "Should I tick 'no' to the sponsorship question on an application form?", "interview"),
    ("interview", "I used Python and it worked well and the client was happy.", "interview"),
    ("interview", "I led the team and we made a schedule, then I found jobs that were failing and fixed them.", "interview"),
    ("general", "What skills am I missing for my target role?", "general"),
    ("visa", "Can I switch from a Graduate visa to a Skilled Worker visa?", "visa"),
    ("tone", "Rewrite this CV bullet for my interview plan", "tone"),
    ("general", "", "general"),
])
def test_route(mode, message, expected):
    assert route(mode, message) == expected
