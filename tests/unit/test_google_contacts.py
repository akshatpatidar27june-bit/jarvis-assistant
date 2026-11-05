import httpx

from shilex.integrations.google.auth import SCOPE_CONTACTS, SCOPE_GMAIL
from shilex.integrations.google.contacts import GoogleContactsSource
from shilex.personal.contact_sources import CombinedSource
from shilex.personal.contacts import Contact, IdentityKind


class Auth:
    def __init__(self, scopes):
        self.scopes = frozenset(scopes)

    def is_connected(self):
        return True

    def granted_scopes(self):
        return self.scopes

    def access_token_sync(self):
        return "ya29.t"


RESULTS = {
    "results": [
        {
            "person": {
                "resourceName": "people/c1",
                "names": [{"displayName": "Kevin Shah"}],
                "nicknames": [{"value": "Kevu"}],
                "phoneNumbers": [{"value": "076000 11111", "canonicalForm": "+917600011111"}],
                "emailAddresses": [{"value": "Kevin@X.com"}],
            }
        },
        {"person": {"resourceName": "people/c2"}},  # no name -> skipped
    ]
}


def source(scopes=(SCOPE_CONTACTS,), status=200):
    calls = []

    def handler(req):
        calls.append(req.url.params.get("query"))
        return httpx.Response(status, json=RESULTS if req.url.params.get("query") else {})

    return GoogleContactsSource(Auth(scopes), httpx.MockTransport(handler)), calls


def test_search_maps_people_and_warms_up_once():
    src, calls = source()
    people = src.search("Kevin")
    assert calls == ["", "Kevin"]
    kevin = people[0]
    assert kevin.name == "Kevin Shah" and kevin.aliases == ["Kevu"]
    assert kevin.identities[IdentityKind.PHONE] == ["+917600011111"]
    assert kevin.identities[IdentityKind.EMAIL] == ["kevin@x.com"]
    src.search("Kevin")
    assert calls == ["", "Kevin", "Kevin"]
    assert src.problem() == ""


def test_missing_scope_and_disabled_api_are_explained():
    src, calls = source(scopes=(SCOPE_GMAIL,))
    assert src.search("Kevin") == [] and calls == []
    assert "Reconnect" in src.problem()
    src, _ = source(status=403)
    assert src.search("Kevin") == []
    assert "People API is disabled" in src.problem()


def test_combined_source_dedupes_and_reports_only_when_all_fail():
    class Static:
        def __init__(self, name, people, problem=""):
            self.name, self.people, self._problem = name, people, problem

        def search(self, q):
            return self.people

        def problem(self):
            return self._problem

    def person(name, phone):
        c = Contact(id=name, name=name)
        c.identities[IdentityKind.PHONE] = [phone]
        return c

    a = Static("Google", [person("Kevin Shah", "+91 76000 11111")])
    b = Static(
        "Mac", [person("Kevin S", "07600011111"), person("Kevin Rao", "+91 90000 00000")], "denied"
    )
    combined = CombinedSource([a, b])
    assert [p.name for p in combined.search("Kevin")] == ["Kevin Shah", "Kevin Rao"]
    assert combined.problem() == ""
    a._problem = "not connected"
    assert "Google: not connected" in combined.problem() and "Mac: denied" in combined.problem()
