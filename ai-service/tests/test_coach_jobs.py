import os
import sys
from datetime import date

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


TODAY = date(2026, 12, 23)


def job(title, company="Example Ltd", location="London", created="2026-12-20", **more):
    return {"title": title, "company": company, "location": location, "created": created, "visa_sponsor": True, **more}


def test_listings_show_everything_the_coach_needs():
    jobs = [
        job("Analyst", "Far Ltd", visa_sponsor=False),
        job("Data Analyst", "Near\nLtd", "Leeds, West Yorkshire", "2026-12-20T09:00:00Z", salary="£35,000",
            url="https://x.test/1", description="SQL " * 200),
    ]
    text = cj.listings_context(jobs, "leeds", today=TODAY)
    assert "1. Data Analyst | Near Ltd | Leeds, West Yorkshire | £35,000 | employer is on the sponsor register" in text
    assert "posted 3 days ago | link: https://x.test/1" in text
    assert "2. Analyst | Far Ltd | London | employer not confirmed" in text


def test_picks_suit_a_student():
    # The live coach answered with four internships from one employer, and senior jobs posted in 2022
    jobs = [job(f"Software Engineer, Internship {n}", "Palantir") for n in range(4)] + [
        job("Principal Software Engineer", "Autotrader", created="2022-02-22"),
        job("Software Engineer", "Zopa", created="2025-07-21"),
        job("Junior Software Engineer", "Monzo"),
    ]
    titles = [j["title"] for j in cj.pick(jobs, "london", "Find me jobs that could sponsor me", today=TODAY)]
    assert titles[:2] == ["Junior Software Engineer", "Software Engineer"]
    assert titles[-1].startswith("Principal")
    assert sum("Internship" in t for t in titles) == 2
    interns = cj.pick(jobs, "london", "Find internships that could sponsor me", today=TODAY)
    assert "Internship" in interns[0]["title"]


def test_old_and_reed_dates():
    assert "over 6 months ago" in cj.plain_answer([job("A", created="2022-02-22")], "london", today=TODAY)
    assert "posted 2 days ago" in cj.plain_answer([job("A", created="21/12/2026")], "london", today=TODAY)
    assert "posted" not in cj.plain_answer([job("A", created="soon")], "london", today=TODAY).split("Being")[0]


def test_plain_answer_is_a_linked_list():
    text = cj.plain_answer([job("Data Analyst", "Monzo", salary="Salary not specified", url="https://x.test/1")], "london", today=TODAY)
    assert "1. **Data Analyst**, Monzo, London, posted 3 days ago, on the sponsor register, [View job](https://x.test/1)" in text


def test_only_jobs():
    assert cj.only_jobs("Find me jobs that could sponsor me. and in Manchester?")
    assert not cj.only_jobs("Find me jobs, and how long is left on my visa?")


def test_no_results_says_so():
    assert "found nothing" in cj.listings_context([], "leeds")


def test_graduate_roles_come_first():
    jobs = [job("Software Engineer II", "A"), job("Software Engineer", "B"), job("Software Engineer - New Grad (2027 Start)", "C")]
    assert [j["company"] for j in cj.pick(jobs, "london", "Find me jobs", today=TODAY)] == ["C", "B", "A"]
