const test = require("node:test");
const assert = require("node:assert");
const { studyFields } = require("../utils/studyFields");

test("saves only the fields that were sent", () => {
  assert.deepStrictEqual(studyFields({}), { update: {} });
  assert.deepStrictEqual(studyFields({ course: "  Artificial   Intelligence " }), { update: { course: "Artificial Intelligence" } });
});

test("accepts a full set and clears with empty values", () => {
  const { update } = studyFields({ studyLevel: "Master's", university: "Example University", courseEndDate: "2028-02-28" });
  assert.strictEqual(update.studyLevel, "Master's");
  assert.strictEqual(update.courseEndDate.toISOString().slice(0, 10), "2028-02-28");
  assert.deepStrictEqual(studyFields({ studyLevel: "", courseEndDate: "" }).update, { studyLevel: "", courseEndDate: null });
});

test("rejects bad values", () => {
  assert.ok(studyFields({ studyLevel: "Wizard" }).error);
  for (const bad of ["soon", "0202-02-28", "9999-01-01"]) assert.ok(studyFields({ courseEndDate: bad }).error, bad);
  assert.strictEqual(studyFields({ course: "x".repeat(500) }).update.course.length, 100);
});
