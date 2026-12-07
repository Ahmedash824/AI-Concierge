# Voice and talking-avatar front end: integration plan

**Status:** plan only, nothing implemented yet. The current code is already shaped so this can be added as **another front end**, not a rewrite.

## Goal

A guest taps a microphone, or stands in front of a lobby kiosk, and talks to a life-like avatar in Arabic or English. The avatar answers from the same knowledge base, shows the same catalog cards, and hands requests to the same teams.

Candidate providers:

- **HeyGen Interactive Avatar**
- **D-ID Agents / Streams**
- **Simli**
- plain **TTS + STT** with no face, as the cheapest option

## Why the current design already fits

| Need | Already in place |
|---|---|
| UI-agnostic brain | `ChatEngine.run()` is an async generator of `token` events, then one `done` result (answer, suggestions, actions, catalog cards, handoff state). It knows nothing about HTML. |
| One API for every front end | `POST /api/v1/{tenant}/chat` with `stream: true` returns SSE. The web chat, the widget and a future avatar all call it. |
| Text-only conversation state | Handoff flows (collecting name, phone, dates…) are plain text turns kept in the server session, so they work by voice unchanged. |
| Clean speakable text | `StreamFilter` already strips citations and the metadata trailer before tokens leave the server. |
| Page-level hooks | The guest page exposes `window.Concierge.{open, close, send, language}`, so an avatar layer on the same page can drive the chat and mirror it. |
| Per-tenant config | `tenant.yaml` is the natural home for avatar and voice IDs; the strict schema means adding a block is a deliberate change. |

## Architecture

```
 mic ──► STT ──► text ─┐                                      ┌─► text chat (existing UI)
                       ▼                                      │
              POST /api/v1/{t}/chat  (stream, voice=true) ────┤
                       │  SSE: token… sentence… done          │
                       ▼                                      └─► catalog cards / buttons on screen
              sentence buffer ──► avatar.speak(sentence)  (provider in "repeat" mode, its own LLM OFF)
```

Key rule: **the avatar provider never runs its own LLM.** We use each provider's "repeat / speak this text" mode. Answers stay grounded, logged, rate-limited and tenant-branded in one place.

## Changes needed (backend: small)

1. **`voice: bool` in `ChatIn`.** When true:
   - add a prompt rule: "spoken reply: 1–3 short sentences, no lists, no markdown, spell out prices and times naturally";
   - lower `max_tokens`.
2. **A `sentence` SSE event.** The server segments the filtered stream on `. ! ? ؟ ،` and newlines, then emits whole sentences. The avatar can start speaking after the first sentence, at roughly first-token time + 300 ms.
3. **Session-token endpoint `POST /api/v1/{tenant}/avatar/session`.** It exchanges our server-side provider API key for a short-lived client token (HeyGen streaming token, D-ID session, or Simli session) and applies the same rate limits as chat. **API keys never reach the browser.**
4. **Schema: an optional `avatar:` block in `tenant.yaml`.**
   ```yaml
   avatar:
     provider: heygen            # heygen | did | simli | tts
     avatar_id: "…"
     voices: {en: "…", ar: "…"}  # Arabic voice per provider; Egyptian vs Gulf if offered
     idle_prompt: {en: "Tap to talk", ar: "اضغط للتحدث"}
   ```
5. **Logging:** add `channel` (`web` / `voice` / `kiosk`) to `ChatTurn` so stats can be split by front end.

## Changes needed (front end: new module)

- `src/web/static/js/avatar.js`, loaded only when the tenant has an `avatar` block:
  - **Video:** WebRTC video element, using the provider SDK.
  - **Speech-to-text:**
    1. Browser Web Speech API (`ar-EG` / `en-US`), which is free but quality varies by browser.
    2. Server STT (Gemini Live audio, or Whisper on Groq) for kiosks and Safari.
  - **Barge-in:** when the guest starts talking, stop TTS (`avatar.interrupt()`) and cancel the SSE stream.
  - **Language:** take it from the last `done.language`, then switch the voice and STT locale.
  - **Screen:** catalog cards, chips and the request reference still appear on screen next to the avatar; voice alone is poor for prices and confirmations.
- **Kiosk mode:** `/t/{tenant}?kiosk=1`. Full screen, avatar first, auto-reset the session after 60 s idle, and no stored history.

## Provider comparison (to validate during a spike)

| | HeyGen Interactive | D-ID | Simli | TTS only |
|---|---|---|---|---|
| Arabic voice | check voice list (Egyptian/Gulf?) | via Microsoft/ElevenLabs voices | bring-your-own TTS | Gemini/Azure/ElevenLabs Arabic |
| Latency to first speech | ~1–2 s after text | ~1–2 s | lowest (designed for real-time) | ~300–600 ms |
| "Repeat our text" mode | yes (task type *repeat*) | yes (text script) | yes | n/a |
| Pricing model | per streaming minute | per minute / credits | per minute | per character |
| Fit | premium lobby kiosk | web + kiosk | cost-sensitive real time | mobile, accessibility |

## Latency budget (target: avatar starts speaking within 3 s)

| Step | Budget |
|---|---|
| End-of-speech detection + STT | 400–800 ms |
| Retrieval + first LLM token (Gemini Flash, thinking low) | ≤ 1.5 s |
| First sentence complete | +300 ms |
| Avatar TTS + lip-sync first frame | 500–1,000 ms |

## Privacy and safety

- Show a microphone consent prompt. Audio is not stored, only the transcript, the same as text chat.
- Keep the card-number masking and "no payment details" rules; they apply to transcripts too.
- In kiosk mode, end the session after idle so the next guest never sees the previous one.

## Rollout plan

1. **Spike, about 2 days:**
   - add a `sentence` event;
   - prototype HeyGen and Simli in repeat mode with Arabic and English voices;
   - measure latency and voice quality with 10 real questions.
2. **MVP, about 1 week:**
   - `voice` flag, the session-token endpoint, `avatar.js`, the schema block and the `channel` column;
   - one provider behind an interface (`AvatarProvider.create_session()`), mirroring `stores/llm` (Interface + Enums + ProviderFactory + `providers/`).
3. **Kiosk, about 3 days:** kiosk mode, idle reset, barge-in, wake button.
4. **Second provider and costs:** add the second provider, then extend [COSTS.md](COSTS.md) with per-minute avatar costs. These usually cost more than the LLM.
