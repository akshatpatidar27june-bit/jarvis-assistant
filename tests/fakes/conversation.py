"""Wire a ConversationSession + supervisor around the ScriptedProvider."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field

from shilex.ai.provider import SessionConfig
from shilex.ai.providers.fake.provider import ScriptedProvider
from shilex.ai.session import ConversationSession
from shilex.ai.supervisor import BackoffPolicy, ConnectionSupervisor
from shilex.tools.builtin import builtin_tools
from tests.fakes.platform import FakeOS, fake_platform
from tests.fakes.tools import Harness, make_harness


@dataclass
class FakeSpeaker:
    played: list[bytes] = field(default_factory=list)
    flushes: int = 0

    def play(self, pcm: bytes, sample_rate: int) -> None:
        self.played.append(pcm)

    def flush(self) -> None:
        self.flushes += 1


@dataclass
class Rig:
    h: Harness
    os: FakeOS
    provider: ScriptedProvider
    session: ConversationSession
    supervisor: ConnectionSupervisor
    speaker: FakeSpeaker


def make_rig(*extra_specs, os: FakeOS | None = None, wake_gate=None) -> Rig:
    services, os = fake_platform(os)
    h = make_harness(*builtin_tools(), *extra_specs, platform=services)
    provider = ScriptedProvider()
    speaker = FakeSpeaker()
    session = ConversationSession(
        provider=provider,
        executor=h.executor,
        confirmations=h.confirmations,
        bus=h.bus,
        build_config=lambda: SessionConfig(
            model="test-model", system_instruction="test", tools=h.registry.model_declarations()
        ),
        audio_out=speaker,
        tools_revision=lambda: h.registry.revision,
        wake_gate=wake_gate,
    )
    supervisor = ConnectionSupervisor(
        session.run_once,
        h.bus,
        policy=BackoffPolicy(base_s=0.01, cap_s=0.05, offline_after=3, offline_retry_s=0.05),
    )
    return Rig(h, os, provider, session, supervisor, speaker)


async def until(predicate, limit: float = 2.0) -> None:
    async def poll():
        while not predicate():
            await asyncio.sleep(0.005)

    await asyncio.wait_for(poll(), limit)
