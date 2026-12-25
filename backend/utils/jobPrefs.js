// Job preferences on the profile. Everything is optional.
// Kept apart from the controller so the rules can be tested without a database.
const WORK_MODES = ["onsite", "hybrid", "remote"];
const MAX_CITIES = 3;
const MAX_OTHER_ROLES = 2;

const names = (list, max) => {
  const out = [];
  for (const v of Array.isArray(list) ? list : []) {
    const name = typeof v === "string" ? v.replace(/\s+/g, " ").trim().slice(0, 60) : "";
    if (name && !out.some((o) => o.toLowerCase() === name.toLowerCase())) out.push(name);
  }
  return out.slice(0, max);
};

// Returns { update } holding only the fields that were sent, as jobPrefs.* paths, or { error }
function jobPrefFields(prefs) {
  const update = {};
  if (prefs === undefined) return { update };
  if (!prefs || typeof prefs !== "object" || Array.isArray(prefs)) return { error: "Invalid job preferences" };
  if (prefs.cities !== undefined) update["jobPrefs.cities"] = names(prefs.cities, MAX_CITIES);
  if (prefs.otherRoles !== undefined) update["jobPrefs.otherRoles"] = names(prefs.otherRoles, MAX_OTHER_ROLES);
  if (prefs.workModes !== undefined) {
    const chosen = Array.isArray(prefs.workModes) ? prefs.workModes : [];
    update["jobPrefs.workModes"] = WORK_MODES.filter((m) => chosen.includes(m));
  }
  if (prefs.canMove !== undefined) update["jobPrefs.canMove"] = prefs.canMove === true;
  if (prefs.sponsorsOnly !== undefined) update["jobPrefs.sponsorsOnly"] = prefs.sponsorsOnly === true;
  if (prefs.startDate !== undefined) {
    if (!prefs.startDate) update["jobPrefs.startDate"] = null;
    else {
      const d = new Date(prefs.startDate);
      const year = d.getUTCFullYear();
      if (Number.isNaN(d.getTime()) || year < 2020 || year > 2060) return { error: "Check your earliest start date" };
      update["jobPrefs.startDate"] = d;
    }
  }
  if (prefs.weeklyTarget !== undefined) {
    if (prefs.weeklyTarget === null) update["jobPrefs.weeklyTarget"] = null;
    else if (!Number.isInteger(prefs.weeklyTarget) || prefs.weeklyTarget < 1 || prefs.weeklyTarget > 50) return { error: "Choose a weekly target between 1 and 50" };
    else update["jobPrefs.weeklyTarget"] = prefs.weeklyTarget;
  }
  return { update };
}

const publicJobPrefs = (p) => ({
  cities: [...(p?.cities || [])],
  canMove: !!p?.canMove,
  workModes: [...(p?.workModes || [])],
  startDate: p?.startDate || null,
  otherRoles: [...(p?.otherRoles || [])],
  sponsorsOnly: !!p?.sponsorsOnly,
  weeklyTarget: p?.weeklyTarget || null,
});

module.exports = { jobPrefFields, publicJobPrefs };
