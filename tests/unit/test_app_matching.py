from shilex.platform.app_matching import MatchKind, base_name, match_app, normalise
from shilex.platform.base import AppInfo


def apps(*names):
    return [AppInfo(n, f"id.{i}") for i, n in enumerate(names)]


CATALOG = apps(
    "Google Chrome",
    "YT Music",
    "Safari",
    "Visual Studio Code",
    "Adobe Premiere Pro 2025",
    "Adobe Premiere Pro 2026",
    "WhatsApp",
    "Microsoft Word",
    "Microsoft Excel",
    "Notes",
    "Notion",
    "System Settings",
)


def test_normalise():
    assert normalise("Visual Studio Code.app") == "visual studio code"
    assert base_name("Adobe Premiere Pro 2026") == "adobe premiere pro"


def test_aliases_and_exact():
    assert match_app("Chrome", CATALOG).best.name == "Google Chrome"
    assert match_app("vs code", CATALOG).best.name == "Visual Studio Code"
    assert match_app("whatsapp", CATALOG).best.name == "WhatsApp"
    assert match_app("word", CATALOG).best.name == "Microsoft Word"
    assert match_app("YouTube Music", CATALOG).best.name == "YT Music"


def test_newest_version_wins():
    assert match_app("Premiere Pro", CATALOG).best.name == "Adobe Premiere Pro 2026"
    assert match_app("premiere", CATALOG).best.name == "Adobe Premiere Pro 2026"


def test_fuzzy_typo():
    assert match_app("whatsap", CATALOG).best.name == "WhatsApp"
    assert match_app("safar", CATALOG).best.name == "Safari"


def test_ambiguous_reports_candidates():
    result = match_app("microsoft", CATALOG)
    assert result.kind is MatchKind.AMBIGUOUS
    assert {c.name for c in result.candidates} >= {"Microsoft Word", "Microsoft Excel"}


def test_user_alias():
    result = match_app("editor", CATALOG, aliases={"editor": "Visual Studio Code"})
    assert result.best.name == "Visual Studio Code"


def test_not_found():
    assert match_app("photoshop", CATALOG).kind is MatchKind.NOT_FOUND
    assert match_app("", CATALOG).kind is MatchKind.NOT_FOUND
