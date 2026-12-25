import { useState } from "react";
import { LOOKING_FOR, WORK_MODES, WEEKLY_TARGETS, CITY_IDEAS } from "../../constants/profileOptions";

const day = (value) => (value ? value.slice(0, 10) : "");
const longDate = (value) =>
  new Date(value).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });

const fromProfile = (p) => {
  const j = p.jobPrefs || {};
  return {
    targetRole: p.targetRole || "",
    lookingFor: p.lookingFor || [],
    otherRoles: j.otherRoles || [],
    cities: j.cities || [],
    canMove: !!j.canMove,
    workModes: j.workModes || [],
    startDate: day(j.startDate),
    sponsorsOnly: !!j.sponsorsOnly,
    weeklyTarget: j.weeklyTarget || null,
  };
};

// A short list the student types into, one item at a time
function ListInput({ label, items, max, onChange, placeholder, suggestions, id }) {
  const [draft, setDraft] = useState("");
  const add = () => {
    const name = draft.replace(/\s+/g, " ").trim();
    setDraft("");
    if (!name || items.some((i) => i.toLowerCase() === name.toLowerCase())) return;
    onChange([...items, name].slice(0, max));
  };
  return (
    <div className="prof-field">
      <label htmlFor={id}>{label}</label>
      {items.length > 0 && (
        <div className="prof-tags">
          {items.map((item) => (
            <span key={item} className="prof-pill">
              {item}
              <button type="button" onClick={() => onChange(items.filter((i) => i !== item))} aria-label={`Remove ${item}`}>
                ×
              </button>
            </span>
          ))}
        </div>
      )}
      {items.length < max && (
        <div className="prof-add">
          <input
            id={id}
            className="prof-input"
            value={draft}
            maxLength={60}
            placeholder={placeholder}
            list={suggestions ? `${id}-list` : undefined}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                add();
              }
            }}
            onBlur={add}
          />
          <button type="button" className="prof-tag prof-tag--btn" onClick={add} disabled={!draft.trim()}>
            Add
          </button>
          {suggestions && (
            <datalist id={`${id}-list`}>
              {suggestions.map((s) => (
                <option key={s} value={s} />
              ))}
            </datalist>
          )}
        </div>
      )}
    </div>
  );
}

function Choices({ label, options, isOn, onToggle }) {
  return (
    <div className="prof-field" role="group" aria-label={label}>
      <span>{label}</span>
      <div className="prof-tags">
        {options.map((o) => (
          <button
            key={o.value}
            type="button"
            className={`prof-tag prof-tag--btn ${isOn(o.value) ? "prof-tag--good" : ""}`}
            aria-pressed={isOn(o.value)}
            onClick={() => onToggle(o.value)}
          >
            {o.label}
          </button>
        ))}
      </div>
    </div>
  );
}

const asOptions = (values) => values.map((v) => ({ value: v, label: String(v) }));
const flip = (list, v) => (list.includes(v) ? list.filter((x) => x !== v) : [...list, v]);

export default function JobPrefsCard({ profile, updateProfile, flash }) {
  const saved = fromProfile(profile);
  const [form, setForm] = useState(saved);
  const [saving, setSaving] = useState(false);
  const set = (field, value) => setForm((prev) => ({ ...prev, [field]: value }));
  const dirty = JSON.stringify({ ...form, targetRole: form.targetRole.trim() }) !== JSON.stringify(saved);

  const { targetRole, lookingFor, ...jobPrefs } = form;
  const beforeCourseEnds =
    profile.visaType === "Student visa" &&
    lookingFor.includes("Graduate job") &&
    form.startDate &&
    profile.courseEndDate &&
    form.startDate < day(profile.courseEndDate);

  const save = async () => {
    setSaving(true);
    try {
      await updateProfile({ targetRole: targetRole.trim(), lookingFor, jobPrefs });
      flash("success", "Job preferences saved");
    } catch (err) {
      flash("error", err.response?.data?.message || "Could not save job preferences");
    }
    setSaving(false);
  };

  return (
    <section className="prof-card" id="prof-prefs" aria-labelledby="prof-prefs-h">
      <h2 className="prof-card-h" id="prof-prefs-h">Job preferences</h2>
      <div className="prof-grid">
        <label className="prof-field">
          <span>Main target role</span>
          <input className="prof-input" value={targetRole} maxLength={100} placeholder="e.g. Data Analyst" onChange={(e) => set("targetRole", e.target.value)} />
        </label>
        <ListInput id="pref-roles" label="Other roles (up to 2)" items={form.otherRoles} max={2} placeholder="e.g. BI Analyst" onChange={(v) => set("otherRoles", v)} />
        <ListInput
          id="pref-cities"
          label="Cities (up to 3, favourite first)"
          items={form.cities}
          max={3}
          placeholder="e.g. Manchester"
          suggestions={CITY_IDEAS}
          onChange={(v) => set("cities", v)}
        />
        <label className="prof-field">
          <span>Earliest start date</span>
          <input className="prof-input" type="date" value={form.startDate} onChange={(e) => set("startDate", e.target.value)} />
        </label>
      </div>
      {beforeCourseEnds && (
        <p className="prof-note">
          Your course ends on {longDate(profile.courseEndDate)}. On a Student visa you usually can&apos;t start a permanent full-time
          job before then, so employers may ask about this date.
        </p>
      )}
      <Choices label="Looking for" options={asOptions(LOOKING_FOR)} isOn={(v) => lookingFor.includes(v)} onToggle={(v) => set("lookingFor", flip(lookingFor, v))} />
      <Choices label="How you'd like to work" options={WORK_MODES} isOn={(v) => form.workModes.includes(v)} onToggle={(v) => set("workModes", WORK_MODES.map((m) => m.value).filter((m) => flip(form.workModes, v).includes(m)))} />
      <Choices label="Applications a week" options={asOptions(WEEKLY_TARGETS)} isOn={(v) => form.weeklyTarget === v} onToggle={(v) => set("weeklyTarget", form.weeklyTarget === v ? null : v)} />
      <div className="prof-ticks">
        <label>
          <input type="checkbox" checked={form.sponsorsOnly} onChange={(e) => set("sponsorsOnly", e.target.checked)} />
          Show only employers on the sponsor register in Jobs
        </label>
        <label>
          <input type="checkbox" checked={form.canMove} onChange={(e) => set("canMove", e.target.checked)} />
          I&apos;d move elsewhere in the UK for the right job
        </label>
      </div>
      <button className="prof-primary" onClick={save} disabled={!dirty || saving}>
        {saving ? "Saving…" : "Save preferences"}
      </button>
      <p className="prof-hint prof-hint--left">Home and the Sponsorship Scout search your first city. Jobs starts there too, and you can switch.</p>
    </section>
  );
}
