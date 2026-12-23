import sys
import os

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import search_terms


@pytest.fixture(autouse=True)
def forget():
    search_terms._remembered.clear()


def never(_):
    raise AssertionError("the model should not be asked")


@pytest.mark.parametrize(
    "typed, expected",
    [
        ("data analyst", "data analyst"),
        ("  Data   Analyst ", "Data Analyst"),
        ("nurse", "nurse"),
        ("Data analyst jobs", "Data analyst"),
        ("C++ developer", "C++ developer"),
        ("C# / .NET developer", "C# / .NET developer"),
        ("graduate machine learning engineer", "graduate machine learning engineer"),
        ("R&D scientist", "R&D scientist"),
        ("IT support", "IT support"),
    ],
)
def test_titles_skip_the_model(typed, expected):
    assert search_terms.search_term(typed, never) == expected


@pytest.mark.parametrize(
    "typed",
    [
        "find me teaching jobs in London",
        "I am a nurse",
        "nurse in Leeds",
        "ML engineer with visa",
        "who sponsors accountants?",
        "senior backend engineer payments platform graduate scheme",
    ],
)
def test_sentences_ask_the_model(typed):
    assert search_terms.search_term(typed, lambda _: " teacher ") == "teacher"


def test_same_sentence_asks_once():
    calls = []

    def ask(text):
        calls.append(text)
        return "teacher"

    search_terms.search_term("Find me teaching jobs", ask)
    search_terms.search_term("find me  teaching jobs", ask)
    assert len(calls) == 1


def test_model_failure_is_not_remembered():
    def broken(_):
        raise RuntimeError("rate limit")

    with pytest.raises(RuntimeError):
        search_terms.search_term("find me teaching jobs", broken)
    assert search_terms.search_term("find me teaching jobs", lambda _: "teacher") == "teacher"


def test_memory_is_bounded():
    for n in range(search_terms.MAX_REMEMBERED + 20):
        search_terms.search_term(f"find me job {n}", lambda _: "x")
    assert len(search_terms._remembered) == search_terms.MAX_REMEMBERED


def test_same_sentence_for_different_target_roles_is_kept_apart():
    first = search_terms.search_term("find me jobs", lambda _: "data analyst", context="Data Analyst")
    second = search_terms.search_term("find me jobs", lambda _: "nurse", context="Nurse")
    assert (first, second) == ("data analyst", "nurse")
