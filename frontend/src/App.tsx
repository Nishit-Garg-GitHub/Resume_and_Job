import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, profiles, switchProfile, uid, type Focus } from "./api";
import type { Inbox, Me } from "./types";
import PickList, { useBookmarks, type Group } from "./components/PickList";
import { Logo } from "./components/bits";
import JobPane from "./components/JobPane";
import ChatPanel from "./components/ChatPanel";
import MasterChat from "./components/MasterChat";
import { Menu } from "./components/Composer";

type Pane = "open" | "wide" | "closed";
const jobOf = (h: string) => { const m = /^#tailor-(\d+)$/.exec(h); return m ? Number(m[1]) : null; };
const Icon = ({ d }: { d: string }) => <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={d} /></svg>;
const dayHead = (iso: string | null | undefined) => {
  const d = iso ? new Date(iso) : new Date();
  return d.toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short" }).replace(",", " ·");
};

export default function App() {
  const [tailorJob, setTailorJob] = useState<number | null>(() => jobOf(location.hash));
  const [inbox, setInbox] = useState<Inbox | null>(null);
  const [me, setMe] = useState<Me | null>(null);
  const [showAll, setShowAll] = useState(false);
  const [savedOnly, setSavedOnly] = useState(false);
  const [order, setOrder] = useState<"best" | "newest">("best");
  const [pane, setPane] = useState<Pane>("open");
  const [tab, setTab] = useState<"chat" | "picks">("chat"); // phones only
  const [sel, setSel] = useState<number | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [version, setVersion] = useState(0); // bump to refetch after profile changes
  const [focus, setFocus] = useState<Focus | null>(null); // set by the latest master-chat answer
  const marks = useBookmarks();
  const loadId = useRef(0);

  const load = useCallback(async () => {
    const id = ++loadId.current;
    setErr(null);
    try {
      const [profile, picks] = await Promise.all([api.me(), api.inbox(true)]);
      if (id === loadId.current) { setMe(profile); setInbox(picks); }
    } catch (error) {
      if (id === loadId.current) setErr((error as Error).message);
    }
  }, []);
  const profileChanged = useCallback(() => {
    setInbox(null); setMe(null); setFocus(null); setSel(null); setSavedOnly(false); setShowAll(false);
    return load();
  }, [load]);
  useEffect(() => { load(); }, [load, version]);
  useEffect(() => { document.title = "Nishit · Verified Picks"; }, []);
  useEffect(() => {
    const f = () => {
      const j = jobOf(location.hash);
      setTailorJob(j);
      if (j != null || location.hash === "#tailor") { setSel(null); setTab("chat"); } // open the chat, where tailoring happens
    };
    addEventListener("hashchange", f);
    return () => removeEventListener("hashchange", f);
  }, []);

  const shown = useMemo(() => inbox?.picks.filter((p) => !p.set_aside) ?? [], [inbox]);
  const aside = useMemo(() => inbox?.picks.filter((p) => p.set_aside) ?? [], [inbox]);
  const keep = <T extends { id: number; age_days: number | null }>(xs: T[]) => {
    const ys = savedOnly ? xs.filter((p) => marks.ids.includes(p.id)) : xs;
    return order === "newest" ? [...ys].sort((a, b) => (a.age_days ?? 999) - (b.age_days ?? 999)) : ys; // server order = best chances first
  };
  const focused = useMemo(() => (focus && inbox ? focus.ids.map((id) => inbox.picks.find((p) => p.id === id)).filter(Boolean) as typeof shown : null), [focus, inbox]);
  const groups: Group[] = focused ? [{ head: `From your question · ${focus!.label}`, picks: keep(focused) }] : [
    { head: order === "best" ? `Best chances first · checked ${dayHead(shown.map((p) => p.last_checked_at).filter(Boolean).sort().pop())}` : dayHead(shown.map((p) => p.last_checked_at).filter(Boolean).sort().pop()), picks: keep(shown) },
    ...(showAll ? [{ head: "Set aside", picks: keep(aside) }] : []),
  ];
  const list = groups.flatMap((g) => g.picks);
  const current = inbox?.picks.find((p) => p.id === sel) ?? null;
  const idx = current ? list.findIndex((p) => p.id === current.id) : -1;
  const step = (d: -1 | 1) => { const n = list[idx + d]; if (n) setSel(n.id); };
  const open = (id: number) => { setSel(id); setTab("picks"); if (pane === "closed") setPane("open"); };
  const doneTailor = useCallback(() => { setTailorJob(null); if (location.hash.startsWith("#tailor")) history.replaceState(null, "", "#picks"); }, []);
  const toChat = () => { setSel(null); setTab("chat"); };
  const candidate = String(me?.facts.find((f) => f.field === "name")?.value.value ?? "No resume yet");

  return (
    <div className="shell">
      <aside className="rail" aria-label="Main">
        <a className="brand" href="#/" aria-label="Nishit, home" title="Nishit · Verified Picks"><span className="mark">N</span></a>
        <nav>
          <button className="railbtn" title={pane === "closed" ? "Show picks" : "Hide picks"} aria-label={pane === "closed" ? "Show picks" : "Hide picks"} aria-pressed={pane !== "closed"} onClick={() => setPane(pane === "closed" ? "open" : "closed")}>
            <Icon d="M4 5h16v14H4zM9 5v14" />
          </button>
          <a href="#picks" onClick={toChat} title="Master chat" aria-label="Master chat" aria-current={!current ? "page" : undefined}>
            <Icon d="M4 5h16v11H9l-5 4z" />
          </a>
          <a href="#picks" onClick={() => { setPane("open"); setTab("picks"); }} title="Picks" aria-label="Picks" aria-current={current ? "page" : undefined}>
            <Icon d="M4 13l2.5-7h11L20 13M4 13v5a1 1 0 001 1h14a1 1 0 001-1v-5M4 13h4.5l1 2h5l1-2H20" />
            {inbox && inbox.shown > 0 && <span className="count">{inbox.shown}</span>}
          </a>
        </nav>
        <div className="profile-menu">
          <Menu label={`Profile: ${candidate}`} icon={me ? candidate[0].toUpperCase() : "?"} triggerClass="avatar">
            {profiles().map((profile) => <button type="button" role="menuitem" key={profile.id} disabled={profile.id === uid()} onClick={() => switchProfile(profile.id)}>{profile.label}</button>)}
          </Menu>
        </div>
      </aside>

      {err && <div className="banner bad" role="alert">Couldn't load your profile or picks. {err} <button className="btn" onClick={() => void load()}>Retry</button></div>}

      <main className={`work pane-${pane} tab-${tab} ${current ? "has-sel" : ""}`}>
          <div className="mtabs" role="tablist">
            <button role="tab" aria-selected={tab === "chat"} onClick={() => setTab("chat")}>Chat</button>
            <button role="tab" aria-selected={tab === "picks"} onClick={() => setTab("picks")}>Picks{focused ? ` · ${focused.length} of ${inbox?.shown}` : inbox ? ` · ${inbox.shown}` : ""}</button>
          </div>
          <section className="panel chat-col" aria-label="Chat">
            <div className="mwrap" hidden={!!current}>
              <MasterChat inbox={inbox} me={me} tailorJob={tailorJob} onTailorJobDone={doneTailor} onFocus={setFocus} onOpen={open} onShowAside={() => { setShowAll(true); setPane("open"); setTab("picks"); }} onChanged={profileChanged} />
            </div>
            {current ? (
              <>
                <button className="pill" onClick={() => setSel(null)} title="Back to master chat">
                  <span aria-hidden="true">‹</span> <Logo name={current.company} size={18} /> {current.company} · {current.title}
                </button>
                <ChatPanel key={current.id} pick={current} onProfileChanged={() => setVersion((v) => v + 1)} />
              </>
            ) : null}
          </section>
          {pane !== "closed" && (
            <section className="panel pane" aria-label="Your picks">
              {current ? (
                <JobPane pick={current} onBack={() => setSel(null)} pos={idx + 1} total={list.length} onStep={step} />
              ) : (
                <>
                  <header className="pane-head">
                    <div className="ph-top">
                      <h1>Your picks</h1>
                      <span className="grow" />
                      <button className="ibtn" aria-label={pane === "wide" ? "Shrink picks" : "Expand picks"} onClick={() => setPane(pane === "wide" ? "open" : "wide")}>
                        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={pane === "wide" ? "M10 14l-6 6M4 15v5h5M14 10l6-6M15 4h5v5" : "M14 4h6v6M20 4l-7 7M10 20H4v-6M4 20l7-7"} /></svg>
                      </button>
                      <button className="ibtn" aria-label="Close picks" onClick={() => setPane("closed")}>×</button>
                    </div>
                    {focused ? (
                      <div className="focus-bar">
                        <span className="small"><b>{focused.length}</b> of {inbox?.shown} picks match your question: {focus!.label}</span>
                        <button className="btn" onClick={() => setFocus(null)}>Show all {inbox?.shown}</button>
                      </div>
                    ) : <span className="muted small">{inbox ? `${inbox.shown} you can apply to · ${inbox.set_aside} set aside` : "Loading…"}</span>}
                    <div className="ph-row">
                      <div className="seg" role="group" aria-label="Filter">
                        <button aria-pressed={!savedOnly} onClick={() => setSavedOnly(false)}>All</button>
                        <button aria-pressed={savedOnly} onClick={() => setSavedOnly(true)}>Saved{marks.ids.length ? ` · ${marks.ids.length}` : ""}</button>
                      </div>
                      <div className="seg" role="group" aria-label="Order">
                        <button aria-pressed={order === "best"} onClick={() => setOrder("best")} title="Ranked by Hiring Potential">Best chances</button>
                        <button aria-pressed={order === "newest"} onClick={() => setOrder("newest")}>Newest</button>
                      </div>
                      {inbox && !focused && (
                        <label className="toggle">
                          <input type="checkbox" checked={showAll} onChange={(e) => setShowAll(e.target.checked)} />
                          Show the {inbox.set_aside} set aside
                        </label>
                      )}
                    </div>
                  </header>
                  {inbox ? <PickList groups={groups} selected={sel} onSelect={open} marks={marks.ids} onMark={marks.toggle} />
                    : !err && <div className="empty" role="status">Loading your picks…</div>}
                </>
              )}
            </section>
          )}
        </main>
    </div>
  );
}
