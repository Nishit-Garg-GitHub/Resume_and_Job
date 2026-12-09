import { useEffect, useRef, useState, type ReactNode } from "react";

export function Composer({ value, onChange, onSend, busy, placeholder, label, footer }: {
  value: string; onChange: (v: string) => void; onSend: () => void; busy: boolean; placeholder: string; label: string; footer?: ReactNode;
}) {
  return (
    <form className="composer2" onSubmit={(e) => { e.preventDefault(); onSend(); }}>
      <div className="c-row">
        <input value={value} onChange={(e) => onChange(e.target.value)} aria-label={label} placeholder={placeholder} maxLength={2000} />
        <button className="send" disabled={busy || !value.trim()} aria-label="Send">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 19V5M5 12l7-7 7 7" /></svg>
        </button>
      </div>
      {footer && <div className="c-foot">{footer}</div>}
    </form>
  );
}

/** Small popover menu used by the "Actions" button. Closes on outside click or Escape. */
export function Menu({ label, icon, children, triggerClass }: { label: string; icon?: ReactNode; children: ReactNode; triggerClass?: string }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const off = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false); };
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    addEventListener("mousedown", off); addEventListener("keydown", esc);
    return () => { removeEventListener("mousedown", off); removeEventListener("keydown", esc); };
  }, [open]);
  return (
    <div className="menu" ref={ref}>
      <button type="button" className={triggerClass ?? "fbtn"} aria-label={label} title={triggerClass ? label : undefined} aria-expanded={open} onClick={() => setOpen(!open)}>{icon}{triggerClass ? null : label}</button>
      {open && <div className="menu-pop" role="menu" onClick={() => setOpen(false)}>{children}</div>}
    </div>
  );
}
