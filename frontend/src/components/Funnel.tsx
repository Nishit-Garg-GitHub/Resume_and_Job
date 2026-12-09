import { useState } from "react";
import type { Stage } from "../types";

const SHORT: Record<string, string> = {
  "Listings found": "found",
  "One card per job": "unique",
  "Still open": "open",
  "No pay-to-work": "safe",
  "Fits your pay and work mode": "fit",
  "You qualify": "qualify",
};

const short = (s: string) => s.replace(/ (Technologies )?Private Limited/, "");

export default function Funnel({ stages }: { stages: Stage[] }) {
  const [open, setOpen] = useState(false);
  const top = stages[0]?.count || 1;
  return (
    <div className="funnel">
      <button className="funnel-row" onClick={() => setOpen(!open)} aria-expanded={open}>
        {stages.map((s, i) => (
          <span key={s.label} className="fstep" title={s.label}>
            <b>{s.count}</b> {SHORT[s.label] ?? s.label}
            {i < stages.length - 1 && <span className="arrow" aria-hidden="true">›</span>}
          </span>
        ))}
      </button>
      <div className="fbar" aria-hidden="true">
        <i style={{ width: `${(stages[stages.length - 1].count / top) * 100}%` }} />
      </div>
      {open && (
        <ul className="fdetail">
          {stages.slice(1).map((s) =>
            s.removed.length ? (
              <li key={s.label}>
                <b>{s.label}:</b> {s.removed.map(short).join(" · ")}
              </li>
            ) : null,
          )}
        </ul>
      )}
    </div>
  );
}
