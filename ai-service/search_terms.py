"""Turn what someone typed into a job title to search for, without asking the model when we don't need to.

Groq's free plan allows few requests a day. "data analyst" is already a job title, so it goes straight
to the job boards. Only sentences ("find me teaching jobs in Leeds") go to the model, and the answer is
remembered so the same sentence never costs a second request.
"""

import re
from collections import OrderedDict

MAX_WORDS = 5
MAX_REMEMBERED = 500

# Any of these means it is a sentence or carries a place or condition, not a plain title
_SENTENCE_WORDS = set(
    "i im i'm i've ive am is are was be me my we you your this that a an the "
    "find show give get help tell want need looking look search searching apply hire hiring sponsor "
    "sponsors sponsorship visa visas can could do does should would will how what where when which who why "
    "in at near with without for from to as on about please hi hello hey thanks thank".split()
)
_TRAILING = re.compile(r"\s+(jobs?|roles?|positions?|vacanc(?:y|ies)|openings?)$", re.I)
_TITLE_CHARS = re.compile(r"^[\w\s+#./&,()'’-]+$")

_remembered = OrderedDict()


def plain_title(text):
    """The job title if the text already is one, otherwise None."""
    text = " ".join(str(text or "").split())
    if not text or not _TITLE_CHARS.match(text):
        return None
    title = _TRAILING.sub("", text)
    words = [w.strip(".,()").replace("’", "'").lower() for w in title.split()]
    if len(words) > MAX_WORDS or any(w in _SENTENCE_WORDS for w in words):
        return None
    return title


def search_term(text, ask_model, context=""):
    """The term to search for. ask_model(text) is only called for sentences we have not seen before.

    context is anything else the answer depends on, such as the student's target role, so one student's
    remembered answer is never given to another with a different role.
    """
    title = plain_title(text)
    if title:
        return title
    key = (" ".join(str(text or "").lower().split()), str(context or "").lower())
    if key in _remembered:
        _remembered.move_to_end(key)
        return _remembered[key]
    term = (ask_model(text) or "").strip()
    if not term:
        return text
    _remembered[key] = term
    if len(_remembered) > MAX_REMEMBERED:
        _remembered.popitem(last=False)
    return term
