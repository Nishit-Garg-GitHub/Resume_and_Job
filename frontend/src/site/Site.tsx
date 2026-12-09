import { useEffect } from "react";
import { About, Agents, Blog, Fairness, Home, How, Pricing, Privacy, Questions, ToolsPage } from "./pages";

const NAV: [string, string][] = [["/how", "How it works"], ["/pricing", "Pricing"], ["/questions", "Questions"], ["/fairness", "Fairness"], ["/tools", "Tools"], ["/blog", "Blog"], ["/about", "About"]];
const TITLES: Record<string, string> = { how: "How it works", pricing: "Pricing", questions: "Questions", fairness: "Fairness and limits", tools: "Career calculators", blog: "Blog", about: "About", privacy: "Privacy", agents: "For AI agents" };

export const isSiteHash = (h: string) => h === "" || h === "#" || h.startsWith("#/");

export default function Site({ hash }: { hash: string }) {
  const [page = "", slug] = hash.replace(/^#\/?/, "").split("/");
  useEffect(() => {
    document.title = (page ? `${TITLES[page] ?? "Nishit"} · ` : "") + "Nishit · Verified Picks";
    document.getElementById("site-scroll")?.scrollTo(0, 0);
  }, [page, slug]);

  const body =
    page === "" ? <Home /> : page === "how" ? <How /> : page === "pricing" ? <Pricing /> : page === "questions" ? <Questions /> :
    page === "fairness" ? <Fairness /> : page === "tools" ? <ToolsPage /> : page === "blog" ? <Blog slug={slug} /> :
    page === "about" ? <About /> : page === "privacy" ? <Privacy /> : page === "agents" ? <Agents /> : <Home />;

  return (
    <div className="site" id="site-scroll">
      <header className="topbar">
        <a className="logo-link" href="#/" aria-label="Nishit, Verified Picks home"><span className="mark">N</span><span className="wordmark">nishit<i>.</i></span></a>
        <nav aria-label="Site">
          {NAV.map(([to, label]) => <a key={to} href={"#" + to} aria-current={"/" + page === to ? "page" : undefined}>{label}</a>)}
        </nav>
        <a className="btn dark big" href="#picks">Open app <span aria-hidden="true">↗</span></a>
      </header>
      <main className="page">{body}</main>
      <footer className="foot">
        <div className="foot-row">
          <span className="logo-link"><span className="mark">N</span><span className="wordmark">nishit<i>.</i></span></span>
          <nav aria-label="Footer"><a href="#/privacy">Privacy</a><a href="#/agents">For AI agents</a><a href="#/fairness">Fairness</a><a href="#/questions">Questions</a></nav>
        </div>
        <p className="muted small">Built by Nishit as a rebuild concept. Not affiliated with Elip or any employer. Job data is a snapshot taken 6 Dec 2026.</p>
      </footer>
    </div>
  );
}
