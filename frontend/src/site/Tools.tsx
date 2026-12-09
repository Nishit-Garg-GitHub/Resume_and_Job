import { useMemo, useState, type ReactNode } from "react";

const inr = (n: number) => (Number.isFinite(n) ? "₹" + Math.round(n).toLocaleString("en-IN") : "–");
const num = (s: string) => (s.trim() === "" ? NaN : Number(s.replace(/,/g, "")));

function Field({ label, value, set, hint, type = "text" }: { label: string; value: string; set: (v: string) => void; hint?: string; type?: string }) {
  return (
    <label className="fld">
      <span>{label}</span>
      <input value={value} onChange={(e) => set(e.target.value)} inputMode={type === "date" ? undefined : "decimal"} type={type} />
      {hint && <small className="muted">{hint}</small>}
    </label>
  );
}
function Out({ rows, note }: { rows: [string, string][]; note?: ReactNode }) {
  return (
    <div className="out" aria-live="polite">
      {rows.map(([k, v]) => <div key={k}><span className="muted">{k}</span><b>{v}</b></div>)}
      {note && <p className="muted small">{note}</p>}
    </div>
  );
}
const days = (a: Date, b: Date) => Math.round((b.getTime() - a.getTime()) / 86_400_000);
const fmt = (d: Date) => d.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });

function PayConverter() {
  const [m, setM] = useState("35000");
  const v = num(m);
  return (
    <>
      <Field label="Monthly pay (₹)" value={m} set={setM} hint="Your pay floor in the app is a monthly figure." />
      <Out rows={[["Per year", inr(v * 12)], ["In LPA", Number.isFinite(v) ? (v * 12 / 100000).toFixed(2) + " LPA" : "–"]]}
        note="Straight multiplication by 12. A posting's 'CTC' usually includes things you never receive monthly." />
    </>
  );
}

function Experience() {
  const [a, setA] = useState("2025-05-01");
  const [b, setB] = useState("2025-07-31");
  const r = useMemo(() => {
    const s = new Date(a), e = new Date(b);
    if (isNaN(+s) || isNaN(+e) || e < s) return null;
    const end = new Date(e.getTime() + 86_400_000); // end date counts as worked
    let m = (end.getFullYear() - s.getFullYear()) * 12 + end.getMonth() - s.getMonth();
    let d = end.getDate() - s.getDate();
    if (d < 0) { m -= 1; d += new Date(end.getFullYear(), end.getMonth(), 0).getDate(); }
    return { m, d, total: days(s, end) };
  }, [a, b]);
  return (
    <>
      <Field label="Start date" value={a} set={setA} type="date" />
      <Field label="End date (last day worked)" value={b} set={setB} type="date" />
      <Out rows={r ? [["Duration", `${Math.floor(r.m / 12)} yr ${r.m % 12} mo ${r.d} d`], ["In months", (r.m + r.d / 30).toFixed(1)], ["Calendar days", String(r.total)]] : [["Duration", "Check the dates"]]}
        note="Add each internship or job separately. The app keeps internship months apart from full-time months, because postings that ask for '1–3 years' mean industry experience." />
    </>
  );
}

function Notice() {
  const [last, setLast] = useState(() => new Date().toISOString().slice(0, 10));
  const [nd, setNd] = useState("60");
  const [sal, setSal] = useState("");
  const n = num(nd);
  const d = new Date(last);
  const end = !isNaN(+d) && Number.isFinite(n) ? new Date(d.getTime() + (n - 1) * 86_400_000) : null;
  const buy = (num(sal) / 30) * n;
  return (
    <>
      <Field label="Resignation accepted on" value={last} set={setLast} type="date" />
      <Field label="Notice period (days)" value={nd} set={setNd} />
      <Field label="Monthly gross pay (₹, optional)" value={sal} set={setSal} hint="For a rough buy-out figure." />
      <Out rows={[["Last working day", end ? fmt(end) : "–"], ...(Number.isFinite(buy) ? [["Rough buy-out", inr(buy)] as [string, string]] : [])]}
        note="Counts the start date as day 1, including weekends. Your contract decides whether weekends count and how a buy-out is priced." />
    </>
  );
}

function Gratuity() {
  const [sal, setSal] = useState("");
  const [y, setY] = useState("");
  const [mo, setMo] = useState("0");
  const s = num(sal), yrs = num(y), mos = num(mo) || 0;
  const eff = Number.isFinite(yrs) ? yrs + (mos > 6 ? 1 : 0) : NaN;
  const g = Math.min(2_000_000, (s * 15 / 26) * eff);
  return (
    <>
      <Field label="Last drawn basic + DA, per month (₹)" value={sal} set={setSal} />
      <Field label="Completed years" value={y} set={setY} />
      <Field label="Extra months" value={mo} set={setMo} hint="More than 6 extra months counts as a full year." />
      <Out rows={[["Estimated gratuity", inr(g)]]}
        note="Standard formula: salary × 15/26 × years, capped at ₹20 lakh. Eligibility (usually 5 years) and recent labour-code changes can differ. Check your contract." />
    </>
  );
}

function Leave() {
  const [sal, setSal] = useState("");
  const [d, setD] = useState("");
  const v = (num(sal) / 30) * num(d);
  return (
    <>
      <Field label="Monthly basic + DA (₹)" value={sal} set={setSal} />
      <Field label="Leave days to encash" value={d} set={setD} />
      <Out rows={[["Per day", inr(num(sal) / 30)], ["Estimated payout", inr(v)]]} note="Uses basic ÷ 30 per day. Many employers use ÷ 26 or ÷ 30 of a different base. Your leave policy decides." />
    </>
  );
}

function Hike() {
  const [o, setO] = useState("");
  const [n, setN] = useState("");
  const [p, setP] = useState("");
  const oo = num(o), nn = num(n), pp = num(p);
  return (
    <>
      <Field label="Current pay (₹)" value={o} set={setO} />
      <Field label="New pay (₹), to get the % hike" value={n} set={setN} />
      <Field label="…or hike %, to get the new pay" value={p} set={setP} />
      <Out rows={[["Hike", Number.isFinite(oo) && Number.isFinite(nn) ? (((nn - oo) / oo) * 100).toFixed(1) + "%" : "–"], ["New pay at that %", Number.isFinite(oo) && Number.isFinite(pp) ? inr(oo * (1 + pp / 100)) : "–"]]} />
    </>
  );
}

function Hra() {
  const [basic, setBasic] = useState("");
  const [hra, setHra] = useState("");
  const [rent, setRent] = useState("");
  const [metro, setMetro] = useState(true);
  const b = num(basic), h = num(hra), r = num(rent);
  const parts = [h, r - 0.1 * b, (metro ? 0.5 : 0.4) * b];
  const ex = Math.max(0, Math.min(...parts));
  return (
    <>
      <Field label="Basic + DA, per month (₹)" value={basic} set={setBasic} />
      <Field label="HRA received, per month (₹)" value={hra} set={setHra} />
      <Field label="Rent paid, per month (₹)" value={rent} set={setRent} />
      <label className="fld chk"><input type="checkbox" checked={metro} onChange={(e) => setMetro(e.target.checked)} /> Delhi, Mumbai, Kolkata or Chennai</label>
      <Out rows={[["Exempt per month", Number.isFinite(ex) ? inr(ex) : "–"], ["Exempt per year", Number.isFinite(ex) ? inr(ex * 12) : "–"]]}
        note="Least of: HRA received, rent minus 10% of basic, and 50% (metro) or 40% of basic. This is the old tax regime rule. The new regime has no HRA exemption." />
    </>
  );
}

export const TOOLS: { id: string; name: string; blurb: string; C: () => ReactNode }[] = [
  { id: "pay", name: "Monthly pay to LPA", blurb: "Turn your monthly pay floor into a yearly figure.", C: PayConverter },
  { id: "experience", name: "Experience calculator", blurb: "Months and years between two dates.", C: Experience },
  { id: "notice", name: "Notice period", blurb: "Your last working day, and a rough buy-out.", C: Notice },
  { id: "gratuity", name: "Gratuity", blurb: "Estimate with the standard formula.", C: Gratuity },
  { id: "leave", name: "Leave encashment", blurb: "What your unused leave may pay out.", C: Leave },
  { id: "hike", name: "Hike", blurb: "Percentage hike, or the pay at a given hike.", C: Hike },
  { id: "hra", name: "HRA exemption", blurb: "The old-regime exemption, month and year.", C: Hra },
];

export default function Tools() {
  const [open, setOpen] = useState(TOOLS[0].id);
  const cur = TOOLS.find((t) => t.id === open)!;
  return (
    <div className="tools">
      <div className="tool-tabs" role="tablist" aria-label="Calculators">
        {TOOLS.map((t) => (
          <button key={t.id} role="tab" aria-selected={t.id === open} className={t.id === open ? "on" : ""} onClick={() => setOpen(t.id)}>{t.name}</button>
        ))}
      </div>
      <div className="card tool-body" role="tabpanel">
        <h3 style={{ marginTop: 0 }}>{cur.name}</h3>
        <p className="muted small" style={{ marginTop: 0 }}>{cur.blurb}</p>
        <cur.C key={cur.id} />
      </div>
    </div>
  );
}
