// The short profile summary that goes to the coach with each message.
// It is passed on to the language model provider, so it must never hold the student's name, email,
// CV text, university or the employers they applied to. ai-service/profile_context.py drops anything not listed
// here, and the privacy policy (constants/legal.js) describes it: change all three together.

const DAY = 24 * 60 * 60 * 1000;
const FOLLOW_UP_AFTER_DAYS = 10; // same as "Your runway"
const STAGES = ["saved", "applied", "interview", "offer", "rejected"];

const appliedTime = (a) => new Date(a.appliedAt || a.updatedAt || a.createdAt).getTime();
const same = (a, b) => (a || "").trim().toLowerCase() === (b || "").trim().toLowerCase();

// profile: from useCareerProfile, or the smaller copy cached in localStorage
// apps: the tracker list, or null while it is still loading
export function buildCoachProfile(profile, apps, now = Date.now()) {
  if (!profile) return null;
  const summary = {
    targetRole: profile.targetRole || "",
    visaType: profile.visaType || "",
    visaEndDate: profile.visaEndDate || null,
    studyLevel: profile.studyLevel || "",
    course: profile.course || "",
    courseEndDate: profile.courseEndDate || null,
    otherRoles: profile.jobPrefs?.otherRoles || [],
    cities: profile.jobPrefs?.cities || [],
    canMove: !!profile.jobPrefs?.canMove,
    workModes: profile.jobPrefs?.workModes || [],
    startDate: profile.jobPrefs?.startDate || null,
    weeklyTarget: profile.jobPrefs?.weeklyTarget || null,
    skills: (profile.skills || []).map((s) => (typeof s === "string" ? s : s.name)),
    // A comparison made for a different role would mislead the coach
    missingSkills: profile.gap && same(profile.gapRole, profile.targetRole) ? profile.gap.missing_required || [] : [],
  };
  if (apps) {
    const daysSince = (a) => (now - appliedTime(a)) / DAY;
    summary.applications = {
      ...Object.fromEntries(STAGES.map((s) => [s, apps.filter((a) => a.status === s).length])),
      sentLast7Days: apps.filter((a) => a.appliedAt && daysSince(a) <= 7).length,
      followUpDue: apps.filter((a) => a.status === "applied" && daysSince(a) >= FOLLOW_UP_AFTER_DAYS).length,
    };
  }
  return summary;
}
