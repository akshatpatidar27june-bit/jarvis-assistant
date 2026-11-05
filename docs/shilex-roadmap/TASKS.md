# SHILEX tasks

**Statuses:**
- `TODO`
- `IN_PROGRESS`
- `BLOCKED` (reason)
- `DONE` (evidence and commit)
- `DEFERRED` (reason)

**What DONE requires:**
- the code is in the repo;
- the scoped tests pass, with the command recorded;
- security, privacy and confirmation behaviour is checked;
- docs are updated;
- the next step is clear.

**Where a test result comes from:**
- unit test
- integration test (simulated)
- manual device test
- external approval (Google etc.)

Never mark Google approval DONE until Google actually approves it. IDs never change.

**Columns:** ID · priority (P0–P3) · status · depends on · what · files · acceptance · evidence / commit

## Phase 0 — Baseline and protection

- **BASE-001** · P0 · DONE · — · Record HEAD, working tree, hardware, baseline tests · `SESSION_STATE.md`
  - **Acceptance:** recorded.
  - **Evidence:** HEAD 4265c81; other session's uncommitted files listed; M2 16 GB, macOS 27.0.1; `uv run pytest -q` → 521 passed, 2 skipped, 2 deselected (live) on 2026-11-03 12:33; ruff, mypy, size OK.
- **BASE-002** · P0 · DONE · — · Create this tracker (7 files) and a pointer in `CLAUDE.md` · `docs/shilex-roadmap/*`, `CLAUDE.md`
  - **Acceptance:** files exist and all phases are seeded.
  - **Evidence:** this commit.
- **BASE-003** · P0 · DONE · — · Inventory of capabilities and architecture · `docs/ARCHITECTURE.md` (existing), MASTER_PLAN boundaries
  - **Acceptance:** documented.
  - **Evidence:** the 2026-11-03 audit report (scratchpad, shared with the owner) plus MASTER_PLAN.
- **BASE-004** · P0 · DONE · — · Audit the Google OAuth failure (classified) · `GOOGLE_OAUTH_RELEASE_CHECKLIST.md` §Audit
  - **Acceptance:** causes classified.
  - **Evidence:** see the checklist. The exact error codes were not logged by the app, so the classification comes from the messages the owner saw.
- **BASE-005** · P0 · DONE · — · Audit egress of private data to cloud models · DECISIONS D-003
  - **Acceptance:** findings recorded.
  - **Evidence:** confirmed by reading the code (`gmail_tools._summary_dict`, `mail/tools.py:132`, `briefing.py`).
- **BASE-006** · P1 · TODO · — · Data-flow diagrams and risk register · `docs/shilex-roadmap/MASTER_PLAN.md`
  - **Acceptance:** diagrams covering voice, tools, data and Google.
- **BASE-007** · P1 · TODO · QA-001 · Manual baseline of Mac voice/control success and latency · `TEST_MATRIX.md`
  - **Acceptance:** 20 commands timed on the M2.
- **BASE-008** · P2 · TODO · — · Make the app log exact OAuth error codes (redacted) on a failed sign-in · `integrations/google/auth.py`
  - **Acceptance:** a unit test covers the error-code parsing.

## Phase 1 — Local command router and local voice

- **LOC-001** · P0 · DONE · — · Deterministic local command grammar (EN/HI/Hinglish, whole utterance, multi-step → cloud) · `src/shilex/local/commands.py`
  - **Acceptance:** table tests pass; dictated text is never parsed.
  - **Evidence:** unit: tests/unit/test_local_commands.py (EN/Hinglish/Hindi table, multi-step → AI, dictation literal, 'write a poem'/'ek email likho' → AI); full suite 555 passed 2026-11-03.
- **LOC-002** · P0 · DONE · LOC-001 · Local runner: commands through `ToolExecutor` and policy (no second executor) · `src/shilex/local/runner.py`
  - **Acceptance:** approvals still apply; results are reported truthfully.
  - **Evidence:** unit: real ToolExecutor+policy via harness; Enter asks approval; not_found falls through to the AI online, reported offline.
- **LOC-003** · P0 · DONE · LOC-002 · `ai.command_mode` (cloud default / hybrid / local) plus the typed path; local fallback when the AI is offline · `config/schema.py`, `app/gateway.py`
  - **Acceptance:** cloud mode unchanged; typed commands work offline.
  - **Evidence:** unit: cloud mode online unchanged; hybrid local-first; offline works in every mode; local mode never sends. Device test still TODO (TEST_MATRIX).
- **LOC-004** · P1 · DONE · LOC-003 · Settings UI for the mode, and a truthful "local / cloud used" indicator · `VoicePanel.qml` / `AIPanel.qml`, `status`
  - **Acceptance:** UI test loads; the label is shown.
  - **Evidence:** Settings → AI → "Simple commands" (Cloud / Hybrid / Local only); `tests/ui` 13 passed 2026-11-03. Replies from local commands are tagged "(on this computer, no AI used)". A live 'cloud used' indicator in the status bar is still TODO under LOC-022.
- **LOC-005** · P1 · TODO · LOC-003 · Local spoken replies (macOS `say` / NSSpeechSynthesizer, Windows SAPI) for local results · `src/shilex/local/speech_out.py`
  - **Acceptance:** works offline; can be muted.
- **LOC-010** · P1 · TODO · — · Research local speech recognition on Apple Silicon (whisper.cpp / Core ML / Apple on-device Speech) and Windows · `EXPERIMENTS.md` E-001
  - **Acceptance:** licence, accuracy (EN/HI/Hinglish/GU), RAM, startup time measured.
- **LOC-020** · P1 · BLOCKED · LOC-010 · Local speech recognition provider, opt-in, model downloaded only on approval · `src/shilex/local/stt.py`
  - **Blocked:** needs a model choice and the owner's OK for the download size.
- **LOC-021** · P1 · TODO · LOC-020 · Single-mic arbitration: the local recogniser shares the `VoiceInput` stream (no double listening, no echo loops) · `audio/engine.py`
  - **Acceptance:** tests; idle CPU measured.
- **LOC-022** · P1 · TODO · LOC-020 · Voice fast path in hybrid mode; the model's duplicate tool call in the same turn is suppressed · `agent/routing.py`
  - **Acceptance:** no duplicate actions (test).
- **LOC-030** · P1 · TODO · LOC-020 · Dictation mode: "type …" captures literal text; commands are never executed from inside it · `src/shilex/local/`
  - **Acceptance:** tests, including injection phrases.
- **LOC-040** · P0 · TODO · LOC-020 · Offline emergency stop from local speech (keyword) that works when the network is down · `src/shilex/local/`, `agent/routing.py`
  - **Acceptance:** the stop matrix in TEST_MATRIX passes offline.
- **LOC-041** · P1 · TODO · — · Global stop hotkey as a backup · `ui/global_hotkey.py`
  - **Acceptance:** cancels tasks and pending approvals (test).
- **LOC-050** · P3 · DEFERRED · LOC-010 · Optional local LLM (Ollama / MLX) for ambiguous commands
  - **Deferred:** an experiment only after the benchmarks; no automatic large downloads.

## Phase 2 — Reliable computer control

- **CTRL-001** · P1 · TODO · — · Right-click and double-click (Mac AX/CGEvent, Windows UIA/SendInput) plus policy classification · `platform/*/ui_control.py`, `tools/builtin/ui_control.py`
  - **Acceptance:** unit tests; a manual Mac test.
- **CTRL-002** · P1 · TODO · — · Mouse-wheel scroll and per-pane scroll · same files
  - **Acceptance:** tests.
- **CTRL-003** · P2 · TODO · — · Drag and drop, guarded (approval when the target is unknown) · same
  - **Acceptance:** tests.
- **CTRL-004** · P1 · TODO · — · List, focus and switch windows · `platform/*`
  - **Acceptance:** tests; manual check.
- **CTRL-005** · P1 · TODO · — · Browser tab list, select and navigate · `platform/*`
  - **Acceptance:** tests.
- **CTRL-006** · P2 · TODO · — · Multi-display capture and per-display coordinate mapping · `platform/*/screen.py`, `app/live_screen.py`
  - **Acceptance:** tests; manual check with 2 displays (hardware?).
- **CTRL-007** · P1 · TODO · — · Detect when an app has finished (output stability plus app signals); prevent double submits · `agent/computer.py`
  - **Acceptance:** a simulated ChatGPT test uses fewer steps.
- **CTRL-008** · P1 · TODO · — · Screen model: hierarchy, paging past 80 controls, numbered/ordinal targets · `platform/*/ui_control.py`, `agent/planner.py`
  - **Acceptance:** tests.
- **CTRL-009** · P1 · TODO · — · Negative tests:
  - cancel mid-task;
  - permission refused;
  - focus change;
  - prompt injection on a page;
  - an unauthorised destructive step;
  - network drop;
  - app crash;
  - duplicate intent.

  **Files:** `tests/`. **Acceptance:** all pass.
- **CTRL-010** · P2 · TODO · CTRL-007 · Allow-listed, approval-gated "run project checks" · new
  - **Acceptance:** the owner decides first (Q-2).

- **CTRL-011** · P1 · TODO · — · System settings tools (Mac first, Windows aligned): Focus/Do Not Disturb, Wi-Fi, Bluetooth, dark mode, brightness, with policy classification · `platform/*`, `tools/builtin/`
  - **Acceptance:** unit tests plus a manual Mac test.
  - **Requested by:** the owner, 2026-11-03 ("all the Mac settings").
- **CTRL-012** · P0 · DONE · — · App notices wait until the assistant finishes speaking (they made Gemini cut itself off; 9 times in one run) · `ai/session.py`
  - **Evidence:** `tests/integration/test_conversation.py::test_app_notices_wait_until_the_assistant_finishes_speaking`; full suite (see SESSION_STATE). Device re-check TODO.
- **CTRL-013** · P1 · DONE · — · No step-by-step commentary from screen tasks (only approvals and the result) · `agent/routing.py`, `ai/instructions.py` v50
  - **Evidence:** `test_screen_routing::test_no_step_by_step_commentary_only_approvals_and_the_result`.
- **CTRL-014** · P1 · DONE · — · After sending, the planner must see an empty input box and a NEW reply before "done"; an unusable planner reply gets a format reminder (and is logged, 80 characters) · `agent/computer.py`, `agent/planner.py`
  - **Evidence:** `test_computer_agent::test_after_sending_old_answers_dont_count_and_bad_replies_get_a_reminder`.
  - **Limit:** the check is in the prompt only; a deterministic check is part of CTRL-007.
## Phase 3 — Connect Google (no Shilex account)

- **GOOG-001** · P0 · DONE · — · Inventory the current OAuth implementation and scopes · checklist §Inventory
  - **Evidence:** read `integrations/google/auth.py` and `accounts.py`.
- **GOOG-010** · P1 · TODO · — · Re-check Google's current scope classes in the official docs (gmail.send, readonly, compose, modify; Calendar; Contacts) · checklist
  - **Acceptance:** each class cited with a date.
- **GOOG-020** · P1 · TODO · GOOG-010 · Per-capability incremental consent (Gmail send / Gmail read / Calendar / Contacts), revocable separately · `integrations/google/*`
  - **Acceptance:** tests assert the scopes for each feature.
- **GOOG-021** · P1 · TODO · GOOG-020 · Revoking one permission disables only the features that depend on it, with actionable UI · same
  - **Acceptance:** tests.
- **GOOG-022** · P2 · TODO · — · Confirm loopback redirect, PKCE, state and exact redirect checks (existing installed-app flow) · `auth.py`

- **GOOG-023** · P0 · DONE · — · Google sign-in can always be cancelled (Cancel/Escape in the dialog, "Cancel sign-in" on the card and in Settings); Google's refusal ("This app is blocked", access_denied) is explained instead of a 10-minute wait · `integrations/google/loopback.py`, `auth.py`, QML
  - **Evidence:** `tests/unit/test_google_sign_in_cancel.py` (cancel, timeout, code/error redirect, refusal message, connector cancel); the real flow still sends PKCE S256, offline access and the account chooser (checked by hand).
  - **Limit:** "This app is blocked" itself is Google's decision: while the app is in Testing, only Gmail accounts added as test users in Google Cloud can sign in (GOOG-040).
  - **Acceptance:** mocked flow tests.
- **GOOG-030** · P1 · BLOCKED · MAIL-001, GOOG-020 · Turn "Connect Google" back on (`GOOGLE_SIGN_IN`)
  - **Blocked:** the data boundary must come first; the owner decides.
- **GOOG-040** · P1 · BLOCKED · — · Owner's Google Cloud work: dev and prod projects, branding, domain, privacy policy, scopes, demo video, submission
  - **Blocked:** owner-only. See the checklist.
- **GOOG-041** · P1 · BLOCKED · GOOG-040 · Google verification approved
  - **Blocked:** external (Google).

## Phase 4 — Gmail local-first

- **MAIL-001** · P0 · TODO · — · Data boundary:
  - Gmail and IMAP bodies, snippets and addresses are not returned to cloud models by default;
  - local extractive summary instead;
  - an opt-in setting for the current behaviour.

  **Files:** `gmail_tools.py`, `mail/tools.py`, `briefing.py`. **Acceptance:** mocked-HTTP egress tests prove nothing leaves.
- **MAIL-002** · P1 · TODO · MAIL-001 · Local extractive summary (sender, subject, key sentences) with no fabrication · `src/shilex/local/summary.py`
  - **Acceptance:** fixture tests.
- **MAIL-003** · P2 · TODO · MAIL-002 · Optional compact on-device model for better summaries · `EXPERIMENTS.md` E-003
  - **Acceptance:** accuracy and RAM on the M2.
- **MAIL-004** · P1 · TODO · MAIL-001 · The UI states truthfully when the internet is needed (fetching) and when it isn't (summarising) · UI
  - **Acceptance:** UI text.
- **MAIL-005** · P1 · TODO · — · Redaction tests: no email content or tokens in logs, telemetry or diagnostics · `tests/`
  - **Acceptance:** pass.

## Phase 5 — NVIDIA experiment

- **NVID-001** · P2 · TODO · — · Research NIM/API Catalog models: tool calls, limits, pricing, terms · `EXPERIMENTS.md` E-004
  - **Acceptance:** cited facts.
- **NVID-002** · P3 · TODO · NVID-001 · Off-by-default NVIDIA adapter behind the provider abstraction; private data never routed · `integrations/other_ai/`
  - **Acceptance:** isolation tests.
- **NVID-003** · P3 · TODO · NVID-002 · 10-task planning benchmark vs the current providers; GO/NO-GO · `EXPERIMENTS.md`
  - **Acceptance:** measured results.

## Phase 6 — NotebookLM

- **NOTE-001** · P3 · TODO · — · Feasibility from official docs (personal vs Enterprise API) · `EXPERIMENTS.md` E-005
  - **Acceptance:** a verdict with citations.
- **NOTE-002** · P3 · DEFERRED · NOTE-001 · A minimal official connector, only if justified
  - **Deferred:** waits for the verdict.

## Phase 7 — Integration and QA

- **QA-001** · P1 · TODO · — · Repeatable 10-task real-device benchmark (Mac) · `TEST_MATRIX.md`
  - **Acceptance:** results with dates.
- **QA-002** · P1 · TODO · LOC-040 · Offline (airplane mode) 20-command matrix · `TEST_MATRIX.md`
  - **Acceptance:** no provider calls.
- **QA-003** · P2 · BLOCKED · — · Windows real-PC round
  - **Blocked:** needs the owner's PC run via JARVIS Test.
- **QA-004** · P1 · TODO · — · Latency p50/p95: speech end → intent → first action → verified · `TEST_MATRIX.md`
  - **Acceptance:** measured on the M2.
- **QA-005** · P1 · TODO · — · Packaging: include the `livekit` and EventKit libraries in the PyInstaller spec (no publishing) · `packaging/`
  - **Acceptance:** a local build starts (when the owner asks for a rebuild).
- **QA-006** · P1 · TODO · — · Docs: permissions, model sizes, settings, privacy, release notes · `docs/`
  - **Acceptance:** updated.
