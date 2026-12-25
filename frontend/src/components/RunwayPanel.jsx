import { useState } from "react";
import { SETTLEMENT } from "../constants/settlement";
import { WEEKLY_TARGETS } from "../constants/profileOptions";

// "Your runway": the home page's answer to "am I on track before my visa runs out?"
// Uses only the student's own data: visa end date from the profile, and tracker dates.
// The weekly target is saved to the account. "Remind me later" is kept in this browser only.

const DAY = 24 * 60 * 60 * 1000;
const FOLLOW_UP_AFTER_DAYS = 10;
const SNOOZE_DAYS = 7;
const OLD_TARGET_KEY = "arivo_weekly_target"; // where targets were kept before they moved to the account
const SNOOZE_KEY = "arivo_followup_snooze";

const CSS = `
.rw { background: var(--c-surface); border: 1px solid var(--c-line); border-radius: var(--radius-lg); }
.rw-block { padding: 20px 22px; border-top: 1px solid var(--c-line); }
.rw-block:first-child { border-top: 0; }
.rw-h { font-size: 1.6rem; margin: 0 0 6px; }
.rw-big { margin: 4px 0 4px; font-size: 1rem; color: var(--c-ink-2); }
.rw-big .iv-display { font-size: 3.2rem; line-height: 1; color: var(--c-ink); }
.rw-text { margin: 0; font-size: 0.92rem; line-height: 1.55; color: var(--c-ink-2); }
.rw-text strong { color: var(--c-ink); }
.rw-sub { margin: 0 0 8px; font: 600 0.95rem var(--font-body); color: var(--c-ink); }
.rw-bar { height: 8px; margin: 10px 0 4px; overflow: hidden; border-radius: 4px; background: var(--c-line); }
.rw-bar span { display: block; height: 100%; background: var(--c-amber); transition: width 0.3s var(--ease); }
.rw-targets { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; margin-top: 12px; }
.rw-targets-l { margin-right: 4px; font-size: 0.85rem; color: var(--c-ink-3); }
.rw-chip { min-width: 36px; height: 30px; border: 1px solid var(--c-line-2); border-radius: var(--radius); background: transparent; color: var(--c-ink-2); font: 600 0.85rem var(--font-body); cursor: pointer; }
.rw-chip:hover { border-color: var(--c-ink); color: var(--c-ink); }
.rw-chip.is-on { background: var(--c-green); border-color: var(--c-green); color: var(--c-on-green); }
.rw-link { display: inline-block; margin-top: 12px; padding: 0; background: none; border: 0; color: var(--c-green); font: 600 0.88rem var(--font-body); text-align: left; text-decoration: underline; text-underline-offset: 3px; cursor: pointer; }
.rw-pipeline { display: block; }
.rw-settle { margin: 14px 0 0; padding-top: 12px; border-top: 1px dashed var(--c-line-2); font-size: 0.85rem; line-height: 1.5; color: var(--c-ink-2); }
.rw-settle a { color: var(--c-green); font-weight: 600; }
.rw-hint { margin: 10px 0 0; font-size: 0.82rem; color: var(--c-ink-3); }
.rw-list { margin: 0; padding: 0; list-style: none; }
.rw-item { padding: 12px 0; border-bottom: 1px solid var(--c-line); }
.rw-item:first-child { padding-top: 2px; }
.rw-item:last-child { border-bottom: 0; }
.rw-item-co { font-weight: 600; }
.rw-item-meta { margin: 2px 0 10px; font-size: 0.88rem; color: var(--c-ink-2); }
.rw-actions { display: flex; flex-wrap: wrap; gap: 6px; }
.rw-btn { padding: 6px 10px; border: 1px solid var(--c-line-2); border-radius: var(--radius); background: var(--c-surface); color: var(--c-ink); font: 600 0.8rem var(--font-body); cursor: pointer; }
.rw-btn:hover:not(:disabled) { border-color: var(--c-ink); }
.rw-btn:disabled { opacity: 0.5; cursor: default; }
.rw-btn--quiet { padding-left: 2px; padding-right: 2px; border-color: transparent; background: transparent; color: var(--c-ink-2); text-decoration: underline; text-underline-offset: 3px; }
.rw-note { margin: 8px 0 0; font-size: 0.85rem; color: var(--c-ok); }
.rw-note:empty { display: none; }
`;

const readJSON = (key, fallback) => {
  try {
    const v = localStorage.getItem(key);
    return v ? JSON.parse(v) : fallback;
  } catch {
    return fallback;
  }
};
const writeJSON = (key, value) => {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    /* storage unavailable: the choice lasts for this visit only */
  }
};

const appliedTime = (a) => new Date(a.appliedAt || a.updatedAt || a.createdAt).getTime();
const longDate = (d) => d.toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

function monthsBetween(now, end) {
  const a = new Date(now);
  return (end.getFullYear() - a.getFullYear()) * 12 + (end.getMonth() - a.getMonth()) - (end.getDate() < a.getDate() ? 1 : 0);
}

export default function RunwayPanel({ visaEndDate, visaType, apps, setStatus, weeklyTarget, saveWeeklyTarget, onNavigate }) {
  const [now] = useState(() => Date.now());
  const [oldTarget] = useState(() => readJSON(OLD_TARGET_KEY, null));
  const [choice, setChoice] = useState(null); // shown at once, while the account saves
  const target = choice || weeklyTarget || oldTarget;
  const [snoozed, setSnoozed] = useState(() => readJSON(SNOOZE_KEY, {}));
  const [busyId, setBusyId] = useState("");
  const [note, setNote] = useState("");

  // Runway
  const end = visaEndDate ? new Date(visaEndDate) : null;
  const validEnd = end && !Number.isNaN(end.getTime()) ? end : null;
  const daysLeft = validEnd ? Math.ceil((validEnd.getTime() - now) / DAY) : null;
  const monthsLeft = validEnd ? Math.max(0, monthsBetween(now, validEnd)) : null;

  // Pace: applications sent in the last 7 days
  const applied = apps.filter((a) => a.appliedAt || ["applied", "interview", "offer", "rejected"].includes(a.status));
  const thisWeek = apps.filter((a) => a.appliedAt && now - new Date(a.appliedAt).getTime() <= 7 * DAY).length;
  const counts = ["saved", "applied", "interview", "offer"]
    .map((st) => [st, apps.filter((a) => a.status === st).length])
    .filter(([, n]) => n > 0);

  // Follow-ups: still "applied" after 10 days, not snoozed
  const due = apps
    .filter((a) => a.status === "applied")
    .filter((a) => now - appliedTime(a) >= FOLLOW_UP_AFTER_DAYS * DAY)
    .filter((a) => !snoozed[a._id] || new Date(snoozed[a._id]).getTime() <= now)
    .sort((a, b) => appliedTime(a) - appliedTime(b));
  const waiting = apps.filter((a) => a.status === "applied").length;

  const chooseTarget = async (n) => {
    setChoice(n);
    setNote("");
    try {
      await saveWeeklyTarget(n);
    } catch {
      setChoice(null);
      setNote("Couldn't save your target just now. Try again in a minute.");
    }
  };

  const snooze = (a) => {
    const next = { ...snoozed, [a._id]: new Date(now + SNOOZE_DAYS * DAY).toISOString() };
    setSnoozed(next);
    writeJSON(SNOOZE_KEY, next);
    setNote(`We'll remind you about ${a.company} in a week.`);
  };

  const move = async (a, status) => {
    setBusyId(a._id);
    setNote("");
    try {
      await setStatus(a._id, status);
      setNote(status === "interview" ? `Moved ${a.company} to interviews. Good luck.` : `Marked ${a.company} as rejected.`);
    } catch {
      setNote("Couldn't update that just now. Try again in a minute.");
    }
    setBusyId("");
  };

  const pct = target ? Math.min(100, Math.round((thisWeek / target) * 100)) : 0;

  return (
    <aside className="rw" aria-label="Your runway">
      <style>{CSS}</style>
      {/* Runway */}
      <section className="rw-block">
        <h2 className="rw-h iv-display">Your runway</h2>
        {!validEnd ? (
          <>
            <p className="rw-text">Add your visa end date and Arivo will show how much time you have to find a sponsored role.</p>
            <button type="button" className="rw-link" onClick={() => onNavigate("profile", { tab: "overview" })}>
              Add my visa end date
            </button>
          </>
        ) : daysLeft <= 0 ? (
          <p className="rw-text">The visa end date in your profile has passed. If it has changed, update it in your profile.</p>
        ) : (
          <>
            <p className="rw-big">
              <span className="iv-display">{monthsLeft > 0 ? monthsLeft : daysLeft}</span>{" "}
              {monthsLeft > 0 ? (monthsLeft === 1 ? "month" : "months") : daysLeft === 1 ? "day" : "days"} left
            </p>
            <p className="rw-text">
              Your {visaType || "visa"} ends on {longDate(validEnd)}.
            </p>
          </>
        )}
        {visaType !== "UK citizen / settled" && (
          <p className="rw-settle">
            From {SETTLEMENT.startsOn}, settlement as a Skilled Worker normally takes 10 years, or 5 if your sponsor pays at
            least £{SETTLEMENT.fiveYearSalary.toLocaleString("en-GB")} a year. Job cards show which path each salary points to.{" "}
            <a href={SETTLEMENT.sourceUrl} target="_blank" rel="noreferrer">
              Source
            </a>
          </p>
        )}
      </section>

      {/* Pace */}
      <section className="rw-block">
        <h3 className="rw-sub">This week</h3>
        {target ? (
          <>
            <p className="rw-text">
              <strong>
                {thisWeek} of {target}
              </strong>{" "}
              applications sent in the last 7 days.
              {thisWeek >= target ? " You've hit your target." : ` ${target - thisWeek} more to reach it.`}
            </p>
            <div className="rw-bar" role="progressbar" aria-valuemin={0} aria-valuemax={target} aria-valuenow={Math.min(thisWeek, target)} aria-label="Applications this week">
              <span style={{ width: `${pct}%` }} />
            </div>
          </>
        ) : (
          <p className="rw-text">
            {thisWeek > 0 ? `You've sent ${plural(thisWeek, "application")} in the last 7 days. ` : "No applications sent in the last 7 days. "}
            Set a weekly target to track your pace.
          </p>
        )}
        <div className="rw-targets" role="group" aria-label="Weekly target">
          <span className="rw-targets-l">Target per week</span>
          {WEEKLY_TARGETS.map((n) => (
            <button key={n} type="button" className={`rw-chip${target === n ? " is-on" : ""}`} aria-pressed={target === n} onClick={() => chooseTarget(n)}>
              {n}
            </button>
          ))}
        </div>
        {counts.length > 0 && (
          <button type="button" className="rw-link rw-pipeline" onClick={() => onNavigate("profile", { tab: "tracker" })}>
            Tracker: {counts.map(([st, n]) => `${n} ${st}`).join(", ")}
          </button>
        )}
        {applied.length === 0 && apps.length === 0 && (
          <p className="rw-hint">Star a role in Jobs and mark it as applied to start tracking your pace.</p>
        )}
      </section>

      {/* Follow-ups */}
      <section className="rw-block">
        <h3 className="rw-sub">Follow-ups due</h3>
        {due.length === 0 ? (
          <p className="rw-text">
            {waiting > 0
              ? `Nothing due. Applications show up here ${FOLLOW_UP_AFTER_DAYS} days after you apply with no reply.`
              : "Nothing to chase yet."}
          </p>
        ) : (
          <ul className="rw-list">
            {due.slice(0, 3).map((a) => {
              const days = Math.floor((now - appliedTime(a)) / DAY);
              return (
                <li key={a._id} className="rw-item">
                  <div className="rw-item-co">{a.company}</div>
                  <div className="rw-item-meta">
                    {a.title}. No reply after {days} days.
                  </div>
                  <div className="rw-actions">
                    <button type="button" className="rw-btn" disabled={busyId === a._id} onClick={() => move(a, "interview")}>
                      Got an interview
                    </button>
                    <button type="button" className="rw-btn" disabled={busyId === a._id} onClick={() => move(a, "rejected")}>
                      Rejected
                    </button>
                    <button type="button" className="rw-btn rw-btn--quiet" disabled={busyId === a._id} onClick={() => snooze(a)}>
                      Remind me in a week
                    </button>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
        {due.length > 3 && (
          <button type="button" className="rw-link" onClick={() => onNavigate("profile", { tab: "tracker" })}>
            {due.length - 3} more in your tracker
          </button>
        )}
        <p className="rw-note" aria-live="polite">
          {note}
        </p>
      </section>
    </aside>
  );
}
