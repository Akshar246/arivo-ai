// When a job was posted, read safely from the three date formats our sources use:
// Adzuna "2026-12-18T09:12:00Z", employer boards "2026-12-18", Reed "18/12/2026".

const DAY = 24 * 60 * 60 * 1000;
export const STALE_AFTER_DAYS = 30;

export function parseJobDate(value) {
  if (!value) return null;
  const s = String(value).trim();
  const uk = s.match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/);
  const d = uk ? new Date(Number(uk[3]), Number(uk[2]) - 1, Number(uk[1])) : new Date(s);
  return Number.isNaN(d.getTime()) ? null : d;
}

export function daysSincePosted(job, now = Date.now()) {
  const d = parseJobDate(job?.created);
  return d ? Math.max(0, Math.floor((now - d.getTime()) / DAY)) : null;
}

export function postedLabel(days) {
  if (days === null || days === undefined) return "";
  if (days <= 0) return "Posted today";
  if (days === 1) return "Posted yesterday";
  if (days < 7) return `Posted ${days} days ago`;
  if (days < 14) return "Posted 1 week ago";
  if (days < 30) return `Posted ${Math.floor(days / 7)} weeks ago`;
  if (days < 60) return "Posted 1 month ago";
  return `Posted ${Math.floor(days / 30)} months ago`;
}

export const isStale = (days) => days !== null && days !== undefined && days > STALE_AFTER_DAYS;
