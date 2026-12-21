import { useEffect, useRef, useState } from "react";

// Interactive demo for the landing page. Everything here is example data:
// the employers are made up, so no real company is shown with invented vacancies.

const JOBS = [
  { title: "Graduate Data Analyst", org: "Quillstone Analytics", place: "London", pay: "£32,000", sponsor: true },
  { title: "Junior Data Analyst", org: "Brambleway Retail", place: "London", pay: "£29,500", sponsor: false },
  { title: "Insights Analyst", org: "Larkfield Health", place: "London, hybrid", pay: "£34,000", sponsor: true },
  { title: "Data Analyst, Payments", org: "Tidewell Payments", place: "London", pay: "£38,000", sponsor: true },
];

const CV_BASE = 64;
const CV_ISSUES = [
  {
    id: "photo",
    label: "Photo at the top of your CV",
    fix: "UK employers don't expect a photo, and screening software can misread the layout around it. Remove it.",
    gain: 8,
  },
  {
    id: "dates",
    label: "Dates written as 03/09/2024",
    fix: "Write months as words, like Sep 2024, so the dates can't be read the wrong way round.",
    gain: 6,
  },
  {
    id: "keywords",
    label: "SQL and Power BI are in the advert but not in your CV",
    fix: "If you've used them, name them in the same words the advert uses.",
    gain: 11,
  },
];

const QUESTIONS = [
  {
    line: "Built a churn model in Python that flagged at-risk customers for a retail client.",
    q: "Walk me through how you chose the features for your churn model, and how you checked it was working.",
  },
  {
    line: "Led a team of four on a dashboard project during my MSc.",
    q: "Tell me about a disagreement in that team of four and how you handled it.",
  },
  {
    line: "Cleaned and merged 50,000 rows of sales data in SQL.",
    q: "What problems did you find in the sales data, and how did you decide what to fix first?",
  },
];

const TABS = [
  { id: "jobs", label: "Jobs" },
  { id: "cv", label: "CV check" },
  { id: "interview", label: "Interview practice" },
];

const prefersReduced = () =>
  typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

function JobsPanel() {
  const [run, setRun] = useState(0);
  const [onlySponsors, setOnlySponsors] = useState(false);
  const ref = useRef(null);

  // Run the first search when the panel scrolls into view
  useEffect(() => {
    const el = ref.current;
    if (!el) return undefined;
    const io = new IntersectionObserver(([e]) => {
      if (e.isIntersecting) {
        setRun((r) => (r === 0 ? 1 : r));
        io.disconnect();
      }
    }, { threshold: 0.3 });
    io.observe(el);
    return () => io.disconnect();
  }, []);

  const shown = JOBS.filter((j) => !onlySponsors || j.sponsor);

  return (
    <div ref={ref}>
      <form
        className="dm-search"
        onSubmit={(e) => {
          e.preventDefault();
          setRun((r) => r + 1);
        }}
      >
        <label>
          <span className="lp-sr">Role</span>
          <input defaultValue="Data analyst" readOnly />
        </label>
        <label>
          <span className="lp-sr">Location</span>
          <input defaultValue="London" readOnly />
        </label>
        <button type="submit" className="lp-btn dm-btn">
          Search
        </button>
      </form>

      <label className="dm-toggle">
        <input type="checkbox" checked={onlySponsors} onChange={(e) => setOnlySponsors(e.target.checked)} />
        <span>Only show employers on the sponsor register</span>
      </label>

      <ul className="dm-results" key={run} aria-live="polite">
        {run > 0 &&
          shown.map((j, i) => (
            <li key={j.title} className="dm-job" style={{ "--i": i }}>
              <div>
                <div className="dm-job-title">{j.title}</div>
                <div className="dm-job-meta">
                  {j.org}, {j.place}, {j.pay}
                </div>
              </div>
              <span className={`dm-stamp ${j.sponsor ? "dm-stamp--yes" : "dm-stamp--no"}`}>
                {j.sponsor ? "On the register" : "Not found on register"}
              </span>
            </li>
          ))}
      </ul>
    </div>
  );
}

function useCountTo(target) {
  const reduce = prefersReduced();
  const [value, setValue] = useState(target);
  const from = useRef(target);
  useEffect(() => {
    if (reduce) return undefined;
    const start = performance.now();
    const a = from.current;
    let raf;
    const tick = (t) => {
      const k = Math.min(1, (t - start) / 600);
      const eased = 1 - Math.pow(1 - k, 3);
      setValue(Math.round(a + (target - a) * eased));
      if (k < 1) raf = requestAnimationFrame(tick);
      else from.current = target;
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [target, reduce]);
  return reduce ? target : value;
}

function CvPanel() {
  const [fixed, setFixed] = useState({});
  const target = CV_BASE + CV_ISSUES.reduce((s, i) => s + (fixed[i.id] ? i.gain : 0), 0);
  const score = useCountTo(target);
  const allFixed = CV_ISSUES.every((i) => fixed[i.id]);

  return (
    <div className="dm-cv">
      <div className="dm-score" style={{ "--p": score }} role="img" aria-label={`CV score ${score} out of 100`}>
        <span className="dm-score-num">{score}</span>
        <span className="dm-score-of">out of 100</span>
      </div>
      <div className="dm-issues">
        <p className="dm-note">Example CV checked against a graduate data analyst advert.</p>
        <ul>
          {CV_ISSUES.map((issue) => (
            <li key={issue.id} className={fixed[issue.id] ? "is-fixed" : ""}>
              <div>
                <div className="dm-issue-label">{issue.label}</div>
                <div className="dm-issue-fix">{issue.fix}</div>
              </div>
              <button
                type="button"
                className="dm-fix"
                aria-pressed={Boolean(fixed[issue.id])}
                onClick={() => setFixed((f) => ({ ...f, [issue.id]: !f[issue.id] }))}
              >
                {fixed[issue.id] ? "Fixed" : `Fix +${issue.gain}`}
              </button>
            </li>
          ))}
        </ul>
        {allFixed && <p className="dm-done">Every issue fixed. Your CV is ready to send.</p>}
      </div>
    </div>
  );
}

// Types the question out; remounted (via key) for each new question
function TypedQuestion({ text }) {
  const reduce = prefersReduced();
  const [count, setCount] = useState(0);
  useEffect(() => {
    if (reduce) return undefined;
    const id = setInterval(() => {
      setCount((c) => {
        if (c + 2 >= text.length) clearInterval(id);
        return Math.min(text.length, c + 2);
      });
    }, 28);
    return () => clearInterval(id);
  }, [text, reduce]);
  const shown = reduce ? text : text.slice(0, count);
  return (
    <p>
      <span aria-hidden="true">
        {shown}
        {shown.length < text.length && <span className="dm-caret" />}
      </span>
      <span className="lp-sr">{text}</span>
    </p>
  );
}

function InterviewPanel() {
  const [n, setN] = useState(0);
  const item = QUESTIONS[n];
  return (
    <div className="dm-iv">
      <figure className="dm-quote">
        <figcaption>From your CV</figcaption>
        <blockquote>{item.line}</blockquote>
      </figure>
      <div className="dm-question" aria-live="polite">
        <div className="dm-q-label">
          Question {n + 1} of {QUESTIONS.length}
        </div>
        <TypedQuestion key={n} text={item.q} />
      </div>
      <button type="button" className="lp-btn lp-btn--ghost dm-next" onClick={() => setN((v) => (v + 1) % QUESTIONS.length)}>
        Next question
      </button>
    </div>
  );
}

export default function ProductDemo() {
  const [tab, setTab] = useState("jobs");
  const tabRefs = useRef({});

  const onKey = (e) => {
    const i = TABS.findIndex((t) => t.id === tab);
    let next = null;
    if (e.key === "ArrowRight") next = TABS[(i + 1) % TABS.length];
    if (e.key === "ArrowLeft") next = TABS[(i - 1 + TABS.length) % TABS.length];
    if (next) {
      e.preventDefault();
      setTab(next.id);
      tabRefs.current[next.id]?.focus();
    }
  };

  return (
    <div className="dm">
      <div className="dm-tabs" role="tablist" aria-label="Demo" onKeyDown={onKey}>
        {TABS.map((t) => (
          <button
            key={t.id}
            ref={(el) => (tabRefs.current[t.id] = el)}
            type="button"
            role="tab"
            id={`dm-tab-${t.id}`}
            aria-selected={tab === t.id}
            aria-controls={`dm-panel-${t.id}`}
            tabIndex={tab === t.id ? 0 : -1}
            className="dm-tab"
            onClick={() => setTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>
      <div className="dm-panel" role="tabpanel" id={`dm-panel-${tab}`} aria-labelledby={`dm-tab-${tab}`} key={tab}>
        {tab === "jobs" && <JobsPanel />}
        {tab === "cv" && <CvPanel />}
        {tab === "interview" && <InterviewPanel />}
      </div>
      <p className="dm-footnote">Example data. Employers and CV lines are made up for this demo.</p>
    </div>
  );
}
