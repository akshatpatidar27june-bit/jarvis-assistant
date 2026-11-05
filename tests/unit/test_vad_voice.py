import asyncio

import numpy as np

from shilex.ai.events import Activity
from shilex.audio.devices import resample
from shilex.audio.engine import SpeechEvidence, VoiceInput, VoiceOptions
from shilex.audio.vad import EnergyVad, VadEvent, frame_rms, perceptual_level
from shilex.core.events import EventBus


def tone(amplitude: float, ms: int = 20, rate: int = 16000) -> bytes:
    n = rate * ms // 1000
    t = np.arange(n) / rate
    return (np.sin(2 * np.pi * 220 * t) * amplitude * 32767).astype(np.int16).tobytes()


SILENCE = tone(0.0)
QUIET = tone(0.002)
LOUD = tone(0.3)


def test_rms_and_level():
    assert frame_rms(SILENCE) == 0.0
    assert 0.2 < frame_rms(LOUD) < 0.22
    assert perceptual_level(0.0) == 0.0 and 0.5 < perceptual_level(0.3) <= 1.0


def test_vad_start_and_hangover():
    vad = EnergyVad()
    for _ in range(50):
        assert vad.process(frame_rms(QUIET)) is None
    events = [vad.process(frame_rms(LOUD)) for _ in range(3)]
    assert events[-1] is VadEvent.SPEECH_START
    ends = [vad.process(frame_rms(QUIET)) for _ in range(45)]
    assert ends[-1] is VadEvent.SPEECH_END and ends.count(VadEvent.SPEECH_END) == 1


def test_vad_ignores_single_click():
    vad = EnergyVad()
    assert vad.process(frame_rms(LOUD)) is None
    assert vad.process(frame_rms(QUIET)) is None
    assert not vad.speaking


def test_resample_lengths():
    assert len(resample(tone(0.3, rate=48000), 48000, 16000)) == len(tone(0.3))
    assert resample(LOUD, 16000, 16000) is LOUD


class FakeMic:
    def __init__(self):
        self.started = 0
        self.stopped = 0

    def start(self, device, on_frame, on_error):
        self.started += 1

    def stop(self):
        self.stopped += 1


class Sink:
    def __init__(self):
        self.audio: list[bytes] = []
        self.ends = 0
        self.turn_ends = 0

    async def send_audio(self, pcm):
        self.audio.append(pcm)

    async def end_audio_stream(self):
        self.ends += 1

    def mark_user_turn_ended(self):
        self.turn_ends += 1


def make_voice(speaker_busy=lambda: False, half_duplex=True, timeout=45.0, keep_alive=None):
    bus = EventBus()
    acts = []
    bus.subscribe(lambda e: acts.append(e.payload.activity), types={"conversation.activity"})
    sink, mic, evidence = Sink(), FakeMic(), SpeechEvidence()
    voice = VoiceInput(
        bus=bus,
        sink=sink,
        mic=mic,
        speaker_busy=speaker_busy,
        evidence=evidence,
        options=lambda: VoiceOptions(half_duplex=half_duplex, listen_timeout_s=timeout),
        keep_alive=keep_alive or (lambda: False),
    )
    return voice, sink, mic, evidence, acts


async def drain():
    for _ in range(10):
        await asyncio.sleep(0)


async def test_only_speech_with_preroll_is_streamed():
    voice, sink, mic, evidence, acts = make_voice()
    voice.start_listening()
    for _ in range(30):
        voice.on_frame(QUIET)
    for _ in range(10):
        voice.on_frame(LOUD)
    for _ in range(50):
        voice.on_frame(QUIET)
    await drain()
    # pre-roll (15 frames, ending with the 2 loud frames before detection) + speech + hangover
    assert 15 + 8 <= len(sink.audio) <= 15 + 8 + 46
    assert sink.ends == 1 and sink.turn_ends == 1
    assert Activity.USER_SPEAKING in acts and len(evidence.starts) == 1
    await voice.close()
    assert mic.stopped >= 1 and acts[-1] is Activity.LISTENING_OFF


async def test_half_duplex_ignores_assistant_audio():
    busy = {"v": True}
    voice, sink, *_ = make_voice(speaker_busy=lambda: busy["v"])
    voice.start_listening()
    for _ in range(20):
        voice.on_frame(LOUD)
    await drain()
    assert sink.audio == []
    await voice.close()


async def test_listen_timeout_stops(monkeypatch):
    voice, sink, mic, _, acts = make_voice(
        timeout=-1.0
    )  # below 0: trips even on coarse (Windows) clocks
    voice.start_listening()
    await asyncio.sleep(0.01)
    voice.on_frame(QUIET)
    assert not voice.listening and acts[-1] is Activity.LISTENING_OFF
    await voice.close()


async def test_pending_approval_keeps_mic_on():
    waiting = [True]
    voice, *_ = make_voice(timeout=-1.0, keep_alive=lambda: waiting[0])
    voice.start_listening()
    await asyncio.sleep(0.01)
    voice.on_frame(QUIET)
    assert voice.listening  # still waiting for "confirm"
    waiting[0] = False
    await asyncio.sleep(0.01)
    voice.on_frame(QUIET)
    assert not voice.listening
    await voice.close()


async def test_silent_mic_warning(monkeypatch):
    import shilex.audio.engine as engine

    monkeypatch.setattr(engine, "SILENT_MIC_CHECK_S", -1.0)
    voice, *_ = make_voice()
    notices = []
    voice._bus.subscribe(lambda e: notices.append(e.payload.code), types={"notice"})
    voice.start_listening()
    await asyncio.sleep(0.01)
    voice.on_frame(SILENCE)
    voice.on_frame(SILENCE)
    assert notices == ["mic_silent"]
    await voice.close()
