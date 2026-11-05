# Test matrix

**Labels:**
- **U:** unit test
- **S:** simulated integration
- **D:** manual device test
- **E:** external

Every result has a date and hardware.

## Baseline (2026-11-03, MacBook Air M2 16 GB, macOS 27.0.1)

- **U/S:** `QT_QPA_PLATFORM=offscreen uv run pytest -q` → 521 passed, 2 skipped, 2 deselected (live-API tests not run).
- **D (from the logs, 2026-11-03):**
  - Two ChatGPT screen tasks completed end to end. Each planning step took about 1–5 s with Claude Sonnet.
  - Voice approvals worked.
  - Two real interruptions worked over the speakers (echo cancellation on).
  - "Always allow" not tried yet.
- **Windows:** not tested this round (BLOCKED, QA-003).

## Local commands (LOC-001..003)

Columns: command (EN / HI / Hinglish) · mode · online/offline · expected · result

| Command | Mode | Network | Expected | U | D |
|---|---|---|---|---|---|
| "open Notes" / "Notes kholo" / "नोट्स खोलो" | any | offline | `open_application` runs locally, no AI call | ✓ (unit) | TODO |
| "scroll down" / "neeche scroll karo" | hybrid/local | any | `ui_scroll` down | ✓ | TODO |
| "new tab" / "next tab" / "go back" | hybrid/local | any | `ui_key` with the right combo | ✓ | TODO |
| "type hello and send it" | any | any | literal text typed, nothing sent (no execution from dictation) | ✓ | TODO |
| "open ChatGPT and ask …" | hybrid | online | goes to the cloud (multi-step) | ✓ | TODO |
| any unmatched sentence | local | offline | says it's not available locally; no cloud call | ✓ | TODO |
| "press enter" | any | any | approval required (policy) | ✓ | TODO |

## Stop matrix (LOC-040, QA-002): all TODO for offline

During: scrolling · a long plan · a page loading · before submitting · while speaking · after a network drop
