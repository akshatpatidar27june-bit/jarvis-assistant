from shilex.safety.policy import PolicyEngine, PolicySubject, Verdict
from shilex.safety.risk import OriginKind, Permission, RiskLevel


class DenyScreen:
    def is_granted(self, p):
        return p is not Permission.SCREEN_CAPTURE


def subject(risk, perms=(), tool="t.x"):
    return PolicySubject(tool, risk, frozenset(perms))


def test_floors():
    engine = PolicyEngine(DenyScreen())
    assert engine.decide(subject(RiskLevel.READ_ONLY)).verdict is Verdict.ALLOW
    assert engine.decide(subject(RiskLevel.LOCAL_CHANGE)).verdict is Verdict.ALLOW
    for risk in (RiskLevel.EXTERNAL_COMMS, RiskLevel.DESTRUCTIVE, RiskLevel.FINANCIAL):
        assert engine.decide(subject(risk)).verdict is Verdict.CONFIRM


def test_voice_not_allowed_for_destructive_or_financial():
    engine = PolicyEngine(DenyScreen())
    assert OriginKind.VOICE in engine.decide(subject(RiskLevel.EXTERNAL_COMMS)).origins
    for risk in (RiskLevel.DESTRUCTIVE, RiskLevel.FINANCIAL):
        origins = engine.decide(subject(risk)).origins
        assert OriginKind.VOICE not in origins and OriginKind.DESKTOP in origins


def test_user_can_only_make_stricter():
    engine = PolicyEngine(DenyScreen(), stricter_tools=lambda: ["t.x"])
    assert engine.decide(subject(RiskLevel.LOCAL_CHANGE)).verdict is Verdict.CONFIRM
    assert engine.decide(subject(RiskLevel.DESTRUCTIVE)).verdict is Verdict.CONFIRM


def test_missing_os_permission_denies():
    decision = PolicyEngine(DenyScreen()).decide(
        subject(RiskLevel.READ_ONLY, [Permission.SCREEN_CAPTURE])
    )
    assert decision.verdict is Verdict.DENY and "screen" in decision.reason
