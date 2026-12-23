import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import coach_jobs as cj  # noqa: E402


@pytest.mark.parametrize("text", [
    "Find me data analyst roles in London that could sponsor me.",
    "find jobs matching my skills",
    "Show me some graduate software engineer jobs",
    "Are there any openings for nurses?",
    "I'm looking for a placement in finance, looking for a job in Leeds",
    "nurse jobs in Leeds",
    "Data analyst internships London",
    "Who is hiring accountants right now?",
    "Which companies are recruiting graduates?",
    "Can you give me a list of junior marketing roles?",
    "Is there a teaching vacancy near Bristol?",
])
def test_asks_for_jobs(text):
    assert cj.job_request(text)


@pytest.mark.parametrize("text", [
    "How long do I have left on my visa?",
    "Which of my applications should I follow up on this week?",
    "If I get a £38,000 data analyst offer, how long until I could settle in the UK?",
    "What skills am I missing for the data analyst roles I'm targeting?",
    "Make me a plan for the next 4 weeks.",
    "Can you guarantee this company will sponsor me?",
    "Give me tips for graduate jobs",
    "How do I prepare for my new job?",
    "What salary do data analyst roles pay?",
    "Should I apply for roles I'm not qualified for?",
    "hi", "thanks", "", None,
])
def test_other_questions_do_not_search(text):
    assert cj.job_request(text) is None


def test_follow_up_after_a_job_search():
    first = "Find data analyst jobs in London"
    asked = cj.job_request("and in Leeds?", first)
    assert asked == "Find data analyst jobs in London. and in Leeds?"
    assert cj.city(asked) == "leeds"
    assert cj.job_request("show me more", first)
    assert cj.job_request("and in Leeds?", "How long is left on my visa?") is None
    assert cj.job_request("How long do I have left on my visa?", first) is None


def test_city():
    assert cj.city("nurse jobs in Leeds") == "leeds"
    assert cj.city("nurse jobs") == "london"
    assert cj.city("jobs in reading and writing") == "reading"  # accepted: rare, and harmless
    assert cj.city("I love reading, find me jobs") == "london"


def test_listings_show_everything_the_coach_needs():
    jobs = [
        {"title": "Analyst", "company": "Far Ltd", "location": "London", "visa_sponsor": False},
        {"title": "Data Analyst", "company": "Near\nLtd", "location": "Leeds, West Yorkshire", "salary": "£35,000",
         "visa_sponsor": True, "url": "https://x.test/1", "created": "2026-12-20T09:00:00Z", "description": "SQL " * 200},
    ]
    text = cj.listings_context(jobs, "leeds")
    assert "1. Data Analyst | Near Ltd | Leeds, West Yorkshire | £35,000 | employer is on the sponsor register" in text
    assert "posted 2026-12-20 | link: https://x.test/1" in text
    assert "2. Analyst | Far Ltd | London | employer not confirmed" in text
    assert len(text) < 1500


def test_no_results_says_so():
    assert "found nothing" in cj.listings_context([], "leeds")
