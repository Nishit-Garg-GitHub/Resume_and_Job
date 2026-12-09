import { useState } from "react";
import { api } from "../api";
import type { Pick } from "../types";
import { LabelChip, Logo, ageText, safeUrl, where } from "./bits";

const ICON = { meets: ["✓", "ok", "Meets"], fails: ["✕", "bad", "Doesn't meet"], unknown: ["?", "mid", "Not settled"] } as const;

export default function JobPane({ pick: p, onBack, pos, total, onStep }: { pick: Pick; onBack: () => void; pos: number; total: number; onStep: (d: -1 | 1) => void }) {
  const apply = safeUrl(p.listings.find((l) => l.url)?.url);
  const [stage, setStage] = useState<string | null>(p.outcome);
  const [saving, setSaving] = useState(false);
  const track = async (st: string) => { setSaving(true); try { await api.outcome(p.id, st); setStage(st); } finally { setSaving(false); } };
  const pot = p.potential;
  return (
    <article className="job">
      <div className="crumbs">
        <button className="ibtn" onClick={onBack} aria-label="Back to your picks">‹</button>
        <span className="muted">Your picks</span><span className="muted">/</span><b>{p.company}</b>
        <span className="grow" />
        <span className="muted small">{pos} of {total}</span>
        <button className="ibtn" onClick={() => onStep(-1)} disabled={pos <= 1} aria-label="Previous job">‹</button>
        <button className="ibtn" onClick={() => onStep(1)} disabled={pos >= total} aria-label="Next job">›</button>
      </div>
      <header>
        <div className="head-row">
          <Logo name={p.company} size={36} />
          <div className="co"><b>{p.company}</b><span className="muted small">{where(p)}</span></div>
          <span className="grow" />
          <LabelChip pick={p} />
          {apply ? <a className="btn dark" href={apply} target="_blank" rel="noopener noreferrer">Open listing</a> : <a className="btn dark" href={`#tailor-${p.id}`}>Tailor resume</a>}
        </div>
        <h2>{p.title}</h2>
        <div className="facts">
          <div><span>Pay</span><b>{p.pay_text ?? "Not listed"}</b></div>
          <div><span>Work</span><b>{p.work_mode === "unknown" ? "Not stated" : p.work_mode === "onsite" ? "On-site" : p.work_mode[0].toUpperCase() + p.work_mode.slice(1)}</b></div>
          <div><span>Type</span><b>{p.job_type === "internship" ? "Internship" : p.job_type === "full_time" ? "Full-time" : "Not stated"}</b></div>
          <div><span>Posted</span><b className={p.aging ? "mid" : ""}>{ageText(p.age_days).replace("posted ", "")}</b></div>
        </div>
      </header>

      {p.set_aside && (
        <div className="flag">
          Set aside: {p.set_aside_text}.
          {p.set_aside === "pay_to_work" && p.red_flag_quote && <> The posting says: “{p.red_flag_quote}”</>}
          {p.set_aside === "stale" && p.posted && <> Posted {p.posted}.</>}
        </div>
      )}
      {p.warnings.map((w) => (
        <div key={w.kind} className="flag amb">{w.text}</div>
      ))}

      <div className="take"><span>Verified take</span><p>{p.summary}</p></div>

      {pot && (
        <section className="potential">
          <h3>Hiring potential</h3>
          {pot.score == null ? <p className="muted">{pot.note}</p> : (
            <>
              <div className="pot-head">
                <b className={`pot-big ${pot.score >= 70 ? "hi" : pot.score >= 50 ? "mid" : "lo"}`}>{pot.score}<small>/100</small></b>
                <p className="small muted">How likely this application is to reach an interview, from what can be checked. {pot.note} Confidence: {pot.confidence}.</p>
              </div>
              <ul className="factors">
                {pot.factors.map((f) => (
                  <li key={f.key} className={f.value == null ? "unk" : ""}>
                    <span className="fl">{f.label} <span className="muted">{Math.round(f.weight * 100)}%</span></span>
                    <span className="bar" aria-hidden="true"><i style={{ width: `${Math.round((f.value ?? 0) * 100)}%` }} /></span>
                    <span className="fv">{f.value == null ? "unknown" : Math.round(f.value * 100)}</span>
                    <span className="fw small">{f.why}</span>
                  </li>
                ))}
              </ul>
            </>
          )}
          <div className="track">
            <span className="small muted">Track this application{stage ? `: ${stage}` : ""}. Outcomes are what the score learns from later.</span>
            <div className="seg" role="group" aria-label="Application outcome">
              {["applied", "interview", "offer", "rejected"].map((st) => (
                <button key={st} aria-pressed={stage === st} disabled={saving} onClick={() => track(st)}>{st[0].toUpperCase() + st.slice(1)}</button>
              ))}
            </div>
          </div>
        </section>
      )}

      {p.verdicts.length > 0 && (
        <section>
          <h3>What it asks, and how you match</h3>
          {p.verdicts.map((v) => {
            const [ic, cl, al] = ICON[v.verdict];
            return (
              <div key={v.id} className="req">
                <span className={`ic ${cl}`} aria-label={al}>{ic}</span>
                <div>
                  <b>{v.label}</b> <span className="kind">{v.hard ? "requirement" : "skill"}</span>
                  <div>{v.why}</div>
                  <q>{v.quote}</q>
                </div>
              </div>
            );
          })}
        </section>
      )}

      {p.skills.length > 0 && (
        <section>
          <h3>Skills the posting names</h3>
          <div className="chips">
            {p.matched_skills.map((s) => <span key={s} className="chip blue">✓ {s}</span>)}
            {p.missing_skills.map((s) => <span key={s} className="chip">{s}</span>)}
          </div>
        </section>
      )}

      <section>
        <h3>Pipeline trace</h3>
        <dl className="trace">
          <dt>Canonical key</dt><dd><code>{p.key}</code></dd>
          <dt>Listings</dt><dd>{p.listings.map((l) => `${l.source}:${l.source_id}`).join(", ")}</dd>
          <dt>Source check</dt><dd>{p.check_note}</dd>
          {p.listings.some((l) => l.source === "github_india") && (
            <><dt>Job data</dt><dd>From the <a href="https://github.com/sidtiwari98/india-tech-jobs" target="_blank" rel="noopener noreferrer">india-tech-jobs</a> list on GitHub (ASAI, CC BY 4.0). The post belongs to its employer.</dd></>
          )}
          <dt>Pay read from</dt><dd>{p.pay_quote ? `“${p.pay_quote}”` : "not stated"}</dd>
          <dt>Requirements read by</dt><dd>{p.extracted_by ?? "not yet read"}</dd>
        </dl>
      </section>

      <div className="inline">
        <a className="btn dark" href={`#tailor-${p.id}`}>Tailor my resume for this job</a>
      </div>
    </article>
  );
}
