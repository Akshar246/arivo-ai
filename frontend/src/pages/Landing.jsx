import { useEffect, useState } from "react";
import ThemeToggle from "../components/ThemeToggle";
import FlapBoard from "../components/FlapBoard";
import ProductDemo from "../components/ProductDemo";
import { BOARD_ROWS, REGISTER_DATE } from "../data/sponsorBoard";
import { CONTACT_EMAIL } from "../constants/legal";
import "@fontsource/barlow/latin-400.css";
import "@fontsource/barlow/latin-600.css";
import "@fontsource/barlow-condensed/latin-600.css";
import "./landing.css";

const WIDE_COLUMNS = [
  { key: "name", w: 14, label: "Employer", shortKey: "short" },
  { key: "town", w: 11, label: "Town" },
  { key: "status", w: 8, label: "Sponsor licence", fixed: "Licensed", tone: "amber" },
];

const NARROW_COLUMNS = [
  { key: "name", w: 11, label: "Employer", shortKey: "short" },
  { key: "status", w: 3, label: "Sponsor", fixed: "Yes", tone: "amber" },
];

const CTA_COLUMNS = [{ key: "t", w: 12, fixed: "Now boarding", tone: "amber" }];
const CTA_ROWS = [{}];

const BOARD_SR = `Employers on the Home Office register of licensed sponsors with a Skilled Worker licence, including ${BOARD_ROWS.map(
  (r) => `${r.name} in ${r.town}`
).join(", ")}.`;

const COMPARE = [
  {
    topic: "Finding sponsors",
    usual:
      "Job boards list every role, whether or not the employer can sponsor a visa. You apply blind and rarely learn why you were turned down.",
    arivo:
      "Each employer is checked against the Home Office register, so you can see who holds a sponsor licence before you spend time applying.",
  },
  {
    topic: "Getting past CV software",
    usual:
      "Hiring software reads a CV in seconds. Photos, date formats and other international habits often fail UK screening, and nobody tells you.",
    arivo:
      "The CV checker reads your CV the way that software does and points out the formatting and keyword gaps to fix.",
  },
  {
    topic: "Advice that fits you",
    usual:
      "Most job advice assumes you already have the right to work here. Visa timelines and salary thresholds rarely come up.",
    arivo:
      "The coach and interview practice are built around international students and grounded in live UK job listings.",
  },
];

const STEPS = [
  {
    title: "Set up your profile",
    text: "Add your target role, your experience and your visa situation. Arivo uses this to filter and match roles.",
  },
  {
    title: "Find roles and fix your CV",
    text: "Browse jobs from employers on the sponsor register, then check your CV against a job description before you apply.",
  },
  {
    title: "Apply and prepare",
    text: "Ask the coach about a role or company, and practise interview questions drawn from your own CV.",
  },
];

const FAQ = [
  {
    q: "Is it free?",
    a: "Yes, while Arivo is in early access. It's in active development and built for international students, not as a paid product.",
  },
  {
    q: "How do you check sponsorship?",
    a: "Each employer's name is matched against the Home Office register of licensed Skilled Worker sponsors. Names can differ slightly between sources, so a missing match isn't proof an employer can't sponsor. Being on the register also doesn't mean every role is sponsored, so confirm with the employer before you apply.",
  },
  {
    q: "Who built this?",
    a: "I'm an international MSc student. I spent months checking whether companies sponsor by opening ten tabs and cross-referencing the Home Office register by hand. This tool should exist, so I built it.",
  },
  {
    q: "What if I still get rejected?",
    a: "Rejection can come from a CV format issue, a skills gap or simply strong competition. The CV checker and the coach are there to help with the parts you can control.",
  },
];

function LondonTime() {
  const fmt = () =>
    new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit", timeZone: "Europe/London" }).format(new Date());
  const [time, setTime] = useState(fmt);
  useEffect(() => {
    const id = setInterval(() => setTime(fmt()), 20000);
    return () => clearInterval(id);
  }, []);
  return <span>London {time}</span>;
}

export default function Landing({ onGetStarted }) {
  return (
    <div className="lp">
      <a className="lp-skip" href="#lp-main">Skip to content</a>

      <header className="lp-nav">
        <div className="lp-wrap lp-nav-inner">
          <span className="lp-wordmark">Arivo AI</span>
          <div className="lp-nav-actions">
            <ThemeToggle />
            <button type="button" onClick={onGetStarted} className="lp-btn lp-btn--ghost">
              Sign in
            </button>
          </div>
        </div>
      </header>

      <main id="lp-main">
        <section className="lp-hero lp-wrap">
          <h1 className="lp-hero-title">Find UK jobs at employers licensed to sponsor your visa</h1>
          <div className="lp-hero-row">
            <p className="lp-hero-desc">
              Arivo checks employers against the Home Office register of licensed sponsors, then helps you get your CV and
              interviews ready. Built by an international student, for international students.
            </p>
            <div className="lp-actions">
              <button type="button" onClick={onGetStarted} className="lp-btn">
                Get started free
              </button>
              <a href="#lp-inside" className="lp-link">
                Try the demo
              </a>
            </div>
          </div>

          <FlapBoard
            className="lp-board"
            rows={BOARD_ROWS}
            columns={WIDE_COLUMNS}
            narrowColumns={NARROW_COLUMNS}
            rowsPerPage={5}
            interval={7000}
            title="Licensed sponsors"
            aside={<LondonTime />}
            srText={BOARD_SR}
          />
          <p className="lp-board-note">
            Every employer shown holds an A rated Skilled Worker licence on the Home Office register published {REGISTER_DATE}.
          </p>
        </section>

        <section className="lp-section lp-wrap" aria-labelledby="lp-compare-h">
          <h2 id="lp-compare-h" className="lp-h2">
            General job boards weren&apos;t built for people who need a visa
          </h2>
          <table className="lp-compare">
            <thead>
              <tr>
                <td />
                <th scope="col">On a general job board</th>
                <th scope="col">With Arivo</th>
              </tr>
            </thead>
            <tbody>
              {COMPARE.map((row) => (
                <tr key={row.topic}>
                  <th scope="row">{row.topic}</th>
                  <td data-label="On a general job board">{row.usual}</td>
                  <td data-label="With Arivo" className="lp-compare-arivo">
                    {row.arivo}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>

        <section id="lp-inside" className="lp-section lp-wrap" aria-labelledby="lp-inside-h">
          <h2 id="lp-inside-h" className="lp-h2">
            Try it before you sign up
          </h2>
          <p className="lp-lede">
            Click through a demo of the three main tools. Signed in, the same tools use live job listings and the current
            sponsor register.
          </p>
          <ProductDemo />
        </section>

        <section className="lp-section lp-wrap" aria-labelledby="lp-how-h">
          <h2 id="lp-how-h" className="lp-h2">
            How it works
          </h2>
          <ol className="lp-route">
            {STEPS.map((s, i) => (
              <li key={s.title} className="lp-stop">
                <span className="lp-stop-dot" aria-hidden="true">
                  {i + 1}
                </span>
                <h3>{s.title}</h3>
                <p>{s.text}</p>
              </li>
            ))}
          </ol>
        </section>

        <section className="lp-section lp-wrap" aria-labelledby="lp-faq-h">
          <h2 id="lp-faq-h" className="lp-h2">
            Questions people ask
          </h2>
          <div className="lp-faq">
            {FAQ.map((f) => (
              <details key={f.q}>
                <summary>{f.q}</summary>
                <p>{f.a}</p>
              </details>
            ))}
          </div>
        </section>

        <section className="lp-cta lp-wrap" aria-labelledby="lp-cta-h">
          <FlapBoard className="lp-cta-board" rows={CTA_ROWS} columns={CTA_COLUMNS} srText="Now boarding" />
          <h2 id="lp-cta-h" className="lp-h2">
            Start with the employers who can sponsor you
          </h2>
          <p className="lp-lede">Free during early access. Set up your profile in a few minutes.</p>
          <button type="button" onClick={onGetStarted} className="lp-btn">
            Get started free
          </button>
        </section>
      </main>

      <footer className="lp-footer">
        <div className="lp-wrap lp-footer-inner">
          <span className="lp-wordmark">Arivo AI</span>
          <nav className="lp-footer-links" aria-label="Legal">
            <a href="#/privacy">Privacy</a>
            <a href="#/terms">Terms</a>
            <a href={`mailto:${CONTACT_EMAIL}`}>Contact</a>
          </nav>
        </div>
      </footer>
    </div>
  );
}
