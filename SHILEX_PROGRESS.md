# Shilex Android progress

Updated 2026-11-03. "Phone" means tested on the Galaxy M31 (Android 12) in this
project; anything else says what it was tested with. Design: [docs/SHILEX_MASTER_SPEC.md](docs/SHILEX_MASTER_SPEC.md).

## Completed

| Item | Evidence |
|---|---|
| Standby battery: ONNX one thread, quiet gate with 2.5 s replay | Phone: 169 → 8 CPU-s/min (people nearby), 0–3% of a core in a quiet room; wakes through the gate (233f00a) |
| Local commands: router, actions, Vosk offline speech | Phone, test voices: time, volume, torch on/off, battery, "YouTube kholo"; 8 router unit tests (about 90 phrases) pass (6b10b4e) |
| New UI: Material 3 light/dark, Home/Automations/Activity/Settings, onboarding | Phone, light mode: all screens and onboarding steps (8666ce4) |
| Allow card can't get stuck; never shown on a locked phone | Phone: the orphaned card gone after the fix (1a4cc0b) |
| Live wake-word badge, liquid orb | Phone: badge toggles live; orb standby frame (c6efe0b) |
| Phone controls also through Gemini (`device_control`, same code as local commands) | Phone: in a Gemini session, torch on, then torch off and volume 40% (camera log and audio state confirm) |
| Learning on the phone (learn/Habits): usage counts by hour, phrases learned from Gemini fallbacks, favourites on Home, summary for Gemini, Settings switch and Forget | Unit tests (HabitsTest); Settings section seen on the phone; learning from real use not yet seen |
| Wake-word standby notification silent and minimized (own channel) | Built; not yet seen on the phone (wake word was off) |
| Interrupting a reply: tap the orb, notification Stop, talk over it with headphones, and wave over the phone (proximity sensor, only while a reply plays) | Wave: built, not yet tested by hand on the phone |
| Talk over JARVIS on the loudspeaker: SpeexDSP echo canceller fed with the exact played audio (aligned by the track's playback position), talk-over only once the canceller is proven in this conversation | Phone: echo cut from 3000–7600 to 10–270 once settled; 5 quiet replies (14–40 s) played through with no self-interruption after the readiness rule; talking over it with a real voice not yet tested (a Mac speaker is 30 dB too quiet to stand in) |
| Capability registry, risk levels, task states, duplicate guard | Unit tests (TaskTest) |
| Task card on Home, Automations tab | Phone: Automations tab rendered; task card not yet seen with a real task |
| WhatsApp send check (only "sent" when seen in the chat) | Unit tests on screen data; not yet on the phone |
| Movie booking up to the payment screen (`book_tickets` + `InAppSearch` + ui tools; Pay/Buy taps refused) | Phone, 2026-11-05: "Udta Teer, any show after 3 PM" went search → film page → Allow for Book tickets → today 3:00 PM show → 2 seats → seats picked → stopped at "Pay ₹600" (no pay tap). City change done by the phone/Gemini in a later run. Gemini sometimes hands a step back to the user ("aap pick kar lijiye") instead of carrying on; saying "continue" resumes it |

Android unit tests: 72 pass, 0 fail (`./gradlew testDebugUnitTest`, 2026-11-03).

## Pending

- Phone test by the owner: WhatsApp to a real contact (preview, Send, "sent"
  detection), ambiguous contact names; booking with the owner's own voice end to end.
- Booking: Gemini Live sometimes stops mid-flow and asks the user to tap; the task
  card shows "Done" after screen steps although payment is the user's.
- Routines ("good morning") and a routine builder screen.
- Quick notes; local reminders by voice (reminders exist through Gemini).
- Notification read-aloud with explicit consent.
- Gujarati: not handled by the local router; Gemini only.
- ChatGPT handoff (Phase 3 of the upgrade plan): ChatGPT is not installed on the
  test phone.
- Own "Hey Shilex" wake model (licence audit first); release build without the
  non-commercial model.
- Battery over a full day (the 14:30 run ended when the phone was charged).

## Failed tests

- Google's network speech service returned "no match" twice for the owner's
  commands (15:54, 20:01); cause not known. Offline (Vosk) speech worked in
  tests with test voices.
- An American test voice was badly recognised by the Indian-English offline
  model ("what time is it" → "but china said").

- Talking over a reply on the loudspeaker (owner test 2026-11-03/05): the owner's
  voice reaches the mic at about 120–220, the echo left after the canceller is
  100–300 (spikes 500–800), so a voice can't be told from it; the bottom speaker sits
  next to the bottom mic. Raw (unprocessed) mic clips at high volume. Talk-over works
  with headphones; on the loudspeaker use the orb, Stop, or a wave.
- Voice interruption on the loudspeaker without our own echo canceller: the
  phone's built-in canceller let the reply through at mic levels 3000–5800, so
  talking over it cut the reply off by itself, and a "stop" word listener fired on
  the echo (confidence 1.0) and missed two real "stop"s. Replaced by SpeexDSP
  (below).

## Unverified features

- Dark mode on the phone; large font sizes; TalkBack.
- Orb's moving states (listening, thinking, speaking) on the phone.
- Airplane-mode use of local commands.
- Task card with real Gemini tasks; WhatsApp send detection; booking handoff.
- Allow-card fix with two real simultaneous risky taps.
- Wave to interrupt: the M31's proximity sensor is Samsung's touchscreen-based
  "Ear Hover" sensor; whether it sees a wave with the screen off is unknown.

## Technical blockers

- A "Hey Google"-style wake word (system hardware, no notification, near-zero
  battery) is reserved for preinstalled assistants. Zero-battery alternatives:
  the assistant gesture (JARVIS as default digital assistant) and Samsung's side
  key (Settings → Advanced features → Side key → Double press → Open app).

- No on-device speech recogniser on the M31 (verified), hence Vosk.
- System hotword APIs are not available to third-party apps (verified against
  the public SDK), so the wake word needs a foreground mic service.
- No public booking API for Indian ticket apps: booking stays a handoff.
- Personal WhatsApp has no public send API: the user taps Send.
- The hey_jarvis model is CC BY-NC-SA: debug builds only.

## Next steps

1. Owner phone test of WhatsApp and booking (above), then fix what it finds.
2. Tune the Hinglish sound-alike table on the owner's own voice.
3. Routines (good morning / night) with a simple builder, local only.
4. ChatGPT handoff once ChatGPT is installed.
