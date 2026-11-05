import asyncio

import pytest

from shilex.ai.wake_gate import FOLLOW_UP_S, WakeGate, mentions_wake_word, sounds_like_user


@pytest.mark.parametrize(
    "text",
    [
        "Jarvis, pause karo",
        "jarvis next song",
        "Jervis what's playing",
        "Hey Javis",
        "जार्विस गाना बदलो",
    ],
)
def test_wake_word_variants(text):
    assert mentions_wake_word(text)


@pytest.mark.parametrize("text", ["tum hi ho", "jar of hearts", "service", "harvest moon"])
def test_lyrics_are_not_wake_words(text):
    assert not mentions_wake_word(text)


class Clock:
    t = 100.0

    def __call__(self):
        return self.t


def test_gate_only_applies_while_media_plays():
    playing = [False]
    gate = WakeGate(lambda: playing[0], Clock())
    assert gate.allows()
    playing[0] = True
    assert not gate.allows()
    assert gate.hear("Jarvis, next") and gate.allows()
    assert not gate.hear("Jarvis again")  # already addressed this turn


def test_follow_up_window_after_addressed_turn():
    clock = Clock()
    gate = WakeGate(lambda: True, clock)
    gate.hear("Jarvis, what's playing?")
    assert gate.end_turn() is False
    clock.t += FOLLOW_UP_S - 1
    assert not gate.allows()  # nothing heard yet: hold the reply
    assert gate.hear("aur next wala?") and gate.allows()  # follow-up without the name
    gate.end_turn()
    clock.t += FOLLOW_UP_S + 1
    gate.hear("aur volume kam karo")
    assert not gate.allows()  # window over
    assert gate.end_turn() is True  # this turn's reply was dropped


def test_lyrics_heard_as_korean_never_count_as_follow_up():
    # 23:19:28 on 2026-10-08: music right after "play the song" was transcribed as
    # Korean and paused the song.
    clock = Clock()
    gate = WakeGate(lambda: True, clock)
    gate.hear("Jarvis, Arjun hoon main wala song play karo")
    gate.end_turn()
    clock.t += 2
    assert not gate.hear("나오자") and not gate.allows()
    assert sounds_like_user("Nahin, play karo") and sounds_like_user("नहीं, गाना चलाओ")
    assert not sounds_like_user("しゃ") and not sounds_like_user("")


def test_name_transcribed_in_korean_still_counts():
    # 23:19:58: "Jarvis, pause music" came out as "자비스 포스트 뮤직".
    gate = WakeGate(lambda: True, Clock())
    assert gate.hear("유대스들의 자비스 포스트 뮤직") and gate.allows()
    assert mentions_wake_word("ジャービス、止めて") and mentions_wake_word("જાર્વિસ")


def test_name_split_across_transcript_chunks():
    gate = WakeGate(lambda: True, Clock())
    assert not gate.hear("Jar")
    assert gate.hear("vis, pause") and gate.allows()


def test_held_reply_is_capped_and_released():
    gate = WakeGate(lambda: True, Clock())
    gate.hold_audio(b"a" * 10, 24000)
    gate.hold_text("Hi")
    audio, text = gate.release()
    assert audio == [(b"a" * 10, 24000)] and text == ["Hi"]
    gate.hold_audio(b"x" * 10_000_000, 24000)
    assert gate.release()[0] == []


def test_spoken_approval_needs_the_name_during_playback():
    playing = [True]
    gate = WakeGate(lambda: playing[0], Clock())
    assert not gate.accepts_answer("haan confirm")
    assert gate.accepts_answer("Jarvis, confirm")
    playing[0] = False
    assert gate.accepts_answer("haan")


async def test_tool_wait_succeeds_when_name_arrives_late():
    gate = WakeGate(lambda: True, Clock())
    waiter = asyncio.create_task(gate.wait_addressed(timeout=1.0))
    await asyncio.sleep(0.01)
    gate.hear("Jarvis pause")
    assert await waiter
    assert not await WakeGate(lambda: True, Clock()).wait_addressed(timeout=0.01)
