import { useState, useEffect, useRef } from "react";
import axios from "axios";
import { useAuth } from "../context/AuthContext";
import { PF_CONTEXT_KEY, useCareerProfile } from "../hooks/useCareerProfile";
import { useApplications } from "../hooks/useApplications";
import { buildCoachProfile } from "../lib/coachProfile";
import { parseBlocks, parseInline } from "../lib/coachText";

// ─────────────────────────────────────────────────────────────
// ARIVO CAREER ENGINE · The "Anti-ChatGPT" UI
// Features: Coach Bridge, LocalStorage Persistence, Mobile-First
// Horizontal Tabs, and Contextual Smart-Tap Prompts.
// ─────────────────────────────────────────────────────────────

const AI_URL = import.meta.env.VITE_AI_URL;
const now = () =>
  new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

// ── Local Storage Helpers ──
const readLS = (key, fallback) => {
  try {
    const r = localStorage.getItem(key);
    return r ? JSON.parse(r) : fallback;
  } catch (err) {
    console.warn("Storage read error:", err);
    return fallback;
  }
};
const writeLS = (key, val) => {
  try {
    localStorage.setItem(key, JSON.stringify(val));
  } catch (err) {
    console.warn("Storage write error:", err);
  }
};

// ── Icons ─────────────────────────────────────────────────────
const Ic = {
  spark: (s = 16) => (
    <svg width={s} height={s} viewBox="0 0 24 24" fill="currentColor">
      <path d="M12 2l1.7 6.1c.2.7.5 1 1.2 1.2L21 11l-6.1 1.7c-.7.2-1 .5-1.2 1.2L12 20l-1.7-6.1c-.2-.7-.5-1-1.2-1.2L3 11l6.1-1.7c.7-.2 1-.5 1.2-1.2z" />
    </svg>
  ),
  send: () => (
    <svg
      width="18"
      height="18"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.2"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M12 19V5" />
      <path d="m5 12 7-7 7 7" />
    </svg>
  ),
  copy: () => (
    <svg
      width="13"
      height="13"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <rect x="9" y="9" width="12" height="12" rx="2" />
      <path d="M5 15V5a2 2 0 0 1 2-2h10" />
    </svg>
  ),
  check: () => (
    <svg
      width="13"
      height="13"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.4"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M20 6 9 17l-5-5" />
    </svg>
  ),
  globe: () => (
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
      <circle cx="12" cy="12" r="10" />
      <line x1="2" y1="12" x2="22" y2="12" />
      <path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z" />
    </svg>
  ),
  shield: () => (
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
      <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
    </svg>
  ),
  target: () => (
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
      <circle cx="12" cy="12" r="10" />
      <circle cx="12" cy="12" r="6" />
      <circle cx="12" cy="12" r="2" />
    </svg>
  ),
  pen: () => (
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
      <path d="M12 20h9" />
      <path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z" />
    </svg>
  ),
  server: () => (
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
      <rect x="2" y="2" width="20" height="8" rx="2" ry="2" />
      <rect x="2" y="14" width="20" height="8" rx="2" ry="2" />
      <line x1="6" y1="6" x2="6.01" y2="6" />
      <line x1="6" y1="18" x2="6.01" y2="18" />
    </svg>
  ),
  arrowRight: () => (
    <svg
      width="14"
      height="14"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.4"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M5 12h14M12 5l7 7-7 7" />
    </svg>
  ),
};

// ── Modules + Smart Prompts ───────────────────────────────────
const COACH_MODES = [
  {
    id: "general",
    icon: Ic.spark(),
    name: "Ask anything",
    desc: "Job and career questions, using live UK listings.",
    suggestions: [
      "Which companies sponsor ML engineers?",
      "Write a UK-style cover letter template",
    ],
  },
  {
    id: "localizer",
    icon: Ic.globe(),
    name: "Explain your experience",
    desc: "Present overseas experience for UK employers.",
    status: "beta",
    suggestions: [
      "How do I show my CGPA on a UK CV?",
      "Rewrite this bullet point for UK recruiters",
    ],
  },
  {
    id: "visa",
    icon: Ic.shield(),
    name: "Sponsorship Guide",
    desc: "General information about sponsorship, not immigration advice.",
    suggestions: [
      "How do I ask an employer about sponsorship?",
      "Can I switch from a Graduate visa to a Skilled Worker visa?",
    ],
  },
  {
    id: "interview",
    icon: Ic.target(),
    name: "Interview practice",
    desc: "Practise questions and get feedback.",
    suggestions: [
      "Ask me a UK behavioral question",
      "How do I answer 'Tell me about a time you failed'?",
    ],
  },
  {
    id: "tone",
    icon: Ic.pen(),
    name: "UK tone check",
    desc: "Check emails and messages for UK workplace tone.",
    suggestions: [
      "Does this networking email sound too aggressive?",
      "Make this sound more British corporate",
    ],
  },
];

const LOADING_PHRASES = [
  "Reading your question...",
  "Checking live listings where relevant...",
  "Writing your answer...",
];

// ── Rich Text Parser ──────────────────────────────────────────
function inline(text) {
  return parseInline(text).map((part, i) => {
    if (part.type === "bold")
      return (
        <strong key={i} className="rt-bold">
          {part.text}
        </strong>
      );
    if (part.type === "code")
      return (
        <code key={i} className="rt-code">
          {part.text}
        </code>
      );
    if (part.type === "link")
      return (
        <a key={i} href={part.href} target="_blank" rel="noopener noreferrer">
          {part.text}
        </a>
      );
    return part.text;
  });
}
function RichText({ text }) {
  return (
    <div className="rt-container">
      {parseBlocks(text).map((b, i) => {
        if (b.type === "h") return <h4 key={i}>{inline(b.text)}</h4>;
        if (b.type === "p") return <p key={i}>{inline(b.text)}</p>;
        if (b.type === "table")
          return (
            <div key={i} className="rt-table" tabIndex={0} role="region" aria-label="Table">
              <table>
                <thead>
                  <tr>
                    {b.head.map((c, j) => (
                      <th key={j}>{inline(c)}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {b.rows.map((row, r) => (
                    <tr key={r}>
                      {row.map((c, j) => (
                        <td key={j}>{inline(c)}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          );
        const Tag = b.type;
        return (
          <Tag key={i} start={b.start}>
            {b.items.map((it, j) => (
              <li key={j}>{inline(it)}</li>
            ))}
          </Tag>
        );
      })}
    </div>
  );
}

// The coach remembers a conversation by this id, so a new id is what makes it forget
const newConversationId = () =>
  crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(36).slice(2)}`;

// The career profile is also cached in localStorage, so a question asked before it has
// loaded (the backend can take a while to wake up) still gets the main details
const readCachedProfile = () => readLS(PF_CONTEXT_KEY, null);

// What the side panel says the coach can see: the same summary that is sent
const profileLines = (p, trackerFailed) => {
  if (!p) return [];
  const a = p.applications;
  const end = p.visaEndDate && new Date(p.visaEndDate);
  const until =
    end && !Number.isNaN(end.getTime()) && p.visaType !== "UK citizen / settled"
      ? `until ${end.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })}`
      : "";
  const total = a ? a.saved + a.applied + a.interview + a.offer + a.rejected : 0;
  return [
    ["Target role", p.targetRole],
    ["Cities", p.cities.join(", ")],
    ["Visa", [p.visaType, until].filter(Boolean).join(", ")],
    ["Course", [p.studyLevel, p.course].filter(Boolean).join(", ")],
    ["Skills", p.skills.length ? `${p.skills.length} saved` : ""],
    ["Tracker", a ? `${total} ${total === 1 ? "job" : "jobs"} (numbers only)` : trackerFailed ? "Couldn't load" : "Loading"],
  ];
};

export default function Chat() {
  const { currentUser } = useAuth();
  const { profile } = useCareerProfile();
  const { apps, loading: appsLoading, error: appsError } = useApplications();
  const [cachedProfile] = useState(readCachedProfile);
  const coachProfile = buildCoachProfile(
    profile || cachedProfile,
    appsLoading || appsError ? null : apps,
  );
  // A question passed from another page is sent from a timer, which would otherwise hold an old copy
  const coachProfileRef = useRef(coachProfile);
  useEffect(() => {
    coachProfileRef.current = coachProfile;
  });
  const firstName = currentUser?.name?.split(" ")[0] || "there";

  const [activeMode, setActiveMode] = useState(() =>
    readLS("arivo_chat_mode", "general"),
  );

  // UX FIX: Load initial state directly inside useState to prevent cascading renders
  const [messages, setMessages] = useState(() => {
    const history = readLS("arivo_chat_history", []);
    if (history.length === 0) {
      return [
        {
          role: "arivo",
          text: `Hi ${firstName}, I'm Arivo's career coach. When you ask about jobs or employers, I look at live UK listings and the Home Office sponsor register before answering. Pick a mode to begin.`,
        },
      ];
    }
    return history;
  });

  const [conversationId, setConversationId] = useState(
    () => readLS("arivo_chat_session", null) || newConversationId(),
  );
  useEffect(() => {
    writeLS("arivo_chat_session", conversationId);
  }, [conversationId]);

  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [loadingText, setLoadingText] = useState(LOADING_PHRASES[0]);
  const [lastUserText, setLastUserText] = useState("");
  const [copiedIdx, setCopiedIdx] = useState(null);

  const bottomRef = useRef(null);
  const taRef = useRef(null);

  // Auto-save history & mode
  useEffect(() => {
    writeLS("arivo_chat_mode", activeMode);
  }, [activeMode]);
  useEffect(() => {
    writeLS("arivo_chat_history", messages);
  }, [messages]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  useEffect(() => {
    if (!loading) return;
    let i = 0;
    const interval = setInterval(() => {
      i = (i + 1) % LOADING_PHRASES.length;
      setLoadingText(LOADING_PHRASES[i]);
    }, 1500);
    return () => clearInterval(interval);
  }, [loading]);

  const grow = () => {
    const el = taRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = Math.min(el.scrollHeight, 150) + "px";
  };
  useEffect(grow, [input]);

  const send = async (textArg, isRetry = false) => {
    const text = (textArg ?? input).trim();
    if (!text || loading) return;

    if (isRetry) setMessages((prev) => prev.filter((m) => !m.isError));
    else setMessages((prev) => [...prev, { role: "user", text, time: now() }]);

    setLastUserText(text);
    setInput("");
    setLoading(true);
    setLoadingText(LOADING_PHRASES[0]);

    try {
      const res = await axios.post(`${AI_URL}/chat`, {
        message: text,
        session_id: conversationId,
        mode: activeMode,
        // The tone check only rewrites the text it is given
        profile: activeMode === "tone" ? null : coachProfileRef.current,
      });
      setMessages((prev) => [
        ...prev,
        {
          role: "arivo",
          text: res.data.response,
          time: now(),
          // Set when the coach answered in a better-fitting mode than the one selected
          via: res.data.mode && res.data.mode !== activeMode ? res.data.mode : undefined,
        },
      ]);
    } catch (e) {
      console.warn("API Error:", e);
      // The AI service sends 503 with a "detail" when every model is over its limit.
      // Anything else means we never got an answer from it.
      const busy =
        e.response?.status === 503 &&
        typeof e.response.data?.detail === "string";
      setMessages((prev) => [
        ...prev,
        {
          role: "arivo",
          isError: true,
          text: busy
            ? "The coach is busy right now. Try again in a few minutes, or later today if it's still busy."
            : "I couldn't reach the coach just now. It may be waking up, so try again in a minute.",
          time: now(),
        },
      ]);
    }
    setLoading(false);
  };

  // ── THE COACH BRIDGE (Auto-receive deep links) ──
  // UX FIX: Must be placed below the `send` function declaration
  useEffect(() => {
    const pendingPrompt = sessionStorage.getItem("arivo_pending_coach_prompt");
    if (pendingPrompt) {
      sessionStorage.removeItem("arivo_pending_coach_prompt");
      // Set a slight delay so the user sees the transition before the message sends
      setTimeout(() => {
        send(pendingPrompt);
      }, 600);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const onKeyDown = (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      send();
    }
  };

  const copy = async (text, idx) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedIdx(idx);
      setTimeout(() => setCopiedIdx(null), 1500);
    } catch (e) {
      console.warn("Clipboard error:", e);
    }
  };

  const currentModeData =
    COACH_MODES.find((m) => m.id === activeMode) || COACH_MODES[0];

  return (
    <div className="engine-wrapper">
      <style>{styles}</style>

      <div className="engine-layout">
        {/* ── LEFT: The Arsenal (Mobile: Top Scroll Bar) ── */}
        <aside className="panel panel-left">
          <div className="panel-header">
            <span className="eyebrow">Modes</span>
          </div>
          <div className="sidebar-nav">
            {COACH_MODES.map((mode) => (
              <button
                key={mode.id}
                className={`nav-item ${activeMode === mode.id ? "is-active" : ""}`}
                onClick={() => setActiveMode(mode.id)}
              >
                <div className="nav-icon">{mode.icon}</div>
                <div className="nav-text">
                  <div className="nav-name">
                    {mode.name}
                    {mode.status === "beta" && (
                      <span className="tag-beta">BETA</span>
                    )}
                  </div>
                  <div className="nav-desc">{mode.desc}</div>
                </div>
              </button>
            ))}
          </div>
        </aside>

        {/* ── CENTER: The Console ── */}
        <main className="panel panel-center">
          <header className="console-header">
            <div className="ch-left">
              <div className="ch-icon">{currentModeData.icon}</div>
              <h2 className="ch-title">{currentModeData.name}</h2>
            </div>
          </header>

          <div className="console-thread">
            {messages.length === 1 && !loading && (
              <div className="empty-state">
                <div className="es-icon">{currentModeData.icon}</div>
                <h3>{currentModeData.name}</h3>
                <p>
                  Answers about jobs draw on live UK listings and the Home
                  Office sponsor register.
                </p>

                {/* DYNAMIC SMART PROMPTS */}
                <div className="es-suggestions">
                  {currentModeData.suggestions.map((sug, i) => (
                    <button key={i} onClick={() => send(sug)}>
                      {sug} {Ic.arrowRight()}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {messages.map((msg, i) => {
              if (i === 0 && messages.length === 1) return null;
              const isArivo = msg.role === "arivo";
              return (
                <div
                  className={`msg-block ${isArivo ? "msg-arivo" : "msg-user"}`}
                  key={i}
                >
                  {isArivo && <div className="msg-avatar">{Ic.spark(16)}</div>}
                  <div className="msg-content">
                    <div className="msg-meta">
                      <span className="meta-author">
                        {isArivo ? "Arivo System" : firstName}
                      </span>
                      {msg.time && (
                        <span className="meta-time">{msg.time}</span>
                      )}
                      {msg.via && (
                        <span className="meta-time">
                          Answered in {COACH_MODES.find((m) => m.id === msg.via)?.name}
                        </span>
                      )}
                    </div>

                    <div
                      className={`msg-body ${isArivo ? "bg-arivo" : "bg-user"} ${msg.isError ? "bg-error" : ""}`}
                    >
                      {isArivo ? (
                        <RichText text={msg.text} />
                      ) : (
                        <span className="user-text-format">{msg.text}</span>
                      )}
                      {msg.isError && (
                        <button
                          className="btn-retry"
                          onClick={() => send(lastUserText, true)}
                        >
                          Try again
                        </button>
                      )}
                    </div>

                    {isArivo && !msg.isError && (
                      <div className="msg-actions">
                        <button
                          className="btn-action"
                          onClick={() => copy(msg.text, i)}
                        >
                          {copiedIdx === i ? (
                            <span className="action-success">
                              {Ic.check()} Copied
                            </span>
                          ) : (
                            <>{Ic.copy()} Copy</>
                          )}
                        </button>
                      </div>
                    )}
                  </div>
                </div>
              );
            })}

            {loading && (
              <div className="msg-block msg-arivo">
                <div className="msg-avatar is-loading">{Ic.spark(16)}</div>
                <div className="msg-content">
                  <div className="msg-meta">
                    <span className="meta-author">Arivo System</span>
                  </div>
                  <div className="msg-body bg-arivo telemetry">
                    <span className="t-spinner"></span>
                    {loadingText}
                  </div>
                </div>
              </div>
            )}
            <div ref={bottomRef} />
          </div>

          <div className="console-input-area">
            {/* Clear History Button */}
            {messages.length > 1 && (
              <button
                className="btn-clear-chat"
                onClick={() => {
                  setConversationId(newConversationId());
                  setMessages([
                    {
                      role: "arivo",
                      text: `Hi ${firstName}, I'm Arivo's career coach. When you ask about jobs or employers, I look at live UK listings and the Home Office sponsor register before answering. Pick a mode to begin.`,
                    },
                  ]);
                }}
              >
                Clear History
              </button>
            )}

            <div className="input-box">
              <textarea
                ref={taRef}
                rows={1}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={onKeyDown}
                placeholder="Type your message..."
              />
              <button
                className="btn-send"
                onClick={() => send()}
                disabled={loading || !input.trim()}
              >
                {Ic.send()}
              </button>
            </div>
            <div className="input-footer">
              Press Enter to send · Shift + Enter for new line
            </div>
          </div>
        </main>

        {/* ── RIGHT: Context Board (Hidden on Mobile) ── */}
        <aside className="panel panel-right">
          <div className="panel-header">
            <span className="eyebrow">What the coach uses</span>
          </div>
          <div className="context-scroll">
            <div className="ctx-group">
              <div className="ctx-group-label">Live data</div>
              <div className="ctx-card active">
                <div className="ctx-header">
                  {Ic.shield()} Sponsor register check
                </div>
                <div className="ctx-desc">
                  In Sponsorship Guide, employers you mention are checked against the Home
                  Office register of 120,000+ licensed sponsors.
                </div>
              </div>
              <div className="ctx-card active">
                <div className="ctx-header">{Ic.server()} Live job listings</div>
                <div className="ctx-desc">
                  Job questions use current listings from Adzuna and Reed.
                </div>
              </div>
            </div>
            <div className="ctx-group">
              <div className="ctx-group-label">Your profile</div>
              <div className="ctx-card">
                <div className="ctx-header">{Ic.target()} What the coach knows</div>
                {activeMode === "tone" ? (
                  <div className="ctx-desc">
                    Nothing. UK tone check only reads the text you paste.
                  </div>
                ) : (
                  <>
                    <dl className="ctx-facts">
                      {profileLines(coachProfile, !!appsError).map(([label, value]) => (
                        <div key={label}>
                          <dt>{label}</dt>
                          <dd>{value || "Not set"}</dd>
                        </div>
                      ))}
                    </dl>
                    <div className="ctx-desc">
                      It also gets your other job preferences. Not shared: your name, email, university, CV text or the
                      employers you applied to. You can change these details in your profile.
                    </div>
                  </>
                )}
              </div>
            </div>
          </div>
        </aside>
      </div>
    </div>
  );
}

// ─────────────────────────────────────────────────────────────
// STRICT FLEXBOX CSS (Mobile Optimized)
// ─────────────────────────────────────────────────────────────
const styles = `
:root {--bg:var(--c-bg);--surface:var(--c-surface);--surface-hover:rgba(var(--c-ink-rgb),0.04);--border:var(--c-line);--border-hi:rgba(var(--c-green-rgb),0.4);--pur:var(--c-green);--pur2:var(--c-green);--teal:var(--c-ok);--text:var(--c-ink);--text-2:var(--c-ink-2);--text-3:var(--c-ink-3);--red:var(--c-danger);--red-bg:rgba(var(--c-danger-rgb),0.1);}

.engine-wrapper {background-color:var(--bg);height:calc(100vh - 56px);/* Exact height minus navbar */

  padding:24px;box-sizing:border-box;font-family:var(--font-body);color:var(--text);overflow:hidden;/* Prevent page scroll */
  display:flex;flex-direction:column;}

@media (max-width: 860px) {
  .engine-wrapper {height:calc(100vh - 56px - 76px);}
}

* {box-sizing:border-box;}

/* ── BULLETPROOF FLEX LAYOUT ── */
.engine-layout {display:flex;flex-direction:row;align-items:stretch;gap:20px;flex:1;min-height:0;width:100%;max-width:1600px;margin:0 auto;}

/* Base Panel */
.panel {display:flex;flex-direction:column;height:100%;min-height:0;background:var(--surface);border:1px solid var(--border);border-radius:16px;overflow:hidden;}

.panel-left, .panel-right {flex:0 0 300px;}
.panel-center {flex:1;min-width:0;}

.panel-header {padding:16px 20px;border-bottom:1px solid var(--border);flex-shrink:0;background:rgba(255,255,255,0.01);}
.eyebrow {font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:0.1em;color:var(--text-2);}

/* ── LEFT PANEL ── */
.sidebar-nav {padding:12px;overflow-y:auto;display:flex;flex-direction:column;gap:4px;}
.sidebar-nav::-webkit-scrollbar {width:4px;}
.sidebar-nav::-webkit-scrollbar-thumb {background:var(--border);border-radius:4px;}

.nav-item {display:flex;align-items:center;gap:12px;padding:14px 12px;width:100%;text-align:left;background:transparent;border:1px solid transparent;border-radius:10px;cursor:pointer;transition:all 0.2s;color:var(--text-2);font-family:inherit;}
.nav-item:hover {background:var(--surface-hover);color:var(--text);}
.nav-item.is-active {background:rgba(var(--c-green-rgb),0.08);border-color:var(--border-hi);color:var(--text);}
.nav-icon {width:28px;height:28px;border-radius:8px;background:rgba(var(--c-ink-rgb),0.05);display:flex;align-items:center;justify-content:center;flex-shrink:0;transition:all 0.2s;}
.nav-item.is-active .nav-icon {background:rgba(var(--c-green-rgb),0.2);color:var(--pur);}
.nav-text {flex:1;min-width:0;}
.nav-name {font-size:13px;font-weight:700;display:flex;align-items:center;gap:6px;}
.tag-beta {font-size:9px;padding:2px 6px;background:rgba(var(--c-brass-rgb),0.15);color:var(--c-brass);border:1px solid rgba(var(--c-brass-rgb),0.3);border-radius:4px;font-weight:800;}
.nav-desc {font-size:12px;color:var(--text-3);line-height:1.4;margin-top:4px;}

/* ── CENTER CONSOLE ── */
.console-header {padding:16px 24px;border-bottom:1px solid var(--border);display:flex;align-items:center;justify-content:space-between;flex-shrink:0;background:rgba(255,255,255,0.01);}
.ch-left {display:flex;align-items:center;gap:14px;}
.ch-icon {width:36px;height:36px;border-radius:10px;background:rgba(var(--c-green-rgb),0.15);border:1px solid var(--border-hi);display:flex;align-items:center;justify-content:center;color:var(--pur);}
.ch-title {margin:0;font-size:16px;font-weight:800;color:var(--text);letter-spacing:-0.01em;}
.ch-right {display:flex;align-items:center;gap:8px;}
.status-dot {width:8px;height:8px;background-color:var(--teal);border-radius:50%;box-shadow:none;}
@keyframes pulse { 0%, 100% {opacity:1;} 50% { opacity: 0.4; } }
.status-text {font-size:12px;font-weight:600;}
.text-teal {color:var(--teal);}

.console-thread {flex:1;overflow-y:auto;padding:24px;display:flex;flex-direction:column;gap:24px;}
.console-thread::-webkit-scrollbar {width:6px;}
.console-thread::-webkit-scrollbar-thumb {background:var(--border);border-radius:6px;}

/* Empty State */
.empty-state {margin:auto;max-width:480px;text-align:center;display:flex;flex-direction:column;align-items:center;}
.es-icon {width:56px;height:56px;border-radius:16px;background:var(--surface-hover);display:flex;align-items:center;justify-content:center;color:var(--text);margin-bottom:20px;border:1px solid var(--border);}
.empty-state h3 {margin:0 0 10px;font-size:20px;font-weight:800;letter-spacing:-0.02em;}
.empty-state p {margin:0 0 24px;font-size:14px;color:var(--text-2);line-height:1.6;}
.es-suggestions {display:flex;flex-direction:column;gap:10px;width:100%;}
.es-suggestions button {display:flex;align-items:center;justify-content:space-between;width:100%;padding:14px 18px;background:transparent;border:1px solid var(--border);border-radius:12px;color:var(--text-2);font-size:13.5px;font-weight:600;cursor:pointer;transition:all 0.2s;font-family:inherit;}
.es-suggestions button:hover {background:rgba(var(--c-green-rgb),0.08);color:var(--text);border-color:var(--border-hi);}

/* Chat Messages */
.msg-block {display:flex;gap:14px;max-width:85%;}
.msg-arivo {align-self:flex-start;}
.msg-user {align-self:flex-end;flex-direction:row-reverse;}

.msg-avatar {width:32px;height:32px;border-radius:10px;display:flex;align-items:center;justify-content:center;flex-shrink:0;background:var(--c-surface-2);box-shadow:none;color:var(--c-ink);}
.msg-avatar.is-loading {;}

.msg-content {display:flex;flex-direction:column;min-width:0;}
.msg-user .msg-content {align-items:flex-end;}

.msg-meta {display:flex;align-items:baseline;gap:8px;margin:0 4px 6px;}
.meta-author {font-size:12px;font-weight:700;color:var(--pur2);text-transform:uppercase;letter-spacing:0.05em;}
.msg-user .meta-author {color:var(--text);}
.meta-time {font-size:10px;color:var(--text-3);}

.msg-body {font-size:14px;line-height:1.6;padding:14px 18px;border-radius:14px;}
.bg-arivo {background:var(--c-surface);border:1px solid var(--border);border-top-left-radius:4px;color:var(--text);}
.bg-user {background:var(--c-surface-2);border:1px solid var(--border-hi);border-top-right-radius:4px;color:var(--c-ink);}
.bg-error {background:var(--red-bg);border-color:rgba(var(--c-danger-rgb),0.3);color:var(--red);}
.user-text-format {white-space:pre-wrap;}

.msg-actions {margin-top:6px;display:flex;gap:8px;}
.btn-action {background:transparent;border:none;padding:4px;display:flex;align-items:center;gap:6px;font-size:11px;color:var(--text-3);font-weight:600;cursor:pointer;transition:color 0.15s;}
.btn-action:hover {color:var(--text);}
.action-success {color:var(--teal);display:flex;align-items:center;gap:4px;}
.btn-retry {background:transparent;border:1px solid var(--red);color:var(--red);padding:6px 12px;border-radius:6px;font-size:12px;font-weight:700;cursor:pointer;margin-top:8px;}

/* Rich Text */
.rt-container p {margin:0 0 12px;} .rt-container p:last-child {margin-bottom:0;}
.rt-container h4 {margin:16px 0 8px;font-size:14px;font-weight:700;color:var(--c-ink);}
.rt-container h4:first-child {margin-top:0;}
.rt-container ul, .rt-container ol {margin:0 0 12px;padding-left:20px;}
.rt-container li {margin-bottom:6px;overflow-wrap:anywhere;}
.rt-container a {color:var(--c-green);font-weight:600;text-decoration:underline;text-underline-offset:3px;}
.rt-table {margin:0 0 12px;overflow-x:auto;}
.rt-table table {border-collapse:collapse;min-width:100%;font-size:13px;}
.rt-table th, .rt-table td {padding:8px 12px 8px 0;border-bottom:1px solid var(--border);text-align:left;vertical-align:top;}
.rt-table th {font-weight:700;white-space:nowrap;}
.rt-bold {font-weight:700;color:var(--c-ink);}
.rt-code {font-family:ui-monospace, Menlo, monospace;font-size:12px;padding:2px 6px;background:rgba(var(--c-green-rgb),0.15);border-radius:4px;color:var(--c-ink-2);}

/* Telemetry */
.telemetry {display:flex;align-items:center;gap:10px;font-family:ui-monospace, Menlo, monospace;font-size:12px;color:var(--pur2);border-color:var(--border-hi);background:rgba(var(--c-green-rgb),0.05);}
.t-spinner {width:14px;height:14px;border:2px solid rgba(var(--c-green-rgb),0.3);border-top-color:var(--pur2);border-radius:50%;animation:spin 1s linear infinite;}

/* Composer */
.console-input-area {padding:0 24px 24px;flex-shrink:0;display:flex;flex-direction:column;}
.btn-clear-chat {align-self:center;margin-bottom:12px;background:transparent;border:none;color:var(--text-3);font-size:12px;cursor:pointer;transition:color 0.2s;}
.btn-clear-chat:hover {color:var(--text);}
.input-box {display:flex;align-items:flex-end;gap:12px;background:var(--bg);border:1px solid var(--border);border-radius:14px;padding:10px 10px 10px 18px;transition:border-color 0.2s, box-shadow 0.2s;}
.input-box:focus-within {border-color:var(--pur);box-shadow:none;}
.input-box textarea {flex:1;resize:none;border:none;outline:none;background:transparent;color:var(--text);font-size:14px;line-height:1.5;padding:6px 0;max-height:150px;font-family:inherit;}
.input-box textarea::placeholder {color:var(--text-3);}
.btn-send {width:40px;height:40px;border-radius:10px;background:var(--c-surface-2);color:var(--c-ink);border:none;display:flex;align-items:center;justify-content:center;cursor:pointer;transition:all 0.2s;flex-shrink:0;}
.btn-send:hover:not(:disabled) {filter:brightness(1.1);box-shadow:none;}
.btn-send:disabled {background:rgba(var(--c-ink-rgb),0.05);color:var(--text-3);cursor:not-allowed;box-shadow:none;transform:none;}
.input-footer {text-align:center;font-size:11px;color:var(--text-3);margin-top:10px;}

/* ── RIGHT PANEL ── */
.context-scroll {padding:20px;overflow-y:auto;display:flex;flex-direction:column;gap:24px;}
.ctx-group {display:flex;flex-direction:column;gap:12px;}
.ctx-group-label {font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:0.1em;color:var(--text-3);margin-left:4px;}
.ctx-card {background:rgba(var(--c-ink-rgb),0.08);border:1px solid var(--border);border-radius:12px;padding:16px;}
.ctx-card.active {border-color:var(--c-line-2);background:var(--c-surface);}
.ctx-header {display:flex;align-items:center;gap:8px;font-size:13px;font-weight:700;color:var(--text);margin-bottom:6px;}
.ctx-header svg {color:var(--text-3);}
.ctx-card.active .ctx-header svg {color:var(--teal);}
.ctx-desc {font-size:12px;color:var(--text-2);margin-bottom:12px;line-height:1.4;}
.ctx-facts {margin:0 0 10px;font-size:12px;line-height:1.4;}
.ctx-facts > div {display:flex;gap:10px;padding:3px 0;}
.ctx-facts dt {flex:0 0 74px;color:var(--text-2);}
.ctx-facts dd {margin:0;min-width:0;font-weight:700;color:var(--text);overflow-wrap:anywhere;}
.ctx-card > .ctx-desc:last-child, .ctx-card > :last-child > .ctx-desc:last-child {margin-bottom:0;}

/* ── STRICT MOBILE OPTIMIZATIONS ── */
@media (max-width: 1100px) {
  .engine-layout {grid-template-columns:260px 1fr;}
  .panel-right {display:none;}
}

@media (max-width: 860px) {
  .engine-wrapper {padding:12px 12px 0;height:calc(100vh - 56px);}
  .engine-layout {flex-direction:column;gap:12px;}
  
  /* Left Panel becomes horizontal scrollbar above chat */
  .panel-left {flex:0 0 auto;border-radius:12px;height:auto;}
  .panel-header {display:none;}
  .sidebar-nav {flex-direction:row;overflow-x:auto;padding:8px;gap:8px;scrollbar-width:none;-webkit-overflow-scrolling:touch;}
  .panel-left {position:relative;}
.panel-left::after {content:"";position:absolute;top:0;right:0;bottom:0;width:36px;background:var(--c-surface-2);pointer-events:none;border-radius:0 12px 12px 0;}
  .sidebar-nav::-webkit-scrollbar {display:none;}
  .nav-item {width:auto;flex-shrink:0;padding:8px 12px;border-radius:8px;}
  .nav-desc {display:none;}
  
  /* Adjust center console */
  .panel-center {flex:1;border-radius:12px 12px 0 0;border-bottom:none;}
  .console-header {padding:12px 16px;}
  .ch-title {font-size:14px;}
  
  .console-thread {padding:16px 12px;}
  .msg-block {max-width:95%;}
  
  .console-input-area {padding:0 12px 12px;}
  .input-box {padding:8px 8px 8px 14px;border-radius:12px;}
  .input-footer {display:none;}
}

/* ivory refinements */
.ch-title { font-family: var(--font-display); font-weight: 400; letter-spacing: -0.01em; }
.bg-user { background: var(--c-green); color: var(--c-on-green); border-color: var(--c-green); }
.bg-user * { color: inherit; }
.btn-send { background: var(--c-green); color: var(--c-on-green); }
.btn-send:hover:not(:disabled) { background: var(--c-green-2); }
.msg-avatar { background: var(--c-surface-2); color: var(--c-green); border: 1px solid var(--c-line); }
`;
