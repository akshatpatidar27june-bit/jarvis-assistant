"""Translate between our provider contract and google-genai Live types."""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Any

from google.genai import types

from shilex.ai.provider import (
    INPUT_SAMPLE_RATE,
    OUTPUT_SAMPLE_RATE,
    AudioOut,
    InputTranscript,
    Interrupted,
    OutputTranscript,
    ProviderEvent,
    ResumeHandleUpdated,
    SessionConfig,
    SessionEnding,
    ToolCallCancelled,
    ToolCallRequested,
    TurnComplete,
)

INPUT_MIME = f"audio/pcm;rate={INPUT_SAMPLE_RATE}"
_RATE_RE = re.compile(r"rate=(\d+)")


def build_live_config(config: SessionConfig, resume_handle: str | None) -> types.LiveConnectConfig:
    tools: list[Any] = []
    if config.tools:
        tools.append(
            types.Tool(
                function_declarations=[
                    types.FunctionDeclaration(
                        name=t.name,
                        description=t.description,
                        parameters_json_schema=t.parameters,
                    )
                    for t in config.tools
                ]
            )
        )
    if config.web_search:
        tools.append(types.Tool(google_search=types.GoogleSearch()))

    speech = None
    if config.voice:
        speech = types.SpeechConfig(
            voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=config.voice)
            )
        )

    return types.LiveConnectConfig(
        response_modalities=[types.Modality.AUDIO],
        system_instruction=types.Content(parts=[types.Part(text=config.system_instruction)]),
        tools=tools or None,
        speech_config=speech,
        input_audio_transcription=types.AudioTranscriptionConfig(
            language_codes=list(config.languages) or None,
            custom_vocabulary=list(config.vocabulary) or None,
        ),
        output_audio_transcription=types.AudioTranscriptionConfig(),
        session_resumption=types.SessionResumptionConfig(handle=resume_handle),
        context_window_compression=types.ContextWindowCompressionConfig(
            sliding_window=types.SlidingWindow()
        ),
        realtime_input_config=types.RealtimeInputConfig(
            automatic_activity_detection=types.AutomaticActivityDetection(
                prefix_padding_ms=200, silence_duration_ms=700
            )
        ),
    )


def translate(message: types.LiveServerMessage) -> Iterator[ProviderEvent]:
    """One server message may carry several events; yield them in a stable order."""
    if message.session_resumption_update is not None:
        update = message.session_resumption_update
        if update.resumable and update.new_handle:
            yield ResumeHandleUpdated(update.new_handle)

    content = message.server_content
    if content is not None:
        if content.input_transcription is not None and content.input_transcription.text:
            yield InputTranscript(content.input_transcription.text)
        if content.model_turn is not None:
            for part in content.model_turn.parts or []:
                blob = part.inline_data
                if blob is not None and blob.data and (blob.mime_type or "").startswith("audio/"):
                    yield AudioOut(blob.data, _sample_rate(blob.mime_type))
        if content.output_transcription is not None and content.output_transcription.text:
            yield OutputTranscript(content.output_transcription.text)
        if content.interrupted:
            yield Interrupted()
        if content.turn_complete:
            yield TurnComplete()

    if message.tool_call is not None:
        for fc in message.tool_call.function_calls or []:
            if fc.name and fc.id:
                yield ToolCallRequested(fc.id, fc.name, dict(fc.args or {}))

    if message.tool_call_cancellation is not None:
        yield ToolCallCancelled(tuple(message.tool_call_cancellation.ids or ()))

    if message.go_away is not None:
        yield SessionEnding(_seconds(message.go_away.time_left))


def function_response(call_id: str, name: str, result: dict[str, Any]) -> types.FunctionResponse:
    return types.FunctionResponse(id=call_id, name=name, response=result)


def _sample_rate(mime: str | None) -> int:
    match = _RATE_RE.search(mime or "")
    return int(match.group(1)) if match else OUTPUT_SAMPLE_RATE


def _seconds(value: object) -> float | None:
    if value is None:
        return None
    if hasattr(value, "total_seconds"):
        return float(value.total_seconds())
    text = str(value).strip().removesuffix("s")
    try:
        return float(text)
    except ValueError:
        return None
