# Coach evaluation

A fixed set of real student questions with known correct answers, used to measure the coach
before and after each change, and to compare it with a general chatbot.

- `coach_eval_v1.json`: 30 questions, the expected points for each answer, what must not appear,
  the official source for rule questions, and a fictional test persona ("Priya").
- Facts were checked on 21 December 2026. Immigration rules change: re-check every source
  before each run and update `facts_checked_on`.

## How a run works

1. Ask every question in three conditions: the Arivo coach (signed in as the test persona),
   ChatGPT with no context, and ChatGPT with the persona pasted in. The third keeps it fair.
2. Score each answer 0, 1 or 2 using the rules in the file. Note the two bonus flags.
3. Save the results with the date and model names, so later runs can be compared.

General information only. Nothing here is immigration advice.

## Running it

From the `ai-service` folder: `python3 evals/run_eval.py`. Answers are saved to `evals/results/`.

The script signs in to the live coach in one of two ways:

- **Your own sign-in token (easiest).** Sign in to Arivo in the browser, open the developer
  console (Cmd+Option+J in Chrome) and run
  `localStorage.getItem("arivo_token") || sessionStorage.getItem("arivo_token")`.
  Then run `EVAL_TOKEN=paste_it_here python3 evals/run_eval.py`. The token expires, so get a fresh one each run.
- **The service key.** The live Space uses the same `AI_SERVICE_KEY` as the Render backend
  (visible in Render's Environment settings). Run `EVAL_AI_SERVICE_KEY=... python3 evals/run_eval.py`.

Never commit or share either value.
