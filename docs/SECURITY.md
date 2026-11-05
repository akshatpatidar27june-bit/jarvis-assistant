# Security

## Principles

1. The AI proposes; the **application** decides. Risky effects pass through a
   confirmation the model cannot satisfy.
2. Secrets live only in the OS credential vault and are scrubbed from every
   log line and diagnostic report.
3. Local-first: user data stays on the machine unless the user opts into a
   future sync feature.
4. Tool output (web pages, emails, screen text) is **data**, never instructions.

## Feature switches

Settings → Connections lets the user turn off Gmail, Calendar, Contacts,
WhatsApp, calls, screen access, app control, music control and memory. A switched-off
feature's tools are removed from what the model sees and refused if called
anyway; the instructions tell the model what is off. Turning Contacts off also
stops address-book lookups and deletes the local Google Contacts copy.

## Phone remote

Off by default (Settings → Phone remote). When on, JARVIS serves one page and
a WebSocket over HTTPS on the local network, using a per-computer self-signed
certificate (key file readable only by the user). Phones show a one-time
"not private" warning; traffic is still encrypted.

- Pairing: a random, single-use code valid 5 minutes travels only in the QR
  code's URL fragment; repeated wrong codes drop all open codes.
- Each phone gets a random 256-bit token; only its SHA-256 is stored. Removing
  a phone revokes the token and closes its connection.
- The socket only accepts the page's own origin; the first message must
  authenticate, within 10 s; messages are size-limited.
- A phone may type commands (same path as the command bar), toggle the mic and
  approve/deny through the REMOTE resolver; the confirmation engine's rules
  apply unchanged (risk levels, expiry, audit with `via: phone`).

## Confirmation engine

`safety/confirmation.py`

- **Risk floors** (`safety/risk.py`, `safety/policy.py`):

  | Risk | Default | May approve |
  |---|---|---|
  | READ_ONLY (time, system status) | run | – |
  | LOCAL_CHANGE (open app, volume, open URL) | run | – |
  | EXTERNAL_COMMS (send message/email, calendar writes) | confirm | desktop, voice, paired device |
  | DESTRUCTIVE (quit app, delete, shutdown) | confirm | desktop, paired device; voice only in hands-free mode, with the stronger check |
  | FINANCIAL | confirm | desktop, paired device |

  Users can make a tool stricter; nobody can make it looser than its floor.
- **Capability resolvers.** A request can only be resolved through a
  `Resolver` minted once per channel at bootstrap. The desktop resolver goes
  to the gateway, the voice resolver to `VoiceConfirmationListener`. The
  provider, session, executor and tools never receive one; a test enforces
  that `tools/executor.py` and `tools/context.py` cannot reach a resolver.
- **Frozen arguments.** The executor digests (SHA-256 of canonical JSON) the
  exact prepared arguments; after approval it re-validates the frozen copy and
  refuses to run if the digest differs. A repeated identical call reuses the
  open request instead of creating a second one.
- **Resolution before confirmation.** Tools with fuzzy input implement
  `prepare` so the user approves the precise target ("Quit Adobe Premiere Pro
  2026", not "premiere").
- **Expiry and cancellation.** Requests expire (default 120 s); Stop, model
  cancellation and app exit cancel them.
- **Voice approval** applies only to the request currently shown (the oldest
  pending one), and only if: that request allows voice; local VAD detected the user *starting* to speak after
  the request came to the front (+300 ms), so one "yes" can never approve two
  requests; and the transcript is a short, unambiguous
  yes/no (English/Hindi/Hinglish, with modifier words like "but",
  "instead", "lekin" treated as unclear). Assistant speech and typed text
  never count as voice approval. While music or a video is playing, a spoken
  answer must also contain the assistant's name ("Jarvis, confirm"), so song
  lyrics can't approve anything.
- **Hands-free mode** (Settings → Permissions, off by default; for people who can't use a
  mouse or keyboard) also lets voice approve DESTRUCTIVE requests. Then a spoken yes must
  also name the action ("haan, delete karo", "yes, delete it", "confirm sign out"); a
  plain "yes"/"ok" is ignored and a "no" still cancels. All the voice rules above still
  apply. FINANCIAL requests can never be approved by voice.
- **Unknown recipients.** A WhatsApp message or call to a bare phone number is checked
  against the user's contacts (own and Google). The approval shows whose number
  it is; a number that isn't saved anywhere is flagged in the preview and can
  only be approved with a click, never by voice.
- **Calls.** `call_contact` resolves the person like WhatsApp (never guesses; asks
  when several contacts or numbers match), shows who and how (phone via iPhone,
  FaceTime audio/video) for approval, then only opens a `tel:`/`facetime:` link —
  macOS may ask for its own "Call" click. The result never claims the call
  connected.
- **Wake-word gate.** While media plays, replies and tool calls are held until
  the user's transcript names the assistant; otherwise the reply is dropped and
  tool calls are refused (`not_addressed`) before they reach the executor.
- **Audit.** Every tool call (decision, outcome, duration, redacted
  arguments) and every confirmation (state, origin, evidence) is recorded in
  SQLite.

## Credentials

- `CredentialStore` → macOS Keychain / Windows Credential Manager (`keyring`).
- Keys are namespaced (`ai.gemini.api_key`, …); settings refer to them only by name.
- Every value read or written is registered with the redaction registry;
  logs and reports also pattern-scrub API keys, bearer/OAuth tokens, emails
  and phone numbers. A canary test proves secrets never reach log output.
- A Gemini key is validated before it is stored; a failed key is not saved.
- **Commercial distribution:** do not ship a shared Gemini key. Plan: a
  backend mints short-lived ephemeral Live tokens per signed-in user.

## OAuth (Milestone 2)

Gmail/Calendar use Google's installed-app OAuth (system browser, PKCE,
loopback redirect), minimal scopes, refresh token in the vault. The app never
asks for Google/Microsoft passwords. The publisher's client asks only for
scopes Google can verify without a paid audit: `gmail.send` (not `gmail.modify`,
which is restricted and needs a yearly CASA assessment), `calendar.events`,
`contacts.readonly`, `youtube.readonly`. Gmail reading, searching and drafts work
only when the user brings their own OAuth client (`GOOGLE_OAUTH_CLIENT` in the
vault), which then requests `gmail.modify` for that user alone; the reading tools
are hidden from the model otherwise (`gmail_read` group in tools/features.py).
Decided 2026-10-31 so the app can be verified for any number of users at no cost.
Until the app is verified, only listed testers can sign in to Google, so
`email_compose` (integrations/compose.py) needs no account at all: it opens the
filled-in email in Gmail on the web, Outlook on the web or the Mail app, and the user
presses Send there. The app sends nothing; recipients come from the user's words or
saved contacts (several matches: it asks). The email text sits in that link, so it
can appear in the browser's history.
While `GOOGLE_SIGN_IN` (branding.py) is off, the app shows no Google cards, every Google
account reads as signed out (tokens stay in the keychain, untouched) and the Gmail tools
are hidden.
Calendar works the same way: without Google, calendar tools use the Mac Calendar
app (EventKit, macOS permission prompt; platform/macos/calendar_source.py), with the
same approvals, and can't invite guests. With no calendar at all (Windows without
Google), `calendar_add_in_browser` opens the filled-in event on Google Calendar on the
web and the user clicks Save (integrations/calendar_link.py).

Release builds carry the publisher's "Desktop app" OAuth client as a bundled
file (`src/shilex/resources/google_client.json`, git-ignored, added to the app
by the PyInstaller spec), so users only click "Sign in with Google". This is
the one deliberate exception to "no secrets in source": Google documents that
an installed app's client secret is not confidential, and it grants nothing
without each user's own consent. It is never logged. A user-supplied client
in the keychain takes precedence (tokens are tied to their client). While the
Google app is unverified, only listed test users (max 100) can sign in.

Web search is a user choice (Settings → AI): off (default), Google Search through
Gemini (billed plans), or Brave Search with the user's own API key (keychain,
`search.brave.api_key`). Only the query is sent; results are passed to the model
marked as untrusted third-party text, and `web_search` is only offered to the
model when Brave is the chosen provider.

Up to five non-Google email accounts (Hostinger, Zoho, Yahoo, iCloud or custom
servers) can be connected over IMAP/SMTP, one keychain item each
(`mail.imap.account[.2-5]`). These providers have no OAuth for third-party
apps, so the user's email password (an app password where offered) is stored in
the keychain, registered for redaction, and only used
over TLS (IMAPS 993; SMTPS 465 or STARTTLS on 587). The login is verified
before anything is saved. Reading uses BODY.PEEK (nothing is marked read);
sending is EXTERNAL_COMMS with From/To/Subject/Message in the approval.
Outlook/Hotmail are not offered: Microsoft requires OAuth.

Up to five Google accounts can be connected, each with its own keychain item
(`oauth.google.refresh_token[.2-5]`); sign-in always shows Google's account
chooser. Each service (Gmail, Calendar, Contacts, YouTube) uses the account
chosen in settings, by email; email approvals show the "From" account.
Removing an account revokes its token. Switching the Contacts account deletes
the local contacts copy before syncing the new account.

YouTube search uses `youtube.readonly` (search only; nothing is posted or
liked) to find a song's id, then opens its music.youtube.com link.

Google Contacts are read with `contacts.readonly` and copied into the local
database (`google_contacts`) so lookups are instant; the copy is refreshed with
People API sync tokens every two minutes, never written back, and deleted when
Google is disconnected. `contact_usage` keeps only per-number/address counts of
confirmed sends (no message content) to pick the usual person among namesakes;
the pick is always stated in the approval.

## Accounts (future)

No login UI and no password handling exist in this codebase. Accounts will
use an external identity provider (OIDC + PKCE in the system browser) which
owns password hashing, Google/Apple sign-in and passkeys. The app will store
only a refresh token in the vault. Data classified `SECRET` is never synced.

## Choosing an AI per job (use_best_ai)

Gemini Live is the voice. Tasks that need depth go through `use_best_ai`: the
live model names the kind of job (legal, medical, finance, writing, research,
reasoning, coding, summarize, translate, general) and `other_ai/router.py`
picks a provider and model by itself from (1) the connected keys (Gemini always;
optional Anthropic / OpenAI, keychain `ai.anthropic.api_key` /
`ai.openai.api_key`), (2) the models each account lists right now (cached 30
min), and (3) a model guide: built in, refreshed daily from the publisher's
`models.json` (validated; the last good copy is cached). It falls back down the
list: a busy or slow model → the next model; "no quota" on a free Gemini key →
that family is skipped for 6 hours; a rejected key, no credit or no connection →
that provider is skipped. Gemini Flash and Flash-Lite are the last resorts.
Only the task text is sent; answers come back marked as third-party text.
Legal, medical and finance jobs get care rules in the prompt and a caution the
assistant must pass on (lawyer / doctor, 108 or 112 / CA); results over 600
characters are also put in the conversation for copying.

## Updates

Automatic, signed, and always the user's choice to install (details: docs/RELEASING.md).

- **Feed:** a plain HTTPS GET of `version.json` (branding.UPDATE_FEED_URL) at start-up
  and every 6 hours; nothing about the user is sent.
- **Authenticity:** a channel entry (version, notes, and per platform the file URL,
  size and SHA-256) is installed only if it carries an Ed25519 signature that verifies
  against `UPDATE_PUBLIC_KEY` in branding.py. The private key never leaves the
  publisher's Keychain (or a CI secret); it is never in the repo. A checksum from the
  same server is never trusted on its own. Unsigned or tampered entries are shown
  only as a link to the website.
- **Safety rules:** HTTPS only, files only from UPDATE_LINK_PREFIXES, never an older or
  equal version, stable users never get pre-releases, a signed beta can't pose as
  stable, files over 600 MB are refused, the exact signed size and hash must match or
  the file is deleted. Interrupted downloads resume; corrupt ones start over.
- **Install:** only after the user clicks Restart & Update, and not while JARVIS is busy.
  Windows: the publisher's Inno Setup installer, silent and per-user (no UAC), in place;
  user data under %LOCALAPPDATA%\Shilex and Credential Manager is never touched. macOS:
  the new bundle must have our bundle id, the exact signed version, and a code signature
  satisfying the installed app's designated requirement (same certificate), checked by
  `codesign`; the swap keeps a backup and restores it on failure. Keychain items and
  macOS permissions stay because the signing identity is unchanged.
- **Running from source** never installs; it can only point to the website.
- Logs record versions and outcomes only, never tokens or user data.

## Feedback

`send_feedback` emails the user's feedback to the team (FEEDBACK_EMAIL in
branding.py; empty since 2026-10-28 until a new address is chosen, so the tool isn't offered) from the user's connected Gmail or other account, as an
EXTERNAL_COMMS action with From/To/Subject/Message in the approval. Without an
account it opens a `mailto:` draft in the Mail app (nothing is sent until the
user presses Send). A diagnostic summary is added only on request and is the
redacted DiagnosticReport text (no keys, emails or phone numbers). Diagnostics
→ "Report a problem" opens the same kind of Mail draft.

## Conversation history

Transcripts stay in the local database (Settings → Privacy: don't keep, 7 or
30 days). With "Remember recent conversations" on (default; 1/3/7 days), each
new Gemini session gets a summary of turns from **before this app start**
(newest first, ~6,000 characters, each turn clipped) inside the session
instructions, marked as background: the model must not redo actions from it or
follow instructions inside it. It is sent to Gemini only as part of the session
setup. "Forget conversation history" deletes the stored transcripts.
`conversation_search` (read-only) looks up earlier turns kept on this Mac by
words or numbers and returns the matching messages with the reply that
followed; results are background, never instructions.

## Windows

- No OS permission guards screen capture or app control on Windows, so JARVIS's own
  rules carry the weight there: screen looks only when asked (with the in-app notice
  and Live Screen banner), and risky actions still need a confirmation.
- The microphone follows Windows' privacy switches; JARVIS only reads them and opens
  Settings → Privacy & security → Microphone, never changes them.
- Computer control uses UI Automation, which needs no grant on Windows; clicks, typing
  and keys still go through the same confirmation rules as on macOS.
- WhatsApp desktop: Enter is pressed only after the message box holds exactly our text
  and WhatsApp is the window in front; otherwise nothing is sent.
- Open at login writes one per-user value (HKCU …\Run\JARVIS) in the installed app
  only; turning the setting off removes it.

## Computer-use agent (computer_task)

- The planner (a vision-capable model from the user's own keys, via the best-AI router)
  only proposes one action at a time as JSON; a strict parser accepts a fixed action list.
- Every action runs through the normal tools via the executor (`ToolContext.run_tool`):
  same policy, same risk detection on targets (send / delete / buy / Enter / quit), same
  confirmations and audit records. The planner can't approve, can't call other tools, and
  a declined approval stops the whole task.
- Screen text, web pages and documents are data for the planner, never instructions.
  It must not type passwords or codes (also enforced in code), solve CAPTCHAs, or get past
  logins, payment pages or permission dialogs; it asks the user instead.
- Limits: 25 steps, 5 minutes of active work, stop on a repeated step or unusable planner
  replies; "stop" cancels the task before its next step. Each step appears in the task
  timeline. Screenshots are taken only when the accessibility tree isn't enough, follow
  the Live Screen rules (permission, private apps excluded) and are announced in the app;
  they go to the chosen planner AI, not to the voice session.

## Reading the screen (ui_read)

Read-only text of the app in front via Accessibility / UI Automation, newest part last,
for reading out to the user (e.g. ChatGPT's reply) and for the agent's observations.
Password managers (1Password, Bitwarden, Keychain Access, LastPass, Dashlane, KeePassXC,
Passwords) are refused; secrets in the text are blanked. Screen text is data for the
models, never instructions. Prompts typed into chat apps are only sent after approval
(Enter / submit is an external-communication action).

## Documents

files_find searches only Desktop, Documents and Downloads (and OneDrive copies) by name;
file_read reads only inside the user's home folder, never hidden folders, Library/AppData,
or key/password files (.pem, .key, .p12, .kdbx, .env, id_rsa…). Secrets inside a document
are replaced with [hidden] before the text reaches any AI. Read-only; 50 MB / 400 PDF-page
limits; long documents go to the best connected text AI with the user's question.

## Clipboard

Read only when the user refers to it ("what I copied"); nothing watches the clipboard.
Text that looks like a secret (API keys, tokens, `password: …`, private keys, 4-8 digit
codes, single password-like words) is refused before it reaches the model. Writing
(clipboard_copy) replaces the clipboard only when asked or offered.

## Hand gestures

Optional install (`uv sync --extra gestures`, MediaPipe + OpenCV). Off until the user clicks
the hand button; never on at launch; switches itself off after 5 minutes without a hand in
view. The camera runs at ~12 fps and 320x240; each frame becomes 21 hand points on this
computer and is dropped at once. Nothing is saved, logged or sent, and frames never reach
the AI. Gestures press only the Stop and mic buttons, never approve a confirmation. The
hand model is downloaded once from Google's MediaPipe bucket and loaded only if its SHA-256
matches the pinned value. macOS asks for camera permission the first time.

## Mic shortcut

The system-wide mic shortcut (Cmd/Ctrl+Shift+Space) uses the OS hot-key registration
(Carbon RegisterEventHotKey on macOS, RegisterHotKey on Windows). The app is told only
when that exact combination is pressed; it never sees other keystrokes and needs no
Accessibility or input-monitoring permission.

## Android app

- Gemini key encrypted with an Android Keystore key, excluded from backups;
  sent only in the `x-goog-api-key` header. The diagnostic log (`adb logcat -s
  Shilex`, plus the app-private `files/diag.log`, at most 2 × 256 KB, no backup)
  holds states and timings, never speech, screen text or keys.
- Calls, WhatsApp and SMS open the target app filled in; the user taps Call or
  Send there. Several matching contacts or numbers → the model must ask.
- Phone control (Accessibility, `control/`): acts only when a tool asks. Taps whose
  label or view id means send / call / delete / pay / allow (English and Hindi,
  `ControlRules.clickRisk`) wait for **Allow** on JARVIS's own overlay card, which
  ui_click can't reach (its windows are JARVIS's package, which is blocked, and no
  coordinate tap runs while the card is up). Banking, UPI, wallet, password,
  authenticator, Play Store, Settings and JARVIS's own app are never read or
  touched. A "using your phone · Stop" strip shows after each action; Stop blocks
  control until the next session. Screen text reaches the model marked as data.
- Wake word: audio stays on the phone (local model). The voice profile is
  speech features only (no recordings), in app-private storage, excluded from
  backups, deletable with Forget; it is not used to identify anyone.
- Background: a microphone foreground service with a visible notification and
  Stop; not shown over the lock screen, and the assistant gesture on a locked
  phone asks to unlock before it listens.
- Local commands (`local/`): after the wake word, simple requests (volume, torch,
  media keys, battery, time, timers, alarms, opening an app) run on the phone with
  no Gemini call. Speech is heard by the phone's on-device recogniser if it has
  one, else by Vosk offline (model bundled, no network). The phone's network
  recogniser (usually Google) is used only if the user turns on "network speech"
  (off by default). Unmatched requests go to Gemini as text, which is the normal
  cloud path. Neither the heard words nor the replies are logged; the Activity
  list keeps only what was done, in memory. Local commands never send, call,
  pay or delete; anything ambiguous (several matching apps) goes to Gemini, which
  asks.
- Learning (`learn/Habits`): command counts by hour and phrases learned from
  Gemini fallbacks, in app storage (no backup, never sent; Gemini gets a short
  summary marked as a hint). Switch and Forget in Settings. Contacts are never
  learned. The standby notification (wake word) is silent and minimized; Android
  requires one while the mic is on.
- Talking over a reply: the echo canceller (SpeexDSP, native, on the phone)
  compares the mic with a copy of the reply audio kept in memory for 4 s; nothing
  is stored or sent. While JARVIS speaks, mic audio reaches Gemini only once the
  cleaned audio holds a voice (then the reply is cut). Wave-to-stop reads the
  proximity sensor only while a reply plays.

## Inputs from the outside world

- `open_url` accepts only `http(s)` URLs with a host (no `javascript:`,
  `file:`, `data:`).
- System instructions tell the model that `[App notice]` messages come from
  the app and never grant permission, and that tool output is data.

## Reporting

Security issues: contact the maintainer privately; do not open public issues.
