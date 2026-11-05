from google.genai import types

from shilex.ai.provider import (
    AudioOut,
    InputTranscript,
    Interrupted,
    OutputTranscript,
    ResumeHandleUpdated,
    SessionConfig,
    SessionEnding,
    ToolCallCancelled,
    ToolCallRequested,
    TurnComplete,
)
from shilex.ai.providers.gemini_live.mapping import build_live_config, translate
from shilex.tools.builtin import builtin_tools
from shilex.tools.registry import ToolRegistry


def test_build_config_declares_tools_and_resumption():
    reg = ToolRegistry()
    for spec in builtin_tools():
        reg.register(spec)
    cfg = build_live_config(
        SessionConfig(
            model="m", system_instruction="hi", tools=reg.model_declarations(), voice="Puck"
        ),
        "handle-1",
    )
    decls = cfg.tools[0].function_declarations
    assert {d.name for d in decls} >= {"open_application", "control_volume"}
    volume = next(d for d in decls if d.name == "control_volume")
    assert volume.parameters_json_schema["properties"]["action"]["enum"][0] == "set"
    assert cfg.tools[1].google_search is not None
    assert cfg.session_resumption.handle == "handle-1"
    assert cfg.input_audio_transcription is not None
    assert cfg.speech_config.voice_config.prebuilt_voice_config.voice_name == "Puck"


def test_speech_languages_and_name_hint_reach_the_recogniser():
    cfg = build_live_config(
        SessionConfig(
            model="m", system_instruction="hi", languages=("en-IN", "hi-IN"), vocabulary=("Jarvis",)
        ),
        None,
    )
    assert cfg.input_audio_transcription.language_codes == ["en-IN", "hi-IN"]
    assert cfg.input_audio_transcription.custom_vocabulary == ["Jarvis"]
    plain = build_live_config(SessionConfig(model="m", system_instruction="hi"), None)
    assert plain.input_audio_transcription.language_codes is None


def test_translate_server_content_order():
    msg = types.LiveServerMessage(
        server_content=types.LiveServerContent(
            input_transcription=types.Transcription(text="volume kam"),
            model_turn=types.Content(
                parts=[
                    types.Part(
                        inline_data=types.Blob(data=b"\x01\x02", mime_type="audio/pcm;rate=24000")
                    )
                ]
            ),
            output_transcription=types.Transcription(text="Done"),
            interrupted=True,
            turn_complete=True,
        ),
        session_resumption_update=types.LiveServerSessionResumptionUpdate(
            new_handle="h2", resumable=True
        ),
    )
    events = list(translate(msg))
    assert events == [
        ResumeHandleUpdated("h2"),
        InputTranscript("volume kam"),
        AudioOut(b"\x01\x02", 24000),
        OutputTranscript("Done"),
        Interrupted(),
        TurnComplete(),
    ]


def test_translate_tool_calls_cancel_and_go_away():
    msg = types.LiveServerMessage(
        tool_call=types.LiveServerToolCall(
            function_calls=[
                types.FunctionCall(id="a", name="open_application", args={"name": "Chrome"}),
                types.FunctionCall(id=None, name="ignored", args={}),
            ]
        ),
        tool_call_cancellation=types.LiveServerToolCallCancellation(ids=["z"]),
        go_away=types.LiveServerGoAway(time_left="7s"),
    )
    assert list(translate(msg)) == [
        ToolCallRequested("a", "open_application", {"name": "Chrome"}),
        ToolCallCancelled(("z",)),
        SessionEnding(7.0),
    ]


def test_non_resumable_update_ignored():
    msg = types.LiveServerMessage(
        session_resumption_update=types.LiveServerSessionResumptionUpdate(resumable=False)
    )
    assert list(translate(msg)) == []
