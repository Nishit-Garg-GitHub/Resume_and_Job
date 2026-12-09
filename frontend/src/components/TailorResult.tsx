import { useEffect, useId, useMemo, useState } from "react";
import { api, type BulletDecision, type TailorOut } from "../api";

function pdfUrl(b64: string) {
  const bin = atob(b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return URL.createObjectURL(new Blob([bytes], { type: "application/pdf" }));
}

/** The tailored resume as an ATS reads it back from the PDF: headings, entries, bullets. */
export function Preview({ text }: { text: string }) {
  const lines = text.split("\n").filter((l) => l.trim());
  const out: { kind: "name" | "contact" | "h" | "b" | "p"; text: string }[] = [];
  const heading = (t: string) => /^[A-Z][A-Z &/]{2,}$/.test(t);
  lines.forEach((l, i) => {
    const t = l.trim();
    if (i === 0) out.push({ kind: "name", text: t });
    else if (!out.some((x) => x.kind === "h") && !heading(t)) out.push({ kind: "contact", text: t });
    else if (heading(t)) out.push({ kind: "h", text: t });
    else if (t.startsWith("•")) out.push({ kind: "b", text: t.slice(1).trim() });
    else if (out.length && out[out.length - 1].kind === "b" && /^[a-z0-9(]/.test(t)) out[out.length - 1].text += " " + t; // wrapped bullet line
    else out.push({ kind: "p", text: t });
  });
  return (
    <div className="resume-preview">
      {out.map((x, i) =>
        x.kind === "name" ? <h2 key={i}>{x.text}</h2>
        : x.kind === "contact" ? <p key={i} className="rp-contact">{x.text}</p>
        : x.kind === "h" ? <h4 key={i}>{x.text}</h4>
        : x.kind === "b" ? <p key={i} className="rp-b">{x.text}</p>
        : <p key={i}>{x.text}</p>,
      )}
    </div>
  );
}

/** Keywords, skills, projects and bullets: what tailoring changed, in the job's own words. Nothing here was added to the resume. */
function Changes({ out }: { out: TailorOut }) {
  const kw = out.keywords.filter((k) => !k.soft);
  const has = kw.filter((k) => k.status === "present" || k.status === "confirmed");
  const renamed = kw.filter((k) => k.status === "renamed");
  const implied = kw.filter((k) => k.status === "implied");
  const missing = kw.filter((k) => k.status === "missing");
  const front = [...has, ...renamed, ...implied].sort((a, b) => b.weight - a.weight).map((k) => k.keyword);
  const kept = out.projects.filter((p) => p.kept), left = out.projects.filter((p) => !p.kept);
  const fitDrops = out.dropped.filter((d) => d.startsWith("Bullet"));
  // keywords grouped by skill cluster (skill knowledge graph), biggest share of the posting's weight first
  const byDomain = new Map<string, typeof kw>();
  kw.forEach((k) => { const d = k.cluster?.domain ?? "Other"; byDomain.set(d, [...(byDomain.get(d) ?? []), k]); });
  const sum = (ks: typeof kw) => ks.reduce((a, k) => a + k.weight, 0);
  const groups = [...byDomain.entries()].sort((a, b) => (a[0] === "Other" ? 1 : b[0] === "Other" ? -1 : sum(b[1]) - sum(a[1])));
  return (
    <div className="tchanges">
      <div>
        <h5>Keywords from {out.job ? "this posting" : "these postings"}: {has.length + renamed.length + implied.length} of {kw.length} now in your resume</h5>
        {groups.map(([domain, ks]) => (
          <div key={domain} className="kgroup">
            <span className="kg-label">{domain}</span>
            <div className="chips">
              {ks.map((k) =>
                k.status === "missing" ? (
                  <span key={k.keyword} className="chip miss" title={k.related.length ? `Not in your resume, so not added. Related skills you do show (not the same skill): ${k.related.map((r) => r.skill).join(", ")}` : "Not in your resume, so not added"}>
                    {k.keyword}{k.required ? " · required" : ""}{k.related.length > 0 && <span className="rel"> · you have {k.related.map((r) => r.skill).join(", ")}</span>}
                  </span>
                ) : k.status === "renamed" ? <span key={k.keyword} className="chip ok" title="Same skill, in the posting's spelling">{k.evidence} → {k.keyword}</span>
                : k.status === "implied" ? <span key={k.keyword} className="chip ok" title={`Implied by ${k.evidence}`}>{k.keyword} (from {k.evidence})</span>
                : <span key={k.keyword} className="chip ok" title={`Your resume: “${k.evidence}”`}>{k.keyword}</span>,
              )}
            </div>
          </div>
        ))}
        {missing.length > 0 && (
          <p className="muted small" style={{ margin: "6px 0 0" }}>
            Dashed = not in your resume, so not added. If you have one, add it to your resume and tailor again.
            {missing.some((k) => k.related.length) && <> "You have …" names a related skill you do show; it is not the same skill.</>}
          </p>
        )}
      </div>
      {out.summary_note && <div><h5>Summary</h5>{out.summary_note[0].toUpperCase() + out.summary_note.slice(1)}.</div>}
      {front.length > 0 && <div><h5>Skills</h5>Moved to the front, in the posting's spelling: {front.slice(0, 10).join(", ")}.</div>}
      {out.projects.length > 0 && (
        <div>
          <h5>Projects</h5>
          {kept.length > 0 && <>Kept, most relevant first: {kept.map((p, i) => <span key={p.title}>{i ? "; " : ""}<b>{p.title}</b>{p.matches.length ? ` (shows ${p.matches.join(", ")})` : ""}</span>)}.</>}
          {left.length > 0 && <> Left out to fit one page (least relevant): {left.map((p) => p.title).join(", ")}.</>}
        </div>
      )}
      {fitDrops.length > 0 && (
        <details>
          <summary><b>Left out to fit one page: {fitDrops.length}</b> (least relevant to this job; listed in the match report)</summary>
          {fitDrops.map((d) => <p key={d} className="small">{d}</p>)}
        </details>
      )}
      {out.changes.length > 0 && (
        <details>
          <summary><b>{out.changes.length} bullet{out.changes.length === 1 ? "" : "s"} reworded</b> (same facts and numbers, the posting's wording)</summary>
          {out.changes.map((c, i) => <p key={i}><span className="before">{c.before}</span><br />{c.after}</p>)}
        </details>
      )}
    </div>
  );
}

const TABS = ["Overview", "Experience Changes", "Project Changes", "Skills and Requirements", "Resume Preview", "Match Report"] as const;
type Tab = typeof TABS[number];

function Difference({ original, changed }: { original: string; changed: string }) {
  const a = original.split(/(\s+)/), b = changed.split(/(\s+)/);
  let start = 0, tail = 0;
  while (start < a.length && a[start] === b[start]) start++;
  while (tail < Math.min(a.length, b.length) - start && a[a.length - tail - 1] === b[b.length - tail - 1]) tail++;
  return <>{b.slice(0, start).join("")}<mark>{b.slice(start, b.length - tail).join("")}</mark>{b.slice(b.length - tail).join("")}</>;
}

export function TailoredCard({ out, onPicks, onTarget, onReviewed, busy }: {
  out: TailorOut; onPicks?: () => void; onTarget?: (target: TailorOut["targets"][number]) => void; onReviewed?: (out: TailorOut) => void; busy?: boolean;
}) {
  const [tab, setTab] = useState<Tab>("Overview");
  const [editing, setEditing] = useState<string | null>(null);
  const [draftText, setDraftText] = useState("");
  const [reviewing, setReviewing] = useState(false);
  const [reviewError, setReviewError] = useState<string | null>(null);
  const id = useId();
  const urls = useMemo(() => ({ resume: pdfUrl(out.files.resume.pdf_base64), report: pdfUrl(out.files.report.pdf_base64) }), [out.files]);
  useEffect(() => () => { URL.revokeObjectURL(urls.resume); URL.revokeObjectURL(urls.report); }, [urls]);

  const decisions = out.decisions;
  const general = out.mode === "general";
  const alternatives = out.targets.filter((target) => target.id !== out.job?.id);
  const requirements = new Map(out.requirements.map((req) => [req.id, req]));
  const mandatory = out.requirements.filter((req) => req.priority === "mandatory");
  const preferred = out.requirements.filter((req) => req.priority === "preferred");
  const met = (req: typeof mandatory[number]) => req.status === "met" || req.status === "demonstrated";
  const passed = mandatory.filter(met).length;
  const summaries = (section: "experience" | "projects") => {
    const items = decisions.filter((d) => d.section === section);
    return items.filter((d) => d.change_type === "substantive_rewrite").length + " of " + items.length + " substantively rewritten";
  };

  async function review(row: BulletDecision, action: "accept" | "restore" | "edit" | "regenerate") {
    if (!out.draft || !onReviewed || reviewing) return;
    setReviewError(null); setReviewing(true);
    try {
      onReviewed(await api.reviewTailor(out.draft, row.bullet_id, action, action === "edit" ? draftText : ""));
      setEditing(null);
    } catch (reason) { setReviewError((reason as Error).message); }
    finally { setReviewing(false); }
  }

  async function downloadOriginal() {
    setReviewError(null);
    try {
      const url = URL.createObjectURL(await api.originalResume());
      const link = document.createElement("a");
      link.href = url; link.download = out.source.name; link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (reason) { setReviewError((reason as Error).message); }
  }

  function renderDecisions(section: "experience" | "projects") {
    const rows = decisions.filter((row) => row.section === section);
    return rows.length ? rows.map((row) => <article className="tailoring-bullet" key={row.bullet_id}>
      <header><b>{row.entry || row.section}</b><span className="chip">{row.change_type.replaceAll("_", " ")}</span></header>
      <dl>
        <dt>Original evidence</dt><dd>{row.original_text}</dd>
        {row.change_type !== "retained" && <><dt>Revised bullet</dt><dd><Difference original={row.original_text} changed={row.rewritten_text} /></dd></>}
        <dt>Reason</dt><dd>{row.change_reason}</dd>
        <dt>Validation</dt><dd>{row.validation_status.replaceAll("_", " ")} · {row.processing_mode}</dd>
        {row.rejected_rewrite && <><dt>Rejected proposal</dt><dd>{row.rejected_rewrite}</dd></>}
        {row.matched_requirement_ids.length > 0 && <><dt>Mapped responsibilities and qualifications</dt><dd><ul>{row.matched_requirement_ids.map((req) => <li key={req}>{requirements.get(req)?.evidence}</li>)}</ul></dd></>}
      </dl>
      {out.draft && onReviewed && <div className="inline">
        {row.change_type !== "retained" && <>
          <button type="button" className="btn" disabled={reviewing || busy} onClick={() => void review(row, "accept")}>Accept</button>
          <button type="button" className="btn" disabled={reviewing || busy} onClick={() => void review(row, "restore")}>Reject and restore original</button>
        </>}
        <button type="button" className="btn" disabled={reviewing || busy} onClick={() => { setEditing(row.bullet_id); setDraftText(row.rewritten_text); setReviewError(null); }}>Edit bullet</button>
        {!general && <button type="button" className="btn" disabled={reviewing || busy} onClick={() => void review(row, "regenerate")}>Regenerate</button>}
      </div>}
      {editing === row.bullet_id && <label className="tailoring-label">Revised bullet
        <textarea rows={3} maxLength={1500} value={draftText} onChange={(event) => setDraftText(event.target.value)} />
        <span className="inline"><button type="button" className="btn pri" disabled={reviewing || !draftText.trim()} onClick={() => void review(row, "edit")}>Validate and apply</button>
          <button type="button" className="btn" disabled={reviewing} onClick={() => setEditing(null)}>Cancel edit</button></span>
      </label>}
    </article>) : <p className="muted">No {section} bullets were found in this resume.</p>;
  }

  function requirementList(label: string, items: TailorOut["requirements"]) {
    return items.length ? <details open={label === "Mandatory qualifications"}><summary><b>{label}</b> · {items.length}</summary>
      <ul className="tailoring-requirements">{items.map((req) => <li key={req.id}><span className="chip">{req.status.replaceAll("_", " ")}</span>
        <b>{req.evidence}</b>{req.reason && <p className="small muted">{req.reason}</p>}</li>)}</ul>
    </details> : null;
  }

  return <div className="tcard">
    <div>
      <b>{out.candidate} · {out.job ? out.job.title + (out.job.company ? " at " + out.job.company : "") : "General resume optimization"}</b>
      {out.job?.url && <p className="small muted">Source <a href={out.job.url} target="_blank" rel="noopener noreferrer">employer posting</a> · {out.job.source}</p>}
      {out.listing_warning && <p className="small bad">Listing set aside in recommendations. {out.listing_warning}</p>}
      <p className="small muted">{out.source.name} · {out.pages} PDF page{out.pages === 1 ? "" : "s"} · {general ? "General optimization" : "Job-specific tailoring"}</p>
    </div>
    <div className="tailoring-tabs" role="tablist" aria-label="Optimization report">{TABS.map((name, i) =>
      <button key={name} role="tab" id={id + "-tab-" + i} aria-selected={tab === name} aria-controls={id + "-panel"} type="button" onClick={() => setTab(name)}>{name}</button>)}</div>
    <section id={id + "-panel"} role="tabpanel" aria-labelledby={id + "-tab-" + TABS.indexOf(tab)} className="tailoring-panel">
      {tab === "Overview" && <>
        {out.headline && <p><b>{out.headline}</b></p>}
        {out.summary && <p>{out.summary}</p>}
        <dl className="tailoring-metrics">
          <dt>Original resume version</dt><dd>{out.resume_version}</dd>
          <dt>Experience</dt><dd>{summaries("experience")}</dd>
          <dt>Projects</dt><dd>{summaries("projects")}</dd>
          <dt>Retained originals</dt><dd>{decisions.filter((row) => row.change_type === "retained").length}</dd>
          <dt>Writing provider</dt><dd>{out.execution.provider_used === "offline" ? "Offline evidence-based editing" : out.execution.provider_used + " · " + out.execution.model}</dd>
          {!general && <><dt>Mandatory qualifications evidenced</dt><dd>{passed} of {mandatory.length}</dd>
            <dt>Exact keyword coverage</dt><dd>{out.scores.before_exact.toFixed(0)}% → {out.scores.after_exact.toFixed(0)}%</dd></>}
        </dl>
        {out.execution.fallback_reason && <p className="small muted">{out.execution.fallback_reason}. {out.execution.provider_used === "offline" && "No AI rewrite was accepted. You can retry generation."}</p>}
        {out.diagnostics && <details><summary>{out.diagnostics.suitable} suitable roles out of {out.diagnostics.checked} checked</summary>
          <p className="small">{out.diagnostics.unavailable} unavailable · {out.diagnostics.missing_description} missing descriptions · {out.diagnostics.eligibility_conflicts} conflicts · {out.diagnostics.eligibility_unconfirmed} unconfirmed qualifications · {out.diagnostics.insufficient_overlap} low overlap</p>
        </details>}
        {alternatives.length > 0 && onTarget && <ul className="targets">{alternatives.map((target) => <li key={target.id}>
          <button type="button" className="btn" disabled={busy} onClick={() => onTarget(target)}>Tailor for {target.title} at {target.company}</button>
        </li>)}</ul>}
      </>}
      {tab === "Experience Changes" && renderDecisions("experience")}
      {tab === "Project Changes" && renderDecisions("projects")}
      {tab === "Skills and Requirements" && (general ? <p>Choose a target job to evaluate its requirements and keyword coverage.</p> : <>
        {requirementList("Mandatory qualifications", mandatory)}
        {requirementList("Preferred qualifications", preferred)}
        {requirementList("Responsibilities and other details", out.requirements.filter((req) => !["mandatory", "preferred"].includes(req.priority)))}
        <Changes out={out} />
      </>)}
      {tab === "Resume Preview" && <Preview text={out.tailored_text} />}
      {tab === "Match Report" && <>
        <p className="small muted">Keyword coverage describes overlap with the job text. It does not predict ATS decisions or hiring outcomes.</p>
        <p className="small">Provider configured: {out.execution.configured_provider} · {out.execution.generation_batches} rewrite batches · {out.execution.validation_rejections} rejected proposals · {out.execution.refinement_attempts} refinements · {(out.execution.elapsed_ms / 1000).toFixed(1)} s</p>
        <ul className="small">{out.ats_check.map((check) => <li className={check.ok ? "ok" : "bad"} key={check.text}>{check.text}</li>)}</ul>
        {out.dropped.length > 0 && <ul>{out.dropped.map((drop) => <li key={drop}>{drop}</li>)}</ul>}
      </>}
    </section>
    {reviewing && <p className="small" role="status">Validating and rebuilding the PDFs…</p>}
    {reviewError && <p className="small bad" role="alert">{reviewError}</p>}
    <div className="inline">
      <a className="btn pri" href={urls.resume} download={out.files.resume.name}>Download PDF</a>
      <a className="btn" href={urls.report} download={out.files.report.name}>Match report</a>
      {out.original_pdf_available && <button type="button" className="btn" onClick={() => void downloadOriginal()}>Download original PDF</button>}
      {onPicks && <button type="button" className="btn" disabled={busy} onClick={onPicks}>Show my picks</button>}
    </div>
  </div>;
}
