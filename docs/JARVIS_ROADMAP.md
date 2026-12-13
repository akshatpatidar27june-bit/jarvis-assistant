JARVIS Roadmap

## Delivery checklist · 13 December 2026

The Linux Cloud run uses an isolated profile and sample data. The platform columns
below track individual workflows on real apps and accounts. Automated test results
are listed separately. Earlier Windows results in the original entries below apply
to the commits listed there.

| # | Roadmap item | Delivered in this pass | Still open | Windows | macOS |
|---|---|---|---|---|---|
| 1 | Screenshot and download organizer | Folder watching, recent-file scan, PDF text and optional local screenshot OCR, exact move preview with overwrite protection | Native filesystem and OCR checks | Pending | Pending |
| 2 | Clipboard history | Existing opt-in local history, search by type or time, paste without submitting, and additional macOS private clipboard markers | Live cross-app paste and private-marker checks | Earlier history test | Pending |
| 3 | Smart audio and mic guard | Select JARVIS input/output and mute or unmute the supported default system mic | OS-wide default device switching and speaking-while-muted call warning | Pending | Pending |
| 4 | Meeting prep | Set volume, pause accessible playing media, open a named scratchpad, and run a user-selected macOS Focus shortcut | Windows Do Not Disturb and live browser media checks | Pending | Pending |
| 5 | Highlight-and-Ask | Windows UI Automation plus macOS selected text through Accessibility, a distinct global shortcut, explanation, summary and grammar actions | Physical shortcuts on each platform, real Mac app selection, and connected Gemini reply | Registration previously checked | Pending |
| 6 | Dictated snippets | Reviewed insertion through the existing desktop typing tool, without submission | Live dictation and Slack, WhatsApp Web and email compatibility | Pending | Pending |
| 7 | Tab sessions | Save selected links to a named local Markdown file and restore them | Collect and close selected live browser tabs automatically | Pending | Pending |
| 8 | Article and video takeaways | Up to three local excerpts from supplied or accessible browser text, with an attempt to open the browser's **Show transcript** button | Real-player verification, plus a fallback for sites without accessible transcript controls | Pending | Pending |
| 9 | Timers and app limits | Persistent one-shot reminders and opt-in daily foreground-app warnings | Per-site usage limits and native foreground checks | Earlier timer test | Pending |
| 10 | End-of-day wrap-up | Completed tasks, changes in chosen folders, and a short list for tomorrow | Native checks, including external drive or protected folder behavior | Pending | Pending |
| 11 | Google and email connections | Existing Google and mailbox connectors, local Gmail summaries, reply drafts, and support for an installed publisher OAuth client | Publisher's approved client, live Google sign-in, and production Gmail scope coverage | Earlier test mailbox | Pending |
| 12 | Plugin catalog | Connections page shows supported built-in integrations, availability, setup and credentials needed; platform checks tracked below | Live verification with each provider on both platforms | Pending | Pending |

- [x] Keep the original roadmap and its historical results.
- [x] Implement and test the local changes available in this environment.
- [x] Render the native Cloud Desktop demo with sample data.
- [x] Run the full automated suite on Linux, Windows and macOS.
- [x] Build and launch the Windows installer on a native Windows runner.
- [ ] Verify physical shortcuts and live integrations in the regular Windows app.
- [ ] Run the regular macOS app and verify the new code on a Mac.
- [ ] Supply the publisher's approved Desktop OAuth client and complete live account coverage.
- [ ] Verify live audio with an actual input/output device and a connected Gemini account.
- [ ] Complete the remaining behavior listed in the table.

### Automated verification

- Linux passed 568 tests. The regular source entry point started with the scripted
  provider, and the preview produced 12 native screenshots with no QML warnings.
  Tab-session saving, article takeaways, reminders, and the daily wrap-up ran
  through the normal executor with sample data. The organizer read a synthetic
  screenshot with local OCR, generated a move preview, and moved the file.
- Windows passed 574 tests on `141bfba`. [Windows CI](https://github.com/akshatpatidar27june-bit/jarvis-assistant/actions/runs/49124318346)
- macOS passed 584 tests on `141bfba`. [macOS CI](https://github.com/akshatpatidar27june-bit/jarvis-assistant/actions/runs/49124318210)
- The Windows installer on `e891f8c` installed and launched JARVIS, updated it in
  place, relaunched it with its data intact, and uninstalled it. The runner uploaded
  the installer and setup guide. [Windows installer run](https://github.com/akshatpatidar27june-bit/jarvis-assistant/actions/runs/49124699475)

The organizer uses Tesseract on PATH for local screenshot text when available. It can
suggest a name from the file date when there is no readable text. The organizer only
moves a file after the user approves the exact source and destination, and both paths
must be on the same volume. Site-level limits, automatic tab closing and the call mute
warning are still open.

### Try these in JARVIS

- “Watch my Downloads and Screenshots folders for files to organize.” Give the exact folders when asked.
- “Prepare for my meeting at 25% volume and open Project Sync notes.” On macOS, name the Focus shortcut if you've set one up.
- “Draft this for Slack and leave it in the focused field for review.”
- “Save these links as Project Research,” then “Restore Project Research.”
- “Give me three takeaways from the current video's transcript.”
- “Warn me after 45 minutes a day in this app.”
- “Wrap up my day using the folders I chose for the organizer.”

### Integration verification

| Connection | Setup and access | Windows | macOS |
|---|---|---|---|
| Gemini | API key for live conversation | Live reply pending | Pending |
| Google Calendar, Contacts and YouTube | Google browser sign-in and the individual allowed scopes | Earlier sample Calendar and Contacts; live account and YouTube pending | Pending |
| Gmail | Google browser sign-in; reading and adding drafts need the appropriate Gmail scopes | Earlier test endpoint; real account pending | Pending |
| Other mail | Provider mailbox sign-in or app password, with IMAP/SMTP as supported | Pending | Pending |
| WhatsApp | Connect via a supported native app or linked browser session | Pending | Pending |
| OpenAI, Anthropic, Brave Search | Provider API key | Pending | Pending |


## Google Connections · 13 December 2026

**Status** — Built and checked on Windows. The regular app started, and a sample Google account exercise showed Calendar, Contacts, and Gmail connected. JARVIS extracted key sentences locally and saved an edited reply through the test Gmail Drafts endpoint. All 44 focused tests passed. A broader repeated-window Qt run crashed on the Windows host.

**Still to verify** — Sign in with your own Google Desktop OAuth project and run the same checks on macOS.

Published to [`main` at `d92b3e5`](https://github.com/akshatpatidar27june-bit/jarvis-assistant/commit/d92b3e5335357b730ec17dd20398d5941c2649b4).

**Platform target** — All 12 roadmap items target both Windows and macOS. Track verification for each platform. Highlight-and-Ask currently has a Windows implementation and needs a native macOS selection path.

## Follow-up fixes

- **Google Connections without a JSON import** — Set up the publisher's Desktop OAuth client and complete Google's approval process for the requested access. Users should be able to click **Sign in with Google** and finish in their browser without importing a client file.
- **Highlight-and-Ask on macOS** — Add native selected-text capture through macOS Accessibility, a global shortcut, and the existing preview and ask workflow. Verify it in supported Mac apps.

## Build and test cadence

- **13 December** — Finish today's Google Connections batch.
- **14 December** — Clarify open items and run through the current builds.
- **15 December** — Start the next batch of three features.
- **After that batch** — Reserve one day for testing and corrections.

## Today's build queue · 13 December 2026

**Status** — Built and verified locally. The regular Windows app started and registered Ctrl+Shift+F8. The demo retained two sample clipboard entries, skipped a sample code, and fired a reminder. All 48 focused tests passed.

Published to [`main` at `1e28fc8`](https://github.com/akshatpatidar27june-bit/jarvis-assistant/commit/1e28fc85622c4df220d0fa0b909edc37d43fc7bf).

1. **Highlight-and-Ask** — Select text in a supported Windows app and press a shortcut. Show JARVIS the selection and offer a short explanation or grammar fix. Start with apps that expose their selection through Windows accessibility.
2. **Voice-activated clipboard history** — Keep an opt-in local history of up to 20 copied text items, with timestamps, pause, and clear controls. Retrieve an earlier link or paste a chosen item on request.
3. **Contextual timers** — Start with one-shot reminders that can be set by text or voice and appear in JARVIS. Add a list of pending timers and a way to cancel them. Daily app limits stay on the roadmap.

## Feature backlog

1. **Screenshot and download organizer** — Watch the folders the user chooses. On request, inspect a screenshot or PDF, suggest a descriptive name and destination, and preview the changes before moving files.
2. **Voice-activated clipboard history** — Find a recent link, email address, or text snippet by approximate time or type. Paste the selected item when asked. Include controls for sensitive clipboard contents.
3. **Smart audio and mic guard** — Switch Windows audio devices, mute the system input where supported, and alert the user if they speak while muted during a call.
4. **One-command meeting prep** — Run a meeting preset that quiets notifications, handles noisy tabs, sets the volume, and opens the right scratchpad.
5. **Highlight-and-Ask** — Use text selected in a supported app to request a short explanation, summary, or grammar edit.
6. **Quick voice-to-text snippets** — Turn dictation into a clean draft and insert it into the active Slack, WhatsApp Web, or email field. Leave the draft ready for review.
7. **Tab declutter and session saver** — Save the current tab URLs under a name in a local Markdown file, close the selected tabs, and restore the session later.
8. **Video and article summaries** — Read the available transcript or article text and give three takeaways from the current page.
9. **Contextual timers and app limits** — Set reminders in natural language and warn when time spent in a selected app or site crosses a user-set limit.
10. **End-of-day wrap-up** — Summarize logged tasks and files modified in user-selected folders. Include a short list to pick up tomorrow.
11. **Google sign-in, integrations, and email connectors** — Add Google sign-in and a Connections page for linking services such as Calendar, Contacts, and Gmail. Add an email connector or plugin where each user can connect a supported mailbox, ask JARVIS to understand and summarize messages, and draft replies for review.
12. **Plugins and integrations** — Add a catalog and connection settings for all supported plugins, including email providers. Track availability, setup, permissions, and Windows/macOS verification for each plugin.

## Delivery

Keep this roadmap open beside the chat and update it in place. For each build, launch the regular Windows app and report the observed results, including any live services that still need setup to verify.

**Live checks pending** — Cross-app selection with the physical shortcut and a connected Gemini reply. The Windows test editor could not take foreground focus in the verification session.
