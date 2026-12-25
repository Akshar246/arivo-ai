import { useState } from "react";
import { VISA_TYPES, NEEDS_END_DATE, STUDY_LEVELS } from "../../constants/profileOptions";

const day = (value) => (value ? value.slice(0, 10) : "");

const fromProfile = (p) => ({
  visaType: p.visaType || "",
  visaEndDate: day(p.visaEndDate),
  studyLevel: p.studyLevel || "",
  course: p.course || "",
  university: p.university || "",
  courseEndDate: day(p.courseEndDate),
});

// Visa and course. Styles live in Profile.jsx with the rest of the page.
export default function AboutYouCard({ profile, updateProfile, flash }) {
  const saved = fromProfile(profile);
  const [form, setForm] = useState(saved);
  const [saving, setSaving] = useState(false);
  const change = (field) => (e) => {
    const { value } = e.target;
    setForm((prev) => ({ ...prev, [field]: value }));
  };
  const dirty = Object.keys(saved).some((k) => form[k].trim() !== saved[k]);
  const knownVisa = VISA_TYPES.some((v) => v.value === form.visaType);

  const save = async () => {
    setSaving(true);
    try {
      await updateProfile({
        ...form,
        visaType: knownVisa || !form.visaType ? form.visaType : undefined,
        visaEndDate: NEEDS_END_DATE.includes(form.visaType) ? form.visaEndDate : "",
      });
      flash("success", "Details saved");
    } catch (err) {
      flash("error", err.response?.data?.message || "Could not save details");
    }
    setSaving(false);
  };

  return (
    <section className="prof-card" id="prof-details" aria-labelledby="prof-details-h">
      <h2 className="prof-card-h" id="prof-details-h">Visa and course</h2>
      <div className="prof-grid">
        <label className="prof-field">
          <span>UK visa</span>
          <select className="prof-select prof-select--wide" value={form.visaType} onChange={change("visaType")}>
            <option value="">Not set</option>
            {form.visaType && !knownVisa && <option value={form.visaType}>{form.visaType} (please re-select)</option>}
            {VISA_TYPES.map((v) => (
              <option key={v.value} value={v.value}>{v.value}</option>
            ))}
          </select>
        </label>
        {NEEDS_END_DATE.includes(form.visaType) && (
          <label className="prof-field">
            <span>Visa end date</span>
            <input className="prof-input" type="date" value={form.visaEndDate} onChange={change("visaEndDate")} />
          </label>
        )}
        <label className="prof-field">
          <span>Degree level</span>
          <select className="prof-select prof-select--wide" value={form.studyLevel} onChange={change("studyLevel")}>
            <option value="">Not set</option>
            {STUDY_LEVELS.map((v) => (
              <option key={v} value={v}>{v}</option>
            ))}
          </select>
        </label>
        <label className="prof-field">
          <span>Subject</span>
          <input className="prof-input" value={form.course} onChange={change("course")} maxLength={100} placeholder="e.g. Computer Science" />
        </label>
        <label className="prof-field">
          <span>University (never shared with the coach)</span>
          <input className="prof-input" value={form.university} onChange={change("university")} maxLength={120} />
        </label>
        <label className="prof-field">
          <span>Course end date</span>
          <input className="prof-input" type="date" value={form.courseEndDate} onChange={change("courseEndDate")} />
        </label>
      </div>
      <button className="prof-primary" onClick={save} disabled={!dirty || saving}>
        {saving ? "Saving…" : "Save details"}
      </button>
    </section>
  );
}
