import asyncio

from shilex.ai.events import TranscriptUpdated
from shilex.safety.confirmation import ConfirmationPreview, ConfirmationState
from shilex.safety.risk import OriginKind, RiskLevel
from shilex.safety.voice_confirm import Answer, VoiceConfirmationListener, classify
from tests.fakes.tools import make_harness


def test_classify_multilingual():
    for yes in (
        "yes",
        "Haan bhej do",
        "haan ji",
        "ok send it",
        "theek hai",
        "हाँ भेज दो",
        "go ahead",
    ):
        assert classify(yes) is Answer.YES, yes
    for no in ("no", "nahi", "mat bhejo", "cancel it", "ruk jao", "rehne do", "नहीं"):
        assert classify(no) is Answer.NO, no
    for unclear in (
        "",
        "haan nahi",
        "yes but change the message",
        "send it to Rahul instead",
        "what is the weather like in Mumbai today please",
        "ha ha",
    ):
        assert classify(unclear) is Answer.UNCLEAR, unclear


class Clock:
    t = 100.0

    def __call__(self):
        return self.t


def setup(origins=frozenset({OriginKind.DESKTOP, OriginKind.VOICE}), risk=RiskLevel.EXTERNAL_COMMS):
    h = make_harness()
    clock = Clock()
    speech: list[float] = []
    VoiceConfirmationListener(
        h.bus,
        h.confirmations.mint_resolver(OriginKind.VOICE),
        now=clock,
        spoke_after=lambda t: any(s > t for s in speech),
    )
    pending = h.confirmations.request(
        tool_id="t.send",
        risk=risk,
        preview=ConfirmationPreview(title="Send"),
        args_digest="d",
        allowed_origins=origins,
        timeout_s=5,
    )
    return h, clock, speech, pending


def say(h, text):
    h.bus.publish(TranscriptUpdated(role="user", turn_id="u", text=text, final=True))


async def test_fresh_speech_yes_approves():
    h, clock, speech, pending = setup()
    speech.append(clock.t + 1.0)
    say(h, "haan bhej do")
    assert await asyncio.wait_for(pending.wait(), 1) is ConfirmationState.APPROVED
    assert pending.resolved_by is OriginKind.VOICE


async def test_speech_before_request_does_not_count():
    h, clock, speech, pending = setup()
    speech.append(clock.t - 2.0)  # user was speaking before the request appeared
    say(h, "yes")
    await asyncio.sleep(0)
    assert pending.state is ConfirmationState.PENDING


async def test_typed_or_model_text_without_local_speech_is_ignored():
    h, clock, speech, pending = setup()
    say(h, "yes")
    h.bus.publish(TranscriptUpdated(role="assistant", turn_id="a", text="yes", final=True))
    await asyncio.sleep(0)
    assert pending.state is ConfirmationState.PENDING


async def test_voice_cannot_approve_destructive():
    h, clock, speech, pending = setup(
        origins=frozenset({OriginKind.DESKTOP}), risk=RiskLevel.DESTRUCTIVE
    )
    speech.append(clock.t + 1)
    say(h, "yes")
    await asyncio.sleep(0)
    assert pending.state is ConfirmationState.PENDING


async def test_voice_applies_to_the_visible_request_one_at_a_time():
    h, clock, speech, first = setup()
    second = h.confirmations.request(
        tool_id="t.other",
        risk=RiskLevel.EXTERNAL_COMMS,
        preview=ConfirmationPreview(title="B"),
        args_digest="e",
        allowed_origins=frozenset({OriginKind.VOICE, OriginKind.DESKTOP}),
        timeout_s=5,
    )
    speech.append(clock.t + 1)
    clock.t += 2  # the "yes" is processed after the user started speaking
    say(h, "okay confirm")
    assert await asyncio.wait_for(first.wait(), 1) is ConfirmationState.APPROVED
    await asyncio.sleep(0)
    say(h, "okay confirm")  # same utterance again: it started before B came to the front
    await asyncio.sleep(0)
    assert second.state is ConfirmationState.PENDING
    speech.append(clock.t + 1)  # a new spoken yes after B is visible
    say(h, "haan")
    assert await asyncio.wait_for(second.wait(), 1) is ConfirmationState.APPROVED


async def test_click_only_front_request_blocks_voice_for_hidden_ones():
    h, clock, speech, destructive = setup(
        origins=frozenset({OriginKind.DESKTOP}), risk=RiskLevel.DESTRUCTIVE
    )
    hidden = h.confirmations.request(
        tool_id="t.other",
        risk=RiskLevel.EXTERNAL_COMMS,
        preview=ConfirmationPreview(title="B"),
        args_digest="e",
        allowed_origins=frozenset({OriginKind.VOICE}),
        timeout_s=5,
    )
    speech.append(clock.t + 1)
    say(h, "yes")
    await asyncio.sleep(0)
    assert (
        destructive.state is ConfirmationState.PENDING and hidden.state is ConfirmationState.PENDING
    )


async def test_no_rejects():
    h, clock, speech, pending = setup()
    speech.append(clock.t + 1)
    say(h, "nahi rehne do")
    assert await asyncio.wait_for(pending.wait(), 1) is ConfirmationState.REJECTED


def test_answers_that_name_the_assistant_still_classify():
    from shilex.safety.voice_confirm import Answer, classify

    assert classify("Jarvis, confirm") is Answer.YES
    assert classify("jarvis haan") is Answer.YES


def test_english_words_written_in_devanagari_count():
    # 2026-10-11 15:41: "यस" and "ओके, कंफर्म।" were ignored, so the user had to click.
    from shilex.safety.voice_confirm import Answer, classify

    assert classify("यस।") is Answer.YES
    assert classify("ओके, कंफर्म।") is Answer.YES
    assert classify("नो, कैंसिल") is Answer.NO


def test_cancel_with_a_bare_verb_is_a_no():
    # Said on 2026-10-13 and ignored as unclear; the approval stayed open.
    for no in ("नहीं, कैंसिल करो कॉल को", "cancel karo", "nahi karo"):
        assert classify(no) is Answer.NO, no
    for yes in ("हाँ करो", "karo", "haan kardo"):
        assert classify(yes) is Answer.YES, yes
    assert classify("haan nahi") is Answer.UNCLEAR


# -- hands-free mode: destructive approvals by voice need a stronger answer ------------------


def test_destructive_yes_must_name_the_action():
    from shilex.safety.voice_confirm import classify_destructive

    for yes in ("haan delete karo", "yes, delete it", "confirm sign out", "हाँ डिलीट करो",
                "ok remove it", "haan hata do"):  # fmt: skip
        assert classify_destructive(yes) is Answer.YES, yes
    for unclear in ("yes", "ok", "haan", "confirm", "go ahead", "haan bhej do"):
        assert classify_destructive(unclear) is Answer.UNCLEAR, unclear
    for no in ("no", "nahi", "delete mat karo", "cancel"):
        assert classify_destructive(no) is Answer.NO, no


def test_policy_allows_voice_for_deletions_only_in_hands_free_mode():
    from shilex.safety.policy import AllowAllProbe, PolicyEngine, PolicySubject

    def origins(hands_free: bool, risk: RiskLevel) -> frozenset[OriginKind]:
        engine = PolicyEngine(AllowAllProbe(), hands_free=lambda: hands_free)
        return engine.decide(PolicySubject("t.x", risk, frozenset())).origins

    assert OriginKind.VOICE not in origins(False, RiskLevel.DESTRUCTIVE)
    assert OriginKind.VOICE in origins(True, RiskLevel.DESTRUCTIVE)
    assert OriginKind.VOICE not in origins(True, RiskLevel.FINANCIAL)  # money: never by voice
    assert OriginKind.VOICE in origins(False, RiskLevel.EXTERNAL_COMMS)  # unchanged


async def test_hands_free_deletion_ignores_plain_yes_and_takes_the_named_action():
    voice_and_click = frozenset({OriginKind.DESKTOP, OriginKind.VOICE})
    h, clock, speech, pending = setup(origins=voice_and_click, risk=RiskLevel.DESTRUCTIVE)
    speech.append(clock.t + 1)
    say(h, "yes")
    await asyncio.sleep(0)
    assert pending.state is ConfirmationState.PENDING  # a plain yes isn't enough
    say(h, "haan, delete karo")
    assert await asyncio.wait_for(pending.wait(), 1) is ConfirmationState.APPROVED
    assert pending.resolved_by is OriginKind.VOICE
    h2, clock2, speech2, pending2 = setup(origins=voice_and_click, risk=RiskLevel.DESTRUCTIVE)
    speech2.append(clock2.t + 1)
    say(h2, "nahi")
    assert await asyncio.wait_for(pending2.wait(), 1) is ConfirmationState.REJECTED


def always_setup(tool_id="ui.type", app="ChatGPT", risk=RiskLevel.EXTERNAL_COMMS):
    from types import SimpleNamespace

    h = make_harness()
    clock = Clock()
    speech: list[float] = []
    store = SimpleNamespace(current=SimpleNamespace(permissions=SimpleNamespace(always_allow=[])))
    store.update = lambda mutate: mutate(store.current)
    VoiceConfirmationListener(
        h.bus, h.confirmations.mint_resolver(OriginKind.VOICE), now=clock,
        spoke_after=lambda t: any(s > t for s in speech), rules=store,
    )  # fmt: skip
    pending = h.confirmations.request(
        tool_id=tool_id, risk=risk, preview=ConfirmationPreview(title="Press Enter in ChatGPT"),
        args_digest="d", allowed_origins=frozenset({OriginKind.DESKTOP, OriginKind.VOICE}),
        timeout_s=5, allow_scope=app,
    )  # fmt: skip
    speech.append(clock.t + 1.0)
    return h, pending, store


async def test_saying_always_allow_approves_and_remembers_the_rule():
    from shilex.safety.voice_confirm import is_always_allow

    for text in ("always allow", "hamesha allow karo", "हमेशा", "haan, hamesha", "ask nahi karna"):
        assert is_always_allow(text), text
    for text in ("nahi, hamesha mat", "always but change it", "send it"):
        assert not is_always_allow(text), text
    h, pending, store = always_setup()
    say(h, "Jarvis, hamesha allow karo")
    assert await asyncio.wait_for(pending.wait(), 1) is ConfirmationState.APPROVED
    assert store.current.permissions.always_allow == ["ui.type|ChatGPT"]


async def test_always_allow_by_voice_never_covers_what_always_asks():
    h, pending, store = always_setup(app="WhatsApp")  # a messaging app
    say(h, "always allow")
    await asyncio.sleep(0)
    assert (
        pending.state is ConfirmationState.PENDING and store.current.permissions.always_allow == []
    )
    h.confirmations.cancel_all("t")
