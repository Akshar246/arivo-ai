const test = require("node:test");
const assert = require("node:assert/strict");
const { jobPrefFields, publicJobPrefs } = require("../utils/jobPrefs");

test("saves only what was sent", () => {
  assert.deepEqual(jobPrefFields(undefined), { update: {} });
  assert.deepEqual(jobPrefFields({ weeklyTarget: 5 }), { update: { "jobPrefs.weeklyTarget": 5 } });
});

test("tidies lists: trims, removes repeats and junk, keeps the first few", () => {
  const { update } = jobPrefFields({
    cities: [" Leeds ", "leeds", "Milton  Keynes", 7, "", "York", "Bath"],
    otherRoles: ["Data Analyst", "ML Engineer", "BI Analyst"],
    workModes: ["remote", "moon", "hybrid"],
  });
  assert.deepEqual(update["jobPrefs.cities"], ["Leeds", "Milton Keynes", "York"]);
  assert.deepEqual(update["jobPrefs.otherRoles"], ["Data Analyst", "ML Engineer"]);
  assert.deepEqual(update["jobPrefs.workModes"], ["hybrid", "remote"]);
});

test("rejects bad values and accepts clearing", () => {
  for (const bad of [null, "x", [], { startDate: "soon" }, { startDate: "0027-01-01" }, { weeklyTarget: 0 }, { weeklyTarget: "5" }, { weeklyTarget: 500 }])
    assert.ok(jobPrefFields(bad).error, JSON.stringify(bad));
  assert.deepEqual(jobPrefFields({ startDate: "", weeklyTarget: null }).update, { "jobPrefs.startDate": null, "jobPrefs.weeklyTarget": null });
});

test("accounts from before job preferences get safe defaults", () => {
  assert.deepEqual(publicJobPrefs(undefined), {
    cities: [], canMove: false, workModes: [], startDate: null, otherRoles: [], sponsorsOnly: false, weeklyTarget: null,
  });
});
