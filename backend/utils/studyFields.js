// Education details on the profile. Everything is optional.
// Kept apart from the controller so the rules can be tested without a database.
const STUDY_LEVELS = ["Bachelor's", "Master's", "PhD", "Other"];

const text = (v, max) => String(v || "").replace(/\s+/g, " ").trim().slice(0, max);

// Returns { update } with only the fields that were sent, or { error } with a message for the student
function studyFields(body = {}) {
  const update = {};
  if (body.studyLevel !== undefined) {
    const level = text(body.studyLevel, 20);
    if (level && !STUDY_LEVELS.includes(level)) return { error: "Unknown study level" };
    update.studyLevel = level;
  }
  if (body.course !== undefined) update.course = text(body.course, 100);
  if (body.university !== undefined) update.university = text(body.university, 120);
  if (body.courseEndDate !== undefined) {
    if (!body.courseEndDate) update.courseEndDate = null;
    else {
      const d = new Date(body.courseEndDate);
      const year = d.getUTCFullYear();
      if (Number.isNaN(d.getTime()) || year < 1980 || year > 2060) return { error: "Check your course end date" };
      update.courseEndDate = d;
    }
  }
  return { update };
}

module.exports = { studyFields, STUDY_LEVELS };
