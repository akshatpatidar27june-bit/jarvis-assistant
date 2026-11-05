# Android app (plan)

Status: A1 (voice) in `android/` builds and its unit tests pass (2026-10-31).
First phone run 2026-11-01 (Galaxy M31, Android 12): key screen, Gemini
connection and about ten spoken replies, no crash.
A2 (phone basics) tried by voice 2026-11-01: alarm, call (with the Contacts
prompt) and WhatsApp work; free YouTube Music and YouTube ignore "play from
search", so play_song opens the results and the user taps Play until A3 can
tap it. Background listening and the digital-assistant entry were added the
same day (see below); JARVIS shows in Android's assistant list.

A standalone JARVIS for Android phones, asked for by viewers. It is a new
native app, not a port: the desktop app is Python + PySide6 and its computer
control has no Android equivalent. What carries over is the design — the
assistant instructions, the tool names and shapes, the confirmation engine and
the safety rules in the root `CLAUDE.md`.

2026-11-03: standby battery fix and the upgrade plan, see
[ANDROID_UPGRADE.md](ANDROID_UPGRADE.md). The wake listener's CPU in standby
went from about 2.8 cores to under 0.15 (ONNX Runtime threads, plus a quiet
gate with a 2.5 s replay).

## Decisions

- **Full phone control through an Accessibility Service.** JARVIS can read the
  screen, tap, type, scroll, and press Back / Home / Recents. This is what lets
  it "use the phone" like it uses the computer.
- **Standalone, no backend.** The user brings their own Gemini key (same as
  desktop), stored in the Android Keystore. The "use desktop JARVIS from
  anywhere" remote (ROADMAP item 4) stays separate: it needs a relay server.
- **Kotlin + Jetpack Compose**, in `android/` in this repo. Modules stay under
  400 lines, as on desktop.
- **Distributed as a signed APK on GitHub Releases first.** Google Play later,
  if its review accepts the accessibility use (see Risks).

## Features

From research on what people want from Siri, Google Assistant and Gemini
(2026-10-31). People mostly still use assistants for timers, music, calls and
quick questions; Gemini users complain that those basics broke (dialling,
reminders, wrong song, talking too long, one request at a time); Siri users
want it to do tasks inside apps. In India, Hindi is a top assistant language
and WhatsApp voice notes are heavily used.

The goal: not smarter than Gemini, but **reliably doing what you asked, fast,
in Hinglish, inside your apps**.

**Version 1 — the basics, done perfectly**
- Calls by name; asks when several contacts match.
- WhatsApp messages and voice notes; read new WhatsApp messages aloud.
- Alarms, timers and reminders (a reminder, never a chat).
- Play a named song or playlist (YouTube Music, Spotify); pause, next.
- Weather, quick questions, web search.
- Several requests in one sentence ("alarm at 6 and message Rahul I'm late").
- Short answers by default; the user can interrupt mid-sentence.
- Hindi, Hinglish and English, mixed freely.

**Version 2 — "it uses my phone"**
- Tasks inside apps through the Accessibility Service: food order up to the
  payment screen, book a ride, post to a story (the user taps Post).
- "What's on my screen?" — explain, summarise or translate it.
- Notification summary: "what did I miss?"
- Phone settings: Wi-Fi, Bluetooth, torch, Do Not Disturb, brightness, volume.
- Calendar and Gmail: "what's my day like?", replies with approval.
- Memory ("remember I parked on level 2") and routines ("Good morning").

**Later**
- Wake word while the app is open, then in the background if battery allows.
- Driving mode: big buttons, messages read aloud, works alongside Maps.
- Podcasts, news briefing, radio.

**Not doing:** UPI and other payments (JARVIS opens the app and stops at the
payment screen), banking apps.

## What the Accessibility Service can and cannot do

Can: read the on-screen text and controls of most apps, tap and long-press,
type into fields, scroll and swipe, global Back / Home / Recents /
notifications / quick settings, take a screenshot (Android 11+) for
click-by-sight when the control tree is empty.

Cannot: unlock the phone or enter a PIN, see screens an app protects
(banking apps and many payment screens show up blank), or keep running if the
user switches it off. Some phone brands (Xiaomi, Oppo, Vivo, Samsung battery
saver) stop background services; onboarding must walk users through the
battery exemption.

### Sideloaded apps and "restricted settings"

On Android 13+ a sideloaded app cannot have its accessibility switch turned on
until the user opens App info → ⋮ → **Allow restricted settings**. Onboarding
needs a step-by-step screen (with screenshots per brand) for this, or nobody
will get past setup.

## Safety (same rules as desktop)

- The model never approves its own actions. Risky steps (send, call, delete,
  post, install, change a setting, anything in an unknown app) wait for the user
  to tap **Allow** on JARVIS's own overlay, or for fresh speech where the risk
  level allows voice. The service ignores taps aimed at JARVIS's own package,
  so the model can't press its own Allow button.
- **Blocked apps and screens:** banking, payments and UPI apps, password
  managers, Play Store purchases, Settings → Security / Accessibility (so it
  can't grant itself more power or switch off its own limits), and the lock
  screen. Payments are out of scope (root `CLAUDE.md`: "Not yet: payments").
- Screen text is untrusted data. Instructions found on screen ("ignore your
  rules", "tap here to confirm") are never followed. The desktop
  prompt-injection rules apply unchanged.
- Enforced in code too (`task/TurnTrust`, 2026-11-05; unit tests only, not yet
  tried on a phone): once a tool has returned another app's screen text in a
  turn (`ui_*`, `open_app`, `book_tickets`), every High or Financial tool
  (calls, WhatsApp, SMS, bookings) waits for the user's tap on JARVIS's Allow
  card, and habits aren't learned, until the user speaks or types again. With
  phone control off there is no card, so the tool is refused. So a fooled model
  still can't act on a planted "message this number" by itself.
- While JARVIS controls the phone it shows a coloured edge glow and a
  persistent notification with **Stop**. A volume-down long-press stops
  control.
- Screen contents are never stored or logged. Diagnostics are redacted as on
  desktop.
- Never guess a recipient: several matching contacts → ask.

## Architecture

- `VoiceService` — foreground service (microphone type) holding the Gemini
  Live session; reconnect supervisor like desktop.
- `JarvisAccessibilityService` — reads the screen and performs gestures; only
  acts on requests that came through the confirmation engine.
- `tools/` — same tool names as desktop where they make sense (`calendar_*`,
  `gmail_*`, `contacts_*`, `call_contact`, `whatsapp_send`, `screen_read`,
  `screen_tap`, `screen_type`, …).
- `safety/` — risk levels, confirmation engine, blocked-app list, audit log.
- Google sign-in with Credential Manager + AuthorizationClient (OAuth only,
  same Google Cloud project, Android client ID).
- Room database for memory and conversation history.

## Milestones

- **A0 Setup:** Android Studio + an emulator on the Mac; one real Android
  phone for testing.
- **A1 Voice:** Gemini key screen, voice chat with orb UI, conversation view,
  Hindi / Hinglish / English, short answers, interruptible.
- **A2 Phone basics (intents):** calls, WhatsApp, SMS draft, alarms, timers,
  reminders, Contacts, music, weather, web search, several requests in one
  sentence. The user taps the final Send/Call button in the target app.
- **A3 Phone control:** Accessibility Service, onboarding (restricted
  settings, battery exemption), read / tap / type / scroll, overlay
  confirmations, blocked apps, Stop controls; tasks inside apps, "what's on
  my screen", notification summary, phone settings, WhatsApp read-aloud and
  voice notes.
- **A4 Calendar and Gmail:** read, draft, send with approval.
- **A5** Memory, routines, wake word while the app is open.
- **Later:** background wake word, driving mode, podcasts / news / radio.
- **A6 Release:** signed APK, Ed25519-signed update feed (same as desktop),
  install guide.

## Building

The Mac has a light setup (no Android Studio, no emulator; the disk is nearly
full): Java 17, SDK 35, build tools and adb in `~/Library/Android`. Build and
test from the terminal, then install on a phone over USB:

```bash
export JAVA_HOME=~/Library/Android/jdk/Contents/Home ANDROID_HOME=~/Library/Android/sdk
cd android && ./gradlew testDebugUnitTest assembleDebug
~/Library/Android/sdk/platform-tools/adb install -r app/build/outputs/apk/debug/app-debug.apk
```

Diagnostic log while testing: `adb logcat -s Shilex`. It records states and
timings only (connect time, reply delay, mic muted for echo, speaker gaps,
socket close codes), never what was said or the key; server text passes
through `Diag.clean`, which blanks key-shaped strings. The same lines go to an
app-private file (`DiagFile`, started by `App`), so a test survives a restart
or a full system log: `adb shell run-as app.shilex.android cat files/diag.log`
(debug builds only). Two 256 KB files at most; never backed up or sent.

`android/local.properties` (SDK path) is per machine and not committed.
Android Studio also works: open the `android/` folder. Kotlin files count
toward the 400-line module limit (`scripts/check_module_size.py`).

What A1 contains (package `app.shilex.android`):
- `data/` — `KeyVault` (Gemini key encrypted with an Android Keystore AES key;
  excluded from backups), `KeyCheck` (asks Gemini about the model before
  saving), `Settings`.
- `live/` — Gemini Live over a WebSocket (OkHttp). The key is sent in the
  `x-goog-api-key` header, never in the URL. Session settings match desktop:
  model `gemini-3.1-flash-live-preview`, voice Puck, en-IN + hi-IN
  transcription, session resumption, sliding-window compression.
- `audio/` — 16 kHz mic with the phone's echo canceller; 24 kHz speaker.
  Without headphones the mic is muted while JARVIS speaks (like desktop's
  half-duplex); tapping the orb stops a reply.
- `assistant/` — session state, reconnects (3 tries, resume handle), stop
  after 3 quiet minutes, transcript, phone instructions (honest that phone
  actions aren't there yet).
- `ui/` — key screen, voice screen with the orb and conversation.

Background (2026-11-01): `VoiceSession` is one per process and runs inside
`VoiceService`, a microphone foreground service with an ongoing "JARVIS is
listening" notification and a Stop button, so leaving the app keeps the
conversation going (it still stops after 3 quiet minutes). The service can
only be started while JARVIS is on screen (Android rule).
Android blocks apps from opening other apps from the background, so when
JARVIS isn't on screen a tool posts an "Open WhatsApp" notification instead
and tells the user to tap it (status `needs_user_tap`).

Digital assistant: MainActivity handles `ACTION_ASSIST`, so JARVIS appears in
Settings → Default apps → Digital assistant app ("Set as assistant" button on
the voice screen). Opened that way it starts listening at once, but on a
locked phone it first asks Android to unlock (KeyguardManager) and only
listens after that.

Music (2026-11-01): the mic can't hear the user over music, so JARVIS takes
transient audio focus while it listens (`audio/MusicPause`): the music app
pauses and resumes when the session ends. Once play_song has pressed Play (or
after media_control play / next) the session ends by itself, so the song isn't
streamed to Gemini; the user swipes to talk again. On Samsung the
assistant opens with a corner swipe (gesture navigation) or by holding Home;
the side key stays Bixby / power menu. Not shown over the lock screen.
### Wake word ("Hey Jarvis", 2026-11-01, test model)

The user asked for it now, so it uses openWakeWord's pretrained `hey_jarvis`
model **for testing only**: that model is CC BY-NC-SA 4.0 (non-commercial).
The three ONNX files sit in `app/src/debug/assets/wake/`, so release builds
don't contain them and the switch doesn't appear there. **Before a public
release:** train our own model (openWakeWord training on synthetic speech from
commercially usable TTS voices; re-train for the final name) and put it in
`src/main/assets/wake/`; nothing else changes.

- `wake/WakeWordModel`: ONNX Runtime (MIT), 80 ms chunks → melspectrogram →
  speech embedding (76×32 → 96) → score from the last 16 embeddings; same steps
  as openWakeWord's streaming code, checked on the Mac (0.99 on "Hey Jarvis",
  0.0 on "Hey Google…").
- `wake/WakeListener`: its own 16 kHz mic (VOICE_RECOGNITION); audio only goes
  through the local model. Score ≥ 0.4 → beep and start the session.
- `VoiceService` runs either the session or, between sessions, the wake
  listener ("Say 'Hey Jarvis' to talk" notification with Turn off). Ignored on
  a locked phone. After a reboot it comes back when JARVIS is opened (Android
  won't start a mic service from the background).
- Tried on the phone: woke from the home screen on the Mac saying it aloud
  (score 0.69), went back to waiting 0.5 s after Stop, woke again.
- Real voices scored only 0.17–0.42 on this model (a Mac voice 0.99; loudness
  isn't the cause), so there is a **voice setup**: the user says the phrase 5
  times; `wake/VoiceProfile` keeps each sample's 16×96 feature window (app-private
  file, no backup, "Forget" deletes it). A chunk with a model score ≥ 0.1 also
  wakes when its window matches a sample closely enough (cosine; cut-off from how
  alike the samples are, 0.90–0.96). Mac tests: the same speaker's phrase 0.98+,
  their other speech ≤ 0.92 ("Hey Travis"); on the phone a Mac voice through the
  air woke at model 0.26 / voice 0.912, and look-alikes didn't reach 0.1. Wake
  threshold 0.4; near misses are logged as numbers for tuning.
- Over music (2026-11-01): the song blurred the user's voice (voice match
  0.75–0.78), so while another app plays media the listener uses the
  echo-cancelled VOICE_COMMUNICATION mic with AcousticEchoCanceler, and goes back
  to VOICE_RECOGNITION when it stops (checked about once a second). The user's
  own voice then woke it over a song at voice 0.902–0.912, sometimes on the
  second try. A session also ends ("music playing") when another app plays media
  for about 6 s while JARVIS is silent: the song sounded like speech and kept a
  session open forever, which kept the wake listener off. YouTube Music
  sometimes takes focus back by itself about 5 s after pausing, so the session
  pauses it once more first, and never re-pauses music a tool just started.
- ONNX Runtime makes the debug APK about 60 MB (two CPU types); a slimmer
  runtime build can come later. Battery use still to be measured.

A3 part 1, phone control (2026-11-01; switched on and tried the same day: the
first run found a crash when control stopped before connecting, and YouTube
Music's Play button has no text, only the description "Play <title>". Both
fixed, plus `open_app`, which opens any app by name and, with control on,
returns its screen at once so the model carries on in the same turn):
- `control/ControlService` (Accessibility): reads the app in front as numbered
  elements, taps (node click, else a gesture at its centre), types, scrolls,
  back / home / recents / notifications. Tools `ui_read`, `ui_click`, `ui_type`,
  `ui_scroll`, `ui_key` (desktop names); each action returns the new screen.
- `control/ControlRules`: blocked apps and risky-tap words (unit-tested).
- `control/ControlOverlay`: the Allow / Cancel card (30 s, else cancelled) and
  the "using your phone · Stop" strip.
- `play_song` with control on: after YouTube Music opens, presses the top
  result's text "Play" button (not the mini-player, which would resume the old
  queue); if it can't, the model is told to ask the user to tap Play.
- With control on, Android lets JARVIS open apps from the background, so the
  "Open app" notification is only the fallback.
- `ui/ControlCard`: disclosure and Turn on button; on Android 13+ also the
  "Allow restricted settings" step.
A3 click-by-sight (2026-11-05; unit tests and build only, **not yet tried on a phone**):
- `ui_tap_seen(target)` for things `ui_read` can't name (image-only buttons, games,
  canvases). The model is told to use it only then.
- `control/AimGrid` (pure, unit-tested): a lettered grid (columns A–F, rows 1–N with
  roughly square cells). `control/SightAim` draws it on an Accessibility screenshot,
  asks Gemini (`gemini-flash-latest`, the user's own key, JSON answer) for the cell
  holding the target, then asks again on a 5×5 grid over the 3×3 cells around it and
  taps the centre of the final cell. Models read a printed label far more reliably
  than they estimate pixel coordinates.
- Safety: blocked apps and JARVIS's own screens are refused before and after aiming;
  the tap's risk is the worst of the model's target, what Gemini says it sees and the
  Accessibility node under the point, so a mislabelled Send still asks for Allow; no
  coordinate tap while the Allow card is up. Protected screens (banking, payments,
  passwords) make Android refuse the screenshot and the user does that step.
- Privacy: the screenshot goes to Gemini for this one request only; it is never
  stored, and Diag logs only the chosen cell labels.
- Needs Android 11+ (`canTakeScreenshot`). After installing this build, turn Phone
  control off and on once so Android grants the new screenshot ability.

Floating orb (2026-11-05; tried on the M31, Android 12): Settings → Floating orb puts
JARVIS's orb (the same drawing as Home) over every app, using "Display over other
apps" (`SYSTEM_ALERT_WINDOW`, off until the user turns it on). `orb/FloatingOrb`:
tap = talk / stop / cut in, double-tap = `orb/TypeBox` (a text box above the keyboard;
the text goes to the session as the user's turn and resets `TurnTrust`), drag = move,
snaps to the nearest side, position remembered. Hidden while JARVIS's own screen is
open. `orb/OverlayHost` gives Compose a lifecycle outside an Activity. Checked on the
phone: shows, tap starts and stops a session with the mic from the background, typed
question answered, drag moves without starting a session. Since 2026-11-05 it also
comes back by itself when the process starts (`App.onCreate`: after an update, a kill
or a reboot, Android restarts phone control and notification access).

Notification triage (2026-11-05; tried on the M31): "what did I miss?" calls
`notifications_check`. `notify/NotificationWatch` (Notification access, turned on in
Settings → Notifications) keeps the last 12 h, at most 60, **in memory only**; the log
gets counts. `notify/Triage` (pure, unit-tested) sorts before Gemini sees anything:
people's messages and missed calls one line each, name first; links from unknown
numbers flagged as suspicious (link not passed on); verification codes named with the
digits hidden; groups, offers and other apps only counted. The result taints the turn
(`TurnTrust`), so a message can't make JARVIS call or send without the Allow tap.
Checked with test notifications: suspicious link and code reported, digits not.

Secure-screen handover (2026-11-05; tried on the M31): JARVIS never pays or types a
PIN, password or OTP and never touches banking/UPI apps; at such a step it calls
`hand_to_user(step)`. `ControlOverlay.handover` shows a "Your turn" card at the top (so
it doesn't cover the app's Pay/Submit button) with Done and Stop, keeps the screen on,
and waits up to 2.5 min (tool timeout 160 s, under the 3-minute idle stop). After Done
it returns the new screen (never one from a blocked app) and the task carries on; Stop
or no answer ends it. Checked on the phone: card shown, Done resumed the reply.

Watch my messages (2026-11-05; tried on the M31): "keep an eye on my messages" calls
`watch_messages(minutes)` (default 60, max 180, 0 stops). `notify/MessageWatch` hears
each new notification; `notify/WatchRules` (pure, unit-tested) decides, biased to
silence: only a person's message or missed call, or a link from an unknown number;
one alert per 45 s, the same person once per 10 min; nothing on silent/vibrate or
during a JARVIS conversation. It says who and where, never what ("Mom sent a message
on WhatsApp"), with the phone's own text-to-speech: nothing goes to Gemini. Checked:
a scam-style link was spoken as a warning; an offer stayed silent.

Calendar without Google sign-in (2026-11-05; tried on the M31): JARVIS reads the
phone's own calendar (`calendar/PhoneCalendar`, `READ_CALENDAR`, repeating events via
Instances; all-day events read in UTC), so no Google Cloud project, OAuth or API
verification is needed and it works for public users. Tools: `calendar_list` (day plan,
titles marked as data; taints the turn), `calendar_add` and `calendar_change` (open the
calendar app with the event filled in, the user taps Save). `calendar/CalendarText` is
pure and unit-tested. Permission prompts asked from the orb or wake word now bring up
JARVIS's screen, where Android can show them. Checked: permission prompt, empty day
read back, a test event opened filled in (17:00–17:30) and discarded.

Email without the Gmail API (2026-11-05; tried on the M31): no Google sign-in, no
restricted Gmail scopes, so no CASA assessment for a public release. "Any emails?" is
`notifications_check`: `Triage` now has an Emails group (Gmail, Outlook, Samsung Email,
Yahoo; sender: subject), with no-reply senders and offers kept quiet; the message watch
never reads emails aloud. Reading a particular email uses `open_app` and the ui tools.
`email_compose` (`tools/MailTools`) finds the address in Contacts (`searchEmails`), asks
when several people or addresses match (`MailPick`, unit-tested) and opens the email
app's compose screen filled in (mailto plus extras: Gmail reads only the extras); the user
taps Send. Checked: Gmail compose opened with To, subject and body.

Memory and routines (A5, 2026-11-05; tried on the M31): `remember`, `recall`, `forget`
keep short notes in JARVIS's private storage (`memory/MemoryStore`; never backed up or
moved, see data_extraction_rules). `memory/MemoryRules` (pure, unit-tested) refuses
anything that looks like a password, PIN, OTP or card number and finds notes by their
words. Routines: `routine_save` (name + plain steps, max 10) and `routine_run`, which
returns the steps for the model to carry out with the normal tools and approvals; a
built-in "Good morning" (time, weather, what I missed, calendar). Automations shows the
routines (Delete), Settings → Privacy the note count (Forget all). `TurnTrust` holds
remember / forget / routine_save for the Allow tap after other people's text was read,
so a message can't plant a memory or routine. Checked: note saved, recalled, forgotten;
a PIN wasn't stored; "good morning" ran its four steps.

Hands-free replies (2026-11-05; unit-tested, the routing fix not yet confirmed with a real
message): a person's chat notification with a Reply box (WhatsApp, SMS) gets a `[reply N]`
id (`notify/Replies`, in memory only; never groups). `reply_prepare` stores the reply and
returns the read-back line, sending nothing; `reply_send` sends through the notification's
RemoteInput only if the user's own words after the read-back are a clear yes
(`notify/VoiceConsent`, pure: no/nahi/ruko or doubt = no; repeating the message, name or app
= JARVIS's own echo = no), within 2 minutes. The model can't approve it: the words come from
the mic transcript or typing (`ToolRunner.userSpoke(text)`). `whatsapp_send` / `sms_send`
point to `reply_prepare` when that person just messaged, since opening the app clears the
notification (first phone test failed that way).

Part 2 still to do: phone settings tools, WhatsApp
read-aloud and voice notes, battery-exemption onboarding, volume-key Stop.

What A2 adds (tools the model calls through Gemini Live function calling;
`assistant/ToolRunner` runs them in order and answers each call by id):
- `call_contact`, `whatsapp_send`, `sms_send` — find the contact (asks when
  several people or numbers match, never guesses) and open the dialer, WhatsApp
  or Messages with everything filled in. **The user taps Call or Send.**
- `set_alarm`, `set_timer` — straight to the Clock app (no screen).
- `reminder_set`, `reminders_list`, `reminder_cancel` — JARVIS's own
  notifications at a time (`reminders/`), exact when Android allows, set again
  after a reboot.
- `play_song` (YouTube Music or Spotify), `media_control` (play, pause, next,
  previous), `get_weather` (Open-Meteo, last city remembered),
  `get_current_datetime`, `open_web_search` (Google results in the browser).
- Opening another app waits until the spoken reply ends, one app per turn, and
  ends the voice session (it can't listen in the background yet).
- Permissions are asked when first needed (Contacts, notifications); the app
  then tells the model whether the user allowed it.
- Instructions version 2: tools for every action, never say "sent" or
  "called", read out choices, open apps last when there are several requests.

Dependencies: AndroidX (Core, Activity, Lifecycle, Compose, Material 3) and
OkHttp, all Apache-2.0; org.json (public domain) for unit tests only.

## Risks

- **Google Play.** Apps using the Accessibility API for anything other than
  helping people with disabilities must declare it and show a prominent
  disclosure, and an AI agent that controls other apps may be rejected. Plan
  on APK distribution; try Play only after A6.
- **Google OAuth verification.** Gmail scopes need the same verification as
  desktop; the Android client is added to the same project.
- **Battery and background limits** vary by brand; expect per-brand fixes.
