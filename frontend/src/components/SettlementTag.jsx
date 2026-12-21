import { SETTLEMENT, settlementPath } from "../constants/settlement";

// Shows which settlement path a job's advertised salary points to.
// Information only: the real answer depends on the final offer, the going rate and the student's history.
export default function SettlementTag({ job, visaType, variant = "badge" }) {
  if (visaType === "UK citizen / settled") return null;
  const r = settlementPath(job);
  if (!r) return null;

  if (variant === "card") {
    return (
      <div className={`st-card st-card--${r.path}`}>
        <div className="st-card-t">{r.label}</div>
        <p className="st-card-d">
          {r.detail} General information, not immigration advice.{" "}
          <a href={SETTLEMENT.sourceUrl} target="_blank" rel="noreferrer">
            {SETTLEMENT.sourceLabel}
          </a>
          , checked {SETTLEMENT.checkedOn}.
        </p>
      </div>
    );
  }
  return (
    <span className={`st-badge st-badge--${r.path}`} title={r.detail}>
      {r.label}
    </span>
  );
}
