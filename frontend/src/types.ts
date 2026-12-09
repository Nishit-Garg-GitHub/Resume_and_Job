export type Verdict = "meets" | "fails" | "unknown";
export type Label = "eligible" | "check" | "not_eligible";

export interface Check {
  id: number;
  kind: string;
  hard: boolean;
  label: string;
  quote: string;
  verdict: Verdict;
  why: string;
}

export interface Pick {
  id: number;
  key: string;
  company: string;
  title: string;
  location: string;
  city: string;
  job_type: string;
  work_mode: string;
  work_mode_quote: string | null;
  posted: string | null;
  age_days: number | null;
  aging: boolean;
  status: string;
  check_note: string;
  last_checked_at: string | null;
  pay_text: string | null;
  pay_quote: string | null;
  red_flag_quote: string | null;
  warnings: { kind: string; text: string }[];
  label: Label;
  summary: string;
  verdicts: Check[];
  skills: string[];
  matched_skills: string[];
  missing_skills: string[];
  set_aside: string | null;
  set_aside_text: string | null;
  listings: { source: string; source_id: string; url: string }[];
  listings_merged: number;
  extracted_by: string | null;
  description?: string;
  outcome: string | null;
  potential: Potential;
}

export interface PotentialFactor { key: string; label: string; weight: number; value: number | null; why: string }
export interface Potential { score: number | null; coverage: number; confidence: "good" | "partial" | "thin" | "none"; factors: PotentialFactor[]; note: string }

export interface Stage {
  label: string;
  count: number;
  removed: string[];
}

export interface Inbox {
  picks: Pick[];
  shown: number;
  set_aside: number;
  stages: Stage[];
}

export interface Claim {
  id: number;
  item: string;
  user_words: string;
  status: "pending" | "saved" | "dismissed";
}

export interface Message {
  id: number;
  role: "user" | "assistant";
  text: string;
  quotes: string[];
  dropped_quotes: number;
  claims: Claim[];
}

export interface Fact {
  id: number;
  field: string;
  value: Record<string, unknown>;
  source: "resume" | "user" | "self_reported";
  evidence: string | null;
}

export interface Me {
  id: string;
  prefs: { min_pay_month: number; work_modes: string[] };
  facts: Fact[];
  unconfirmed: string[];
  has_resume: boolean;
  resume_filename?: string | null;
}
