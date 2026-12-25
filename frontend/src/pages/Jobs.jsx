import { useState, useEffect } from "react";
import axios from "axios";
import { useAuth } from "../context/AuthContext";
import { trackJob, untrackJob } from "../hooks/useApplications";
import { LOOKING_FOR, defaultKind, matchesKind, searchBody } from "../constants/profileOptions";
import SalaryCheck from "../components/SalaryCheck";
import SettlementTag from "../components/SettlementTag";
import { daysSincePosted, postedLabel, isStale } from "../lib/jobFreshness";

// ─────────────────────────────────────────────────────────────
// JOBS PAGE · Arivo AI (V2 Premium Architecture)
// Features Zero-Click Auto-Feed & The "Backdoor Application" Coach Bridge.
// ─────────────────────────────────────────────────────────────

const SAVED_KEY = "arivo_savedJobs";
const RECENT_KEY = "arivo_recentSearches";

const readLS = (key, fallback) => {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch (err) {
    console.warn("Storage read error:", err);
    return fallback;
  }
};
const writeLS = (key, value) => {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch (err) {
    console.warn("Storage write error:", err);
  }
};

const jobKey = (j) => j.url || `${j.title}__${j.company}`;

// How likely we can show the whole posting: Reed has an official details API,
// Adzuna "details" pages are readable, Adzuna "land" links are bot-blocked.
const descQuality = (j) => {
  if (j.direct && j.description_full) return 2; // straight from the employer's own job board
  const u = j.url || "";
  if (u.includes("reed.co.uk")) return 2;
  if (u.includes("/jobs/details/")) return 1;
  return 0;
};

const jobType = (time, type) => {
  const t = (time || "").toLowerCase();
  const k = (type || "").toLowerCase();
  if (k === "contract") return "Contract";
  if (t === "part_time") return "Part-time";
  if (t === "full_time") return "Full-time";
  if (k === "permanent") return "Permanent";
  return "";
};

const workModeLabel = (m) => {
  if (m === "remote") return "Remote";
  if (m === "hybrid") return "Hybrid";
  return "On-site";
};

const cleanSalary = (s) => {
  if (!s || typeof s !== "string") return s;
  const m = s.match(/^(£[\d,]+)\s*-\s*(£[\d,]+)$/);
  if (m && m[1] === m[2]) return m[1];
  return s;
};


// ── Icons ─────────────────────────────────────────────────────
const Ic = {
  search: () => (
    <svg
      width="18"
      height="18"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <circle cx="11" cy="11" r="8" />
      <path d="m21 21-4.3-4.3" />
    </svg>
  ),
  shield: () => (
    <svg
      width="14"
      height="14"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.2"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M12 2 4 5v6c0 5 3.4 8.4 8 11 4.6-2.6 8-6 8-11V5z" />
      <path d="m9 12 2 2 4-4" />
    </svg>
  ),
  arrow: () => (
    <svg
      className="aj-arrow"
      width="14"
      height="14"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.4"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M5 12h14" />
      <path d="m13 6 6 6-6 6" />
    </svg>
  ),
  bookmark: (filled) => (
    <svg
      width="16"
      height="16"
      viewBox="0 0 24 24"
      fill={filled ? "currentColor" : "none"}
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M19 21l-7-5-7 5V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2z" />
    </svg>
  ),
  close: () => (
    <svg
      width="15"
      height="15"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.2"
      strokeLinecap="round"
    >
      <path d="M18 6 6 18M6 6l12 12" />
    </svg>
  ),
  clock: () => (
    <svg
      width="12"
      height="12"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <circle cx="12" cy="12" r="9" />
      <path d="M12 7v5l3 2" />
    </svg>
  ),
  back: () => (
    <svg
      width="15"
      height="15"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.2"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M19 12H5M11 18l-6-6 6-6" />
    </svg>
  ),
  filter: () => (
    <svg
      width="15"
      height="15"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M4 6h16M7 12h10M10 18h4" />
    </svg>
  ),
  scan: () => (
    <svg
      width="16"
      height="16"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M3 7V5a2 2 0 0 1 2-2h2" />
      <path d="M17 3h2a2 2 0 0 1 2 2v2" />
      <path d="M21 17v2a2 2 0 0 1-2 2h-2" />
      <path d="M7 21H5a2 2 0 0 1-2-2v-2" />
      <circle cx="12" cy="12" r="3" />
      <path d="m16 16-1.9-1.9" />
    </svg>
  ),
  sparkle: () => (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor">
      <path d="M12 2l2.4 7.6H22l-6.4 4.6 2.4 7.8L12 17.4l-6 4.6 2.4-7.8L2 9.6h7.6z" />
    </svg>
  ),
};

// ── Compact list card ─────────────────────────────────────────
function ListCard({ job, active, saved, onSelect, onToggleSave, visaType }) {
  const days = daysSincePosted(job);
  const posted = postedLabel(days);
  const stale = isStale(days);
  const type = jobType(job.contract_time, job.contract_type);
  const salary = cleanSalary(job.salary);

  return (
    <div
      className={`aj-lc ${active ? "is-active" : ""} ${stale ? "is-stale" : ""}`}
      onClick={() => onSelect(job)}
    >
      <div className="aj-lc-top">
        <div
          className="aj-logo"
        >
          {job.company?.[0]?.toUpperCase() || "?"}
        </div>
        <button
          className={`aj-save-sm ${saved ? "is-saved" : ""}`}
          onClick={(e) => {
            e.stopPropagation();
            onToggleSave(job);
          }}
        >
          {Ic.bookmark(saved)}
        </button>
      </div>
      <div className="aj-lc-title">{job.title}</div>
      <div className="aj-lc-meta">
        {job.company} · {job.location}
      </div>
      <div className="aj-lc-badges">
        {job.visa_sponsor && (
          <span className="aj-badge aj-badge--verified">
            {Ic.shield()} Sponsor
          </span>
        )}
        {job.direct && <span className="aj-badge aj-badge--type">Direct from employer</span>}
        <SalaryCheck check={job.salary_check} />
        <SettlementTag job={job} visaType={visaType} />
        {job.seniority === "entry" && <span className="aj-badge aj-badge--mode">Early career</span>}
        {salary && salary !== "Salary not specified" && (
          <span className="aj-badge aj-badge--salary">{salary}</span>
        )}
        {type && <span className="aj-badge aj-badge--type">{type}</span>}
        {job.work_mode && job.work_mode !== "onsite" && (
          <span className="aj-badge aj-badge--mode">
            {workModeLabel(job.work_mode)}
          </span>
        )}
        {descQuality(job) === 2 && (
          <span className="aj-badge aj-badge--type">Full description</span>
        )}
      </div>
      <div className="aj-lc-posted-row">
        {posted && (
          <div className="aj-lc-posted">
            {Ic.clock()} {posted}
            {stale && <span className="aj-stale"> May have closed</span>}
          </div>
        )}
      </div>
    </div>
  );
}

// ── Detail panel (the in-app description view) ────────────────
function Detail({ job, saved, onToggleSave, onClose, onScan, onNavigate, fullDesc, visaType }) {
  const [companyRoles, setCompanyRoles] = useState(null);
  const [companyRolesLoading, setCompanyRolesLoading] = useState(false);

  const jobIdentity = `${job?.title}-${job?.company}`;
  const [prevJobIdentity, setPrevJobIdentity] = useState(jobIdentity);
  if (jobIdentity !== prevJobIdentity) {
    setPrevJobIdentity(jobIdentity);
    setCompanyRoles(null);
  }

  const loadCompanyRoles = async () => {
    setCompanyRolesLoading(true);
    try {
      const res = await axios.post(
        `${import.meta.env.VITE_AI_URL}/jobs/company-roles`,
        {
          company: job.company,
          exclude_title: job.title,
          location: "london",
        },
      );
      setCompanyRoles(res.data.roles || []);
    } catch {
      setCompanyRoles([]);
    }
    setCompanyRolesLoading(false);
  };

  const [recheckLoading, setRecheckLoading] = useState(false);
  const [recheckResult, setRecheckResult] = useState(null);

  const recheckJob = async () => {
    setRecheckLoading(true);
    setRecheckResult(null);
    try {
      const res = await axios.post(
        `${import.meta.env.VITE_AI_URL}/jobs/recheck`,
        {
          title: job.title,
          company: job.company,
          location: "london",
        },
      );
      setRecheckResult(res.data);
    } catch {
      setRecheckResult({
        still_live: null,
        message: "Couldn't check right now — try again shortly.",
      });
    }
    setRecheckLoading(false);
  };
  // Empty state: shown before a job is selected
  if (!job) {
    return (
      <div className="aj-detail-empty fade-in">
        <div className="aj-empty-card">
          
          <h3 className="aj-empty-h">Select a role to see the details</h3>
          <p className="aj-empty-p">
            You'll see the full description, the employer's register status and
            the salary checks.
          </p>
        </div>
        <div className="aj-empty-tips">
          <h4>How to use this list</h4>
          <ul>
            <li>
              <strong>Filter to verified sponsors:</strong> Toggle "Visa Sponsors Only" to see
              only roles from companies on the UK Home Office register.
            </li>
            <li>
              <strong>Draft networking outreach:</strong> Click "Draft Networking Message" on any
              job to get a tailored LinkedIn connection request template.
            </li>
            <li>
              <strong>Check CV readiness:</strong> Use "Scan CV" to see if your CV has ATS parsing
              issues before submitting an application.
            </li>
          </ul>
        </div>
      </div>
    );
  }

  const type = jobType(job.contract_time, job.contract_type);
  const salary = cleanSalary(job.salary);
  const fullText = fullDesc?.status === "full" ? fullDesc.text : "";
  const bodyText = fullText || job.description || "";
  const hasDesc = !!bodyText.trim();
  const descLoading = fullDesc?.status === "loading";
  const descPreviewOnly = !fullText && !descLoading && job.url;
  const paras = hasDesc
    ? bodyText
        .split(/\n+/)
        .map((p) => p.trim())
        .filter(Boolean)
    : [];

  // Sends a networking-message prompt to the Coach
  const handleNetworkBridge = () => {
    const prompt = `I want to apply for the ${job.title} role at ${job.company}. Write a highly-tailored, 75-word LinkedIn connection request to the hiring manager. I am an international student looking for sponsorship. Make it sound professional, confident, and focus on value, not begging for a visa.`;
    sessionStorage.setItem("arivo_pending_coach_prompt", prompt);
    if (onNavigate) onNavigate("chat");
  };

  return (
    <div className="aj-detail-inner fade-in">
      <button className="aj-detail-back" onClick={onClose}>
        {Ic.back()} Back
      </button>

      <div className="aj-detail-head">
        <div
          className="aj-logo aj-logo-lg"
        >
          {job.company?.[0]?.toUpperCase() || "?"}
        </div>
        <div style={{ minWidth: 0 }}>
          <h2 className="aj-detail-title">{job.title}</h2>
          <div className="aj-detail-company">
            {job.company} · {job.location}
          </div>
        </div>
      </div>

      <div className="aj-facts">
        {salary && salary !== "Salary not specified" && (
          <div className="aj-fact">
            <div className="aj-fact-lbl">Salary</div>
            <div className="aj-fact-val">{salary}</div>
          </div>
        )}
        {type && (
          <div className="aj-fact">
            <div className="aj-fact-lbl">Type</div>
            <div className="aj-fact-val">{type}</div>
          </div>
        )}
        {job.work_mode && (
          <div className="aj-fact">
            <div className="aj-fact-lbl">Mode</div>
            <div className="aj-fact-val">{workModeLabel(job.work_mode)}</div>
          </div>
        )}
      </div>

      {/* Job actions */}
      <div className="aj-detail-actions">
        {job.url && (
          <a
            className="aj-apply"
            href={job.url}
            target="_blank"
            rel="noreferrer"
          >
            Apply Direct {Ic.arrow()}
          </a>
        )}

        {/* Networking message via the Coach */}
        <button className="aj-network-btn" onClick={handleNetworkBridge}>
          {Ic.sparkle()} Draft Networking Message
        </button>

        {hasDesc && (
          <button className="aj-scan" onClick={() => onScan(job)}>
            {Ic.scan()} Scan CV
          </button>
        )}

        <button
          className={`aj-save-btn ${saved ? "is-saved" : ""}`}
          onClick={() => onToggleSave(job)}
        >
          {Ic.bookmark(saved)} {saved ? "Saved" : "Save"}
        </button>
      </div>

      <div className={`aj-visa ${job.visa_sponsor ? "is-ok" : "is-unknown"}`}>
        <div className="aj-visa-ic">{job.visa_sponsor ? Ic.shield() : "?"}</div>
        <div>
          <div className="aj-visa-t">
            {job.visa_sponsor
              ? "On sponsor register"
              : "Sponsorship unconfirmed"}
          </div>
          <div className="aj-visa-s">
            {job.visa_sponsor
              ? `${job.company} is on the official UK Home Office Skilled Worker register (live-verified).`
              : `We couldn't verify ${job.company} on the official sponsor register. Apply cautiously or verify independently.`}
          </div>
        </div>
      </div>

      <SalaryCheck check={job.salary_check} variant="card" job={job} />
      <SettlementTag job={job} visaType={visaType} variant="card" />

      {job.savedAt && (
        <div className="aj-recheck">
          <button
            className="aj-recheck-btn"
            onClick={recheckJob}
            disabled={recheckLoading}
          >
            {recheckLoading ? "Checking…" : "Recheck if this is still live"}
          </button>
          {recheckResult && (
            <div
              className={`aj-recheck-result ${recheckResult.still_live ? "is-live" : "is-gone"}`}
            >
              {recheckResult.message}
            </div>
          )}
        </div>
      )}

      <div className="aj-company-roles">
        {!companyRoles && (
          <button
            className="aj-company-roles-btn"
            onClick={loadCompanyRoles}
            disabled={companyRolesLoading}
          >
            {companyRolesLoading
              ? "Checking…"
              : `See other roles at ${job.company}`}
          </button>
        )}
        {companyRoles && companyRoles.length > 0 && (
          <div className="aj-company-roles-list">
            <div className="aj-section-h">Other roles at {job.company}</div>
            {companyRoles.map((r, i) => (
              <a
                key={i}
                href={r.url}
                target="_blank"
                rel="noreferrer"
                className="aj-company-role-item"
              >
                <span>{r.title}</span>
                <span className="aj-company-role-loc">{r.location}</span>
              </a>
            ))}
          </div>
        )}
        {companyRoles && companyRoles.length === 0 && (
          <div className="aj-company-roles-empty">
            No other open roles found right now at {job.company}.
          </div>
        )}
      </div>

      <div className="aj-section-h">Role Description</div>
      {descLoading && <div className="aj-desc-note">Loading the full description…</div>}
      {fullText && fullDesc?.via === "employer" && (
        <div className="aj-desc-note">Full text from {job.company}'s own job board.</div>
      )}
      {fullText && fullDesc?.via === "reed_match" && (
        <div className="aj-desc-note">
          Full text taken from the matching Reed listing for this role at {job.company}.
        </div>
      )}
      {descPreviewOnly && (
        <div className="aj-desc-note aj-desc-note--warn">
          This is only a preview. {job.source && job.source.includes("adzuna") ? "Adzuna" : "The job board"} limits how much
          text we can pull for this posting.{" "}
          <a href={job.url} target="_blank" rel="noreferrer">Open the full posting</a> for the complete requirements.
        </div>
      )}
      {hasDesc ? (
        <div className="aj-desc-body">
          {paras.map((p, i) => (
            <p key={i}>{p}</p>
          ))}
        </div>
      ) : (
        <div className="aj-desc-body">
          <p>No description provided. Click Apply to view on employer site.</p>
        </div>
      )}
    </div>
  );
}

// ─────────────────────────────────────────────────────────────
// MAIN JOBS COMPONENT
// ─────────────────────────────────────────────────────────────
export default function Jobs({ onNavigate }) {
  const { token } = useAuth();
  // Defaults are read lazily inside useState
  const [query, setQuery] = useState(() => {
    const context = readLS("arivo_pf_context", {});
    return context.targetRole || "Software Engineer";
  });
  const [prefs] = useState(() => readLS("arivo_pf_context", {}).jobPrefs || {});
  const [mainRole] = useState(() => readLS("arivo_pf_context", {}).targetRole || "");
  const cities = prefs.cities || [];
  const roles = mainRole ? [mainRole, ...(prefs.otherRoles || [])] : [];
  const [location, setLocation] = useState(cities[0] || "London");
  const [kind, setKind] = useState(() => defaultKind(readLS("arivo_pf_context", {}).lookingFor));
  const [visaType] = useState(() => readLS("arivo_pf_context", {}).visaType || "");
  const [salaryOk, setSalaryOk] = useState(false);
  const [category] = useState("");
  // eslint-disable-next-line no-unused-vars
  const [categories, setCategories] = useState([]);

  // Start in the loading state because the feed loads on mount
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);
  const [jobs, setJobs] = useState([]);

  const [visaOnly, setVisaOnly] = useState(!!prefs.sponsorsOnly);
  // Offered only when they've said they don't want office-only work
  const flexible = (prefs.workModes || []).length > 0 && !prefs.workModes.includes("onsite") ? prefs.workModes : null;
  const [flexOnly, setFlexOnly] = useState(false);
  const [sortBy, setSortBy] = useState("sponsors");
  const [savedJobs, setSavedJobs] = useState(() => readLS(SAVED_KEY, []));
  const [recent, setRecent] = useState(() => readLS(RECENT_KEY, []));
  const [selectedKey, setSelectedKey] = useState(null);
  const [viewTab, setViewTab] = useState("results");
  const [fullDescs, setFullDescs] = useState({});
  // Load jobs for the student's target role on first visit
  useEffect(() => {
    let isMounted = true;
    const fetchInitialJobs = async () => {
      try {
        const res = await axios.post(
          `${import.meta.env.VITE_AI_URL}/jobs/search`,
          {
            ...searchBody(query, kind, location, visaType),
            category: category || undefined,
          },
        );

        if (isMounted) {
          setJobs(res.data.jobs || []);
          const next = [
            query,
            ...recent.filter((r) => r.toLowerCase() !== query.toLowerCase()),
          ].slice(0, 5);
          setRecent(next);
          writeLS(RECENT_KEY, next);
          setLoading(false);
        }
      } catch (err) {
        if (isMounted) {
          console.warn("Auto-feed error:", err);
          setError(true);
          setLoading(false);
        }
      }
    };

    fetchInitialJobs();
    return () => {
      isMounted = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    axios
      .get(`${import.meta.env.VITE_AI_URL}/jobs/categories`)
      .then((res) => setCategories(res.data?.categories || []))
      .catch((err) => {
        console.warn("Categories fetch error:", err);
        setCategories([]);
      });
  }, []);

  const runSearch = async (term = query, loc = location, k = kind) => {
    const q = term.trim();
    if (!q) return;
    setQuery(q);
    setLocation(loc);
    setLoading(true);
    setError(false);
    setSelectedKey(null);

    try {
      const res = await axios.post(
        `${import.meta.env.VITE_AI_URL}/jobs/search`,
        {
          ...searchBody(q, k, loc, visaType),
          category: category || undefined,
        },
      );
      setJobs(res.data.jobs || []);
      const next = [
        q,
        ...recent.filter((r) => r.toLowerCase() !== q.toLowerCase()),
      ].slice(0, 5);
      setRecent(next);
      writeLS(RECENT_KEY, next);
    } catch (err) {
      console.warn("Manual search error:", err);
      setError(true);
    }
    setLoading(false);
  };

  const isSaved = (job) => savedJobs.some((s) => jobKey(s) === jobKey(job));
  const toggleSave = (job) => {
    if (isSaved(job)) untrackJob(token, job);
    else trackJob(token, job);
    const next = isSaved(job)
      ? savedJobs.filter((s) => jobKey(s) !== jobKey(job))
      : [{ ...job, savedAt: new Date().toISOString() }, ...savedJobs];
    setSavedJobs(next);
    writeLS(SAVED_KEY, next);
  };

  const fetchFullDescription = async (job) => {
    // Jobs taken from an employer's own board already carry the whole posting
    if (job.direct && job.description_full) return { status: "full", text: job.description_full, via: "employer" };
    try {
      const res = await axios.post(
        `${import.meta.env.VITE_AI_URL}/jobs/scrape-description`,
        {
          url: job.url,
          source: job.source || "reed",
          title: job.title,
          company: job.company,
          location: job.location || "london",
        },
        { timeout: 20000 },
      );
      if (res.data.success && res.data.description) {
        return { status: "full", text: res.data.description, via: res.data.via };
      }
    } catch (err) {
      console.warn("Description fetch error:", err);
    }
    return { status: "partial", text: "" };
  };

  const handleScanMatch = async (job) => {
    const cached = fullDescs[jobKey(job)];
    const result = cached && cached.status !== "loading" ? cached : job.url ? await fetchFullDescription(job) : { status: "partial", text: "" };
    const isPartial = result.status !== "full";
    const description = isPartial ? job.description_full || job.description : result.text;

    sessionStorage.setItem(
      "arivo_pending_scan",
      JSON.stringify({ title: job.title, company: job.company, description, isPartial, url: job.url || "" }),
    );
    // Only send the user to the listing when we could not get the whole text
    if (isPartial && job.url) window.open(job.url, "_blank");
    if (onNavigate) onNavigate("ats");
  };
  const baseList = viewTab === "saved" ? savedJobs : jobs;
  const byKind = baseList.filter((j) => matchesKind(j, kind));
  const sponsorFiltered = visaOnly ? byKind.filter((j) => j.visa_sponsor) : byKind;
  const modeFiltered = flexOnly && flexible ? sponsorFiltered.filter((j) => flexible.includes(j.work_mode)) : sponsorFiltered;
  // Keep roles whose published salary could meet the Skilled Worker minimum
  const filtered = salaryOk
    ? modeFiltered.filter((j) => ["meets_general", "graduate_route", "depends"].includes(j.salary_check?.status))
    : modeFiltered;
  const hasSalaryChecks = jobs.some((j) => j.salary_check?.label);
  const kindHidAll = kind && baseList.length > 0 && byKind.length === 0;

  const displayed =
    sortBy === "sponsors"
      ? [...filtered].sort(
          (a, b) =>
            (b.visa_sponsor ? 1 : 0) - (a.visa_sponsor ? 1 : 0) ||
            (a.seniority === "senior" ? 1 : 0) - (b.seniority === "senior" ? 1 : 0) ||
            descQuality(b) - descQuality(a),
        )
      : filtered;
  const active = displayed.find((j) => jobKey(j) === selectedKey) || null;

  const activeKey = active ? jobKey(active) : null;
  const activeUrl = active?.url || "";
  const activeHasEntry = activeKey ? activeKey in fullDescs : true;
  useEffect(() => {
    if (!activeKey || !activeUrl || activeHasEntry) return undefined;
    let alive = true;
    fetchFullDescription(active).then((r) => {
      if (alive) setFullDescs((prev) => ({ ...prev, [activeKey]: r }));
    });
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeKey, activeUrl, activeHasEntry]);

  return (
    <div className="aj-wrapper">
      <style>{styles}</style>

      <div className="aj-container">
        <header className="aj-head">
          <h1 className="aj-title">Jobs from sponsor-register employers</h1>
          <p className="aj-sub">
            Employers are checked against the Home Office register of licensed sponsors.
            Filter to the ones that appear on it. A listing does not guarantee a role is sponsored.
          </p>
        </header>

        {/* Search & Filter Bar */}
        <div className="aj-search-bar">
          <div className="aj-search-inputs">
            <div className="aj-input-wrap">
              {Ic.search()}
              <input
                className="aj-input"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && runSearch()}
                placeholder="Target role..."
              />
            </div>
            <div className="aj-divider"></div>
            <div className="aj-input-wrap">
              {Ic.filter()}
              <input
                className="aj-input"
                value={location}
                onChange={(e) => setLocation(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && runSearch()}
                placeholder="London"
              />
            </div>
          </div>
          <button
            className="aj-btn-primary"
            onClick={() => runSearch()}
            disabled={loading}
          >
            {loading ? "Searching..." : "Search"}
          </button>
        </div>

        {(cities.length > 1 || roles.length > 1) && (
          <div className="aj-view-tabs aj-kinds" role="group" aria-label="Your roles and cities">
            {roles.length > 1 &&
              roles.map((r) => (
                <button key={r} className={query.toLowerCase() === r.toLowerCase() ? "active" : ""} disabled={loading} onClick={() => runSearch(r)}>
                  {r}
                </button>
              ))}
            {cities.length > 1 &&
              cities.map((c) => (
                <button key={c} className={location.toLowerCase() === c.toLowerCase() ? "active" : ""} disabled={loading} onClick={() => runSearch(query, c)}>
                  {c}
                </button>
              ))}
          </div>
        )}

        <div className="aj-view-tabs">
          <button
            className={viewTab === "results" ? "active" : ""}
            onClick={() => setViewTab("results")}
          >
            Results {jobs.length > 0 ? `(${jobs.length})` : ""}
          </button>
          <button
            className={viewTab === "saved" ? "active" : ""}
            onClick={() => setViewTab("saved")}
          >
            Saved {savedJobs.length > 0 ? `(${savedJobs.length})` : ""}
          </button>
        </div>

        <div className="aj-view-tabs aj-kinds" role="group" aria-label="Role type">
          {["", ...LOOKING_FOR].map((k) => (
            <button
              key={k || "any"}
              className={kind === k ? "active" : ""}
              onClick={() => {
                setKind(k);
                if (k === "Part-time" || kind === "Part-time") runSearch(query, location, k);
              }}
            >
              {k || "Any type"}
            </button>
          ))}
        </div>

        {viewTab === "results" && jobs.some((j) => j.direct) && (
          <p className="aj-direct-note">
            {(() => {
              const n = jobs.filter((j) => j.direct).length;
              const e = new Set(jobs.filter((j) => j.direct).map((j) => j.company)).size;
              return `${n} of these ${n === 1 ? "roles comes" : "roles come"} straight from ${e} ${e === 1 ? "employer" : "employers"} on the sponsor register, so ${n === 1 ? "it is" : "they are"} current and ${n === 1 ? "carries" : "carry"} the full description. The rest come from Reed and Adzuna.`;
            })()}
          </p>
        )}

        <div className="aj-controls-row">
          <div className="aj-tabs">
            <button
              className={sortBy === "match" ? "active" : ""}
              onClick={() => setSortBy("match")}
            >
              Relevance
            </button>
            <button
              className={sortBy === "sponsors" ? "active" : ""}
              onClick={() => setSortBy("sponsors")}
            >
              Sponsors First
            </button>
          </div>
          <div className="aj-toggles">
            <button
              className={`aj-visa-toggle ${visaOnly ? "is-on" : ""}`}
              onClick={() => setVisaOnly(!visaOnly)}
            >
              {Ic.shield()} Visa Sponsors Only
            </button>
            {flexible && (
              <button
                className={`aj-visa-toggle ${flexOnly ? "is-on" : ""}`}
                aria-pressed={flexOnly}
                onClick={() => setFlexOnly(!flexOnly)}
                title="Only roles whose advert mentions it. Some adverts don't say."
              >
                {flexible.map(workModeLabel).join(" or ")} only
              </button>
            )}
            {hasSalaryChecks && (
              <button
                className={`aj-visa-toggle ${salaryOk ? "is-on" : ""}`}
                onClick={() => setSalaryOk(!salaryOk)}
                title="Only roles whose published salary could meet the Skilled Worker minimum"
              >
                Salary can qualify
              </button>
            )}
          </div>
        </div>

        {/* Main Split View */}
        <div className="aj-split-view">
          {/* Left Column: Job List */}
          <div className="aj-list-col">
            {loading ? (
              <div className="aj-loading">
                <div className="aj-spinner"></div>
                <p>Searching live listings and the Home Office register...</p>
              </div>
            ) : error ? (
              <div className="aj-msg-card">
                <h3>Search is waking up</h3>
                <p>
                  The job service didn't respond. It sleeps when nobody has
                  used it for a while, so try again in a minute.
                </p>
                <button className="aj-btn-primary" onClick={() => runSearch()}>
                  Retry
                </button>
              </div>
            ) : displayed.length === 0 ? (
              <div className="aj-msg-card">
                <h3>No roles found</h3>
                <p>
                  {kindHidAll
                    ? `None of these ${baseList.length} results read as ${kind.toLowerCase()} roles from their title or description. Choose "Any type" to see them all.`
                    : "Try adjusting your search terms or expanding your location."}
                </p>
              </div>
            ) : (
              <div className="aj-feed">
                {displayed.map((job) => (
                  <ListCard
                    key={jobKey(job)}
                    job={job}
                    active={active && jobKey(active) === jobKey(job)}
                    saved={isSaved(job)}
                    onSelect={(j) => setSelectedKey(jobKey(j))}
                    onToggleSave={toggleSave}
                    visaType={visaType}
                  />
                ))}
                <div className="aj-feed-end">End of results for "{query}"</div>
              </div>
            )}
          </div>

          {/* Right Column: Detail Panel */}
          <div
            className={`aj-detail-col ${selectedKey || (displayed.length > 0 && active) ? "is-open" : ""}`}
          >
            <Detail
              visaType={visaType}
              job={active}
              saved={active ? isSaved(active) : false}
              onToggleSave={toggleSave}
              onClose={() => setSelectedKey(null)}
              onScan={handleScanMatch}
              onNavigate={onNavigate}
              fullDesc={
                active
                  ? fullDescs[jobKey(active)] ||
                    (active.direct && active.description_full
                      ? { status: "full", text: active.description_full, via: "employer" }
                      : active.url
                        ? { status: "loading" }
                        : null)
                  : null
              }
            />
          </div>
        </div>
      </div>
    </div>
  );
}

// ─────────────────────────────────────────────────────────────
// ENTERPRISE CSS (Mobile Optimized)
// ─────────────────────────────────────────────────────────────
const styles = `

:root {--bg:var(--c-bg);--surface:var(--c-surface);--surface-2:rgba(var(--c-ink-rgb),0.03);--border:var(--c-line);--border-hi:rgba(var(--c-green-rgb),0.4);--pur:var(--c-green);--pur2:var(--c-green);--teal:var(--c-green);--gold:var(--c-brass);--red:var(--c-danger);--tx:var(--c-ink);--tx2:var(--c-ink-2);--tx3:var(--c-ink-3);}

.aj-wrapper {background:var(--bg);min-height:calc(100vh - 56px);color:var(--tx);font-family:var(--font-body);}
.aj-wrapper * {box-sizing:border-box;}

.aj-container {max-width:1400px;margin:0 auto;padding:40px 24px;}

/* Header */
.aj-head {margin-bottom:32px;}
.aj-title {font-size:clamp(24px, 4vw, 32px);font-weight:800;letter-spacing:-0.02em;margin:0 0 8px;}
.aj-sub {font-size:15px;color:var(--tx2);margin:0;max-width:600px;line-height:1.5;}

/* Search Bar */
.aj-search-bar {display:flex;gap:12px;margin-bottom:24px;flex-wrap:wrap;}
.aj-search-inputs {flex:1;display:flex;align-items:center;background:var(--surface);border:1px solid var(--border);border-radius:14px;padding:0 16px;transition:border-color 0.2s;}
.aj-search-inputs:focus-within {border-color:var(--pur);box-shadow:none;}
.aj-input-wrap {display:flex;align-items:center;gap:10px;flex:1;color:var(--tx3);padding:12px 0;}
.aj-input {flex:1;min-width:0;background:transparent;border:none;outline:none;color:var(--tx);font-size:15px;font-family:inherit;}
.aj-input::placeholder {color:var(--tx3);}
.aj-divider {width:1px;height:24px;background:var(--border);margin:0 16px;}

.aj-btn-primary {background:var(--c-surface-2);color:var(--c-ink);border:none;padding:0 32px;border-radius:14px;font-size:15px;font-weight:700;cursor:pointer;transition:all 0.2s;white-space:nowrap;height:48px;}
.aj-btn-primary:hover:not(:disabled) {filter:brightness(1.1);box-shadow:none;}
.aj-btn-primary:disabled {opacity:0.6;cursor:not-allowed;}

/* Controls */
.aj-controls-row {display:flex;justify-content:space-between;align-items:center;margin-bottom:24px;flex-wrap:wrap;gap:16px;}
.aj-tabs {display:flex;background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:4px;}
.aj-tabs button {background:transparent;border:none;padding:8px 16px;border-radius:6px;color:var(--tx2);font-size:13px;font-weight:600;cursor:pointer;transition:all 0.2s;}
.aj-tabs button:hover {color:var(--tx);}
.aj-tabs button.active {background:rgba(var(--c-green-rgb),0.15);color:var(--pur);}
.aj-visa-toggle {display:flex;align-items:center;gap:8px;background:transparent;border:1px solid var(--teal);color:var(--teal);padding:8px 16px;border-radius:99px;font-size:13px;font-weight:700;cursor:pointer;transition:all 0.2s;}
.aj-visa-toggle:hover {background:rgba(var(--c-green-rgb),0.08);}
.aj-visa-toggle.is-on {background:var(--teal);color:var(--c-on-green);}


.aj-company-roles {margin-bottom:32px;}
.aj-company-roles-btn {display:inline-flex;align-items:center;gap:8px;background:transparent;border:1px solid var(--border);color:var(--tx2);padding:10px 18px;border-radius:12px;font-size:13px;font-weight:700;cursor:pointer;transition:all 0.2s;}
.aj-company-roles-btn:hover {border-color:var(--teal);color:var(--teal);}
.aj-company-roles-list {display:flex;flex-direction:column;gap:8px;}
.aj-company-role-item {display:flex;justify-content:space-between;align-items:center;padding:12px 16px;background:rgba(var(--c-ink-rgb),0.02);border:1px solid var(--border);border-radius:10px;text-decoration:none;color:var(--tx);font-size:13.5px;font-weight:600;transition:all 0.2s;}
.aj-company-role-item:hover {border-color:var(--teal);background:rgba(var(--c-green-rgb),0.05);}
.aj-company-role-loc {font-size:12px;color:var(--tx3, var(--tx2));font-weight:500;}
.aj-company-roles-empty {font-size:13px;color:var(--tx3, var(--tx2));}

/* Split View Architecture */
.aj-split-view {display:grid;grid-template-columns:420px 1fr;gap:24px;align-items:start;}
.aj-list-col {display:flex;flex-direction:column;gap:12px;height:calc(100vh - 280px);overflow-y:auto;padding-right:8px;scrollbar-width:thin;scrollbar-color:var(--border) transparent;}

/* Job Cards */
.aj-lc {background:var(--surface);border:1px solid var(--border);border-radius:16px;padding:20px;cursor:pointer;transition:all 0.2s;}
.aj-lc:hover {border-color:var(--border-hi);background:var(--surface-2);}
.aj-lc.is-active {border-color:var(--pur);background:rgba(var(--c-green-rgb),0.08);box-shadow:none;transform:translateY(0);}
.aj-lc-top {display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:12px;}
.aj-logo {width:48px;height:48px;border-radius:12px;display:flex;align-items:center;justify-content:center;font-size:18px;font-weight:800;border:1px solid;flex-shrink:0;}
.aj-save-sm {background:transparent;border:1px solid var(--border);border-radius:8px;width:32px;height:32px;display:flex;align-items:center;justify-content:center;color:var(--tx3);cursor:pointer;transition:all 0.2s;}
.aj-save-sm:hover {color:var(--tx);border-color:var(--tx2);}
.aj-save-sm.is-saved {color:var(--pur);border-color:var(--pur);background:rgba(var(--c-green-rgb),0.1);}
.aj-lc-title {font-size:16px;font-weight:700;color:var(--tx);margin-bottom:4px;line-height:1.3;}
.aj-lc-meta {font-size:13px;color:var(--tx2);margin-bottom:12px;}
.aj-lc-badges {display:flex;flex-wrap:wrap;gap:6px;margin-bottom:12px;}
.aj-badge {font-size:11px;font-weight:700;padding:4px 10px;border-radius:6px;display:flex;align-items:center;gap:4px;}
.aj-badge--verified {background:rgba(var(--c-ok-rgb),0.1);color:var(--c-ok);border:1px solid rgba(var(--c-ok-rgb),0.2);}
.aj-badge--salary {background:rgba(var(--c-green-rgb),0.1);color:var(--c-green);border:1px solid rgba(var(--c-green-rgb),0.2);}
.aj-badge--type {background:rgba(var(--c-ink-rgb),0.05);color:var(--tx2);border:1px solid var(--border);}
.aj-badge--mode {background:rgba(var(--c-brass-rgb),0.1);color:var(--gold);border:1px solid rgba(var(--c-brass-rgb),0.2);}
.aj-lc-posted-row {font-size:11.5px;color:var(--tx3);display:flex;align-items:center;gap:6px;}
.aj-lc.is-stale {opacity:0.7;}
.aj-stale {font-weight:600;color:var(--c-warn);}


/* Detail Column */
.aj-detail-col {background:var(--surface);border:1px solid var(--border);border-radius:20px;height:calc(100vh - 280px);overflow-y:auto;position:sticky;top:140px;scrollbar-width:none;}
.aj-detail-inner {padding:40px;}
.aj-detail-back {display:none;}

.aj-recheck {margin-bottom:24px;}
.aj-recheck-btn {display:inline-flex;align-items:center;gap:8px;background:transparent;border:1px solid var(--border);color:var(--tx2);padding:10px 18px;border-radius:12px;font-size:13px;font-weight:700;cursor:pointer;transition:all 0.2s;}
.aj-recheck-btn:hover {border-color:var(--teal);color:var(--teal);}
.aj-recheck-btn:disabled {opacity:0.6;cursor:not-allowed;}
.aj-recheck-result {margin-top:10px;padding:12px 16px;border-radius:10px;font-size:13px;line-height:1.5;}
.aj-recheck-result.is-live {background:rgba(var(--c-ok-rgb),0.08);border:1px solid rgba(var(--c-ok-rgb),0.25);color:var(--c-ok);}
.aj-recheck-result.is-gone {background:rgba(var(--c-brass-rgb),0.08);border:1px solid rgba(var(--c-brass-rgb),0.25);color:var(--c-brass);}

.aj-view-tabs {display:flex;gap:8px;margin:16px 0;}
.aj-view-tabs button {background:transparent;border:1px solid var(--border);color:var(--tx2);padding:8px 18px;border-radius:99px;font-size:13px;font-weight:700;cursor:pointer;transition:all 0.2s;}
.aj-view-tabs button:hover {border-color:var(--teal);color:var(--tx);}
.aj-view-tabs button.active {background:var(--teal);color:var(--c-on-green);border-color:var(--teal);}

/* Empty States */
.aj-detail-empty {padding:40px;display:flex;flex-direction:column;gap:24px;height:100%;justify-content:center;}
.aj-empty-card {background:rgba(var(--c-green-rgb),0.05);border:1px solid rgba(var(--c-green-rgb),0.2);border-radius:16px;padding:32px;text-align:center;}
.aj-empty-ic {font-size:32px;margin-bottom:16px;}
.aj-empty-h {font-size:18px;font-weight:700;margin:0 0 8px;color:var(--tx);}
.aj-empty-p {font-size:14px;color:var(--tx2);margin:0;line-height:1.5;}
.aj-empty-tips {background:var(--bg);border:1px solid var(--border);border-radius:16px;padding:24px;}
.aj-empty-tips h4 {font-size:14px;font-weight:700;color:var(--tx);margin:0 0 16px;}
.aj-empty-tips ul {margin:0;padding-left:20px;color:var(--tx2);font-size:13.5px;line-height:1.6;display:flex;flex-direction:column;gap:12px;}
.aj-empty-tips strong {color:var(--tx);}

/* Detail Content */
.aj-detail-head {display:flex;align-items:center;gap:20px;margin-bottom:32px;}
.aj-logo-lg {width:64px;height:64px;border-radius:16px;font-size:24px;}
.aj-detail-title {font-size:24px;font-weight:800;letter-spacing:-0.02em;margin:0 0 8px;line-height:1.2;}
.aj-detail-company {font-size:15px;color:var(--tx2);}

.aj-facts {display:flex;gap:12px;flex-wrap:wrap;margin-bottom:32px;}
.aj-fact {background:rgba(var(--c-ink-rgb),0.03);border:1px solid var(--border);border-radius:12px;padding:12px 20px;min-width:100px;}
.aj-fact-lbl {font-size:11px;font-weight:700;color:var(--tx3);text-transform:uppercase;letter-spacing:0.05em;margin-bottom:4px;}
.aj-fact-val {font-size:15px;font-weight:700;color:var(--tx);}

/* The Action Bar */
.aj-detail-actions {display:flex;gap:12px;flex-wrap:wrap;margin-bottom:32px;padding-bottom:32px;border-bottom:1px solid var(--border);}
.aj-apply {display:inline-flex;align-items:center;gap:8px;background:var(--c-surface-2);color:var(--c-ink);padding:12px 24px;border-radius:12px;font-size:14px;font-weight:700;text-decoration:none;transition:all 0.2s;box-shadow:none;}
.aj-apply:hover {box-shadow:none;}
.aj-network-btn {display:inline-flex;align-items:center;gap:8px;background:rgba(var(--c-ink-rgb),0.05);color:var(--c-ink);border:1px solid var(--border);padding:12px 20px;border-radius:12px;font-size:14px;font-weight:700;cursor:pointer;transition:all 0.2s;}
.aj-network-btn:hover {background:rgba(var(--c-ink-rgb),0.08);border-color:var(--c-line-2);}
.aj-scan {display:inline-flex;align-items:center;gap:8px;background:rgba(var(--c-ok-rgb),0.1);color:var(--teal);border:1px solid rgba(var(--c-ok-rgb),0.2);padding:12px 20px;border-radius:12px;font-size:14px;font-weight:700;cursor:pointer;transition:all 0.2s;}
.aj-scan:hover {background:rgba(var(--c-ok-rgb),0.15);border-color:var(--teal);}
.aj-save-btn {display:inline-flex;align-items:center;gap:8px;background:transparent;border:1px solid var(--border);color:var(--tx2);padding:12px 20px;border-radius:12px;font-size:14px;font-weight:700;cursor:pointer;transition:all 0.2s;}
.aj-save-btn:hover {color:var(--tx);border-color:var(--tx3);}
.aj-save-btn.is-saved {background:rgba(var(--c-green-rgb),0.1);color:var(--pur);border-color:var(--pur);}

/* Visa Box */
.aj-visa {display:flex;gap:16px;padding:20px;border-radius:16px;margin-bottom:32px;}
.aj-visa.is-ok {background:rgba(var(--c-ok-rgb),0.05);border:1px solid rgba(var(--c-ok-rgb),0.2);}
.aj-visa.is-unknown {background:rgba(var(--c-ink-rgb),0.02);border:1px solid var(--border);}
.aj-visa-ic {width:40px;height:40px;border-radius:50%;display:flex;align-items:center;justify-content:center;font-size:20px;flex-shrink:0;}
.aj-visa.is-ok .aj-visa-ic {background:rgba(var(--c-ok-rgb),0.15);color:var(--teal);}
.aj-visa.is-unknown .aj-visa-ic {background:rgba(var(--c-ink-rgb),0.05);color:var(--tx3);}
.aj-visa-t {font-size:15px;font-weight:700;color:var(--tx);margin-bottom:6px;}
.aj-visa-s {font-size:13.5px;color:var(--tx2);line-height:1.5;}

/* Description */
.aj-section-h {font-size:14px;font-weight:700;text-transform:uppercase;letter-spacing:0.05em;color:var(--tx2);margin-bottom:16px;}
.aj-desc-body {font-size:15px;line-height:1.8;color:var(--c-ink);}
.aj-desc-body p {margin:0 0 20px;}
.aj-desc-note {font-size:13px;color:var(--tx2);margin:-6px 0 16px;line-height:1.5;}
.aj-desc-note--warn {color:var(--c-brass);background:rgba(var(--c-brass-rgb),0.08);border:1px solid rgba(var(--c-brass-rgb),0.25);border-radius:10px;padding:10px 14px;}
.aj-desc-note a {color:inherit;font-weight:700;}

/* Loading & States */
.aj-loading {text-align:center;padding:60px 20px;color:var(--tx2);}
.aj-spinner {width:40px;height:40px;border:3px solid var(--border);border-top-color:var(--pur);border-radius:50%;animation:spin 1s linear infinite;margin:0 auto 20px;}
@keyframes spin { to { transform: rotate(360deg); } }
.aj-msg-card {background:var(--surface);border:1px solid var(--border);border-radius:16px;padding:40px 20px;text-align:center;}
.aj-msg-card h3 {margin:0 0 8px;font-size:18px;}
.aj-msg-card p {margin:0 0 24px;color:var(--tx2);}
.aj-feed-end {text-align:center;padding:24px 0;font-size:13px;color:var(--tx3);font-weight:600;}
.fade-in {;}
@keyframes fadeIn { from { opacity: 0; transform: translateY(10px); } to { opacity: 1; transform: translateY(0); } }

/* ── STRICT MOBILE OPTIMIZATION ── */
@media (max-width: 1024px) {
  .aj-split-view {grid-template-columns:350px 1fr;gap:16px;}
}

@media (max-width: 768px) {
  .aj-container {padding:24px 16px;}
  .aj-head {margin-bottom:24px;}
  .aj-search-inputs {flex-direction:column;padding:0;background:transparent;border:none;}
  .aj-input-wrap {width:100%;background:var(--surface);border:1px solid var(--border);border-radius:12px;padding:12px 16px;margin-bottom:12px;}
  .aj-divider {display:none;}
  .aj-btn-primary {width:100%;}
  
  .aj-controls-row {flex-direction:column;align-items:stretch;gap:12px;}
  .aj-tabs {width:100%;}
  .aj-tabs button {flex:1;text-align:center;}
  
  .aj-split-view {display:block;}
  .aj-list-col {height:auto;padding-right:0;}
  
  /* Mobile Detail Takeover */
.aj-detail-col {position:fixed;inset:0 0 76px 0;z-index:90;background:var(--bg);border:none;border-radius:0;height:100vh;transform:translateX(100%);transition:transform 0.3s cubic-bezier(0.16, 1, 0.3, 1);display:none;}
    .aj-detail-back {display:flex !important;align-items:center;gap:6px;margin:16px;}
    
  .aj-detail-col.is-open {transform:translateX(0);display:block;}
  .aj-detail-inner {padding:24px 16px 80px;}
  
  /* Mobile Back Button */
  .aj-detail-back {display:flex;align-items:center;gap:8px;background:transparent;border:none;color:var(--tx2);font-size:15px;font-weight:700;padding:16px 0;margin-bottom:16px;cursor:pointer;}
  
  /* Mobile Action Bar */
  .aj-detail-actions {flex-direction:column;border-bottom:none;}
  .aj-apply, .aj-network-btn, .aj-scan, .aj-save-btn {width:100%;justify-content:center;}
}

.aj-title { font-family: var(--font-display); font-weight: 400; font-size: clamp(2rem, 4vw, 2.8rem); letter-spacing: -0.01em; }
.aj-logo { background: var(--c-surface-2); color: var(--c-green); border: 1px solid var(--c-line); font-family: var(--font-display); font-weight: 400; }
.aj-btn-primary, .aj-apply { background: var(--c-green); color: var(--c-on-green); }
.aj-btn-primary:hover:not(:disabled), .aj-apply:hover { background: var(--c-green-2); box-shadow: none; }
.aj-visa-toggle.is-on, .aj-view-tabs button.active { color: var(--c-on-green); }
.aj-kinds { margin-bottom: 14px; flex-wrap: wrap; }
.aj-toggles { display: flex; gap: 8px; flex-wrap: wrap; justify-content: flex-end; }
.aj-direct-note { font-size: 12.5px; color: var(--tx2); line-height: 1.55; margin: 0 0 14px; max-width: 70ch; }
.aj-detail-title { font-family: var(--font-display); font-weight: 400; font-size: 30px; letter-spacing: -0.01em; }
`;
