# Android upgrade: audit and phased plan (2026-11-03)

Baseline: commit 227bf76 plus the Android work after it. Facts marked
**measured** or **verified** were checked on the Galaxy M31 (Android 12) or
against the Android SDK in this session; everything else is a plan or an
assumption, and says so.

## 1. Architecture today

- `VoiceService`: foreground service (microphone type). Two modes: a live
  session, or the wake listener between sessions. Stops itself when neither
  is wanted.
- `VoiceSession`: one per process. Mic → Gemini Live websocket → speaker,
  reconnects, 3-minute idle stop, music watchdog. Gemini is connected only
  while a session runs; standby has no network connection.
- `wake/`: openWakeWord in ONNX Runtime (mel → embedding → "hey jarvis"
  score), plus a per-user voice profile (cosine match). Debug assets only.
- `ToolRunner` + `tools/`: about 20 tools that Gemini calls (apps, clock,
  reminders, comms, media, info, screen). Every tool today is reached through
  Gemini; there is no local route.
- `control/`: Accessibility Service, blocked apps, the Allow/Cancel card for
  risky taps (`ControlRules`).
- UI: one Compose screen (`VoiceScreen`), key screen, voice-setup dialog.
- Data: `KeyVault` (Android Keystore), `Settings` (plain preferences, no
  secrets), `DiagFile` (app-private log).

## 2. Problems found

| # | Problem | Evidence |
|---|---|---|
| 1 | Standby used **about 2.8 CPU cores, nonstop**: 169 CPU-seconds per minute, 647 CPU-minutes in 4.5 h. ONNX Runtime's default thread pools (a thread per core, busy-waiting between runs). This was the battery drain. | **measured** (`/proc/<pid>/stat`, `top -H`) |
| 2 | The wake model ran every 80 ms even in a silent room (about 40% of one core after fixing #1). | **measured** |
| 3 | The orb animated at full frame rate while the session was off. | code |
| 4 | Every command, even "pause music", needs Gemini (network, quota, latency, cost). | code |
| 5 | Only one screen; no onboarding flow, no settings, no activity history. | code |
| 6 | Wake model is CC BY-NC-SA (non-commercial). It cannot ship. | licence |
| 7 | A just-stopped wake thread could still be using the model when a new one started. | code |

## 3. Platform limits (do not design around wishes)

- **Hardware/system hotword is not available to us. Verified:** the public
  `android.jar` (API 35) has no hotword methods on `VoiceInteractionService`
  and no `AlwaysOnHotwordDetector` / `HotwordDetectionService` classes; they
  are system APIs for preinstalled assistants. A third-party app hears a wake
  phrase only by holding the mic in a foreground service, as JARVIS does.
- **On-device speech recognition:** `SpeechRecognizer.createOnDeviceSpeechRecognizer`
  exists from API 31 (the M31 is API 31). Whether the phone has an offline
  model for en-IN / hi-IN is **not yet checked**; Phase 2 checks it at run
  time and never labels the network recogniser "offline".
- **Mic sharing (Android 10+):** normally only one app receives mic audio;
  an app capturing for a call (`VOICE_COMMUNICATION`) silences others.
  Whether ChatGPT Voice silences the JARVIS wake listener is **not tested**.
  ChatGPT is **not installed** on the test phone (verified), so Phase 3 waits
  for it.
- **Samsung battery management** can stop background services; onboarding
  must ask for the battery exemption.

## 4. Phases

**Phase 1: battery and wake lifecycle.** Status: see section 5.
- `wake/WakeWordModel.kt`: one thread per model, no spinning.
- `wake/SpeechGate.kt` (new): loudness gate with an adaptive background
  level; the model runs only while there is sound (2 s hold).
- `wake/WakeListener.kt`: keeps the last 2.5 s of audio and replays it
  through the model when the gate opens, so it hears the phrase exactly as
  it would have running nonstop; music keeps the model on; logs every
  10 minutes how often the model ran; waits for an old thread before
  starting.
- `ui/Orb.kt`: still frame in standby.

**Phase 2: local commands (no Gemini).**
- `local/Intent.kt`, `local/LocalRouter.kt` (new): deterministic English and
  Hinglish matching ("YouTube kholo", "volume 30 percent kar do", "torch on
  karo") with parameter extraction; unit-tested phrase tables.
- `local/DeviceActions.kt` (new): volume and mute (`AudioManager`), media keys,
  torch (`CameraManager.setTorchMode`), battery and charging, time and date,
  and app launch through the existing `AppMatch`; timers, alarms and
  reminders through the existing tools.
- Speech: after the wake word, Android's on-device recogniser when
  `isOnDeviceRecognitionAvailable` is true; otherwise ask the user whether
  to use Google's network recogniser or go straight to Gemini. Nothing is sent
  to Gemini for a matched local command; unmatched requests open a Gemini
  session as today.
- Gemini failure (no key, quota, no network) leaves local commands working.

**Phase 3: assistant handoff (ChatGPT).**
- Launch ChatGPT through its launcher intent only (no invented deep links).
  "New chat" and "voice" through the Accessibility Service, with an
  Allow card the first time, stop JARVIS's mic, then measure on the phone
  whether the wake listener still receives audio while ChatGPT Voice runs.
- If it doesn't, the legitimate return paths are the assistant gesture
  (long-press Home / side key, JARVIS is the digital assistant), the
  notification button, or a volume-key shortcut. Document what was measured.

**Phase 4: UI redesign.** Material 3, light and dark, bottom navigation
(Home, Commands, Activity, Settings), status chip (Standby / Listening /
Thinking / Doing), local-or-cloud badge, quick actions, onboarding
(welcome → key → check → local vs cloud → mic → wake word → optional
Accessibility → done).

**Phase 5: productivity.** Notes, routines (good morning / night, custom
sequences), contacts with disambiguation, WhatsApp compose with fresh
approval, notification read-aloud with explicit consent.

**Phase 6: release.** Own "Hey Shilex" model (audit the openWakeWord feature
models' and training data's licences first), battery-exemption onboarding,
signed release build without the non-commercial assets, Play accessibility
policy review.

Every capability gets a label: fully local, local with network, or
Gemini-dependent.

## 5. Phase 1 results

Standby CPU of the app process, phone on battery, screen off, wake word on
(**measured** with `/proc/<pid>/stat` over the stated window):

| Build | CPU-seconds per minute | Share of one core |
|---|---|---|
| Before (227bf76 + Android work) | 169.5 | about 280% |
| One ONNX thread, no spinning | 23.9 | about 40% |
| + quiet gate, people talking nearby (model ran 32% of 10 min) | 8.3 | about 14% |
| + quiet gate, silent room (spot check, `top -H`) | — | 0–3% |

- Wake through the gate **verified**: three Mac text-to-speech voices said
  "Hey Jarvis" after a silent spell; all three woke it (scores 0.83, 0.95,
  0.48). The phone was locked, so the existing lock-screen guard ignored them.
- 46 Android unit tests pass (4 new in `SpeechGateTest`).
- **Not yet measured:** battery percentage over hours (the phone's charge
  counter over 10 minutes includes the whole phone, so it says nothing about
  JARVIS alone), the user's own voice through the gate, quiet or distant
  speech near the gate's floor, and a full day of standby. Next step: an
  overnight run with `dumpsys batterystats --reset` before and
  `dumpsys batterystats app.shilex.android` after.
- Phase 1 status: **code complete, field-testing pending** (the user's
  voice, a day of standby).

## 6. Phase 2 results (local commands)

- **Verified on the phone:** Android reports **no on-device speech recogniser**
  on the M31 (`isOnDeviceRecognitionAvailable` false), so the plan's first choice
  is unavailable. The owner chose Vosk offline as the default, with the
  phone's network recogniser as an opt-in setting (off by default).
- New code in `android/.../local/`: `LocalRouter` (English and Hinglish phrases,
  spoken numbers, a sound-alike table for what the offline model writes),
  `LocalActions` (volume, mute/vibrate, media keys, torch, battery, time,
  date, timers, alarms, open app), `OfflineSpeech` (Vosk), `LocalTurn` (wake →
  speech → router → action → spoken reply via Android text-to-speech, else
  Gemini with the heard text), `ActivityLog` (in memory, for the new UI).
- Capability labels: all of the above are **fully local**; unmatched requests
  are **Gemini-dependent**; the network recogniser option is **local with
  network**.
- **Device tests** (Mac speaker, test voices; the owner's own voice not yet
  tested): offline speech did time, volume 30%, torch on, torch off ("flashlight
  of cairo"), battery and "YouTube kholo" (after adding "collar" as a
  sound-alike); each action took 28–289 ms after the words were recognised.
  The network recogniser did battery, volume and torch. An American test voice
  was recognised badly by the Indian-English model ("what time is it" became
  "but china said"); misses go to Gemini, so they cost a Gemini call, not a
  wrong action.
- Model: unpacked once in 0.6 s, loaded in about 0.85 s while the mic already
  records (nothing said is lost), kept 5 minutes after the last use. The app's
  memory (PSS) with the model loaded: 192 MB. Debug APK: 119 MB (was about
  60 MB; Vosk's native library is 10 MB per CPU type, the model 37 MB).
- 54 Android unit tests pass.
- **Not yet tested:** airplane mode (needs the owner to switch it on), the
  owner's own Hinglish, headphones, alarms and timers by voice on the phone,
  lock screen (wakes are ignored while locked, by design).
- **Settings switches** for local commands and network speech exist in code
  (`Settings.localCommands`, on; `Settings.networkSpeech`, off) and get their
  screen in Phase 4.

## 7. Phase 4 results (new UI)

- Material 3 theme for light and dark (follows the phone), new type scale and
  shapes; the window background now follows day/night too.
- Bottom navigation: **Home** (status: Standby / Listening / Working / Thinking
  / Speaking, an "On phone" or "Gemini" badge, the orb (still in standby), a mic
  button, four quick actions that run locally, recent activity), **Commands**
  (what runs on the phone and what needs Gemini, with Hinglish examples),
  **Activity** (what was done, in memory only, never the words), **Settings**
  (Gemini key, default assistant, wake word and voice, local commands and the
  network-speech opt-in, which recogniser is in use, phone control, battery
  exemption, privacy, version).
- Onboarding (7 steps): welcome, key (checked with Google; says the free tier
  has limits and paid use is billed), what runs where, microphone, wake word
  and voice, optional phone control, done. Optional steps can be skipped.
- **Checked on the phone (light mode):** every onboarding step, all four tabs,
  quick actions Battery and Time (shown in Recent and Activity).
- **Not checked:** dark mode on the phone (the phone is in light mode and
  switching it is a system setting), larger font sizes, TalkBack.
- Follow-up 2026-11-03: the Home "Wake word on/off" badge now updates live
  (it read the setting once); checked on the phone by toggling in Settings. New
  orb: a liquid shape with drifting colour lights that swells with the voice
  level (mic while listening, the reply while speaking), a turning arc while
  thinking, and one still frame in standby. Standby checked on the phone; the
  moving states not yet seen on the phone.
