import { useEffect, useRef, useState } from "react";

// A split-flap display. Each character cell flips through the alphabet
// to its target, the way a station departure board does.
const CHARS = " ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-&.'";
const STEP = 90; // ms per character (two halves of 45ms, see --half in landing.css)
const MAX_STEPS = 9; // characters shown before a cell lands on its target
const NARROW = "(max-width: 760px)";

const fit = (s, w) => (s.length > w ? s.slice(0, w) : s.padEnd(w, " "));

function textFor(row, columns) {
  return columns
    .map((c) => {
      let v = c.fixed ?? row?.[c.key] ?? "";
      if (c.shortKey && v.length > c.w && row?.[c.shortKey]) v = row[c.shortKey];
      return fit(String(v).toUpperCase(), c.w);
    })
    .join("");
}

const widthOf = (w) => `calc(var(--cw) * ${w} + var(--gap) * ${w - 1})`;

export default function FlapBoard({
  rows,
  columns,
  narrowColumns,
  rowsPerPage = 1,
  interval = 0,
  title,
  aside,
  srText,
  className = "",
}) {
  const ref = useRef(null);
  const [narrow, setNarrow] = useState(
    () => Boolean(narrowColumns) && typeof window !== "undefined" && window.matchMedia(NARROW).matches
  );

  useEffect(() => {
    if (!narrowColumns) return undefined;
    const mq = window.matchMedia(NARROW);
    const onChange = (e) => setNarrow(e.matches);
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, [narrowColumns]);

  const cols = narrow && narrowColumns ? narrowColumns : columns;

  useEffect(() => {
    const root = ref.current;
    if (!root) return undefined;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const rowCells = [...root.querySelectorAll(".fb-row")].map((r) => [...r.querySelectorAll(".flap")]);
    const timers = new Set();
    const later = (fn, ms) => {
      const id = setTimeout(() => {
        timers.delete(id);
        fn();
      }, ms);
      timers.add(id);
    };
    let page = 0;
    let started = false;
    let inView = false;

    const paint = (cell, ch) => {
      cell.dataset.c = ch;
      cell.children[0].textContent = ch;
      cell.children[1].textContent = ch;
    };

    // One flip: the old top half falls away, the new bottom half drops in
    const step = (cell, next) => {
      cell.dataset.prev = cell.dataset.c || " ";
      cell.dataset.next = next;
      cell.dataset.c = next;
      cell.children[0].textContent = next;
      cell.classList.remove("go");
      void cell.offsetWidth; // restart the CSS animation
      cell.classList.add("go");
      later(() => {
        cell.children[1].textContent = next;
      }, STEP);
    };

    const flip = (cell, target, delay) => {
      const from = CHARS.indexOf(cell.dataset.c || " ");
      const to = CHARS.indexOf(target);
      if (from === to) return;
      if (from < 0 || to < 0) {
        later(() => paint(cell, target), delay);
        return;
      }
      const path = [];
      for (let k = from; k !== to; ) {
        k = (k + 1) % CHARS.length;
        path.push(CHARS[k]);
      }
      path.slice(-MAX_STEPS).forEach((ch, n) => later(() => step(cell, ch), delay + n * STEP));
    };

    const show = () => {
      rowCells.forEach((cells, r) => {
        const row = rows[(page * rowsPerPage + r) % rows.length];
        const text = textFor(row, cols);
        cells.forEach((cell, i) => {
          if (reduce) paint(cell, text[i]);
          else flip(cell, text[i], r * 160 + i * 22 + Math.random() * 90);
        });
      });
    };

    const tick = () => {
      if (inView && !document.hidden) {
        page += 1;
        show();
      }
      later(tick, interval);
    };

    const io = new IntersectionObserver(
      ([entry]) => {
        inView = entry.isIntersecting;
        if (inView && !started) {
          started = true;
          show();
          if (interval && !reduce && rows.length > rowsPerPage) later(tick, interval);
        }
      },
      { threshold: 0.2 }
    );
    io.observe(root);

    return () => {
      io.disconnect();
      timers.forEach(clearTimeout);
      timers.clear();
    };
  }, [rows, cols, rowsPerPage, interval]);

  const hasLabels = cols.some((c) => c.label);

  return (
    <div key={narrow ? "narrow" : "wide"} ref={ref} className={`fb ${narrow ? "fb--narrow" : ""} ${className}`}>
      {(title || aside) && (
        <div className="fb-bar">
          <span className="fb-title">{title}</span>
          <span className="fb-aside">{aside}</span>
        </div>
      )}
      {hasLabels && (
        <div className="fb-head" aria-hidden="true">
          {cols.map((c) => (
            <span key={c.key} style={{ width: widthOf(c.w) }}>
              {c.label}
            </span>
          ))}
        </div>
      )}
      <div className="fb-rows" aria-hidden="true">
        {Array.from({ length: rowsPerPage }, (_, r) => (
          <div className="fb-row" key={r}>
            {cols.map((c) => (
              <span className={`fb-col${c.tone ? ` fb-col--${c.tone}` : ""}`} key={c.key}>
                {Array.from({ length: c.w }, (_, i) => (
                  <span className="flap" key={i}>
                    <span className="flap-t"> </span>
                    <span className="flap-b"> </span>
                  </span>
                ))}
              </span>
            ))}
          </div>
        ))}
      </div>
      {srText && <p className="lp-sr">{srText}</p>}
    </div>
  );
}
