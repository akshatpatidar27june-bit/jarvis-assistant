# SHILEX master plan: local-first hybrid assistant

Source: the owner's "master implementation prompt" (2026-11-03). This file is the
durable copy. **Repository files are the source of truth, not an agent's memory.**
Work state lives in `TASKS.md` (checklist).

## Recovery rule (every fresh session)

Before acting on a new instruction:
1. Read `CLAUDE.md`, this file, `TASKS.md`, `DECISIONS.md`.
2. Run `git status --short` and `git log -5 --oneline`, and check the real test status.
3. Reconcile the task statuses with the code and evidence. An earlier "done" isn't proof.
4. Resume the first unblocked task, in dependency order.

Don't ask the owner to paste the prompt again.

## Product decisions (non-negotiable)

1. **Local-first, not local-only.**
   - Everyday computer actions work offline, with no AI API call, wherever feasible: opening and switching apps, windows and tabs, scrolling, clicks, typing and dictation, emergency stop.
   - Web search, online sites, Gmail/Calendar/Contacts fetches and cloud reasoning still need the internet.
2. **Command vs content.** "Open ChatGPT" is understood and launched locally; using ChatGPT itself needs the internet. Never equate the two.
3. **Keep Gemini Live** as a working path. The local route is added beside it. No big rewrite, and no silent loss of any capability: voice, multilingual, email, calendar, WhatsApp, memory, screen, computer agent.
4. **No mandatory local LLM for simple commands.** Use deterministic grammar plus OS-native actions. A local model is an opt-in experiment, used only when benchmarks justify it.
5. **Languages:** English, Hindi, Hinglish, Gujarati. Measure the real quality; claim nothing without tests.
6. **"Connect Google" is not a Shilex account.** It's a flow granting Gmail, Calendar and Contacts. No Shilex user accounts at this stage.
7. **Google user data stays local by default.**
   - Never by default: Gmail bodies, contacts, calendar descriptions or tokens go to the Gemini free tier or any other cloud LLM.
   - Never: confidential email on an unpaid Gemini tier.
   - Gmail summaries are done locally first.
8. **No OAuth circumvention:** no cookies or scraping, no fake verification, no unofficial NotebookLM APIs, no embedded WebView sign-in, no copying tokens.
9. **Security invariants:**
   - policy and approvals;
   - typed recipient validation (never guess a recipient);
   - cancellation semantics;
   - OS permissions;
   - data boundaries;
   - redacted audit logs.

   Model output is untrusted, never an authorisation.
10. **No mandatory AI keys for offline controls.** Today's bring-your-own-key setup stays for the cloud features. No invented "free API via provider login".
11. **Owner approval required** before any of these: purchase, billing, publishing, OAuth submission, domain change, real email sending, account creation, production keys, push or deploy. Tests use mocks.

## Architecture boundaries

- **One protected executor.** Every action, local or cloud-initiated, goes through `ToolExecutor` → `PolicyEngine` → `ConfirmationService`. No second, unprotected path.
- **Local command router** (`src/shilex/local/`):
  - Takes text (typed today; local speech recognition later) and makes deterministic, whole-utterance matches.
  - Anything multi-step or ambiguous goes to the cloud path (or reports that it's unavailable).
  - Text being dictated is never parsed for commands.
- **Command mode** (`ai.command_mode`):
  - `cloud`: today's behaviour, the default until benchmarks.
  - `hybrid`: simple commands run locally first.
  - `local`: never sends anything to the cloud.
  - In every mode, simple typed commands still run locally when the AI is offline. That only adds capability; it removes nothing.
- **Microphone ownership:** a single owner (`VoiceInput`). The local speech recognition (LOC-020+) must share it, not open a second stream.
- **Stop:**
  - voice stop from the transcript (done);
  - Stop button (done);
  - a local keyword spotter for offline stop (LOC-040, needs local speech).
- **Google data boundary** (MAIL-001):
  - Tools that fetch Google/IMAP content must not hand bodies or snippets to cloud models by default. They summarise locally and give the model only safe metadata, or nothing.
  - This is a prerequisite for restoring Connect Google (GOOG-030).
- **Providers** (Gemini Live, other-AI router, an optional NVIDIA adapter later): behind the same abstractions; experimental ones off by default.

## Phases

| Phase | Goal | Gate |
|---|---|---|
| 0 | Audit, baseline, tracker | Capabilities and baseline documented; all tasks seeded |
| 1 | Local command router plus local voice pipeline | Offline: common commands and dictation run with no cloud request; stop and approvals reliable; limits reported |
| 2 | Reliable computer control | 20 routine commands + 10 multi-step workflows measured (success, latency, CPU/RAM, unintended actions, cancellation) |
| 3 | Connect Google (no Shilex account) | Mocked auth lifecycle, minimal scopes, revocation, no secret leak, reviewer-ready checklist |
| 4 | Gmail local-first read and summary | No-cloud summary on fixtures; data boundary proven by egress tests |
| 5 | NVIDIA experiment | Isolated, off-by-default adapter; benchmark; GO/NO-GO |
| 6 | NotebookLM feasibility | Evidence-backed verdict; no false integration claims |
| 7 | Integration, launch gates, UX | Full suite, offline matrix, latency p50/p95 vs baseline, honest summary |

## Non-regression gates (every change)

- Full suite green:
  ```
  QT_QPA_PLATFORM=offscreen uv run pytest -q
  ```
  plus ruff, mypy and `scripts/check_module_size.py`.
- These keep working:
  - Gemini Live;
  - WhatsApp recipient safeguards;
  - Gmail/Calendar/Contacts code paths (even while disabled);
  - memory;
  - screen;
  - agent routing;
  - confirmations;
  - voice stop;
  - the Ed25519 updater;
  - Android (`android/` is untouched by desktop work).
- New behaviour goes behind flags. Defaults change only after measured non-regression.
- Commit locally in small pieces. **No push** without owner approval.
