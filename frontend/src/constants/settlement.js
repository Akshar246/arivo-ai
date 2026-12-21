// Settlement (ILR) rules for the Skilled Worker route, shown as information only.
// Statement of Changes HC 791 (laid 10 Dec 2026): from 27 January 2027 the standard
// qualifying period is 10 years, with a 5-year pathway for Skilled Workers paid at least
// £50,271 a year by their sponsor (and at least the going rate for the job).
// Checked against legal summaries of HC 791 (Lewis Silkin, Macfarlanes) on 21 Dec 2026.
// Re-check the HC 791 text on GOV.UK whenever this changes.
export const SETTLEMENT = {
  fiveYearSalary: 50271,
  startsOn: "27 January 2027",
  checkedOn: "21 December 2026",
  sourceLabel: "GOV.UK: A Fairer Pathway to Settlement",
  sourceUrl:
    "https://www.gov.uk/government/consultations/earned-settlement/outcome/a-fairer-pathway-to-settlement-government-response-to-the-consultation",
};

const money = (n) => `£${Math.round(n).toLocaleString("en-GB")}`;

// Read "£40,000 - £55,000", "£52,000+" or similar. Returns { lo, hi } in pounds a year, or null.
export function parseAnnualSalary(text) {
  const nums = String(text || "")
    .replace(/,/g, "")
    .match(/\d+(?:\.\d+)?/g);
  if (!nums) return null;
  const vals = nums.map(Number).filter((n) => n >= 1000); // ignore hourly or daily rates
  if (!vals.length) return null;
  return { lo: Math.min(...vals), hi: Math.max(...vals) };
}

// "five" when even the lowest advertised figure reaches the 5-year level,
// "ten" when even the highest falls short, "depends" when the range straddles it.
export function settlementPath(job) {
  if (!job || job.salary_is_predicted) return null;
  const s = parseAnnualSalary(job.salary);
  if (!s) return null;
  const t = SETTLEMENT.fiveYearSalary;
  if (s.lo >= t) return { path: "five", label: "5-year settlement salary", detail: `The advertised salary is at least ${money(t)}, the level for the 5-year route to settlement as a Skilled Worker (it must also meet the going rate for the job).` };
  if (s.hi < t) return { path: "ten", label: "10-year settlement path", detail: `The advertised salary is below ${money(t)}, so as a Skilled Worker in this role settlement would normally take 10 years, from ${SETTLEMENT.startsOn}.` };
  return { path: "depends", label: "Settlement path depends on offer", detail: `The salary range crosses ${money(t)}. An offer at or above it would put you on the 5-year route to settlement; below it, normally 10 years.` };
}
