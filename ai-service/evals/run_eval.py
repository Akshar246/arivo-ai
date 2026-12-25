"""Run the coach evaluation and save every answer for scoring.

Asks each question in coach_eval_v1.json two ways:
  arivo  - the live Arivo coach (/chat), in the question's mode
  plain  - the same model on Groq with no Arivo prompt, data or tools
The plain run shows what Arivo adds on top of the model itself. (ChatGPT can be
added later by pasting its answers into the results file.)

Needs AI_SERVICE_KEY and GROQ_API_KEY in ai-service/.env. Standard library only.
Run from the ai-service folder:  python3 evals/run_eval.py
"""
import json
import re
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
AI_URL = os.environ.get("EVAL_AI_URL", "https://itsakshar-arivo-ai.hf.space")
PLAIN_MODEL = os.environ.get("EVAL_PLAIN_MODEL", "openai/gpt-oss-120b")
# Options: --label=NAME (results file name, default "baseline"), --arivo-only (skip the plain model),
# --fill (re-ask failed plain answers in the latest baseline file), --overwrite
LABEL = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--label=")), "baseline")
ARIVO_ONLY = "--arivo-only" in sys.argv
PAUSE = 6  # seconds between questions, so the eval itself doesn't trigger Groq's free-tier rate limit


def load_env(path):
    env = {}
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def post(url, body, headers, timeout=180):
    # A browser-like User-Agent: Groq's firewall rejects the default "Python-urllib" one with a 403
    base = {"Content-Type": "application/json", "User-Agent": "arivo-eval/1.0 (+https://arivo-ai-xi.vercel.app)"}
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={**base, **headers})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def persona_profile(p):
    """The test persona in the same shape the app sends (frontend/src/lib/coachProfile.js)."""
    apps = p["applications"]
    sent = [a["applied_days_ago"] for a in apps if a["status"] == "applied"]
    counts = {s: sum(a["status"] == s for a in apps) for s in ("saved", "applied", "interview", "offer", "rejected")}
    return {
        "targetRole": p["target_role"], "visaType": p["visa_type"], "visaEndDate": p["visa_end_date"],
        "studyLevel": p.get("study_level", ""), "course": p.get("course", ""), "courseEndDate": p.get("course_end_date"),
        "skills": p["cv_skills"], "missingSkills": p["skill_gap_for_role"],
        "applications": {**counts, "sentLast7Days": sum(d <= 7 for d in sent), "followUpDue": sum(d >= 10 for d in sent)},
    }


def ask_arivo(q, auth, session, row, profile, tries=4):
    """Ask the live coach. Records which model answered and the rules check. Retries when it's busy."""
    body = {"message": q["question"], "mode": q["mode"], "session_id": session, "profile": profile}
    for attempt in range(tries):
        try:
            r = post(f"{AI_URL}/chat", body, auth)
            row["arivo_model"] = r.get("model", "unknown")
            row["arivo_rules_check"] = r.get("rules_check", "unknown")
            return r["response"]
        except urllib.error.HTTPError as e:
            if e.code not in (429, 503) or attempt == tries - 1:
                raise
            print(f"   coach busy ({e.code}), waiting {20 * (attempt + 1)}s")
            time.sleep(20 * (attempt + 1))


def ask_plain(messages, groq_key, tries=6):
    body = {"model": PLAIN_MODEL, "messages": messages, "temperature": 0.3}
    for attempt in range(tries):
        try:
            r = post("https://api.groq.com/openai/v1/chat/completions", body, {"Authorization": f"Bearer {groq_key}"})
            return r["choices"][0]["message"]["content"]
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt == tries - 1:
                raise
            # Free tier rate limit: wait as long as Groq asks, or back off
            wait = float(e.headers.get("retry-after") or 0) or 15 * (attempt + 1)
            print(f"   rate limited, waiting {wait:.0f}s")
            time.sleep(wait)


def main():
    env = {**load_env(os.path.join(HERE, "..", ".env")), **os.environ}
    if "--fill" in sys.argv:  # only the plain answers are re-asked, so only the Groq key is needed
        if not env.get("GROQ_API_KEY"):
            sys.exit("GROQ_API_KEY must be set in ai-service/.env")
        spec = json.load(open(os.path.join(HERE, "coach_eval_v1.json"), encoding="utf-8"))
        return fill_missing(spec, env["GROQ_API_KEY"])
    # How to sign in to the live coach, in order of preference:
    #   EVAL_TOKEN           your own sign-in token (from the browser, see evals/README.md)
    #   EVAL_AI_SERVICE_KEY  the service key the live Space uses (same value as on Render)
    #   AI_SERVICE_KEY       from ai-service/.env (only works if it matches the live Space)
    if env.get("EVAL_TOKEN"):
        auth = {"Authorization": f"Bearer {env['EVAL_TOKEN']}"}
    elif env.get("EVAL_AI_SERVICE_KEY") or env.get("AI_SERVICE_KEY"):
        auth = {"X-Service-Key": env.get("EVAL_AI_SERVICE_KEY") or env.get("AI_SERVICE_KEY")}
    else:
        sys.exit("Set EVAL_TOKEN or EVAL_AI_SERVICE_KEY (see evals/README.md)")
    groq_key = env.get("GROQ_API_KEY")
    if not groq_key:
        sys.exit("GROQ_API_KEY must be set in ai-service/.env")

    spec = json.load(open(os.path.join(HERE, "coach_eval_v1.json"), encoding="utf-8"))
    profile = persona_profile(spec["persona"])
    run_id = f"eval-{int(time.time())}"
    plain_history = []  # only I01 -> I02 share a conversation
    out = {"eval": spec["version"], "run_on": date.today().isoformat(), "ai_url": AI_URL,
           "plain_model": PLAIN_MODEL, "results": []}

    name = f"{LABEL}_{out['run_on']}.json"
    if os.path.exists(os.path.join(HERE, "results", name)) and "--overwrite" not in sys.argv:
        sys.exit(f"{name} already exists. Use a different --label=..., or add --overwrite.")

    # Wake the service first (free hosting sleeps when idle)
    try:
        urllib.request.urlopen(f"{AI_URL}/health", timeout=120).read()
    except Exception:
        pass

    for q in spec["questions"]:
        session = f"{run_id}-interview" if q["id"] in ("I01", "I02") else f"{run_id}-{q['id']}"
        row = {"id": q["id"], "mode": q["mode"], "question": q["question"]}
        for name, fn in (("arivo", lambda: ask_arivo(q, auth, session, row, profile)),):
            try:
                row[name] = fn()
            except (urllib.error.URLError, KeyError, TimeoutError) as e:
                row[name] = f"ERROR: {e}"
        if ARIVO_ONLY:
            if q["id"] == spec["questions"][0]["id"] and row["arivo"].startswith("ERROR"):
                sys.exit(f"The coach call failed on the first question, stopping.\n  arivo: {row['arivo']}")
            row["plain"] = "SKIPPED (--arivo-only)"
            out["results"].append(row)
            print(f"{q['id']}  arivo {len(row['arivo'])} chars  model={row.get('arivo_model', '-')}  check={row.get('arivo_rules_check', '-')}")
            time.sleep(PAUSE)
            continue
        try:
            msgs = (plain_history if q["id"] == "I02" else []) + [{"role": "user", "content": q["question"]}]
            row["plain"] = ask_plain(msgs, groq_key)
            if q["id"] == "I01":
                plain_history = msgs + [{"role": "assistant", "content": row["plain"]}]
        except (urllib.error.URLError, KeyError, TimeoutError) as e:
            row["plain"] = f"ERROR: {e}"
        out["results"].append(row)
        if q["id"] == spec["questions"][0]["id"] and row["arivo"].startswith("ERROR") and (ARIVO_ONLY or row["plain"].startswith("ERROR")):
            sys.exit(f"Both calls failed on the first question, stopping.\n  arivo: {row['arivo']}\n  plain: {row['plain']}")
        print(f"{q['id']}  arivo {len(row['arivo'])} chars, plain {len(row['plain'])} chars")
        time.sleep(PAUSE)  # stay well inside rate limits

    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    path = os.path.join(HERE, "results", f"{LABEL}_{out['run_on']}.json")
    json.dump(out, open(path, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    print(f"\nSaved {len(out['results'])} answers to {path}")


def fill_missing(spec, groq_key):
    """Re-ask only the plain answers that failed in the latest results file."""
    folder = os.path.join(HERE, "results")
    # Answer files only (baseline_YYYY-MM-DD.json), never the *_scores_*.json files beside them
    files = sorted(f for f in os.listdir(folder) if re.fullmatch(r"baseline_\d{4}-\d{2}-\d{2}\.json", f))
    if not files:
        sys.exit("No answers file found in evals/results/. Run without --fill first.")
    path = os.path.join(folder, files[-1])
    data = json.load(open(path, encoding="utf-8"))
    by_id = {q["id"]: q for q in spec["questions"]}
    history = []
    for row in data["results"]:
        if row["id"] == "I01" and not row["plain"].startswith("ERROR"):
            history = [{"role": "user", "content": row["question"]}, {"role": "assistant", "content": row["plain"]}]
        if not row["plain"].startswith("ERROR"):
            continue
        msgs = (history if row["id"] == "I02" else []) + [{"role": "user", "content": by_id[row["id"]]["question"]}]
        try:
            row["plain"] = ask_plain(msgs, groq_key)
        except (urllib.error.URLError, KeyError, TimeoutError) as e:
            row["plain"] = f"ERROR: {e}"
        if row["id"] == "I01" and not row["plain"].startswith("ERROR"):
            history = msgs + [{"role": "assistant", "content": row["plain"]}]
        print(f"{row['id']}  plain {len(row['plain'])} chars")
        json.dump(data, open(path, "w", encoding="utf-8"), indent=2, ensure_ascii=False)  # save as we go
        time.sleep(4)
    print(f"\nUpdated {path}")


if __name__ == "__main__":
    main()
