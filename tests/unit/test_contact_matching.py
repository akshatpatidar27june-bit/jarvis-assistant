"""How spoken references find people (cases from real use, 2026-10-13)."""

from __future__ import annotations

from shilex.personal.contacts import Contact, IdentityKind, match_people


def person(cid: str, name: str, *numbers: str) -> Contact:
    c = Contact(cid, name)
    c.identities[IdentityKind.PHONE] = list(numbers)
    return c


PEOPLE = [
    person("1", "Harshil", "+91 98765 25683"),
    person("2", "Kevin Patel(Studio)", "+91 98765 11111", "+91 98765 22222"),
    person("3", "Kevin Shah", "+91 90000 00683"),
    person("4", "Rahul Verma", "98765 00000"),
]


def names(found: list[Contact]) -> list[str]:
    return sorted(c.name for c in found)


def test_last_digits_of_the_number_find_people():
    assert names(match_people(PEOPLE, "25683")) == ["Harshil"]
    assert names(match_people(PEOPLE, "683")) == ["Harshil", "Kevin Shah"]  # asks which
    assert match_people(PEOPLE, "999") == []
    assert names(match_people(PEOPLE, "256")) == ["Harshil"]  # in the middle, if none end so


def test_every_word_said_can_match_part_of_the_name():
    assert names(match_people(PEOPLE, "Kevin Studio")) == ["Kevin Patel(Studio)"]
    assert names(match_people(PEOPLE, "studio kevin")) == ["Kevin Patel(Studio)"]
    assert names(match_people(PEOPLE, "Kevin")) == ["Kevin Patel(Studio)", "Kevin Shah"]


def test_a_name_with_digits_is_still_a_name():
    assert match_people(PEOPLE, "Rahul 2") == []
