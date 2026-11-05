# Decisions (newest last)

## D-001 · 2026-11-03 · Local commands are deterministic grammar, not a local LLM

- **Decision:** simple commands (open or switch to an app, scroll, press safe keys, tab actions, typing literal text) are matched by whole-utterance grammar in `src/shilex/local/`. They run through the existing `ToolExecutor`, so policy and approvals apply.
- **Alternatives considered:**
  - a local LLM (Ollama/MLX): slower, large downloads, non-deterministic;
  - letting Gemini decide everything (today): no offline support, cloud latency.
- **Rejected:** a separate executor for local commands. It would bypass policy.
- **Tradeoff:** narrow coverage. Anything unmatched still goes to Gemini (hybrid), or the app says the request isn't available offline (local mode).

## D-002 · 2026-11-03 · Command mode defaults to `cloud`; offline fallback is always on

- **Decision:** `ai.command_mode` = `cloud` (today's behaviour), `hybrid` or `local`. Simple typed commands run locally when the AI isn't connected, in every mode. Before, they just failed with "AI isn't connected", so this only adds capability.
- **Why:** don't change defaults before benchmarks (master plan B.3).

## D-003 · 2026-11-03 · Email content reaching cloud models is a confirmed risk; it gates Connect Google

- **Findings, from the code:**
  - `gmail_tools._summary_dict` returns message bodies, and `gmail_search` returns snippets, to the Gemini Live model.
  - `mail/tools.py` (IMAP) returns bodies.
  - `briefing.py` sends senders and subjects.
  - Gmail is inactive while `GOOGLE_SIGN_IN = False`. **IMAP is active today.**
- **Decision:** before re-enabling Connect Google (GOOG-030), implement MAIL-001: by default the model gets only what it needs (e.g. counts, safe metadata) or a local summary, with egress tests.
- **Open for the owner:** apply the same boundary to IMAP email now (recommended), or keep today's behaviour behind a clear setting.

## D-004 · 2026-11-03 · Voice fast path waits for local speech recognition

- **Decision:** Gemini's transcript arrives only when the model already answers, and it needs the cloud. So the voice fast path (LOC-022) and offline stop (LOC-040) wait for a local recogniser (LOC-020).
- **Done this session:** the typed / command-bar path.
