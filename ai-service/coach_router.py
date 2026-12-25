"""Answers a message in the mode it belongs to, whichever tab the student is on.

On 25 Dec 2026 a CV rewrite and a 4-week plan were both asked in Interview practice and got interview
answers. Only clear signals move a message. The tone check is never left: any text can be pasted there.
"""

import re

import coach_jobs
import coach_modes
import profile_context

_REWRITE = re.compile(
    r"\b(?:rewrite|reword|rephrase|improve|polish|translate|turn)\b[^.?!]{0,60}\b(?:cv|resume|résumé|bullet(?: point)?s?)\b"
    r"|\bexplain my\b[^.?!]{0,60}\b(?:degree|experience|university|college|company|employer)\b[^.?!]{0,40}\b(?:uk|recruiters?|employers?)\b"
    r"|\buk equivalent\b", re.I)
_INTERVIEW = re.compile(r"\binterviewers?\b|\b(?:in|at|for) (?:an?|my|the) (?:\w+ ){0,2}interview\b|\bmock interview\b|\binterview question", re.I)
_PLAN = re.compile(r"\b(?:make|give|create|write|build|need|want)\b[^.?!]{0,30}\b(?:plan|schedule|roadmap)\b", re.I)


def route(mode, message):
    """The mode to answer in."""
    if mode == "tone":
        return mode
    start = " ".join((message or "").split())[:200]  # the request comes first, pasted text after it
    if _REWRITE.search(start):
        return "localizer"
    if _INTERVIEW.search(start):
        return "interview"
    if mode == "interview" and coach_modes.interview_hint(start).endswith("PRACTISE."):
        return mode
    if _PLAN.search(start) or profile_context.asks_visa_time(start):
        return "general"
    if len(start.split()) <= 20 and coach_jobs.job_request(start):
        return "general"
    return mode
