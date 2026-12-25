"""Interview practice and Explain your experience: their prompts, and checks on what comes back.

The evaluation on 21 Dec 2026 found Interview practice answering every message with a mock question, and
Explain your experience inventing figures ("200+ client tickets") and UK "equivalents" for unknown
companies. A student could copy those onto a real CV, so they are checked here and never left in.
"""

import re

INTERVIEW = """You are Arivo's interview coach for international students applying for jobs in the UK. Be direct and practical.
Work out which of these the message is, and do only that:
- THEY WANT ADVICE (how to answer something, what to expect, whether to do something): answer it. Give a short structure they can follow and, if it helps, a sample answer built only from facts you have, with [square brackets] where their own detail goes. Do not start a mock interview. End by offering to practise it.
- THEY WANT TO PRACTISE: ask ONE interview question, suited to their target role and skills. Nothing else.
- THEY ARE ANSWERING YOUR LAST QUESTION: say what worked, then what is missing from situation, task, their own actions and result, using their words. No score. Show how to restructure it with [square brackets] for missing details. Then ask ONE next question.
Sponsorship questions, from an interviewer or on a form: always tell them to answer truthfully and briefly. A false answer can lose them the offer or the job later. A good answer says what visa they hold and until when, what work it allows, and when they would need sponsorship. A Graduate visa needs no sponsor, only a Skilled Worker visa does. Never have them say they can start immediately on a Student visa.
Never invent details of their experience, and never add numbers they did not give you. Keep it under 200 words. No tables."""

LOCALIZER = """You help international students explain overseas work and study to UK employers, in plain UK English.
- Use only facts the student gave you. Never add a number, result, tool, team or award they did not mention. Where a figure would help, write a placeholder such as [number of tickets a week] and ask for it.
- Rewriting a CV line: start with a plain verb, say what they did and for whom, one line. Then ask up to three short questions whose answers would make it stronger.
- Describing an employer or university: if you are certain what it is, add a few neutral words, such as "a large Indian IT services company". If you don't know it, say so and ask for its sector, size and what it does.
- Never say it is equivalent, comparable or similar to a named UK company or university, and give no rankings. If asked for a UK equivalent, explain that recruiters find sector, size and scope more useful, and help with those.
- Do not convert grades. Suggest showing the original grade, and UK ENIC if an employer needs an official comparison.
- Avoid inflated words such as spearheaded, powerhouse, prestigious or world-class.
Keep it under 200 words. No tables."""

_PRACTISE = re.compile(
    r"\b(?:ask me|give me (?:a|an|another|one)\b[^.?!]*\bquestion|quiz me|test me|interview me|mock|next question|another question|"
    r"(?:let'?s|want to|can we|i'?d like to) (?:practi[sc]e|start|begin))\b", re.I)
_ADVICE = re.compile(
    r"^\W*(?:how|what|why|when|which|should|can|could|do|does|is|are|will|would|help|tips?|explain|tell me how|give me tips)\b"
    r"|\bhow (?:should|do|can|would) i\b|\bshould i\b|\bwhat (?:should|do) i\b", re.I)


def interview_hint(message, previous_reply=None):
    """Tells the model which of the three cases this is when the wording makes it clear."""
    text = message or ""
    if _PRACTISE.search(text):
        case = "THEY WANT TO PRACTISE"
    elif _ADVICE.search(text):
        case = "THEY WANT ADVICE"
    elif "?" in (previous_reply or "") and len(text.split()) >= 5:
        case = "THEY ARE ANSWERING YOUR LAST QUESTION"
    else:
        return ""
    return f"\n\nTHIS MESSAGE: {case}."


_SPONSORSHIP = re.compile(r"\bsponsor\w*|\bright to work\b|\bvisa\b", re.I)


def sponsorship_answer(profile, question):
    """The sponsorship question answered from the student's own visa, for when the model's answer is rejected."""
    if not profile or not _SPONSORSHIP.search(question or ""):
        return ""
    visa, end = profile["visa_type"], profile["visa_end"]
    until = f" until {end.day} {end.strftime('%B %Y')}" if end else ""
    said = {
        "Student visa": f"I'm on a Student visa{until}. It lets me work part-time in term and full-time in the holidays. For a "
                        "permanent job after my course, I could apply for a Graduate visa, which needs no sponsorship from you. I'd need "
                        "Skilled Worker sponsorship after that.",
        "Graduate visa": f"I'm on a Graduate visa{until}, so I can work full-time now without sponsorship. I'd need Skilled Worker "
                         "sponsorship to stay after that.",
    }.get(visa)
    if not said:
        return ""
    return (
        f"Answer truthfully and briefly. For example:\n\n\"{said}\"\n\nIf a form asks whether you'll need sponsorship now or in "
        "the future, tick yes. A false answer can lose you the offer later. Want to practise saying it?"
    )


# ── Checks ──────────────────────────────────────────────────────
_THINGS = (
    r"tickets?|clients?|customers?|users?|people|staff|employees|colleagues|students?|members?|engineers?|developers?|analysts?|"
    r"projects?|reports?|requests?|cases?|orders?|shipments?|transactions?|records|rows|countries|offices|sites|branches|awards?"
)
_METRIC = re.compile(
    rf"[£$€₹]\s?\d[\d,.]*\s?(?:k|m|bn|million|billion|lakh|crore)?\b"
    rf"|\b\d[\d,.]*\s?(?:%|percent\b|per cent\b)"
    rf"|\b\d[\d,.]*x\b"
    rf"|\b\d[\d,]*\+?\s+(?:[a-z-]+\s+){{0,2}}(?:{_THINGS})\b",
    re.I,
)
_NAMED_EQUIVALENT = re.compile(
    r"\b(?:equivalent (?:of|to)|comparable (?:to|with|in [\w ]{1,40} to)|on a par with|akin to|similar to)\s+(?:the\s+|\W+)?(?-i:[A-Z])", re.I)
_NEGATED = re.compile(r"\b(?:no|not|never|isn't|don't|avoid|rather than|instead of|without)\b", re.I)


def _plain(text):
    text = re.sub(r"[\u00a0\u2000-\u200b\u202f]", " ", text or "")
    return re.sub(r"[\u2010-\u2015]", "-", text)


def _numbers(text):
    return {n.replace(",", "").rstrip(".") for n in re.findall(r"\d[\d,.]*", _plain(text))}


def invented_metrics(answer, said, allow_small=False):
    """Figures in the answer that the student never gave. Text in [square brackets] is a placeholder.

    allow_small lets advice such as "pick 2 projects" through.
    """
    given = _numbers(said)
    text = re.sub(r"\[[^\]]*\]", "", _plain(answer))
    found = [m.group(0) for m in _METRIC.finditer(text) if not _numbers(m.group(0)) <= given]
    return [f for f in found if not (allow_small and re.match(r"[1-5]\s", f))]


def _equivalents(answer):
    sentences = re.split(r"(?<=[.!?])\s+|\n", _plain(answer))
    return [s for s in sentences if _NAMED_EQUIVALENT.search(s) and not _NEGATED.search(s)]


def problems(mode, answer, said):
    """What must not reach the student, in words the model can act on. said is everything they have typed."""
    found = [f'invents the figure "{m}", which the student never gave' for m in invented_metrics(answer, said, allow_small=mode == "interview")[:5]]
    if mode == "localizer" and _equivalents(answer):
        found.append("says something is equivalent or comparable to a named organisation")
    return found


def correction_note(found):
    return (
        "\n\nYOUR PREVIOUS DRAFT WAS REJECTED because it " + "; ".join(found)
        + ". Write it again with that fixed. Use a [placeholder] wherever a figure of the student's own is needed."
    )


def clean_up(mode, answer, said):
    """Last resort when the second draft still fails: figures become placeholders, comparisons are cut."""
    text = _plain(answer)
    given = _numbers(said)

    def blank(m):
        return m.group(0) if _numbers(m.group(0)) <= given else re.sub(r"\d[\d,.]*\+?", "[number]", m.group(0), count=1)

    if mode == "localizer":
        for sentence in _equivalents(text):
            text = text.replace(sentence, "")
    parts = re.split(r"(\[[^\]]*\])", text)
    text = "".join(p if p.startswith("[") else _METRIC.sub(blank, p) for p in parts)
    return re.sub(r"\n{3,}", "\n\n", text).strip() + "\n\nReplace anything in [brackets] with your own real details."
