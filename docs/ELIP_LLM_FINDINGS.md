# Which LLM does Elip use?

**Short answer: it can't be determined from the outside, and this repo doesn't guess.**

Checked on 6 Dec 2026, signed in as a normal user, using only what the browser already receives.

## What was checked

| Where | Result |
|---|---|
| All ~75 JavaScript bundles served by `app.tryelip.ai` | No model id or provider SDK. Hits were false positives: "Claude Cowork" is an Elip feature (an MCP integration page at `/mcp/claude-cowork`), "OpenAI" appears in a capitalization dictionary, "GPTBot"/"PerplexityBot" in a bot filter, "vertex" in the PostHog recorder (WebGL), `blog.llamaindex.ai` in a list of article domains. |
| Network traffic during chat | The browser only calls Elip's own API (`alumini-api.tryelip.ai/api/v1/...`); chat posts to `/api/v1/jobs/chat`. No direct calls to any model provider. |
| Response bodies of the user's own chat history (`/api/v1/pipeline/session/.../messages`) | Fields: id, seq, kind, text, rich, role, cards, suggestions, search_state (criteria, yoe_min/max, workplace_type), turn_id… No `model`, `provider` or token-usage fields. |
| Response headers | Only `content-type` is exposed cross-origin; nothing provider-specific. |

## Conclusion

The model runs server-side behind Elip's API and leaves no fingerprint in the client. The only remaining way would
be to get the chatbot to describe its own setup, which wasn't attempted: self-reports from models are unreliable,
and probing a company's system that way isn't appropriate without their permission.

If it matters for the conversation with Elip, ask them directly. It doesn't change the design here: the readers
in `backend/app/llm` are provider-agnostic, and grounding works the same with any model.

## Other things visible from the client (not tested further)

- The public bundle includes routes named `/chat/debug`, `/resume-coach/debug` and `/admin/tools`. Their presence
  in client code isn't a vulnerability by itself; worth confirming the server enforces authorization on whatever
  they call. Not visited.
- Elip runs an MCP server ("Elip MCP") and a "Claude Cowork" integration, plus Telegram (`t.me/elip_ai_bot`) and
  WhatsApp entry points.
- Analytics still go to the previous product's domain (`e.trytejas.ai`); errors go to Sentry.
