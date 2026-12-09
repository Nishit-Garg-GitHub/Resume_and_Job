import type { Pick } from "../types";

export const ageText = (d: number | null) => (d == null ? "date unknown" : d <= 0 ? "posted today" : d === 1 ? "posted yesterday" : `posted ${d} days ago`);

export function LabelChip({ pick }: { pick: Pick }) {
  if (pick.set_aside) return <span className="chip red">{pick.set_aside_text}</span>;
  const unk = pick.verdicts.filter((v) => v.hard && v.verdict === "unknown").length;
  if (pick.label === "eligible") return <span className="chip blue">Eligible</span>;
  if (pick.label === "check") return <span className="chip amb">Check {unk} thing{unk === 1 ? "" : "s"}</span>;
  return <span className="chip red">Not eligible</span>;
}

export const safeUrl = (u: string | undefined) => (u && u.startsWith("https://") ? u : "");

const TILES = ["#221c15", "#c9781b", "#5f7a4f", "#9a3f2b", "#6b5a8a", "#3f6b73", "#a1465f", "#6e6558"];
export function Logo({ name, size = 30 }: { name: string; size?: number }) {
  const h = [...name].reduce((a, c) => (a * 31 + c.charCodeAt(0)) >>> 0, 7);
  return <span className="logo" style={{ width: size, height: size, background: TILES[h % TILES.length], fontSize: size * 0.42 }} aria-hidden="true">{name.trim().charAt(0).toUpperCase()}</span>;
}
export const where = (p: { city: string; location: string; work_mode: string }) => {
  const c = p.city === "remote" ? "Remote" : p.location.split(",")[0];
  const m = p.work_mode === "onsite" ? "Onsite" : p.work_mode === "hybrid" ? "Hybrid" : p.work_mode === "remote" && c !== "Remote" ? "Remote" : "";
  return m ? `${c} (${m})` : c;
};

export function PotentialBadge({ pick }: { pick: Pick }) {
  const s = pick.potential?.score;
  if (s == null || pick.set_aside) return null;
  const tone = s >= 70 ? "hi" : s >= 50 ? "mid" : "lo";
  return (
    <span className={`pot ${tone} ${pick.potential.confidence}`} title={`Hiring potential ${s}/100, from ${Math.round(pick.potential.coverage * 100)}% of the weighted factors. A score, not a probability.`}>
      {s}
    </span>
  );
}
