import { useEffect, useState } from "react";
import type { Pick } from "../types";
import { LabelChip, Logo, PotentialBadge, where } from "./bits";

const KEY = "vp.bookmarks";
export function useBookmarks() {
  const [ids, setIds] = useState<number[]>([]);
  useEffect(() => { try { setIds(JSON.parse(localStorage.getItem(KEY) ?? "[]")); } catch { /* storage blocked */ } }, []);
  const toggle = (id: number) => setIds((cur) => {
    const next = cur.includes(id) ? cur.filter((x) => x !== id) : [...cur, id];
    try { localStorage.setItem(KEY, JSON.stringify(next)); } catch { /* storage blocked */ }
    return next;
  });
  return { ids, toggle };
}

export type Group = { head: string; picks: Pick[] };

export default function PickList({ groups, selected, onSelect, marks, onMark }: {
  groups: Group[]; selected: number | null; onSelect: (id: number) => void; marks: number[]; onMark: (id: number) => void;
}) {
  if (!groups.some((g) => g.picks.length)) return <div className="empty">No picks in this view. Show set-aside jobs to see why listings were excluded. You can still tailor for a job by adding its employer link or description in chat.</div>;
  return (
    <div className="groups">
      {groups.filter((g) => g.picks.length).map((g) => (
        <section key={g.head}>
          <h2 className="ghead">{g.head} · {g.picks.length} job{g.picks.length === 1 ? "" : "s"}</h2>
          <ul className="picks">
            {g.picks.map((p) => (
              <li key={p.id} className="prow">
                <button className={`pick ${p.set_aside ? "off" : ""}`} aria-pressed={selected === p.id} onClick={() => onSelect(p.id)}>
                  <Logo name={p.company} />
                  <span className="pick-main">
                    <span className="ti">{p.title}</span>
                    <span className="sub">{p.company} · {where(p)}{p.job_type === "internship" ? " · Internship" : p.job_type === "full_time" ? " · Full-time" : ""}</span>
                  </span>
                  <PotentialBadge pick={p} />
                  <LabelChip pick={p} />
                  <span className="rsp" />
                </button>
                <button className={`bm ${marks.includes(p.id) ? "on" : ""}`} aria-pressed={marks.includes(p.id)} aria-label={marks.includes(p.id) ? `Remove ${p.title} from saved` : `Save ${p.title}`} onClick={() => onMark(p.id)}>
                  <svg width="16" height="16" viewBox="0 0 24 24" fill={marks.includes(p.id) ? "currentColor" : "none"} stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" aria-hidden="true"><path d="M6 3h12v18l-6-4-6 4z" /></svg>
                </button>
                <span className={`dot ${p.status === "closed" ? "bad" : p.status === "unknown" ? "unknown" : ""}`} title={p.status === "unknown" ? "Availability unconfirmed" : p.check_note} />
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}
