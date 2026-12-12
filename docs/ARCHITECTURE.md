# Architecture

## Shape of the system

```
 Surfaces            Desktop UI (Qt/QML, UI thread)      Phone remote (HTTPS + WebSocket)
                              │  CoreBridge                    │ remote/server.py (paired phones)
                              ▼                                ▼
 Core API           CommandGateway (commands in)  ·  EventBus (typed events out)
 ───────────────────────────────── core thread / asyncio loop ─────────────────────
 Conversation       ConversationSession ── RealtimeProvider (GeminiLive | Scripted)
                          │        ▲             ConnectionSupervisor (backoff)
 Voice              VoiceInput (mic → VAD gate) · SoundDeviceSpeaker
 Execution          ToolExecutor → PolicyEngine → ConfirmationService → TaskEngine
 Capabilities       ToolRegistry (built-in tools) · ConnectorRegistry · PlatformServices
 Foundation         SettingsStore · CredentialStore · Database · Diagnostics
 Future             AuthService · SyncService · UpdateService (contracts + local impls)
```

**Rule:** surfaces never call services directly. They send commands through
`CommandGateway` and render events from the `EventBus`. Every event payload is
a pydantic model and serialises to JSON (`Event.to_json_dict()`), so a phone
client can consume exactly what the desktop consumes.

## Threads

| Thread | Owns |
|---|---|
| UI (main) | `QGuiApplication`, QML, view models |
| `shilex-core` | asyncio loop: every core service |
| PortAudio callbacks | mic/speaker I/O only; hand off with `call_soon_threadsafe` |
| `sqlite` worker | the single SQLite connection |
| `shilex-hands` | webcam + hand landmarks while gestures are on; hands results to the core loop |

`CoreRuntime.submit()` schedules gateway coroutines from any thread.
`CoreBridge` re-emits bus events as queued Qt signals.

## Package map (`src/shilex/`)

| Package | Responsibility |
|---|---|
| `version.py`, `branding.py` | Single source of version and user-visible name |
| `app/` | Composition root (`bootstrap.py` builds the `Core` from `core.py`), runtime thread, gateway (`gateway.py` + page commands in `gateway_pages.py`), assistant state, background jobs, console, `volume_hud.py` (announces volume changes for the on-screen indicator) |
| `core/` | Event bus & envelope, ids (UUIDv7), clock, base errors |
| `config/` | Settings schema (pydantic) and atomic store with migrations |
| `credentials/` | `CredentialStore` (keyring / memory), redaction |
| `storage/` | SQLite access, numbered SQL migrations, repositories |
| `ai/` | Provider contract, Gemini Live + scripted providers, session, supervisor, instructions |
| `audio/` | Devices, mic/speaker streams, VAD, `VoiceInput` controller, `AudioRoute` (chosen devices + headphones) |
| `tools/` | `ToolSpec`, registry, schema export, executor, built-in tools |
| `tasks/` | Task model and engine |
| `safety/` | Risk levels, policy, confirmation engine, voice confirmation, audit contract |
| `integrations/` | Connector contract + registry; Gemini, Google, mail, WhatsApp, Brave, calls (`calls/tools.py`: tel:/facetime: links after approval) |
| `platform/` | OS contracts, app matching, macOS, Windows and Linux backends |
| `diagnostics/` | Checks, runner, redacted report |
| `accounts/` | Future boundary with an honest local implementation |
| `agent/` | Computer-use agent: observe → plan (vision model) → act via normal tools → verify |
| `updates/` | Signed update feed, verified download, Mac/Windows install (docs/RELEASING.md) |
| `vision/` | Screen change gate, hand poses → gestures (`gestures.py`), webcam hand tracking (`hand_camera.py`, optional extra) |
| `ui/` | Bridge (`core_bridge.py` + page slots mixin in `page_slots.py`), view models, QML (components, cards, pages) |

## Key flows

**Voice turn.** Mic frames (20 ms, 16 kHz PCM16) → `VoiceInput` runs an energy
VAD; only speech plus 300 ms pre-roll is streamed → `ConversationSession` →
`provider.send_audio`. At the end of speech the gate sends `audio_stream_end`.
Model audio (24 kHz) → speaker queue; `Interrupted` flushes it (barge-in).
Half-duplex mode ignores the mic while the assistant talks, except while headphones are
the output (`voice.headphones_auto`). `app/audio_watch.py` polls the system output every 2 s;
on a change, or a device picked in Settings, it closes the streams, re-reads PortAudio's
device list and reopens them — no restart.

**Tool call.** `ToolCallRequested` → `ToolExecutor.execute`:
resolve (model-visible only) → validate with the tool's pydantic model →
policy (risk floor, OS permissions, user strictness) → create task →
optional `prepare` (resolve fuzzy input such as an app name) → run with a
timeout, or defer for confirmation → normalise into `ToolResult` → audit.

**Confirmation.** See [SECURITY.md](SECURITY.md#confirmation-engine).

**Connection.** `ConnectionSupervisor` calls `session.run_once` in a loop.
Clean ends (server go-away, tool-set change) reconnect at once with the
session-resumption handle; failures back off (equal jitter, 1→30 s, then
OFFLINE with 60 s retries). Non-retryable errors (bad key, unknown model)
wait for the user. A watchdog marks the link DEGRADED after 12 s without a
reply and forces a reconnect after 30 s. Every state change is published.

**Assistant state.** `AssistantStateMachine` derives one state from events,
by priority: awaiting confirmation › error (brief) › executing › offline ›
speaking › thinking › success (brief) › listening › idle.

## Desktop presentation (2026-12-12)

The desktop still renders the same `CoreBridge` and view models. `Main.qml` keeps
the six page indices, keyboard shortcuts, connection dialogs, confirmation drawer,
floating approval window and command bar. The presentation is shared by macOS and
Windows; no platform service or command gateway changes are needed.

`PresencePanel` composes `CoreOrb` (the retained component name), `AvatarGeometry`
and `AvatarPainter` into an original procedural humanoid portrait. Existing
`assistantState`, `micLevel`, `speakerLevel`, `gestureSerial` and `handVisible`
properties drive its appearance. Its face, neck and torso are visualisations, not
additional sensors or capabilities. The voice scopes show the existing audio
level envelope; device vitals come from `DashboardViewModel`.

The portrait timer is bounded to approximately 29 frames per second and pauses
when hidden or minimized. The existing **Reduce motion** setting stops autonomous
movement; state changes and current audio levels still render. Geometry and
static lighting are cached. All artwork is native QML/Canvas, so release resources
continue to be collected by the existing QML packer, with no new dependencies.

Mission Control has a compact **Overview** switch for reaching the existing
calendar, mail, device, connections and activity cards at smaller widths. Task
steps and settings navigation scroll. The shared theme, controls, page headers
and empty states cover Memory, Contacts, Connections, Diagnostics and every
Settings section. See [CONTROL_CENTRE.md](CONTROL_CENTRE.md) for review commands
and verification boundaries.

## Storage

Paths come from `platformdirs` (override with `SHILEX_HOME`):
`config/settings.json` (no secrets), `data/shilex.db` (SQLite WAL),
`logs/shilex.jsonl` (redacted, 7-day rotation). User-owned tables carry
`owner_id`, `updated_at`, `deleted_at`, `rev` so sync can be added later.
Secrets live only in the OS credential vault. `google_contacts` is a
read-only local mirror of Google Contacts (`integrations/google/contacts_sync.py`,
sync-token based, wiped on disconnect); `contact_usage` holds decaying
per-recipient counts used to prefer the usual person among namesakes
(`personal/contact_usage.py`).

## Extension points

Tools → [ADDING_TOOLS.md](ADDING_TOOLS.md). Services → [ADDING_INTEGRATIONS.md](ADDING_INTEGRATIONS.md).
New AI provider → implement `ai.provider.RealtimeProvider`; nothing else changes.
New OS → implement the protocols in `platform/base.py` and select it in `platform/factory.py`.
