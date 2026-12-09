import { useEffect, useRef, useState } from "react";
import { activateProfile, api, type Focus, type TailorOut } from "../api";
import type { Inbox, Me, Pick } from "../types";
import { Composer, Menu } from "./Composer";
import Funnel from "./Funnel";
import { TailoredCard } from "./TailorResult";
import { Logo, PotentialBadge, where } from "./bits";

type M = {
  role: "u" | "a"; text: string; picks?: number[]; cards?: Pick[]; suggestions?: string[];
  tailored?: TailorOut; upload?: boolean;
};
const START = ["Which of these can I realistically get?", "Are any of these already closed?", "Why were some jobs set aside?", "What does each one pay?", "Which skills am I missing?"];
const I = ({ d }: { d: string }) => <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={d} /></svg>;
/** What to tailor for: one of our picks, a job link the user pasted, or a job description pasted as text. */
type Target = { label: string; job_id?: number; job_url?: string; jd_text?: string; jd_file?: File; general?: boolean };
const targetOf = (j: Pick): Target => ({ label: `${j.title} at ${j.company}`, job_id: j.id });
const LINK = /https?:\/\/[^\s<>"']+/i;

export default function MasterChat({ inbox, me, tailorJob, onTailorJobDone, onFocus, onOpen, onShowAside, onChanged }: {
  inbox: Inbox | null; me: Me | null; tailorJob: number | null; onTailorJobDone: () => void; onFocus: (f: Focus | null) => void;
  onOpen: (id: number) => void; onShowAside: () => void; onChanged: () => Promise<void>;
}) {
  const [msgs, setMsgs] = useState<M[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [pending, setPending] = useState<Target | null>(null); // what the next upload is tailored for, if any
  const [retry, setRetry] = useState<(() => void) | null>(null);
  const end = useRef<HTMLDivElement>(null);
  const file = useRef<HTMLInputElement>(null);
  const descriptionFile = useRef<HTMLInputElement>(null);
  const asked = useRef<number | null>(null);
  const [intro, setIntro] = useState<"fresh" | "back" | null>(null); // decided once, so the welcome doesn't turn into a second summary after tailoring
  useEffect(() => { if (me && intro === null) setIntro(me.has_resume ? "back" : "fresh"); }, [me, intro]);
  useEffect(() => { end.current?.scrollIntoView({ block: "nearest" }); }, [msgs, busy]);

  // "Tailor my resume for this job" from a job card lands here, in the chat
  useEffect(() => {
    if (tailorJob == null) { asked.current = null; return; }
    if (asked.current === tailorJob || !me || busy) return;
    asked.current = tailorJob;
    api.job(tailorJob).then((j) => { onTailorJobDone(); tailorFor(targetOf(j), `Tailor my resume for ${j.title} at ${j.company}`); })
      .catch((error: Error) => { onTailorJobDone(); setErr(error.message); });
  }, [tailorJob, onTailorJobDone, me, busy]); // eslint-disable-line react-hooks/exhaustive-deps

  const name = String(me?.facts.find((f) => f.field === "name")?.value.value ?? "");
  const first = name.split(" ")[0];
  const byId = (ids?: number[]) => (ids ?? []).map((id) => inbox?.picks.find((p) => p.id === id)).filter(Boolean) as Pick[];
  const add = (m: M) => setMsgs((xs) => [...xs, m]);

  async function send(q: string) {
    if (!q.trim() || busy) return;
    const link = LINK.exec(q)?.[0];
    if (link && (q.trim().startsWith(link) || q.length < 200)) { setText(""); return tailorFor({ label: "this job posting", job_url: link.replace(/[).,]+$/, "") }, q); }
    if (q.trim().length >= 400) { setText(""); return tailorFor({ label: "this job description", jd_text: q.trim() }, q.trim().slice(0, 240) + "…"); }
    setBusy("Checking your picks…"); setErr(null); setRetry(null); setText("");
    add({ role: "u", text: q });
    try {
      const r = await api.master(q);
      add({ role: "a", text: r.text, picks: r.picks, suggestions: r.suggestions });
      onFocus(r.focus ?? null); // the picks list shows what this answer is about
    } catch (e) { setErr((e as Error).message); setRetry(() => () => { void send(q); }); } finally { setBusy(null); }
  }

  async function generate(target: Target | null) {
    setBusy(target?.job_url ? "Reading the employer posting and tailoring your resume..."
      : target?.general ? "Optimizing your resume for ATS readability..."
      : target ? `Tailoring your resume for ${target.label}...`
      : "Checking verified jobs for one suitable target...");
    setErr(null);
    setRetry(null);
    try {
      const fd = new FormData();
      fd.append("use_saved_resume", "true");
      if (target?.job_id != null) fd.append("job_id", String(target.job_id));
      if (target?.job_url) fd.append("job_url", target.job_url);
      if (target?.jd_text) fd.append("jd_text", target.jd_text);
      if (target?.jd_file) fd.append("jd_file", target.jd_file);
      if (target?.general) fd.append("general", "true");
      add({ role: "a", text: "", tailored: await api.tailor(fd) });
    } catch (error) {
      setErr((error as Error).message);
      setRetry(() => () => { void generate(target); });
    } finally {
      setBusy(null);
    }
  }

  function tailorFor(target: Target, said: string) {
    if (busy) return;
    if (said) add({ role: "u", text: said });
    setErr(null);
    setRetry(null);
    if (!me?.has_resume) {
      setPending(target);
      add({ role: "a", text: `Upload your resume to continue with ${target.label}.`, upload: true });
      return;
    }
    void generate(target);
  }

  async function uploadResume(f: File | undefined) {
    if (!f || busy) return;
    if (file.current) file.current.value = "";
    setErr(null);
    setRetry(null);
    setBusy("Reading your resume and creating your profile...");
    const target = pending;
    try {
      const saved = await api.resume(f, "", true);
      if (!saved.profile) throw new Error("Couldn't activate the new profile. Try uploading again.");
      activateProfile({ id: saved.profile, label: saved.candidate || "Uploaded resume" });
      setPending(null);
      setIntro("back");
      setMsgs([{ role: "u", text: `My resume: ${f.name}` }, {
        role: "a", text: `${saved.candidate ? saved.candidate + "'s" : "Your"} profile is active. Your picks use the original resume.`,
        suggestions: START,
      }]);
      void onChanged();
    } catch (error) {
      setErr((error as Error).message);
      setRetry(() => () => { void uploadResume(f); });
      setBusy(null);
      return;
    }
    await generate(target);
  }

  function uploadDescription(f: File | undefined) {
    if (descriptionFile.current) descriptionFile.current.value = "";
    if (f) tailorFor({ label: f.name, jd_file: f }, `Tailor for this job description: ${f.name}`);
  }

  const upload = (big?: boolean) => (
    <button type="button" className={big ? "btn pri upload-cta" : "btn"} disabled={!!busy} onClick={() => file.current?.click()}>
      <I d="M12 16V4M6 10l6-6 6 6M5 20h14" /> {big ? "Upload resume" : "Tailor a new resume"}
    </button>
  );

  const last = msgs[msgs.length - 1];
  const fresh = intro === "fresh";
  const sugg = busy ? [] : last?.role === "a" ? last.suggestions ?? [] : msgs.length === 0 && !fresh && me ? START : [];
  return (
    <div className="mchat">
      <div className="mscroll">
        <div className="msg a first">
          <b>Master chat</b>
          {!intro ? <p>Loading…</p> : fresh ? (
            <>
              <p>Upload your resume to create your profile and see your picks. I can tailor it for one verified job or optimize it for general use.</p>
              <p className="small muted">Use a PDF or text file. Have a job in mind? Paste its employer link or upload its description.</p>
              <div className="inline cta-row">{upload(true)}</div>
            </>
          ) : (
            <>
              <p>{first ? `Hi ${first}.` : "Hi."} {inbox ? `I checked ${inbox.stages[0]?.count ?? 0} listings against your resume. ${inbox.shown} passed every check and ${inbox.set_aside} were set aside.` : "Loading your picks…"} Answers come from those checks, not from a guess.</p>
              {inbox && <Funnel stages={inbox.stages} />}
              <div className="inline cta-row">{upload()}</div>
            </>
          )}
        </div>
        {msgs.map((m, i) => m.role === "u" ? <div key={i} className="msg u">{m.text}</div> : (
          <div key={i} className="msg a">
            {m.text && <p className="pre">{m.text}</p>}
            {m.upload && <div className="inline cta-row">{upload(true)}</div>}
            {m.tailored && <TailoredCard out={m.tailored} busy={!!busy}
              onPicks={() => { onFocus(null); void onChanged(); }}
              onTarget={(target) => tailorFor({ label: `${target.title} at ${target.company}`, job_id: target.id }, `Tailor my resume for ${target.title} at ${target.company}`)} />}
            {(m.cards ?? byId(m.picks)).length > 0 && <Carousel picks={m.cards ?? byId(m.picks)} onOpen={onOpen} onTailor={busy ? undefined : (p) => tailorFor(targetOf(p), `Tailor my resume for ${p.title} at ${p.company}`)} />}
          </div>
        ))}
        {busy && <div className="msg a muted" role="status">{busy}</div>}
        {err && <div className="msg a" role="alert"><p className="bad small">{err}</p>{retry && <button type="button" className="btn" disabled={!!busy} onClick={retry}>Retry</button>}</div>}
        {sugg.length > 0 && <div className="sugg">{sugg.map((s) => <button key={s} onClick={() => send(s)}>{s}</button>)}</div>}
        <div ref={end} />
      </div>
      <input ref={file} type="file" accept=".pdf,.txt,application/pdf,text/plain" hidden aria-label="Resume file" onChange={(e) => uploadResume(e.target.files?.[0])} />
      <input ref={descriptionFile} type="file" accept=".pdf,.txt,application/pdf,text/plain" hidden aria-label="Job description file" onChange={(e) => uploadDescription(e.target.files?.[0])} />
      <Composer value={text} onChange={setText} onSend={() => send(text)} busy={!!busy} placeholder={fresh && !me?.has_resume ? "Upload your resume, or paste a job link to tailor for" : "Ask about your picks, or paste a job link to tailor for it"} label="Ask about your picks"
        footer={<>
          <span className="grow" />
          <Menu label="Actions" icon={<I d="M13 3L4 14h7l-1 7 9-11h-7z" />}>
            <button type="button" role="menuitem" onClick={() => file.current?.click()}>Tailor a resume</button>
            <button type="button" role="menuitem" disabled={!!busy} onClick={() => descriptionFile.current?.click()}>Upload a job description</button>
            <button type="button" role="menuitem" disabled={!!busy} onClick={() => tailorFor({ label: "general optimization", general: true }, "Optimize my resume for general use")}>General resume optimization</button>
            <button type="button" role="menuitem" onClick={onShowAside}>Show set-aside jobs</button>
            <a href="#/how" role="menuitem">How the checks work</a>
          </Menu>
          <button type="button" className="fbtn" disabled={!!busy} onClick={() => file.current?.click()} title="Attach your resume"><I d="M21 12l-8.5 8.5a5 5 0 01-7-7L14 5a3.3 3.3 0 014.7 4.7L10 18.5a1.7 1.7 0 01-2.4-2.4L15 8.8" /> Attach</button>
        </>} />
    </div>
  );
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
