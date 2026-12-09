import { useEffect, useRef, useState } from "react";
import { activateProfile, api, type Focus, type TailorOut } from "../api";
import type { Inbox, Me, Pick } from "../types";
import { Composer, Menu } from "./Composer";
import Funnel from "./Funnel";
import { TailoredCard } from "./TailorResult";
import { emptyInput, TailoringWorkspace, type TailorInput } from "./TailoringWorkspace";
import { Logo, PotentialBadge, where } from "./bits";

type Message = { role: "u" | "a"; text: string; picks?: number[]; suggestions?: string[]; tailored?: TailorOut };
const START = ["Find AI/ML internships in Bengaluru.", "Find remote backend development jobs.", "Why were some jobs set aside?"];
const Icon = ({ d }: { d: string }) => <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={d} /></svg>;

export default function MasterChat({ inbox, me, tailorJob, onTailorJobDone, onFocus, onOpen, onShowAside, onChanged }: {
  inbox: Inbox | null; me: Me | null; tailorJob: number | null; onTailorJobDone: () => void; onFocus: (f: Focus | null) => void;
  onOpen: (id: number) => void; onShowAside: () => void; onChanged: () => Promise<void>;
}) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [retry, setRetry] = useState<(() => void) | null>(null);
  const [draft, setDraft] = useState<TailorInput | null>(null);
  const [freshFilename, setFreshFilename] = useState<string | null>(null);
  const end = useRef<HTMLDivElement>(null);
  const result = useRef<HTMLDivElement>(null);
  const file = useRef<HTMLInputElement>(null);
  const requestedJob = useRef<number | null>(null);
  const controller = useRef<AbortController | null>(null);

  const resumeName = freshFilename || me?.resume_filename || (me?.has_resume ? "Saved original resume" : null);
  const name = String(me?.facts.find((fact) => fact.field === "name")?.value.value ?? "");
  const add = (message: Message) => setMessages((current) => [...current, message]);
  const lastResult = [...messages].reverse().find((message) => !!message.tailored)?.tailored;
  useEffect(() => { end.current?.scrollIntoView({ block: "nearest" }); }, [messages, busy]);
  useEffect(() => () => controller.current?.abort(), []);

  function open(input: TailorInput) {
    setError(null);
    setRetry(null);
    setDraft(input);
  }

  function openJob(job: { id: number; title: string; company: string }) {
    open({ ...emptyInput("recommended"), jobId: job.id, jobLabel: job.title + " at " + job.company });
  }

  useEffect(() => {
    if (tailorJob == null) { requestedJob.current = null; return; }
    if (requestedJob.current === tailorJob || !me || busy) return;
    requestedJob.current = tailorJob;
    api.job(tailorJob).then((job) => { onTailorJobDone(); openJob(job); })
      .catch((reason: Error) => { onTailorJobDone(); setError(reason.message); });
  }, [tailorJob, onTailorJobDone, me, busy]);

  async function send(input: string) {
    const query = input.trim();
    if (!query || busy) return;
    setError(null); setRetry(null); setText("");
    add({ role: "u", text: query });
    if (/\b(?:show|explain)\b.*\b(?:rewrites?|changes?|changed|bullets?)\b/i.test(query)) {
      if (lastResult) {
        add({ role: "a", text: "The latest result reviewed " + lastResult.decisions.length + " bullets and substantively rewrote "
          + lastResult.execution.substantive_changes + ". Open Experience Changes or Project Changes to see each decision." });
        result.current?.scrollIntoView({ block: "start" });
      } else add({ role: "a", text: "Generate a tailored resume to see individual bullet changes." });
      return;
    }
    if (/\b(?:why|am i)\b.*\b(?:eligible|qualif\w+)\b.*\b(?:this|that|role|job)\b/i.test(query) && lastResult) {
      const gaps = lastResult.requirements.filter((item) => item.priority === "mandatory" && !["met", "demonstrated"].includes(item.status));
      add({ role: "a", text: gaps.length ? gaps.slice(0, 6).map((item) => item.evidence + " — " + item.reason).join("\n")
        : "The last report found no unresolved mandatory requirement among the statements it could assess." });
      return;
    }
    if (/^(?:https?:\/\/)\S+$/i.test(query) || /^(?:tailor|use|open)\b.*https?:\/\//i.test(query)) {
      const url = query.match(/https?:\/\/[^\s<>"']+/i)?.[0]?.replace(/[).,]+$/, "") ?? "";
      open({ ...emptyInput("url"), url });
      return;
    }
    if (/\b(?:paste|add|provide)\b.*\b(?:job description|posting|jd)\b/i.test(query)) { open(emptyInput("text")); return; }
    if (/\b(?:upload|attach)\b.*\b(?:job description|jd)\b/i.test(query)) { open(emptyInput("document")); return; }
    if (/\b(?:optimi[sz]e|tailor)\b.*\b(?:general(?:ly)?|ats readability)\b/i.test(query)) { open(emptyInput("general")); return; }
    if (/^(?:please\s+)?(?:tailor|optimi[sz]e)\s+(?:my|this|the)\s+resume\b/i.test(query)) {
      const previous = lastResult?.job;
      if (previous?.id && /\bthis (?:job|role)\b/i.test(query)) openJob({ id: previous.id, title: previous.title, company: previous.company });
      else open(draft ?? emptyInput("recommended"));
      return;
    }
    setBusy("Checking your picks…");
    try {
      const answer = await api.master(query);
      add({ role: "a", text: answer.text, picks: answer.picks, suggestions: answer.suggestions });
      onFocus(answer.focus ?? null);
    } catch (reason) { setError((reason as Error).message); setRetry(() => () => { void send(query); }); }
    finally { setBusy(null); }
  }

  async function generate(input: TailorInput) {
    if (!resumeName || busy) return;
    const request = new AbortController();
    controller.current = request;
    setBusy(input.mode === "general" ? "Optimizing formatting and checking the PDF…" : "Mapping evidence, reviewing rewrites, and preparing your PDFs…");
    setError(null);
    const form = new FormData();
    form.append("use_saved_resume", "true");
    form.append("editable", "true");
    form.append("pages", String(input.pages));
    if (input.mode === "general") form.append("general", "true");
    if (input.mode === "recommended" && input.jobId) form.append("job_id", String(input.jobId));
    if (input.mode === "text") form.append("jd_text", input.description);
    if (input.mode === "url") form.append("job_url", input.url.trim());
    if (input.mode === "document" && input.document) form.append("jd_file", input.document);
    try {
      const output = await api.tailor(form, request.signal);
      if (request.signal.aborted) return;
      add({ role: "a", text: "", tailored: output });
      setDraft(null);
    } catch (reason) {
      if (!request.signal.aborted) setError((reason as Error).message);
    } finally {
      if (controller.current === request) { controller.current = null; setBusy(null); }
    }
  }

  async function uploadResume(f: File) {
    if (busy) return;
    setError(null); setRetry(null); setBusy("Reading your original resume and activating your profile…");
    try {
      const saved = await api.resume(f, "", true);
      if (!saved.profile) throw new Error("Couldn't activate the new profile. Try uploading again.");
      activateProfile({ id: saved.profile, label: saved.candidate || "Uploaded resume" });
      setFreshFilename(f.name);
      setMessages([{ role: "u", text: "My resume: " + f.name }, {
        role: "a", text: (saved.candidate ? saved.candidate + "'s" : "Your") + " profile is active. Your picks use the original resume.",
        suggestions: START,
      }]);
      setDraft((previous) => previous ?? emptyInput("recommended"));
      void onChanged();
    } catch (reason) {
      setError((reason as Error).message);
      setRetry(() => () => { void uploadResume(f); });
    } finally { setBusy(null); }
  }

  const visibleMessages = messages.map((message, index) => {
    const picks = (message.picks ?? []).flatMap((id) => inbox?.picks.filter((p) => p.id === id) ?? []);
    return message.role === "u" ? <div key={index} className="msg u">{message.text}</div> : (
      <div key={index} className="msg a" ref={message.tailored === lastResult && message.tailored ? result : undefined}>
        {message.text && <p className="pre">{message.text}</p>}
        {message.tailored && <TailoredCard out={message.tailored} busy={!!busy}
          onReviewed={(output) => setMessages((all) => all.map((m, i) => i === index ? { ...m, tailored: output } : m))}
          onPicks={() => { onFocus(null); void onChanged(); }} onTarget={openJob} />}
        {picks.length > 0 && <Carousel picks={picks} onOpen={onOpen} onTailor={busy ? undefined : openJob} />}
      </div>
    );
  });
  const suggestions = busy ? [] : (messages.at(-1)?.suggestions ?? (!messages.length && me ? START : []));

  return <div className="mchat">
    <div className="mscroll">
      <div className="msg a first">
        <b>Master chat</b>
        {!me && !resumeName ? <p>Loading your profile…</p> : resumeName ? (
          <>
            <p>{name ? "Hi " + name.split(" ")[0] + ". " : ""}{inbox ? inbox.shown + " picks passed the recommendation checks. " + inbox.set_aside + " were set aside." : "Checking your picks…"}</p>
            {inbox && <Funnel stages={inbox.stages} />}
          </>
        ) : <p>Upload your original resume to activate your profile. You can add a job description before or after uploading.</p>}
        <div className="inline cta-row">
          <button type="button" className="btn pri" onClick={() => open(emptyInput(resumeName ? "recommended" : "general"))} disabled={!!busy}>Open tailoring workspace</button>
          {!resumeName && <button type="button" className="btn" onClick={() => file.current?.click()} disabled={!!busy}>Upload resume</button>}
        </div>
      </div>
      {visibleMessages}
      {!draft && busy && <div className="msg a muted" role="status">{busy}</div>}
      {!draft && error && <div className="msg a" role="alert"><p className="bad small">{error}</p>{retry && <button type="button" className="btn" disabled={!!busy} onClick={retry}>Retry</button>}</div>}
      {suggestions.length > 0 && <div className="sugg">{suggestions.map((s) => <button key={s} onClick={() => void send(s)}>{s}</button>)}</div>}
      <div ref={end} />
    </div>
    <input ref={file} type="file" accept=".pdf,.txt" hidden aria-label="Resume file" onChange={(event) => {
      const f = event.target.files?.[0]; event.target.value = ""; if (f) void uploadResume(f);
    }} />
    {draft && <TailoringWorkspace draft={draft} onChange={setDraft} resumeName={resumeName} loading={busy} error={error}
      jobs={inbox?.picks ?? []} onResume={(f) => void uploadResume(f)} onGenerate={() => void generate(draft)}
      onClose={() => { setDraft(null); setError(null); }} onCancel={() => { controller.current?.abort(); setError(null); }} />}
    <Composer value={text} onChange={setText} onSend={() => void send(text)} busy={!!busy} placeholder="Ask about your picks or open resume tailoring" label="Ask about your picks"
      footer={<><span className="grow" />
        <Menu label="Actions" icon={<Icon d="M13 3L4 14h7l-1 7 9-11h-7z" />}>
          <button type="button" role="menuitem" onClick={() => open(emptyInput("recommended"))}>Tailor for a job</button>
          <button type="button" role="menuitem" onClick={() => open(emptyInput("text"))}>Paste job description</button>
          <button type="button" role="menuitem" onClick={() => open(emptyInput("document"))}>Upload a job description</button>
          <button type="button" role="menuitem" onClick={() => open(emptyInput("url"))}>Use a job URL</button>
          <button type="button" role="menuitem" onClick={() => open(emptyInput("general"))}>General resume optimization</button>
          <button type="button" role="menuitem" onClick={onShowAside}>Show set-aside jobs</button>
          <a href="#/how" role="menuitem">How the checks work</a>
        </Menu>
        <button type="button" className="fbtn" disabled={!!busy} onClick={() => file.current?.click()} title="Attach your original resume">Attach resume</button>
      </>} />
  </div>;
}

function Carousel({ picks, onOpen, onTailor }: { picks: Pick[]; onOpen: (id: number) => void; onTailor?: (p: Pick) => void }) {

  const row = useRef<HTMLDivElement>(null);

  const by = (d: number) => row.current?.scrollBy({ left: d * 240, behavior: "smooth" });

  return (

    <div className="more">

      <div className="more-head"><b>Picks</b><span className="grow" />

        <button className="ibtn" aria-label="Previous" onClick={() => by(-1)}>‹</button>

        <button className="ibtn" aria-label="Next" onClick={() => by(1)}>›</button>

      </div>

      <div className="more-row" ref={row}>

        {picks.map((p) => (

          <div key={p.id} className="mcard">

            <button className="mc-open" onClick={() => onOpen(p.id)}>

              <span className="mc-co"><Logo name={p.company} size={18} /> {p.company} <span className="grow" /> <PotentialBadge pick={p} /></span>

              <span className="muted small">{where(p)}</span>

              <b>{p.title}</b>

              <span className="muted small">{p.set_aside ? p.set_aside_text : p.summary}</span>

            </button>

            <button className="mc-tailor" disabled={!onTailor} onClick={() => onTailor?.(p)}>Tailor resume for this job</button>

          </div>

        ))}

      </div>

    </div>

  );

}
