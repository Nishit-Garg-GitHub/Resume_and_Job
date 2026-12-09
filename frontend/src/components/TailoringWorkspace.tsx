import { useEffect, useRef } from "react";
import type { Pick } from "../types";

export type TailorMode = "general" | "recommended" | "text" | "url" | "document" | "automatic";
export type TailorInput = {
  mode: TailorMode;
  jobId?: number;
  jobLabel?: string;
  description: string;
  url: string;
  document?: File;
  pages: number;
};

export const emptyInput = (mode: TailorMode = "general"): TailorInput => ({ mode, description: "", url: "", pages: 1 });

const MODES: [TailorMode, string][] = [
  ["general", "General resume optimization"],
  ["recommended", "Select a job from your picks"],
  ["text", "Paste job description"],
  ["url", "Use a job URL"],
  ["document", "Upload job description"],
  ["automatic", "Find one verified match automatically"],
];

export function TailoringWorkspace({ draft, onChange, resumeName, loading, error, jobs, onResume, onGenerate, onClose, onCancel }: {
  draft: TailorInput;
  onChange: (draft: TailorInput) => void;
  resumeName: string | null;
  loading: string | null;
  error: string | null;
  jobs: Pick[];
  onResume: (f: File) => void;
  onGenerate: () => void;
  onClose: () => void;
  onCancel: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const resume = useRef<HTMLInputElement>(null);
  const jd = useRef<HTMLInputElement>(null);
  useEffect(() => {
    const node = dialog.current;
    node?.showModal();
    return () => { if (node?.open) node.close(); };
  }, []);

  const title = draft.mode === "recommended" ? draft.jobLabel
    : draft.mode === "document" ? draft.document?.name
    : draft.mode === "text" ? draft.description.trim().split("\n")[0].slice(0, 95)
    : draft.mode === "url" ? draft.url.trim() : MODES.find(([mode]) => mode === draft.mode)?.[1];
  const targetMissing = (draft.mode === "recommended" && !draft.jobId) ||
    (draft.mode === "text" && draft.description.trim().length < 80) ||
    (draft.mode === "url" && !/^https?:\/\/\S+$/i.test(draft.url.trim())) ||
    (draft.mode === "document" && !draft.document);
  const missing = [!resumeName && "Upload an original resume.", targetMissing && "Add the selected job description source."].filter(Boolean);
  return (
    <dialog className="tailoring-dialog" ref={dialog} aria-labelledby="tailoring-title"
      onCancel={(event) => { event.preventDefault(); if (loading) onCancel(); else onClose(); }}>
      <form onSubmit={(event) => { event.preventDefault(); if (!missing.length && !loading) onGenerate(); }}>
        <header><h2 id="tailoring-title">Resume tailoring</h2><button type="button" className="ibtn" onClick={loading ? onCancel : onClose} aria-label={loading ? "Cancel generation" : "Close workspace"}>×</button></header>
        <fieldset disabled={!!loading}>
          <div className="tailoring-field">
            <b>Original resume</b>
            <span className="tailoring-filename">{resumeName || "No resume selected"}</span>
            <button type="button" className="btn" onClick={() => resume.current?.click()}>{resumeName ? "Replace resume" : "Upload resume"}</button>
            <input ref={resume} type="file" accept=".pdf,.txt,application/pdf,text/plain" hidden aria-label="Workspace resume file"
              onChange={(event) => { const f = event.target.files?.[0]; event.target.value = ""; if (f) onResume(f); }} />
          </div>
          <label className="tailoring-label">Optimization mode
            <select value={draft.mode} onChange={(event) => onChange({ ...draft, mode: event.target.value as TailorMode })}>
              {MODES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select>
          </label>
          {draft.mode === "recommended" && <label className="tailoring-label">Target job
            <select value={draft.jobId || ""} onChange={(event) => {
              const job = jobs.find((p) => p.id === Number(event.target.value));
              onChange({ ...draft, jobId: job?.id, jobLabel: job ? job.title + " at " + job.company : undefined });
            }}>
              <option value="">Choose a job</option>
              {draft.jobId && !jobs.some((job) => job.id === draft.jobId) && <option value={draft.jobId}>{draft.jobLabel}</option>}
              {jobs.map((job) => <option value={job.id} key={job.id}>{job.title} at {job.company}{job.set_aside ? " (set aside)" : ""}</option>)}
            </select>
          </label>}
          {draft.mode === "text" && <label className="tailoring-label">Job description
            <textarea rows={8} maxLength={100000} value={draft.description} placeholder="Paste the complete job description"
              onChange={(event) => onChange({ ...draft, description: event.target.value })} />
          </label>}
          {draft.mode === "url" && <label className="tailoring-label">Employer posting URL
            <input type="url" maxLength={2000} value={draft.url} onChange={(event) => onChange({ ...draft, url: event.target.value })} placeholder="https://…" />
          </label>}
          {draft.mode === "document" && <div className="tailoring-field"><b>Job description</b>
            <span className="tailoring-filename">{draft.document?.name || "PDF, DOCX or TXT"}</span>
            <button type="button" className="btn" onClick={() => jd.current?.click()}>{draft.document ? "Replace job description" : "Choose job description file"}</button>
            <input ref={jd} type="file" accept=".pdf,.docx,.txt" aria-label="Job description file" hidden onChange={(event) => {
              const document = event.target.files?.[0];
              event.target.value = "";
              if (document) onChange({ ...draft, document });
            }} />
          </div>}
          <label className="tailoring-label">Preferred PDF length
            <select value={draft.pages} onChange={(event) => onChange({ ...draft, pages: Number(event.target.value) })}>
              <option value={1}>One page when content fits</option>
              <option value={2}>Two pages when needed</option>
            </select>
          </label>
        </fieldset>
        <div className="tailoring-selection small">
          <div><b>Resume</b> {resumeName || "Required"}</div>
          <div><b>Target</b> {title || "Required"}</div>
          <div><b>Source</b> {MODES.find(([mode]) => mode === draft.mode)?.[1]}</div>
          {draft.mode !== "general" && <p className="muted">When AI is configured, the writer receives original bullet text and relevant job duties for drafting and factual review.</p>}
          {draft.mode === "automatic" && <p className="muted">If no verified match qualifies, you’ll get general optimization and a reason breakdown.</p>}
        </div>
        {missing.length > 0 && <p className="small muted">{missing.join(" ")}</p>}
        {error && <p className="small bad" role="alert">{error}</p>}
        {loading && <p className="small" role="status">{loading}</p>}
        <div className="inline">
          <button type="submit" className="btn pri" disabled={missing.length > 0 || !!loading}>{error ? "Retry generation" : "Generate resume"}</button>
          <button type="button" className="btn" onClick={loading ? onCancel : onClose}>{loading ? "Cancel request" : "Close"}</button>
          <button type="button" className="btn" disabled={!!loading} onClick={() => onChange(emptyInput())}>Start new</button>
        </div>
      </form>
    </dialog>
  );
}
