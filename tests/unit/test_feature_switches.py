from shilex.ai.instructions import build_instructions
from shilex.config.schema import AppSettings, FeatureSettings
from shilex.personal.contact_sources import SwitchableSource
from shilex.tools.builtin import builtin_tools
from shilex.tools.executor import Completed, ToolCall
from shilex.tools.features import FEATURE_TOOLS, disabled_features, feature_of
from shilex.tools.registry import ToolRegistry
from tests.fakes.platform import fake_platform
from tests.fakes.tools import make_harness


def test_every_feature_maps_to_real_tool_groups():
    assert feature_of("gmail.send") == "gmail"
    assert feature_of("ui.click") == "computer_control"
    assert feature_of("system.volume") is None  # basics are always on
    assert disabled_features(FeatureSettings(), "brave", google=True) == {"calendar_link"}
    assert disabled_features(FeatureSettings(), google=True) == {
        "brave_search",
        "calendar_link",
    }  # web_search only with Brave
    off = FeatureSettings(gmail=False, contacts=False)
    assert disabled_features(off, "brave", google=True) == {"gmail", "contacts", "calendar_link"}
    assert feature_of("web.search") == "brave_search"
    assert set(FEATURE_TOOLS) == set(FeatureSettings.model_fields)


def test_switched_off_tools_vanish_for_the_model():
    reg = ToolRegistry()
    for spec in builtin_tools():
        reg.register(spec)
    names = {d.name for d in reg.model_declarations()}
    assert "media_control" in names
    before = reg.revision
    reg.set_disabled(frozenset({"music"}))
    assert reg.revision == before + 1  # the live session re-declares its tools
    assert "media_control" not in {d.name for d in reg.model_declarations()}
    assert reg.resolve_model_call("media_control") is None
    assert reg.get("media.control") is None
    reg.set_disabled(frozenset({"music"}))
    assert reg.revision == before + 1  # no change, no renewal


async def test_model_cannot_call_a_switched_off_tool():
    services, _ = fake_platform()
    h = make_harness(*builtin_tools(), platform=services)
    h.registry.set_disabled(frozenset({"music"}))
    out = await h.executor.execute(ToolCall("media_control", {"action": "now_playing"}))
    assert isinstance(out, Completed) and not out.result.ok


def test_contacts_switch_hides_address_books():
    class Book:
        name = "Google Contacts"

        def search(self, name):
            return ["someone"]

        def problem(self):
            return ""

    on = [True]
    source = SwitchableSource(Book(), lambda: on[0])
    assert source.search("x") == ["someone"]
    on[0] = False
    assert source.search("x") == [] and "turned Contacts off" in source.problem()


def test_assistant_is_told_what_is_off():
    settings = AppSettings()
    assert "turned these off" not in build_instructions(settings, "macOS")
    settings.features.gmail = False
    settings.features.screen = False
    text = build_instructions(settings, "macOS")
    assert "turned these off: Gmail, looking at the screen" in text


def test_instructions_match_the_chosen_search():
    settings = AppSettings()
    assert "You have no web search" in build_instructions(settings, "macOS")
    settings.ai.search = "brave"
    assert "call web_search" in build_instructions(settings, "macOS")
    settings.ai.search = "google"
    assert "use your Google Search" in build_instructions(settings, "macOS")


def test_google_sign_in_off_hides_gmail_and_signs_every_account_out():
    from shilex.integrations.google.accounts import GoogleAccounts

    assert "gmail" in disabled_features(FeatureSettings(), google=False)

    class Vault:
        def exists(self, key):
            return True

        def get(self, key):
            return None

    accounts = GoogleAccounts(Vault(), enabled=False)  # type: ignore[arg-type]
    assert accounts.accounts() == [] and not accounts.any_connected()
