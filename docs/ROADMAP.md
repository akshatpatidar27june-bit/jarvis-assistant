# Roadmap

Status as of 2026-10-11. "Verified" = used on the developer's real accounts;
everything below is covered by automated tests (`uv run pytest`).

## Done

**Desktop visual refresh (2026-12-12).** Humanoid assistant presence with state,
audio and gesture reactions; graphite/mint/amber control centre; all six pages
and Settings sections restyled; readable compact layouts, scrollable task steps,
keyboard focus and reduced-motion support. This is a presentation update: AI,
voice pipeline, tools, permissions, data storage and the existing bridge actions
retain their behavior. Native UI regression tests and scripted screenshot review
are included. Real Windows/macOS microphone and integration smoke tests remain a
release check. See [CONTROL_CENTRE.md](CONTROL_CENTRE.md).

**Foundation (M1).** Desktop shell and Mission Control UI, assistant state
machine, Gemini Live provider + reconnect supervisor, mic pipeline with local
speech gate, tool registry, task engine + timeline, confirmation engine
(click / fresh-speech voice / paired phone), settings, connections,
diagnostics, keychain credentials, SQLite storage, first-run setup screen,
single instance, menu-bar icon, Mac app packaging (self-signed). Verified.

**Personal data (M2).** Gmail (search, read, draft without recipient,
send/reply with approval, From shown) · several Google accounts (up to 5, an
account per service) · other email over IMAP/SMTP (Hostinger etc.; read,
send/reply, Sent copy, signature) · dashboard mail card with both inboxes,
open-to-read and "Reply with JARVIS" · Google Calendar (incl. repeating and all-day events) · WhatsApp via the
desktop app with recipient resolution, unknown-number guard and post-send
verification · Google Contacts mirror (sync tokens, 2 min) with Contacts
page, nicknames and "usual person" picks · local memory. Verified, except the
newest mail card (tests only).

**Seeing and doing (M3, partly).** Live Screen with indicator · computer
control (accessibility first, click-by-sight) · media control + play a named
song via YouTube search · "Jarvis…" wake-word gate while music plays · web
search (Google with billed Gemini, or Brave with a free key) · per-feature
on/off switches · the assistant opens its own pages and switches features ·
phone remote on the same Wi-Fi (QR pairing, approvals, commands, mic) ·
routines (one phrase runs plain-language steps with normal approvals; "Good
morning" and "Recording mode" examples; Settings → Routines) · weather ·
on-screen volume indicator (macOS shows none for scripted changes) · calls
(phone via iPhone, FaceTime audio/video) with approval · hand gestures (optional
webcam: open palm = Stop, pinch = mic) · layered orb (shells, spiral core, waveform,
tool satellites, gesture ripple).

## Next

1. (Done 2026-10-12: volume indicator) On-screen volume indicator.
2. (Done 2026-10-12: idle keep-alive) Steadier idle Gemini connection.
3. (Done 2026-10-12: calls) Calls via FaceTime / iPhone, with approval.
4. Use from anywhere: a dedicated phone app (later; needs a relay backend or a
   private network). A Telegram bot was built and removed on 2026-10-12: setup
   (BotFather token + link code) was too long for every user.
5. Beta for viewers: fresh signed .app + .dmg + "Open Anyway" guide.
6a. Android app with full phone control (Accessibility Service), standalone,
    no backend. Planned 2026-10-31; see docs/ANDROID.md.

Requested by the user on 2026-10-13 (terminal runs), to do one by one:

6. (Done 2026-10-13: send_feedback + Diagnostics → Report a problem) Feedback by voice: "Jarvis, send this feedback" drafts an email to
   the feedback address (removed 2026-10-28; a new one comes later) from the user's connected account, sent only after
   approval (plus a "Report a problem" button that attaches a redacted
   diagnostic report).
7. (Done 2026-10-13) Remember recent conversations across restarts (1/3/7 days,
   Settings → Privacy; "Forget conversation history").
8. (Done 2026-10-13: Copy button on each message) Copy text from the
   conversation.
9. (Done 2026-10-13) Connections page tidy-up: group Google services under the Google account,
   fewer separate cards.
10. (Done 2026-10-13) Several "other email" accounts (today only one, and the card offers just
    Reconnect).
11. (Done 2026-10-13: ask_other_ai) Optional extra AI keys (Claude / OpenAI) for research;
    one key required.
13. (Done 2026-10-14: router + care rules) The best AI for each job, chosen by
    itself: kind of job → connected providers → models available now → model
    guide (models.json, updated without app releases); fallbacks; legal, medical,
    finance and mental-health care rules. Next: draft panel, "which AI for which job"
    settings, Gemini Pro detection on paid keys shown in Settings.
12. (Dropped for now, 2026-10-13) WhatsApp voice/video calls through the WhatsApp
    desktop app: needs clicking inside WhatsApp, which breaks when WhatsApp updates.
20. Computer-use agent (accessibility-first). Step 1 done 2026-10-24: computer_task loop
    (accessibility tree first, screenshot only when needed, vision planner from the user's
    keys incl. images for Gemini/Claude/OpenAI, actions through the normal tools and
    approvals, verification each step, stop / step / time / loop limits); mocked-desktop
    tests with the real executor and approvals. Next: real-desktop runs on macOS and
    Windows (ChatGPT search, forms, tabs); hands-free accessibility mode (voice approval
    for destructive steps with a stronger spoken check — done 2026-10-25, "read my screen", element
    numbering, clarification by voice); multi-monitor and scaling; recovery from dialogs.
19. (Done 2026-10-24) Read my files: files_find (Desktop/Documents/Downloads by name) and
    file_read (PDF, Word, PowerPoint, text, CSV, JSON, web pages); short documents go to
    the live model, long ones and questions to the best-AI router; secrets blanked.
18. (Done 2026-10-24) Clipboard helper: clipboard_read / clipboard_copy on request only,
    secret guard, quick actions (translate, summarise, explain, fix grammar).
17. (Done 2026-10-24) System-wide mic shortcut (Cmd/Ctrl+Shift+Space) from any app, no
    extra permission; falls back to the in-window shortcut if another app owns it. The
    wake word waits for the final assistant name (no Jarvis-specific model).
16. (Done 2026-10-24) Daily briefing tool (date, weather, calendar, important mail, tasks,
    fetched in parallel; switched-off or failing parts skipped), optional morning
    briefing on the first conversation of the morning (off by default), and short spoken
    acknowledgments before slow tools. Next: "Hey Jarvis" wake word (licence check of an
    offline engine first), clipboard helper, read-my-files.
15. (Done 2026-10-23) Automatic updates: Ed25519-signed feed entries, background
    download with resume and SHA-256 check, Restart & Update / Later, Windows silent
    in-place upgrade, macOS same-certificate bundle swap with rollback. Releases are
    published by hand (docs/RELEASING.md) until CI gets publishing credentials.
14. Windows (installers only; source stays private). Linux paused 2026-10-14: its basic
    backend stays in the code, but it isn't in CI or planned releases for now.
    1. (Done 2026-10-14) Core runs on both: single-instance lock without fcntl on
       Windows, Linux backend (.desktop apps, xdg-open, pactl volume), type checks for
       all three OSes, CI on a Windows runner (Ubuntu passed once, then paused). Since
       2026-10-25 that CI is manual-only: Windows is tested on the real PC (JARVIS Test).
    2. (Done 2026-10-15, CI-tested; not yet tried on a real PC) Windows features:
       screen capture (GDI), music (audio sessions + media keys), open at login (Run
       key), tray icon in colour, microphone permission page; apps and volume as before.
    3. (Done 2026-10-15, CI-tested incl. Notepad end to end) Windows computer control
       (UI Automation; Invoke/Toggle/Select before clicks; Unicode typing; Cmd→Ctrl)
       and WhatsApp desktop (whatsapp:// link, verified box, Enter only if in front).
    4. Windows download: JARVIS-<version>-Windows.zip = Inno Setup installer (per-user,
       no admin) + PDF setup guide, built by the windows-release GitHub job. (In progress
       2026-10-15; then a public release and a test on a real PC.)
    5. Calls on Windows via Phone Link.

**Without Google sign-in (2026-10-31).** Sign-in is switched off for now
(`GOOGLE_SIGN_IN` in branding.py; saved sign-ins are kept, unused); songs open a YouTube
Music search instead. Until verification, Google sign-in works
only for listed testers, so each Google feature gets a path with no account: email
compose in Gmail/Outlook/Mail (done) · Calendar via the Mac Calendar app, and a
pre-filled Google Calendar page on Windows (done) · Windows contacts imported from a file ·
YouTube search and play without an account.

## Before a public launch

Apple Developer ID + hardened runtime + notarization · Google OAuth app
verification (free: sensitive scopes only since 2026-10-31 — Gmail send, Calendar,
Contacts, YouTube; steps in docs/GOOGLE_VERIFICATION.md), with the Google Cloud project
moved from a personal account to a dedicated one · rename to Shilex · opt-in
redacted log sharing (needs a backend) · in-app feedback · Windows and Linux
builds tested on real machines (CI only so far) · weather provider with commercial terms.

## Later

accounts, cloud sync, device
management · local/fallback models · proactive assistant with quiet hours ·
connectors for Premiere Pro, VS Code, Notion, Canva · Outlook (needs a
Microsoft OAuth app).
Optional extra AI keys (Claude / OpenAI API) used for research or other tasks
they're better at; only one AI key ever required (requested 2026-10-13) ·
WhatsApp voice/video calls through the WhatsApp desktop app (requested 2026-10-13) ·
in-app "Report a problem" that saves or sends a redacted diagnostic report
(beta: save to file; later: send to a backend).

## Not possible / not planned

Using ChatGPT/Claude subscriptions inside the app (no subscription API; not
allowed by their terms) · Google Search on an unbilled Gemini key · instant
contact push (Google offers none) · brand watermark (decided against).
