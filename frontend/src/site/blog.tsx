import type { ReactNode } from "react";

export type Post = { slug: string; title: string; tag: string; date: string; read: string; summary: string; body: ReactNode };

export const POSTS: Post[] = [
  {
    slug: "one-job-listed-twice",
    title: "Why the same job shows up twice, and how to merge it",
    tag: "How it works", date: "6 Dec 2026", read: "3 min",
    summary: "Company names are written many ways. A job board that treats each spelling as a new company shows you the same opening twice.",
    body: (<>
      <p>"Electronic Arts" and "Electronic Arts (EA)" are the same company. A system that compares the two strings sees two employers, so one opening appears as two cards, each scored on its own.</p>
      <p>Verified Picks gives every job a key before anything else happens: the company, the title and the city, each normalised. Normalising means lowercasing, dropping brackets like "(EA)", mapping known short names to the full name, and removing numbered suffixes such as "Trainee-1". Two listings with the same key become one job with two sources.</p>
      <h3>What a merge must not do</h3>
      <p>If the two sources disagree, for example one says on-site and the other hybrid, the merge keeps both facts and shows a warning. It never picks one quietly.</p>
      <h3>How to check your own list</h3>
      <p>Sort your saved jobs by company, then look for neighbours that differ only by a bracket, a suffix, or "Ltd" and "Limited". Those are the duplicates.</p>
    </>),
  },
  {
    slug: "internship-is-not-a-job-type",
    title: "When the word 'internship' appears in a requirement, it is not the job type",
    tag: "Matching", date: "6 Dec 2026", read: "3 min",
    summary: "\"Internship or project experience with ML frameworks\" is a skill requirement. Read as a job type, it files an engineer role under internships.",
    body: (<>
      <p>Take the line "Internship or project experience with AI / ML or LLM frameworks". It asks for evidence of a skill. Any system that searches the whole posting for the word "internship" will label the role an internship, and a fresher who filtered for internships will see it as a fit.</p>
      <p>Verified Picks reads the job type from the title and the header of the posting only, never from requirement lines. When neither says, the type stays <em>unknown</em>, and an unknown is shown as unknown.</p>
      <h3>The same trap with years</h3>
      <p>"1–3 years of industry experience" is a number you can check against your months of work. Internship months are counted apart from industry months, so a candidate with thirteen months of internships is told "all of your experience is internships" rather than being told they qualify.</p>
    </>),
  },
  {
    slug: "check-before-you-apply",
    title: "Five checks before you spend an evening on an application",
    tag: "Job search tactics", date: "6 Dec 2026", read: "4 min",
    summary: "A short list you can run by hand on any job in under two minutes.",
    body: (<>
      <ol>
        <li><b>Is it still open?</b> Open the apply link in a fresh window. A redirect to a search page or an error means it is gone. Note the date you checked.</li>
        <li><b>Is the experience ask something you can meet?</b> "1–3 years" means industry years. Count them.</li>
        <li><b>Do the degree, year and college lines include you?</b> Some postings name a graduation year or a list of institutes.</li>
        <li><b>Does the pay and work mode match what you will accept?</b> If the pay is not listed, treat it as unknown. Do not assume it clears your floor.</li>
        <li><b>Does it ask you to pay?</b> A registration or training fee is a red flag. Stop there.</li>
      </ol>
      <p>These are the same five stages the app runs for you: verify, screen, extract, match, and a quote from the posting for each one.</p>
    </>),
  },
  {
    slug: "a-reason-needs-a-quote",
    title: "A match reason is only worth reading if it can quote the posting",
    tag: "Trust", date: "6 Dec 2026", read: "3 min",
    summary: "\"Matches your Python skills\" is a claim. A quote from the posting is evidence.",
    body: (<>
      <p>A one-line reason like "meets your FastAPI skills" feels useful. If the posting never mentions FastAPI, it is noise that sounds like help.</p>
      <p>In Verified Picks a language model may read a requirement, but it must return the exact words from the posting as evidence. Code checks that the words really appear in the text. If they do not, the requirement is dropped. A reason can then only cite a requirement that exists.</p>
      <p>The same rule runs on your resume: a skill, school or company is accepted only with a verbatim line from the file. Anything it cannot ground is shown to you as "couldn't verify", not saved as fact.</p>
    </>),
  },
];
