import { useEffect, useRef, useState } from "react";
import { api, saveProfile, uid, type Focus, type TailorOut } from "../api";
import type { Inbox, Me, Pick, Stage } from "../types";
import { Composer, Menu } from "./Composer";
import Funnel from "./Funnel";
import { TailoredCard } from "./TailorResult";
import { Logo, PotentialBadge, where } from "./bits";

type M = {
  role: "u" | "a"; text: string; picks?: number[]; cards?: Pick[]; suggestions?: string[];
  tailored?: TailorOut; forJob?: boolean; stages?: Stage[]; upload?: boolean;
};
const START = ["Which of these can I realistically get?", "Are any of these already closed?", "Why were some jobs set aside?", "What does each one pay?", "Which skills am I missing?"];
const I = ({ d }: { d: string }) => <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={d} /></svg>;
const norm = (s: string) => s.toLowerCase().replace(/[^a-z]/g, "");
/** What to tailor for: one of our picks, a job link the user pasted, or a job description pasted as text. */
type Target = { label: string; job_id?: number; job_url?: string; jd_text?: string };
const targetOf = (j: Pick): Target => ({ label: `${j.title} at ${j.company}`, job_id: j.id });
const LINK = /https?:\/\/[^\s<>"']+/i;

export default function MasterChat({ inbox, me, tailorJob, onTailorJobDone, onFocus, onOpen, onShowAside, onChanged }: {
  inbox: Inbox | null; me: Me | null; tailorJob: number | null; onTailorJobDone: () => void; onFocus: (f: Focus | null) => void;
  onOpen: (id: number) => void; onShowAside: () => void; onChanged: () => void;
}) {
  const [msgs, setMsgs] = useState<M[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [pending, setPending] = useState<Target | null>(null); // what the next upload is tailored for, if any
  const [lastFile, setLastFile] = useState<File | null>(null); // the resume uploaded here, reused for per-job tailoring
  const end = useRef<HTMLDivElement>(null);
  const file = useRef<HTMLInputElement>(null);
  const asked = useRef<number | null>(null);
  const [intro, setIntro] = useState<"fresh" | "back" | null>(null); // decided once, so the welcome doesn't turn into a second summary after tailoring
  useEffect(() => { if (me && intro === null) setIntro(me.has_resume ? "back" : "fresh"); }, [me, intro]);
  useEffect(() => { end.current?.scrollIntoView({ block: "nearest" }); }, [msgs, busy]);

  // "Tailor my resume for this job" from a job card lands here, in the chat
  useEffect(() => {
    if (tailorJob == null) { asked.current = null; return; }
    if (asked.current === tailorJob || !me) return;
    asked.current = tailorJob;
    api.job(tailorJob).then((j) => { onTailorJobDone(); tailorFor(targetOf(j), null, `Tailor my resume for ${j.title} at ${j.company}`); })
      .catch(() => onTailorJobDone());
  }, [tailorJob, onTailorJobDone, me]); // eslint-disable-line react-hooks/exhaustive-deps

  const name = String(me?.facts.find((f) => f.field === "name")?.value.value ?? "");
  const first = name.split(" ")[0];
  const byId = (ids?: number[]) => (ids ?? []).map((id) => inbox?.picks.find((p) => p.id === id)).filter(Boolean) as Pick[];
  const add = (m: M) => setMsgs((xs) => [...xs, m]);

  async function send(q: string) {
    if (!q.trim() || busy) return;
    const link = LINK.exec(q)?.[0];
    if (link) { setText(""); return tailorFor({ label: "this job posting", job_url: link.replace(/[).,]+$/, "") }, null, q); }
    if (q.trim().length >= 400) { setText(""); return tailorFor({ label: "this job description", jd_text: q.trim() }, null, q.trim().slice(0, 240) + "…"); }
    setBusy("Checking your picks…"); setErr(null); setText("");
    add({ role: "u", text: q });
    try {
      const r = await api.master(q);
      add({ role: "a", text: r.text, picks: r.picks, suggestions: r.suggestions });
      onFocus(r.focus ?? null); // the picks list shows what this answer is about
    } catch (e) { setErr((e as Error).message); } finally { setBusy(null); }
  }

  /** Tailor the resume already here (this chat's upload, else the profile's) for one job: skills, keywords, projects, bullets.
   *  said: the user's line to show first (null when it's already shown). With no resume yet, asks for one and waits. */
  async function tailorFor(t: Target, f: File | null, said: string | null) {
    if (busy) return;
    setErr(null);
    if (said) add({ role: "u", text: said });
    const resume = f ?? lastFile;
    if (!resume && !me?.has_resume) {
      setPending(t);
      add({ role: "a", text: `Upload your resume PDF and I'll tailor it for ${t.label}. Nothing is added that your resume doesn't already show.`, upload: true });
      return;
    }
    setBusy(t.job_url ? "Reading the job posting, then tailoring your skills, keywords and projects for it…" : `Tailoring your resume for ${t.label}: skills, keywords and projects…`);
    try {
      const fd = new FormData();
      if (resume) fd.append("resume", resume);
      else fd.append("use_saved_resume", "true");
      if (t.job_id != null) fd.append("job_id", String(t.job_id));
      if (t.job_url) fd.append("job_url", t.job_url);
      if (t.jd_text) fd.append("jd_text", t.jd_text);
      add({ role: "a", text: "", tailored: await api.tailor(fd), forJob: true });
    } catch (e) { setErr((e as Error).message); } finally { setBusy(null); }
  }

  /** Upload -> tailored resume card -> (for a general tailoring) picks read from the tailored resume. */
  async function tailor(f: File | undefined) {
    if (!f || busy) return;
    setLastFile(f);
    if (file.current) file.current.value = "";
    if (pending) { // a job, link or description was waiting for this resume
      const t = pending;
      setPending(null);
      add({ role: "u", text: `My resume: ${f.name}` });
      return tailorFor(t, f, null);
    }
    setErr(null);
    add({ role: "u", text: `Tailor my resume: ${f.name}` });
    setBusy("Reading your resume and finding the real open jobs it can most realistically get…");
    try {
      const fd = new FormData();
      fd.append("resume", f);
      const out = await api.tailor(fd);
      add({ role: "a", text: "", tailored: out });
      await picksFrom(out);
    } catch (e) { setErr((e as Error).message); } finally { setBusy(null); }
  }

  async function picksFrom(out: TailorOut) {
    setBusy("Reading the tailored resume and checking every open job against it…");
    // someone else's resume gets its own profile, so the one already here is not overwritten
    const other = !!me?.has_resume && !!norm(name) && norm(name) !== norm(out.candidate);
    const prev = uid();
    const id = other ? `t-${Date.now().toString(36)}` : prev;
    try {
      if (other) localStorage.setItem("vp_uid", id);
      await api.resume(null, out.tailored_text);
      saveProfile({ id, label: out.candidate });
      const ib = await api.inbox(true);
      onFocus(null);
      onChanged();
      const shown = ib.picks.filter((p) => !p.set_aside);
      add({
        role: "a",
        text: (other ? `This is ${out.candidate}'s resume, so I made a new profile for it; ${name}'s profile is unchanged (switch with the avatar). ` : "")
          + `I checked ${ib.stages[0]?.count ?? 0} listings against your tailored resume. ${ib.shown} passed every check and ${ib.set_aside} were set aside. `
          + (shown.length ? "Your best chances first:" : "None passed every check yet; ask why below."),
        stages: ib.stages, cards: shown.slice(0, 10), suggestions: START,
      });
    } catch (e) {
      if (other) { try { localStorage.setItem("vp_uid", prev); } catch { /* storage blocked */ } }
      throw e;
    }
  }

  const upload = (big?: boolean) => (
    <button type="button" className={big ? "btn pri upload-cta" : "btn"} disabled={!!busy} onClick={() => file.current?.click()}>
      <I d="M12 16V4M6 10l6-6 6 6M5 20h14" /> {big ? "Upload resume PDF" : "Tailor a new resume"}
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
              <p>Start with your resume. I'll tailor it for the real open jobs you can most realistically get, then show your picks from it, all here in this chat.</p>
              <p className="small muted">PDF only. It never adds a skill, tool or number your resume doesn't already show. Have a job in mind? Paste its link (or its description) here too.</p>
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
            {m.tailored && <TailoredCard out={m.tailored} busy={!!busy} onPicks={m.forJob ? () => {
              setErr(null);
              picksFrom(m.tailored!).catch((e) => setErr((e as Error).message)).finally(() => setBusy(null));
            } : undefined} />}
            {m.stages && <Funnel stages={m.stages} />}
            {(m.cards ?? byId(m.picks)).length > 0 && <Carousel picks={m.cards ?? byId(m.picks)} onOpen={onOpen} onTailor={busy ? undefined : (p) => tailorFor(targetOf(p), null, `Tailor my resume for ${p.title} at ${p.company}`)} />}
          </div>
        ))}
        {busy && <div className="msg a muted">{busy}</div>}
        {err && <p className="bad small">{err}</p>}
        {sugg.length > 0 && <div className="sugg">{sugg.map((s) => <button key={s} onClick={() => send(s)}>{s}</button>)}</div>}
        <div ref={end} />
      </div>
      <input ref={file} type="file" accept=".pdf,application/pdf" hidden aria-label="Resume PDF" onChange={(e) => tailor(e.target.files?.[0])} />
      <Composer value={text} onChange={setText} onSend={() => send(text)} busy={!!busy} placeholder={fresh && !me?.has_resume ? "Upload your resume, or paste a job link to tailor for" : "Ask about your picks, or paste a job link to tailor for it"} label="Ask about your picks"
        footer={<>
          <span className="grow" />
          <Menu label="Actions" icon={<I d="M13 3L4 14h7l-1 7 9-11h-7z" />}>
            <button type="button" role="menuitem" onClick={() => file.current?.click()}>Tailor a resume</button>
            <button type="button" role="menuitem" onClick={onShowAside}>Show set-aside jobs</button>
            <a href="#/how" role="menuitem">How the checks work</a>
          </Menu>
          <button type="button" className="fbtn" disabled={!!busy} onClick={() => file.current?.click()} title="Attach your resume PDF to tailor it"><I d="M21 12l-8.5 8.5a5 5 0 01-7-7L14 5a3.3 3.3 0 014.7 4.7L10 18.5a1.7 1.7 0 01-2.4-2.4L15 8.8" /> Attach</button>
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
