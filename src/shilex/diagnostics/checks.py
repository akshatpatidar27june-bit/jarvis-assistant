"""Concrete diagnostic checks. Each returns a CheckResult; none leaks secrets."""

from __future__ import annotations

import asyncio
import socket
from collections.abc import Awaitable, Callable

from shilex.ai.provider import HealthReport
from shilex.credentials.store import CredentialKey, CredentialStore, CredentialStoreError
from shilex.diagnostics.report import CheckResult, CheckStatus
from shilex.diagnostics.runner import DiagnosticCheck
from shilex.integrations.base import ConnectorRegistry, ConnectorState
from shilex.platform.base import PlatformServices
from shilex.safety.risk import Permission
from shilex.tools.registry import ToolRegistry
from shilex.tools.spec import HealthState


def _r(check_id: str, status: CheckStatus, detail: str, fix: str = "") -> CheckResult:
    return CheckResult(id=check_id, label=check_id, status=status, detail=detail, fix=fix)


def internet_check() -> DiagnosticCheck:
    async def run() -> CheckResult:
        def probe() -> None:
            with socket.create_connection(("generativelanguage.googleapis.com", 443), timeout=5):
                pass

        try:
            await asyncio.to_thread(probe)
        except OSError as exc:
            return _r(
                "internet",
                CheckStatus.FAIL,
                f"Unreachable ({type(exc).__name__})",
                "Check your network connection.",
            )
        return _r("internet", CheckStatus.OK, "Google APIs reachable")

    return DiagnosticCheck("internet", "Internet", run, timeout_s=8)


def gemini_check(health: Callable[[], Awaitable[HealthReport]]) -> DiagnosticCheck:
    async def run() -> CheckResult:
        report = await health()
        if report.ok:
            latency = f" · {report.latency_ms} ms" if report.latency_ms is not None else ""
            return _r("gemini", CheckStatus.OK, f"{report.detail}{latency}")
        status = CheckStatus.WARN if report.needs_user_action else CheckStatus.FAIL
        return _r("gemini", status, report.detail, "Open Connections → Gemini.")

    return DiagnosticCheck("gemini", "Gemini", run, timeout_s=15)


def microphone_check() -> DiagnosticCheck:
    async def run() -> CheckResult:
        from shilex.audio.devices import list_devices

        devices = await asyncio.to_thread(list_devices)
        inputs = [d for d in devices if d.is_input]
        if not inputs:
            return _r("mic", CheckStatus.FAIL, "No input device", "Connect a microphone.")
        default = next((d.name for d in inputs if d.is_default), inputs[0].name)
        return _r("mic", CheckStatus.OK, f"{default} ({len(inputs)} available)")

    return DiagnosticCheck("mic", "Microphone", run)


def speaker_check() -> DiagnosticCheck:
    async def run() -> CheckResult:
        from shilex.audio.devices import list_devices

        outputs = [d for d in await asyncio.to_thread(list_devices) if d.is_output]
        if not outputs:
            return _r("speaker", CheckStatus.FAIL, "No output device", "Connect speakers.")
        default = next((d.name for d in outputs if d.is_default), outputs[0].name)
        return _r("speaker", CheckStatus.OK, default)

    return DiagnosticCheck("speaker", "Speaker", run)


def permission_checks(platform: PlatformServices) -> list[DiagnosticCheck]:
    def make(check_id: str, label: str, perm: Permission, why: str) -> DiagnosticCheck:
        async def run() -> CheckResult:
            if platform.os_name != "macos":
                return _r(check_id, CheckStatus.SKIPPED, "Not required on this system")
            if platform.permissions.is_granted(perm):
                return _r(check_id, CheckStatus.OK, "Granted")
            return _r(
                check_id,
                CheckStatus.WARN,
                f"Not granted — {why}",
                f"System Settings → Privacy & Security → {label}",
            )

        return DiagnosticCheck(check_id, label, run)

    return [
        make("screen", "Screen Recording", Permission.SCREEN_CAPTURE, "needed for Live Screen"),
        make(
            "accessibility",
            "Accessibility",
            Permission.ACCESSIBILITY,
            "needed for computer control",
        ),
    ]


def credential_store_check(store: CredentialStore) -> DiagnosticCheck:
    async def run() -> CheckResult:
        probe = "probe-value-ok"

        def roundtrip() -> bool:
            store.set(CredentialKey.HEALTH_PROBE, probe)
            ok = store.get(CredentialKey.HEALTH_PROBE) == probe
            store.delete(CredentialKey.HEALTH_PROBE)
            return ok

        try:
            ok = await asyncio.to_thread(roundtrip)
        except CredentialStoreError as exc:
            return _r("vault", CheckStatus.FAIL, str(exc), "Unlock your system keychain.")
        status = CheckStatus.OK if ok else CheckStatus.FAIL
        return _r("vault", status, f"{store.backend_name} {'working' if ok else 'mismatch'}")

    return DiagnosticCheck("vault", "Credential store", run)


def connectors_check(registry: ConnectorRegistry) -> list[DiagnosticCheck]:
    checks = []
    for status in registry.statuses():
        if status.id == "gemini":
            continue

        async def run(sid: str = status.id) -> CheckResult:
            current = registry.get(sid).status()
            mapping = {
                ConnectorState.CONNECTED: CheckStatus.OK,
                ConnectorState.NEEDS_ATTENTION: CheckStatus.WARN,
                ConnectorState.DISCONNECTED: CheckStatus.WARN,
                ConnectorState.UNAVAILABLE: CheckStatus.SKIPPED,
            }
            return _r(sid, mapping[current.state], current.detail or current.state.value)

        checks.append(DiagnosticCheck(status.id, status.name, run))
    return checks


def browser_automation_check() -> DiagnosticCheck:
    async def run() -> CheckResult:
        return _r("browser", CheckStatus.SKIPPED, "Arrives with WhatsApp (Milestone 2)")

    return DiagnosticCheck("browser", "Browser automation", run)


def tools_check(registry: ToolRegistry) -> DiagnosticCheck:
    async def run() -> CheckResult:
        health = await registry.health()
        bad = [tid for tid, h in health.items() if h.state is not HealthState.OK]
        if bad:
            return _r("tools", CheckStatus.WARN, f"{len(bad)} unhealthy: {', '.join(bad)}")
        return _r("tools", CheckStatus.OK, f"{len(health)} tools ready")

    return DiagnosticCheck("tools", "Tools", run)


def contacts_access_check(source: object | None) -> DiagnosticCheck:
    async def run() -> CheckResult:
        sources = getattr(source, "sources", [source] if source is not None else [])
        if not sources:
            return _r("contacts", CheckStatus.SKIPPED, "No address book configured")
        usable: list[str] = []
        issues: list[str] = []
        for item in sources:
            problem = await asyncio.to_thread(item.problem)
            (issues if problem else usable).append(
                f"{item.name}: {problem}" if problem else item.name
            )
        if usable:
            detail = "Searching " + ", ".join(usable)
            return _r(
                "contacts", CheckStatus.OK, detail + (f" · ({'; '.join(issues)})" if issues else "")
            )
        return _r(
            "contacts",
            CheckStatus.WARN,
            "; ".join(issues),
            "Reconnect Google on the Connections page to allow Google Contacts.",
        )

    return DiagnosticCheck("contacts", "Contacts", run)
