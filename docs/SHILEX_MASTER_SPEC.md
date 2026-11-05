# Shilex Android: master spec

The Android app in `android/`: a voice-first assistant that does real tasks on the
phone and stays honest about what it did. Status of each part lives in
[`SHILEX_PROGRESS.md`](../SHILEX_PROGRESS.md); measurements and phase history
in [ANDROID_UPGRADE.md](ANDROID_UPGRADE.md); background in
[ANDROID.md](ANDROID.md).

## Principles

1. **Local first.** Simple phone actions run on the phone with no Gemini call and
   keep working without internet or a working key.
2. **The model never approves itself.** Anything that sends, calls, books or pays
   is finished by the user (in the target app or on JARVIS's Allow card, which
   only a finger can press).
3. **Report only what happened.** "Opened WhatsApp with the message" is not
   "sent"; "opened BookMyShow" is not "booked".
4. **No backend, bring your own key.** No Firebase, no hosted service; the
   Gemini key stays in Android Keystore.
5. **Battery.** Between requests only the wake word runs (gated by a quiet-room
   check); Gemini is disconnected.

## Pipeline

```
"Hey Jarvis"  (wake/: openWakeWord + voice profile, on the phone)
   ↓
Speech  (local/LocalTurn: on-device recogniser → Vosk offline → network only if allowed)
   ↓
Local intent router  (local/LocalRouter: English + Hinglish, deterministic)
   ├─ match → local/LocalActions → spoken reply → standby
   └─ no match → Gemini Live session with the heard text
                    ↓
              Gemini picks tools (planning and interpretation)
                    ↓
              Capability registry  (task/Capabilities: unknown tools refused)
                    ↓
              Risk check + duplicate guard  (task/DuplicateGuard for High/Financial)
                    ↓
              Tool runs  (tools/*, assistant/ToolRunner)
                    ├─ risky on-screen taps → Allow card (control/ControlOverlay)
                    └─ send / call / pay → opened for the user to finish
                    ↓
              Verification where possible  (tools/SendCheck reads the chat)
                    ↓
              Task state + activity  (task/TaskTracker, local/ActivityLog) → UI and voice
```

The brief's twelve components map to this code:

| Component | Where |
|---|---|
| Voice input manager | `assistant/VoiceService`, `wake/WakeListener`, `audio/MicRecorder` |
| Speech recognition | `local/LocalTurn`, `local/OfflineSpeech`, Gemini Live audio |
| Local intent router | `local/LocalRouter` |
| AI intent interpreter, task planner | Gemini Live with tool declarations (`assistant/Instructions`) |
| Capability registry | `task/Capabilities` |
| Task execution engine | `assistant/ToolRunner`, `tools/*` |
| Confirmation manager | `control/ControlOverlay` + Finish.User handover |
| Android integration layer | `tools/*`, `control/ControlService`, `local/LocalActions` |
| Task state manager | `task/TaskTracker` |
| Activity logger | `local/ActivityLog` (memory) and `Diag`/`DiagFile` (timings only) |
| Error recovery | reconnects in `VoiceSession`, tool timeouts, `DuplicateGuard.forget` on failure |

## Learning (on the phone)

`learn/Habits` (app storage, `habits.json`, no backup, Settings switch, Forget):
counts of each phone command by hour (Home shows the most used ones), and
phrases the local router missed but Gemini then carried out as a phone command
within 60 s, so those words run locally next time. Gemini gets a two-line
summary at session start, marked as a hint, never a reason to act. Contact
choices are never learned: recipients are always asked.

## Risk levels

| Level | Examples | Rule |
|---|---|---|
| Low | open app, volume, battery, timers, weather | runs at once |
| Medium | read the screen, tap or type on screen, cancel a reminder | runs; a tap whose label means send, call, delete, pay or allow waits for the Allow card |
| High | WhatsApp, SMS, call | opened pre-filled; the user taps Send or Call; identical repeats within 90 s are refused |
| Financial | ticket booking | guided handoff only; the user pays in the provider's app; JARVIS never pays and never says "booked" |

Banking, UPI, wallet, password, authenticator, Play Store, Settings and
JARVIS's own app are never read or touched (`ControlRules`).

## Task model

Each request is one `Task`: id, title, risk, state, steps, and a plain `detail`
of what is true now. States: Understanding, Planning (needs an answer),
AwaitingConfirmation, Executing, WaitingForYou (send, call or pay is the
user's), Completed, Failed. Steps come from real tool calls and results, never
from the model's words.

## WhatsApp flow

1. Gemini extracts the recipient and message (English, Hindi, Hinglish; other
   languages as Gemini handles them).
2. `Recipients.resolve`: needs the Contacts permission; several matching
   contacts or numbers → asks; never guesses.
3. WhatsApp opens with the chat and message filled in (the documented
   `api.whatsapp.com/send` link). The message is visible to the user there.
4. The user checks it and taps Send.
5. With phone control on, `SendCheck` watches the chat for 90 s: "sent" only
   when the text shows in the chat and not in the typing box. Otherwise the task
   stays "Your turn".

Personal WhatsApp has no public send API; JARVIS doesn't press Send itself.

## Ticket booking flow (movies)

BookMyShow, District and Paytm publish no public booking API, so JARVIS works the
user's ticket app on screen (`book_tickets`, `tools/InAppSearch`):

1. The ticket app is opened fresh on its home screen (first found by name: BookMyShow,
   District, Paytm; no guessed package names or deep links).
2. With phone control on, the phone itself sets the city if the asked-for one isn't
   shown (finds the city name by sight, searches the new one) and searches the film.
3. Gemini carries on with the ui tools: show list, date, a show matching what the user
   said (or it reads the shows out and asks), number of tickets, seats. "Book tickets"
   taps need the Allow card.
4. Every Pay / Buy tap is refused outright (`ControlRules.Risk.Money`), not offered on
   the Allow card, and payment apps are blocked: JARVIS stops at the payment screen
   and says the total it reads there. The user pays. It never says "booked".

Without phone control it's a handoff: the app opens and the user does it all. Paytm is
a payments app, so it is only opened, never controlled. While JARVIS works in an app
the screen is kept on (the control strip holds FLAG_KEEP_SCREEN_ON for 60 s after the
last action).

## Not doing (now)

Payments or OTP handling of any kind; storing card or UPI details; bypassing
CAPTCHAs or app security; a hosted backend; an unrestricted AI agent over
Accessibility (each action is a separate tool call, risky taps need Allow, and
sensitive apps are blocked).
