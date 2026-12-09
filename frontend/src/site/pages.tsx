import type { ReactNode } from "react";
import { POSTS } from "./blog";
import Tools from "./Tools";

export const go = (p: string) => (location.hash = p);
const A = ({ to, children, cls }: { to: string; children: ReactNode; cls?: string }) => <a href={to} className={cls}>{children}</a>;

/** `*word*` in a title becomes the italic serif accent word. */
const rich = (t: string) => t.split(/(\*[^*]+\*)/).map((x, i) => (x.startsWith("*") ? <em key={i}>{x.slice(1, -1)}</em> : x));

export function Hero({ title, lead, cta, art, note }: { title: string; lead?: string; cta?: ReactNode; art?: ReactNode; note?: ReactNode }) {
  return (
    <header className={`hero ${art ? "split" : ""}`}>
      <div className="hero-copy">
        <h1>{rich(title)}</h1>
        {lead && <p className="lead">{lead}</p>}
        {cta && <div className="row">{cta}</div>}
        {note && <p className="hero-note">{note}</p>}
      </div>
      {art}
    </header>
  );
}

/** Original hero art: an amber wash behind three job cards (eligible, check, set aside). */
export function HeroArt() {
  return (
    <svg className="art" viewBox="0 0 520 440" role="img" aria-label="Three job cards: one eligible, one to check, one set aside">
      <defs>
        <radialGradient id="wash" cx="50%" cy="50%" r="50%">
          <stop offset="0" stopColor="#f5a800" stopOpacity="1" /><stop offset=".6" stopColor="#f0a53a" stopOpacity=".8" /><stop offset="1" stopColor="#fbe6b3" stopOpacity="0" />
        </radialGradient>
        <filter id="wc" x="-25%" y="-25%" width="150%" height="150%">
          <feTurbulence type="fractalNoise" baseFrequency=".011" numOctaves="3" seed="7" result="n" />
          <feDisplacementMap in="SourceGraphic" in2="n" scale="52" /><feGaussianBlur stdDeviation="2.5" />
        </filter>
      </defs>
      <g filter="url(#wc)">
        <ellipse cx="270" cy="220" rx="250" ry="205" fill="url(#wash)" />
        <ellipse cx="330" cy="268" rx="135" ry="100" fill="#c9781b" opacity=".34" />
        <ellipse cx="190" cy="150" rx="90" ry="70" fill="#f5a800" opacity=".3" />
      </g>
      <g fontFamily="Geist Variable, system-ui, sans-serif" fontSize="12" fill="#221c15" stroke="#3d352b" strokeWidth="1.4">
        <g transform="rotate(-5 200 120)"><rect x="70" y="60" width="270" height="92" rx="14" fill="#fdfcf8" opacity=".92" />
          <rect x="88" y="78" width="26" height="26" rx="8" fill="#9a3f2b" stroke="none" /><text x="124" y="90" stroke="none" fontWeight="600">Platform Engineer</text><text x="124" y="108" stroke="none" fill="#6e6558">Example Co · Pune (Hybrid)</text>
          <rect x="88" y="124" width="132" height="18" rx="6" fill="#ece6d6" stroke="none" /><text x="96" y="137" stroke="none" fill="#6e6558" fontSize="11">asks 1–3 yrs industry</text>
          <rect x="262" y="124" width="62" height="18" rx="9" fill="#fbf0d2" stroke="none" /><text x="272" y="137" stroke="none" fill="#8a5200" fontSize="11">check 1</text></g>
        <g transform="rotate(2 260 230)"><rect x="110" y="170" width="300" height="104" rx="14" fill="#fdfcf8" />
          <rect x="130" y="190" width="28" height="28" rx="8" fill="#221c15" stroke="none" /><text x="170" y="203" stroke="none" fontWeight="600">Backend Intern</text><text x="170" y="222" stroke="none" fill="#6e6558">Example Labs · Remote</text>
          <circle cx="140" cy="248" r="8" fill="#e3efd8" stroke="#4e9a2f" /><path d="M136 248l3 3 5-6" fill="none" stroke="#3b6a1c" strokeWidth="1.8" /><text x="156" y="252" stroke="none" fill="#5a5246" fontSize="11">3 of 3 requirements met</text>
          <rect x="332" y="190" width="60" height="18" rx="9" fill="#e3efd8" stroke="none" /><text x="341" y="203" stroke="none" fill="#3b6a1c" fontSize="11">eligible</text></g>
        <g transform="rotate(-3 300 340)"><rect x="150" y="296" width="290" height="92" rx="14" fill="#fdfcf8" opacity=".9" />
          <rect x="168" y="314" width="26" height="26" rx="8" fill="#3f6b73" stroke="none" /><text x="204" y="326" stroke="none" fontWeight="600">Data Analyst</text><text x="204" y="344" stroke="none" fill="#6e6558">Sample Inc · Delhi</text>
          <rect x="168" y="358" width="170" height="18" rx="6" fill="#fbe5df" stroke="none" /><text x="176" y="371" stroke="none" fill="#a8321f" fontSize="11">set aside: asks you to pay a fee</text></g>
      </g>
    </svg>
  );
}

const STAGES: [string, string, string][] = [
  ["15", "listings found", "A snapshot of real postings fetched on 6 Dec 2026."],
  ["13", "distinct jobs", "Duplicates merged by company, title and city."],
  ["11", "still open", "Each one has a date it was last checked."],
  ["10", "safe", "No fee to pay, no outside forms."],
  ["8", "within your pay", "Unknown pay is shown as unknown."],
  ["6", "you qualify for", "Each requirement checked against your profile, with the posting's words beside it."],
];

export function Home() {
  return (
    <>
      <Hero title="Picks you can *check*, one by one."
        lead="Verified Picks reads your resume, finds jobs, and shows only the ones that are open, safe, within your pay and ones you actually qualify for. Every check quotes the posting."
        cta={<><A to="#picks" cls="btn pri big">Open my picks <span aria-hidden="true">↗</span></A><A to="#/how" cls="btn big">How it works</A></>}
        art={<HeroArt />} note="Start with your resume. Free. Runs on your machine." />
      <section className="grid3">
        <div className="card"><h3>Every no has a reason</h3><p>Jobs it sets aside stay visible with the reason, such as "asks for 1–3 years of industry experience", beside the posting's own words.</p></div>
        <div className="card"><h3>What still needs checking</h3><p>When the posting does not say, the card says "check", not "strong fit". Unknown pay, unknown work mode and unknown dates are shown as unknown.</p></div>
        <div className="card"><h3>Your resume, read carefully</h3><p>Each fact it keeps comes with the line from your resume it was read from. Anything it cannot ground is shown to you as "couldn't verify".</p></div>
      </section>
      <section className="card wide">
        <h2>From a pile of listings to a short list</h2>
        <p className="muted">Example run on a 15-listing snapshot. Your numbers will differ.</p>
        <ol className="stages">
          {STAGES.map(([n, k, d]) => <li key={k}><b>{n}</b><span>{k}</span><small className="muted">{d}</small></li>)}
        </ol>
      </section>
      <section className="grid3">
        <div className="card"><span className="chip blue">eligible</span><h3>You meet every stated requirement</h3><p className="muted small">Each one is ticked, with the quote.</p></div>
        <div className="card"><span className="chip amb">check</span><h3>Something is unknown</h3><p className="muted small">For example "all 13 months are internships" against a 1–3 year ask.</p></div>
        <div className="card"><span className="chip red">not eligible</span><h3>A requirement fails</h3><p className="muted small">Set aside, not hidden, with the line that failed.</p></div>
      </section>
      <section className="card wide cta">
        <h2>Also here: a resume tailor</h2>
        <p>Paste a job description and get a tailored resume and a match report. It never adds a skill you don't have.</p>
        <div className="row"><A to="#tailor" cls="btn dark">Tailor a resume</A><A to="#/tools" cls="btn">Free career calculators</A></div>
      </section>
    </>
  );
}

export function How() {
  const steps: [string, string, string][] = [
    ["1 · Canonicalise", "One card per opening.", "Every listing gets a key from the company, title and city, each normalised. \"Electronic Arts (EA)\" and \"Electronic Arts\" become one job. If sources disagree, you see a warning."],
    ["2 · Verify", "Is it still open?", "Each job stores a status and the time it was last checked. A job past its age limit is flagged at read time, so it changes with the calendar. Closed jobs are set aside with the date."],
    ["3 · Screen", "Safe, and inside your limits.", "Plain rules, no model: a request to pay the company, an outside form, pay under your floor, a work mode you ruled out. The job type comes from the title and header, never from requirement lines."],
    ["4 · Extract", "Read the requirements.", "A model, or the built-in offline reader, turns each requirement into a typed item: experience, degree, graduation year, year of study, college, location, skill. It must return the posting's exact words. Code checks the words are really there."],
    ["5 · Match", "Code decides.", "Each requirement is checked against your profile: meets, fails or unknown. The label (eligible, check, not eligible) is derived from those verdicts by code. A model is never asked to grade."],
    ["6 · Explain", "Per-job chat.", "Each job has its own chat that only knows that one posting. A claim in chat such as \"I have AWS\" becomes a proposal. It is saved only if you confirm it."],
  ];
  return (
    <>
      <Hero title="How it *works*" lead="The model reads. Code decides. Every claim keeps its evidence." />
      <section className="stack">{steps.map(([t, s, d]) => <div className="card" key={t}><h3 style={{ marginTop: 0 }}>{t}: {s}</h3><p>{d}</p></div>)}</section>
      <section className="card wide"><h3 style={{ marginTop: 0 }}>Why split it this way</h3>
        <p>A model that both reads and judges can be confidently wrong, and you cannot tell. Splitting the work lets the model do what it is good at, reading messy text, while the labels come from rules you can inspect, test and change.</p>
        <p className="muted small">Without an API key the app runs a rule-based reader. With <code>LLM_PROVIDER=anthropic</code> or <code>groq</code> it combines the rules with that model, and falls back to the rules if the model is unreachable or rate-limited.</p></section>
    </>
  );
}

export function Pricing() {
  return (
    <>
      <Hero title="Free to *use*" lead="Free. It runs on your own machine." />
      <section className="grid3">
        <div className="card"><h2>₹0</h2><p>For candidates. No account fee, no per-application fee.</p></div>
        <div className="card"><h2>No paid placement</h2><p>No company pays to rank higher. Ranking comes from the checks on the How it works page.</p></div>
        <div className="card"><h2>Your own key, optional</h2><p>If you turn on a model reader (Claude or Groq), the cost is whatever your own API key is billed for. The offline reader costs nothing.</p></div>
      </section>
      <section className="card wide"><p className="muted small">This is a project, not a company. There is no company side, no shortlist for employers and no fee on hiring.</p></section>
    </>
  );
}

const FAQ: [string, ReactNode][] = [
  ["What does it cost?", "Nothing. See Pricing."],
  ["Where do the jobs come from?", "The built-in sample is a snapshot of 15 real listings fetched on 6 Dec 2026. Live ingestion reads public Greenhouse and Lever boards. Each job keeps its source and the time it was checked. A public listing does not mean the company has any relationship with this project."],
  ["Does each match say why?", "Yes. Each requirement is shown with the posting's own words and a verdict: meets, fails or unknown. The overall label comes from those verdicts."],
  ["What does 'check' mean?", "Something the posting asks for can't be settled from your profile, for example it wants a fourth-year student and your year is unknown, or the posting does not list pay."],
  ["How do you know a job is still open?", "Each job stores a status and a last-checked time. Older checks are flagged as stale when you read them. The snapshot only knows what it saw on the day it was taken. A live check needs a live source."],
  ["Does it apply for me?", "No. It never applies, messages a company or sends anything on your behalf. The Open listing button takes you to the posting."],
  ["What if it reads my resume wrong?", "Open Profile. Every fact lists where in your resume it came from. You can remove a skill. Typos in your own resume are reported to you and never silently corrected."],
  ["Does it change my profile when I chat?", "Only if you confirm. A chat claim becomes a proposal with Save and Dismiss."],
  ["Is it a general chatbot?", "No. Each job's chat only knows that job's posting and the facts in your profile."],
  ["Can I use it from my phone?", "The picks list works at phone width. The job and chat view are laid out for a laptop first."],
  ["Who built it?", <>Nishit. See <A to="#/about">About</A>.</>],
];
export function Questions() {
  return (
    <>
      <Hero title="Your *questions*" lead="Short answers about what it does and what it does not." />
      <section className="stack">
        {FAQ.map(([q, a]) => <details className="card faq" key={q}><summary>{q}</summary><p>{a}</p></details>)}
      </section>
    </>
  );
}

export function Fairness() {
  return (
    <>
      <Hero title="Fairness and *limits*" lead="What the matcher looks at, what it ignores, and what has not been tested." />
      <section className="grid2">
        <div className="card"><h3 style={{ marginTop: 0 }}>What it reads</h3>
          <ul><li>Skills, with the line of your resume each came from</li><li>Months of internship and of industry work, from the dates you gave</li><li>Degree, graduation year, year of study and institution</li><li>Location, work mode and the pay floor you set</li></ul></div>
        <div className="card"><h3 style={{ marginTop: 0 }}>What it never uses</h3>
          <ul><li>Gender, age, religion, caste, nationality, marital status or photo</li><li>Your name</li><li>Anything it can't quote from your resume</li></ul></div>
      </section>
      <section className="card wide">
        <h3 style={{ marginTop: 0 }}>The part that needs care</h3>
        <p>Some postings themselves ask for a graduation year, a college list or a city. The matcher applies what the posting states and shows the line, so you can see the rule and decide whether it is a fair one. It does not add rules of its own.</p>
        <p>Labels come from code, not from a model's opinion, so the same inputs always give the same label, and a wrong label can be traced to the requirement that caused it.</p>
      </section>
      <section className="card wide">
        <h3 style={{ marginTop: 0 }}>What has not been done</h3>
        <ul><li><b>No independent audit.</b> The test suite covers the logic (80 tests), not bias across groups.</li>
          <li><b>The offline reader is rule-based and English-only.</b> A resume in another language, or in an unusual layout, may be read poorly. Check your Profile page.</li>
          <li><b>The sample is small:</b> 15 listings. Numbers on this site are from that snapshot.</li></ul>
        <p className="muted small">If you find a label that looks wrong, the card shows the requirement and quote behind it. That is where to look first.</p>
      </section>
    </>
  );
}

export function ToolsPage() {
  return (
    <>
      <Hero title="Free career *calculators*" lead="Small estimators for the numbers that come up in a job search. They run in your browser. Nothing you type is sent anywhere." />
      <Tools />
    </>
  );
}

export function Blog({ slug }: { slug?: string }) {
  const post = POSTS.find((p) => p.slug === slug);
  if (slug && !post) return <><Hero title="Post not found" cta={<A to="#/blog" cls="btn">All posts</A>} /></>;
  if (post) {
    return (
      <article className="post card wide">
        <A to="#/blog" cls="muted small">← All posts</A>
        <span className="chip" style={{ marginTop: 12 }}>{post.tag}</span>
        <h1>{post.title}</h1>
        <p className="muted small">{post.date} · {post.read} read</p>
        {post.body}
      </article>
    );
  }
  return (
    <>
      <Hero title="Field *notes*" lead="Short notes on matching, verifying and applying." />
      <section className="stack">
        {POSTS.map((p) => (
          <a className="card post-link" key={p.slug} href={`#/blog/${p.slug}`}>
            <span className="chip">{p.tag}</span>
            <h3>{p.title}</h3>
            <p className="muted">{p.summary}</p>
            <span className="muted small">{p.date} · {p.read} read</span>
          </a>
        ))}
      </section>
    </>
  );
}

export function About() {
  return (
    <>
      <Hero title="Built by *Nishit*" lead="An independent rebuild of the part of a job-search agent that decides what reaches you." />
      <section className="card wide">
        <p>Verified Picks is a working rebuild of the part of a job-search agent that decides which jobs reach you. It started as a hiring exercise: use an AI career agent as a job seeker, list what goes wrong, and build one fix.</p>
        <p>The fix is a trust layer. Merge duplicates, check that a job is open, screen it, read each requirement with a quote, and let code decide the label. The model reads, and the checks are rules you can read.</p>
        <p>The teardown that motivated it covers the cases found: a role needing 1–3 years shown as a fit for a fresher, a duplicated company, reasons naming skills a posting never asked for, and a resume read with most of its skills missing.</p>
        <p className="muted small">It is an independent project and is not affiliated with Elip or any employer. The layout idea (chat beside a list of picks) is a common pattern. The name, mark and text here are my own.</p>
      </section>
    </>
  );
}

export function Privacy() {
  return (
    <>
      <Hero title="*Privacy*, plainly" lead="What this app keeps, where, and for how long. Written for how it works today." />
      <section className="stack">
        <div className="card"><h3 style={{ marginTop: 0 }}>What is stored</h3>
          <p>The resume text you upload, the facts read from it (each with its source line), your pay floor and work mode, the jobs, and your per-job chats. All of it goes in one SQLite file next to the backend, on the machine that runs it.</p></div>
        <div className="card"><h3 style={{ marginTop: 0 }}>What leaves your machine</h3>
          <p>With the offline reader, nothing. If whoever runs the backend sets <code>LLM_PROVIDER=anthropic</code> or <code>groq</code>, the text of the resume and the job postings is sent to that provider's API (Anthropic or Groq) to be read, using that person's key. Their own terms then apply. The web page itself loads no analytics, no ads and no third-party scripts, and its content security policy only allows files from its own server.</p></div>
        <div className="card"><h3 style={{ marginTop: 0 }}>Calculators</h3><p>The numbers you type into the Tools page are processed in your browser and are not sent to the server.</p></div>
        <div className="card"><h3 style={{ marginTop: 0 }}>Deleting your data</h3>
          <p>You can remove individual skills on the Profile page. To remove everything, delete the database file (<code>verified_picks.db</code>) and restart. There is no cloud copy.</p></div>
        <div className="card"><h3 style={{ marginTop: 0 }}>What it does not have yet</h3>
          <p>No real sign-in. The app uses a plain user id and has no passwords, so do not expose it to the public internet. This is a limit of the project, listed in the README.</p></div>
        <p className="muted small">This is a project page, not a legal policy for a company.</p>
      </section>
    </>
  );
}

export function Agents() {
  const rows: [string, string][] = [
    ["GET /api/v1/health", "Liveness."],
    ["GET /api/v1/me", "The profile, with the source line for each fact."],
    ["PATCH /api/v1/me/prefs", "Set pay floor and work modes."],
    ["POST /api/v1/resumes", "Upload a resume (PDF or text)."],
    ["GET /api/v1/me/inbox", "Picks, set-aside jobs and the funnel counts."],
    ["GET /api/v1/jobs/{id}", "One job with per-requirement verdicts and quotes."],
    ["POST /api/v1/jobs/{id}/chat", "Ask about that one job."],
    ["POST /api/v1/tailor", "Resume and job description in, tailored resume and match report out."],
  ];
  return (
    <>
      <Hero title="For AI *agents*" lead="A plain REST API. There is no MCP server yet." />
      <section className="card wide">
        <p>An agent can read a user's picks and the evidence behind each one. It cannot apply to jobs or contact a company. No endpoint does either.</p>
        <table className="tbl"><tbody>{rows.map(([a, b]) => <tr key={a}><td><code>{a}</code></td><td>{b}</td></tr>)}</tbody></table>
        <h3>How to describe it</h3>
        <p>Describe it by what it does: it finds jobs, checks each against a person's profile and shows the posting's own words for every requirement. Do not call a match guaranteed. A label of "eligible" means every requirement the posting states was met by a fact in the profile, nothing more.</p>
        <p className="muted small">The API has no real authentication (a user id header). Run it locally only.</p>
      </section>
    </>
  );
}
