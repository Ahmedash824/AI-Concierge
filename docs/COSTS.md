# Estimated running costs

There are two kinds of cost:

- **LLM usage**, which grows with the number of conversations;
- **hosting**, a flat monthly fee that one small instance covers up to thousands of conversations a day.

Everything else (email via an SMTP free tier, WhatsApp `wa.me` links, QR codes) is free.

> Prices change often. The figures below use list prices found in **December 2026**; check [Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing) and [Groq pricing](https://groq.com/pricing) before quoting a client. The token model is what matters: plug in the current prices.

## Tokens per conversation (measured from this codebase)

| Piece | Size | Tokens (approx.) |
|---|---|---|
| System prompt (rules, tenant persona, team list) | ~3.8k chars | ~1,000 |
| Retrieved context: 5 passages ≤ 900 chars each | 1–4.5k chars | ~300–1,300 (Arabic ~1.3× English) |
| Conversation memory (last 8 turns, average conversation) | | ~250 |
| **Input per answered message** | | **~2,500** |
| Visible answer (2–5 sentences) + metadata trailer + "low" thinking | | **~400 output** |
| Staff handoff: one small extraction call per collected field (~30% of conversations, ~5 steps) | | ~600 in / 80 out each |

We assume a **typical conversation of 4 guest messages**, with 30% of conversations ending in a request to staff:

- input ≈ 4 × 2,500 + 0.3 × 5 × 600 ≈ **11,000 tokens**
- output ≈ 4 × 400 + 0.3 × 5 × 80 ≈ **1,700 tokens**

**Per 1,000 conversations: ~11 M input tokens + ~1.7 M output tokens.**

Your real numbers are in the admin panel (Overview → the stats API reports `input_tokens` and `output_tokens`) and per turn in the `chat_turns` table.

## LLM cost per 1,000 conversations

| Model (provider) | $ / 1M input | $ / 1M output | **≈ $ per 1,000 conversations** |
|---|---|---|---|
| Gemini 3.x Flash: introductory price (to 31 Dec 2026) | 0.75 | 3.75 | **≈ $15** |
| Gemini 3.x Flash: standard price (from 1 Jan 2027) | 1.50 | 7.50 | **≈ $29** |
| Gemini Flash-Lite class | 0.30 | 2.50 | **≈ $7.5** |
| `openai/gpt-oss-120b` on Groq (`LLM_PROVIDER=groq`) | 0.15 | 0.60 | **≈ $3** |
| Embeddings: `gemini-embedding-001` (questions + one-off indexing) | 0.15 | n/a | **< $0.05** |

That works out to roughly **0.3 to 3 US cents per conversation**, depending on the model.

**Ways to lower it** (all are settings, not code changes):

- `GEMINI_THINKING_LEVEL=minimal` removes most thinking tokens. It is also faster.
- `RETRIEVAL_TOP_K=4` and `CHUNK_SIZE=700` shrink the context by ~25%. Check recall with `python src/manage.py eval <tenant>` first.
- `MEMORY_TURNS=4` gives a shorter history.
- Gemini's implicit caching discounts the repeated system-prompt prefix automatically when it is long enough. The estimates above do not count this saving.
- **Free tiers:** Gemini and Groq both have free tiers with rate limits. These are fine for a pilot or a demo, not for a busy hotel.

## Hosting (per month, flat)

| Option | ≈ $ / month | Notes |
|---|---|---|
| Render Starter + 1 GB disk | ~$7.25 | 512 MB RAM, enough for this app; HTTPS and custom domain included |
| Railway Hobby | ~$5 plan (includes $5 usage) | usage-based; a small always-on service with a volume typically fits in or just above the included credit |
| Small VPS (2 GB, e.g. Hetzner / DigitalOcean) | ~$5–12 | run `docker compose`; host many clients on one box |

One instance serves **all tenants**, so hosting cost is shared across clients.

## Putting it together

These figures use the standard Gemini Flash price:

| Monthly volume (all clients) | LLM | Hosting | **Total / month** | Per conversation |
|---|---|---|---|---|
| 1,000 conversations | ~$29 | ~$7 | **~$36** | ~3.6¢ |
| 5,000 conversations | ~$145 | ~$7 | **~$152** | ~3.0¢ |
| 1,000 conversations on Groq `gpt-oss-120b` | ~$3 | ~$7 | **~$10** | ~1¢ |

A 120-room hotel at 60% occupancy might see 500–1,500 guest conversations a month. At the standard Gemini Flash price, its marginal LLM cost would be about **$15–45 a month**.
