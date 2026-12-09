import { useEffect, useMemo, useState } from "react";
import type { TailorOut } from "../api";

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

/** The tailoring result as a chat card: scores, the resume itself, downloads, and (optionally) a picks button. */
export function TailoredCard({ out, onPicks, onTarget, busy }: { out: TailorOut; onPicks?: () => void; onTarget?: (target: TailorOut["targets"][number]) => void; busy?: boolean }) {
  const [full, setFull] = useState(false);
  const urls = useMemo(() => ({ resume: pdfUrl(out.files.resume.pdf_base64), report: pdfUrl(out.files.report.pdf_base64) }), [out]);
  useEffect(() => () => { URL.revokeObjectURL(urls.resume); URL.revokeObjectURL(urls.report); }, [urls]);
  const fails = out.ats_check.filter((c) => !c.ok);
  const kept = out.ats_check.filter((c) => c.ok && /links from your PDF|dates kept|^\d+ page/.test(c.text)).map((c) => c.text.replace(/ \(target \d+\)/, ""));
  const general = out.mode === "general";
  const diagnostic = out.diagnostics;
  const alternatives = out.targets.filter((target) => target.id !== out.job?.id);
  return (
    <div className="tcard">
      <div>
        <b>{out.candidate}: {out.job ? <>tailored for {out.job.title}{out.job.company ? ` at ${out.job.company}` : ""}</> : "general resume optimization"}</b>
        {out.job?.url && <p className="small muted">From <a href={out.job.url} target="_blank" rel="noopener noreferrer">the posting</a>{out.job.location ? ` · ${out.job.location}` : ""} · read via {out.job.source}</p>}
        <p className="small muted">
          {!general && <>Job keywords in exact wording {out.scores.before_exact.toFixed(0)}% → {out.scores.after_exact.toFixed(0)}% · </>}
          ATS read-back <b className={fails.length ? "bad" : "ok"}>{fails.length ? `${fails.length} to fix` : "passed"}</b>
          {kept.length > 0 && <> · {kept.join(" · ")}</>}

        </p>
        {fails.length > 0 && <ul className="ats-fails small bad">{fails.map((c) => <li key={c.text}>{c.text}</li>)}</ul>}
        {general && <p className="small muted">General ATS formatting and readability review. Choose a job or add its description for a job-specific match report.</p>}
        {diagnostic && <details className="small">
          <summary>{diagnostic.suitable ? `${diagnostic.suitable} suitable jobs of ${diagnostic.checked} checked` : `No suitable job found across ${diagnostic.checked} listings`}</summary>
          <ul>
            <li>{diagnostic.unavailable} closed, stale or unverified</li>
            <li>{diagnostic.missing_description} without a readable employer description</li>
            <li>{diagnostic.eligibility_conflicts} with eligibility, safety or preference conflicts</li>
            <li>{diagnostic.eligibility_unconfirmed} with requirements still to confirm</li>
            <li>{diagnostic.insufficient_overlap} with insufficient resume overlap</li>
          </ul>
        </details>}
        {alternatives.length > 0 && onTarget && (
          <ul className="small targets">
            {alternatives.map((target) => <li key={target.id}><button type="button" className="btn" disabled={busy} onClick={() => onTarget(target)}>
              Tailor for {target.title} at {target.company}
            </button></li>)}
          </ul>
        )}
      </div>
      {!general && <Changes out={out} />}
      <div className={`tprev${full ? " full" : ""}`}><Preview text={out.tailored_text} /></div>
      <div className="inline">
        <a className="btn pri" href={urls.resume} download={out.files.resume.name}>Download PDF</a>
        <a className="btn" href={urls.report} download={out.files.report.name}>Match report</a>
        <button type="button" className="btn" onClick={() => setFull(!full)}>{full ? "Show less" : "Show full resume"}</button>
        {onPicks && <button type="button" className="btn" disabled={busy} onClick={onPicks}>Show my picks</button>}
      </div>
    </div>
  );
}
