import type { Inbox, Me, Message, Pick } from "./types";

const BASE = import.meta.env.VITE_API_BASE ?? "";

// Which profile this browser is working in. Each profile has its own resume, picks, chat and skills.
const UID_KEY = "vp_uid";
const PROFILES_KEY = "vp_profiles";
const SCOPE_KEY = "vp_session_scope";
let activeProfile: string | undefined;
export interface ProfileRef { id: string; label: string }
/** What the latest master-chat answer narrowed the picks to ("remote or hybrid · in Delhi NCR"), in its order. */
export interface Focus { label: string; ids: number[] }

export function uid(): string {
  if (activeProfile) return activeProfile;
  try { return localStorage.getItem(UID_KEY) || "demo"; } catch { return "demo"; }
}
export function profiles(): ProfileRef[] {
  let list: ProfileRef[] = [];
  try { list = JSON.parse(localStorage.getItem(PROFILES_KEY) ?? "[]"); } catch { /* storage blocked */ }
  if (!list.some((p) => p.id === "demo")) list.unshift({ id: "demo", label: "Saved profile" });
  if (!list.some((p) => p.id === uid())) list.push({ id: uid(), label: "Profile" });
  return list;
}
export function saveProfile(p: ProfileRef) {
  try {
    const next = profiles().filter((x) => x.id !== p.id).concat(p);
    localStorage.setItem(PROFILES_KEY, JSON.stringify(next));
  } catch { /* storage blocked */ }
}
export function switchProfile(id: string) {
  try { localStorage.setItem(UID_KEY, id); } catch { /* storage blocked */ }
  location.hash = "#picks";
  location.reload();
}

export function activateProfile(profile: ProfileRef) {
  activeProfile = profile.id;
  saveProfile(profile);
  try { localStorage.setItem(UID_KEY, profile.id); } catch { /* storage blocked */ }
}

let session: Promise<void> | undefined;
function ensureSession(): Promise<void> {
  session ??= fetch(BASE + "/api/v1/session", { method: "POST", credentials: "include" }).then(async (r) => {
    if (!r.ok) throw new Error("Couldn't start a private session. Try again.");
    const { scope } = await r.json() as { scope: string };
    try {
      if (localStorage.getItem(SCOPE_KEY) !== scope) {
        activeProfile = undefined;
        localStorage.removeItem(UID_KEY);
        localStorage.removeItem(PROFILES_KEY);
        localStorage.setItem(SCOPE_KEY, scope);
      }
    } catch { /* storage blocked */ }
  }).catch((error) => { session = undefined; throw error; });
  return session;
}

async function req<T>(path: string, init: RequestInit = {}): Promise<T> {
  await ensureSession();
  const selector = uid();
  const send = () => fetch(BASE + path, { credentials: "include", ...init, headers: { ...(init.headers as Record<string, string> | undefined), "X-User-Id": selector } });
  let r = await send();
  if (r.status === 401) {
    session = undefined;
    await ensureSession();
    if (selector !== uid()) throw new Error("This profile belongs to a previous browser session. Upload the resume again to continue.");
    r = await send();
  }
  if (!r.ok) {
    let msg = `${r.status}`;
    try {
      msg = (await r.json()).detail ?? msg;
    } catch {
      /* not json */
    }
    throw new Error(typeof msg === "string" ? msg : JSON.stringify(msg));
  }
  return r.json() as Promise<T>;
}

const json = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export interface BulletDecision {
  bullet_id: string; section: "experience" | "projects"; entry: string;
  original_text: string; rewritten_text: string; matched_requirement_ids: string[]; supporting_evidence_ids: string[];
  change_reason: string; validation_status: string; change_type: "retained" | "copy_edit" | "substantive_rewrite";
  relevance_before: number; relevance_after: number; processing_mode: string; rejected_rewrite: string;
}

export interface TailorOut {
  draft: { id: string; version: number } | null;
  resume_version: string;
  original_pdf_available: boolean;
  listing_warning: string | null;
  headline: string;
  pages: number;
  job_family: string;
  seniority: string;
  execution: { configured_provider: string; provider_used: string; model: string; generation_batches: number; validation_rejections: number; refinement_attempts: number; fallback_reason: string; elapsed_ms: number; substantive_changes: number };
  decisions: BulletDecision[];
  requirements: { id: string; kind: string; priority: string; evidence: string; skills: string[]; min_years: number | null; status: string; reason: string }[];
  mode: "targeted" | "general";
  diagnostics: { checked: number; unavailable: number; missing_description: number; eligibility_conflicts: number; eligibility_unconfirmed: number; insufficient_overlap: number; suitable: number } | null;
  files: { resume: { name: string; pdf_base64: string }; report: { name: string; pdf_base64: string } };
  scores: { before_exact: number; after_exact: number; before_any: number; after_any: number; before_req: [number, number]; after_req: [number, number] };
  reader: string;
  ats_check: { ok: boolean; text: string }[];
  keywords: {
    keyword: string; name: string; required: boolean; weight: number; status: string; evidence: string; soft: boolean;
    cluster: { domain: string; group: string } | null;
    related: { skill: string; via: string }[];
  }[];
  changes: { before: string; after: string; notes: string[] }[];
  summary: string;
  summary_note?: string;
  candidate: string;
  targets: { id: number; company: string; title: string; location: string; score: number }[];
  tailored_text: string;
  job: { id: number | null; title: string; company: string; url?: string | null; source?: string; location?: string } | null;
  projects: { title: string; kept: boolean; matches: string[] }[];
  source: { kind: "upload" | "profile"; name: string };
  dropped: string[];
  flags: string[];
  rejected: { proposal: string; reason: string }[];
}

export const api = {
  sampleResume: () => fetch(BASE + "/api/v1/sample/resume").then((r) => r.text()),
  loadSample: () => req<{ stored: string[]; skills: number }>("/api/v1/me/sample", { method: "POST" }),
  tailor: (f: FormData, signal?: AbortSignal) => req<TailorOut>("/api/v1/tailor", { method: "POST", body: f, signal }),
  reviewTailor: (draft: NonNullable<TailorOut["draft"]>, bullet_id: string, action: "accept" | "restore" | "edit" | "regenerate", text = "") =>
    req<TailorOut>(`/api/v1/tailor/${draft.id}/review`, json("POST", { version: draft.version, bullet_id, action, text })),
  originalResume: async () => {
    await ensureSession();
    const response = await fetch(BASE + "/api/v1/me/resume/original", { credentials: "include", headers: { "X-User-Id": uid() } });
    if (!response.ok) throw new Error("The original PDF is unavailable in this profile.");
    return response.blob();
  },
  inbox: (all: boolean) => req<Inbox>(`/api/v1/me/inbox?include_set_aside=${all}`),
  outcome: (id: number, stage: string) => req<{ job_id: number; stage: string }>(`/api/v1/jobs/${id}/outcome`, json("POST", { stage })),
  job: (id: number) => req<Pick>(`/api/v1/jobs/${id}`),
  chat: (id: number) => req<{ job_id: number; messages: Message[] }>(`/api/v1/jobs/${id}/chat`),
  ask: (id: number, text: string) => req<{ job_id: number; messages: Message[] }>(`/api/v1/jobs/${id}/chat`, json("POST", { text })),
  claim: (id: number, action: "save" | "dismiss") => req<{ status: string }>(`/api/v1/me/claims/${id}`, json("POST", { action })),
  master: (text: string) => req<{ text: string; picks: number[]; suggestions: string[]; focus: Focus | null }>("/api/v1/me/chat", json("POST", { text })),
  me: () => req<Me>("/api/v1/me"),
  prefs: (p: { min_pay_month?: number; work_modes?: string[] }) => req("/api/v1/me/prefs", json("PATCH", p)),
  addSkill: (name: string) => req("/api/v1/me/skills", json("POST", { name })),
  removeSkill: (id: number) => req(`/api/v1/me/skills/${id}`, { method: "DELETE" }),
  resume: (file: File | null, text: string, createProfile = false) => {
    const f = new FormData();
    if (file) f.append("file", file);
    else f.append("text", text);
    f.append("create_profile", String(createProfile));
    return req<{ stored: string[]; skills: number; dropped: string[]; flags: string[]; reader: string; candidate: string | null; profile: string | null }>("/api/v1/resumes", { method: "POST", body: f });
  },
};
