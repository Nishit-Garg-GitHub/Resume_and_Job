import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import type { Message, Pick } from "../types";
import { Composer } from "./Composer";

const SUGGEST = ["Is this remote?", "What's the stipend?", "What would I be missing?", "Is it still open?", "I also know AWS from a college project"];

export default function ChatPanel({ pick, onProfileChanged }: { pick: Pick; onProfileChanged: () => void }) {
  const [msgs, setMsgs] = useState<Message[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    api.chat(pick.id).then((t) => setMsgs(t.messages)).catch((e) => setErr(e.message));
  }, [pick.id]);
  useEffect(() => {
    end.current?.scrollIntoView({ block: "nearest" }); // newer browsers return a Promise here; never hand it to React
  }, [msgs, busy]);

  async function send(q: string) {
    if (!q.trim() || busy) return;
    setBusy(true);
    setErr(null);
    setMsgs((m) => [...m, { id: -1, role: "user", text: q, quotes: [], dropped_quotes: 0, claims: [] }]);
    setText("");
    try {
      setMsgs((await api.ask(pick.id, q)).messages);
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function resolve(id: number, action: "save" | "dismiss") {
    await api.claim(id, action);
    setMsgs((await api.chat(pick.id)).messages);
    if (action === "save") onProfileChanged();
  }

  return (
    <div className="chat">
      <header>
        <h3>Ask about this job</h3>
        <p className="muted small">This thread only sees {pick.company}'s posting and your profile. It can't change your profile or search for jobs.</p>
      </header>
      <div className="msgs">
        {msgs.map((m, i) =>
          m.role === "user" ? (
            <div key={i} className="msg u">{m.text}</div>
          ) : (
            <div key={i} className="msg a">
              {m.text}
              {m.quotes.map((q) => <div key={q} className="src">From the posting: “{q}”</div>)}
              {m.dropped_quotes > 0 && <div className="muted small">{m.dropped_quotes} quote{m.dropped_quotes > 1 ? "s" : ""} removed: not found in the posting.</div>}
              {m.claims.map((c) =>
                c.status === "pending" ? (
                  <div key={c.id} className="claim">
                    <div>You said: “{c.user_words}”. That isn't on your resume. Save <b>{c.item}</b> to your profile, marked self-reported?</div>
                    <div className="row">
                      <button className="btn" onClick={() => resolve(c.id, "save")}>Save as self-reported</button>
                      <button className="btn" onClick={() => resolve(c.id, "dismiss")}>Don't save</button>
                    </div>
                  </div>
                ) : (
                  <div key={c.id} className="claim muted">{c.status === "saved" ? `Saved “${c.item}” as self-reported.` : "Not saved."}</div>
                ),
              )}
            </div>
          ),
        )}
        {busy && <div className="msg a muted">Reading the posting…</div>}
        <div ref={end} />
      </div>
      {err && <p className="bad small">{err}</p>}
      {msgs.length === 0 && (
        <div className="sugg">
          {SUGGEST.map((s) => <button key={s} onClick={() => send(s)}>{s}</button>)}
        </div>
      )}
      <Composer value={text} onChange={setText} onSend={() => send(text)} busy={busy} placeholder={`Ask about ${pick.company}`} label={`Question about ${pick.company}`} />
    </div>
  );
}
