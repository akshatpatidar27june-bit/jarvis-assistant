"""Read my files: safe search, real document formats, secrets blanked, big docs to the router."""

from __future__ import annotations

import os
import zipfile
from dataclasses import dataclass
from pathlib import Path

import pytest

from shilex.core.errors import ShilexError
from shilex.personal import files
from shilex.personal.file_tools import file_tools
from shilex.tools.executor import ToolCall
from tests.fakes.tools import make_harness


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    for name in ("Desktop", "Documents", "Downloads"):
        (tmp_path / name).mkdir()
    return tmp_path


def docx(path: Path, *paragraphs: str) -> Path:
    body = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragraphs)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", f"<w:document><w:body>{body}</w:body></w:document>")
    return path


def pptx(path: Path, *slides: str) -> Path:
    with zipfile.ZipFile(path, "w") as z:
        for n, text in enumerate(slides, 1):
            z.writestr(f"ppt/slides/slide{n}.xml", f"<p:sld><a:p><a:t>{text}</a:t></a:p></p:sld>")
    return path


def pdf(path: Path, text: str) -> Path:
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    })  # fmt: skip
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): font}),
    })  # fmt: skip
    lines = [f"<{line.encode('ascii').hex()}> Tj T*" for line in text.splitlines()]
    stream = DecodedStreamObject()
    stream.set_data("\n".join(["BT /F1 12 Tf 15 TL 30 750 Td", *lines, "ET"]).encode("ascii"))
    page.replace_contents(stream)
    writer.write(path)
    return path


# -- search and safety -----------------------------------------------------------------


def test_search_finds_by_name_newest_first_and_skips_private_places(home):
    old = docx(home / "Documents" / "Rent agreement 2025.docx", "old")
    new = docx(home / "Downloads" / "rent_agreement_2026.docx", "new")
    os.utime(old, (1, 1))
    (home / "Documents" / ".private").mkdir()
    docx(home / "Documents" / ".private" / "rent agreement secret.docx", "hidden")
    (home / "Downloads" / "rent agreement.key").write_text("x")
    found = files.find("rent agreement")
    assert [f.path for f in found] == [new, old]
    assert [f.path for f in files.find("rent", folder="documents")] == [old]
    assert files.find("nothing like this") == []


@pytest.mark.parametrize(
    ("relative", "reason"),
    [
        (".ssh/notes.txt", "hidden"),
        ("Library/Keychains/x.txt", "hidden or system"),
        ("Documents/id_rsa", "key or password"),
        ("Documents/.env", "hidden"),
        ("Documents/vault.kdbx", "key or password"),
        ("Documents/photo.png", "I can read PDF"),
    ],
)
def test_private_or_unsupported_files_are_refused(home, relative, reason):
    assert reason in files.problem_with(home / relative)


def test_files_outside_the_home_folder_are_refused(home, tmp_path_factory):
    outside = tmp_path_factory.mktemp("elsewhere") / "notes.txt"
    outside.write_text("hello")
    with pytest.raises(files.FileProblem, match="own folders"):
        files.read_text(outside)


# -- reading formats ---------------------------------------------------------------------


def test_word_powerpoint_html_and_text_are_read(home):
    d = home / "Documents"
    assert "Party A pays rent" in files.read_text(
        docx(d / "a.docx", "Party A pays rent", "Clause 2")
    )
    deck = files.read_text(pptx(d / "deck.pptx", "Intro", "Q3 numbers", "Thanks"))
    assert deck.index("[Slide 1]") < deck.index("Q3 numbers") < deck.index("[Slide 3]")
    (d / "page.html").write_text("<html><script>evil()</script><p>Fees &amp; dues</p></html>")
    page = files.read_text(d / "page.html")
    assert "Fees & dues" in page and "evil" not in page
    (d / "notes.md").write_text("Meeting notes\napi_key = sk-proj-abcdefghijklmnop12345\nEnd")
    notes = files.read_text(d / "notes.md")
    assert "sk-proj" not in notes and "[hidden]" in notes and "End" in notes


def test_pdf_text_and_password_protected_pdf(home):
    text = files.read_text(
        pdf(home / "Downloads" / "invoice.pdf", "Invoice 4521\nTotal Rs 18,500\nDue 30 Nov")
    )
    assert "[Page 1]" in text and "Invoice 4521" in text and "18,500" in text
    from pypdf import PdfReader, PdfWriter

    locked = home / "Downloads" / "locked.pdf"
    writer = PdfWriter(clone_from=PdfReader(home / "Downloads" / "invoice.pdf"))
    writer.encrypt("secret-pass")
    writer.write(locked)
    with pytest.raises(files.FileProblem, match="password-protected"):
        files.read_text(locked)


def test_short_pdf_is_read_and_blank_pdf_is_rejected(home):
    folder = home / "Downloads"
    assert "Invoice" in files.read_text(pdf(folder / "short.pdf", "Invoice"))
    with pytest.raises(files.FileProblem, match="no text"):
        files.read_text(pdf(folder / "blank.pdf", ""))


# -- the tools ---------------------------------------------------------------------------


@dataclass
class Answer:
    text: str
    provider: str = "gemini"
    model: str = "gemini-flash-latest"


class Router:
    def __init__(self, fail=False):
        self.tasks: list[tuple[str, str]] = []
        self.fail = fail

    async def run(self, task, kind, web=False):
        self.tasks.append((task, kind))
        if self.fail:
            raise ShilexError("quota", user_message="No connected AI can do this right now.")
        return Answer("The rent is Rs 25,000, due on the 5th.")


async def test_small_documents_go_straight_back_and_questions_use_the_best_ai(home):
    path = docx(home / "Documents" / "lease.docx", "Rent Rs 25,000 due on the 5th of each month.")
    router, shown = Router(), []
    h = make_harness(*file_tools(router, shown.append))
    found = await h.executor.execute(ToolCall("files_find", {"query": "lease"}))
    assert found.result.ok and found.result.data["files"][0]["path"] == str(path)
    direct = await h.executor.execute(ToolCall("file_read", {"path": str(path)}))
    assert direct.result.ok and "Rs 25,000" in direct.result.message and router.tasks == []
    asked = await h.executor.execute(
        ToolCall("file_read", {"path": str(path), "question": "When is rent due?"})
    )
    assert asked.result.ok and "Gemini" in asked.result.message
    task, kind = router.tasks[0]
    assert task.startswith("When is rent due?") and "Rs 25,000 due" in task and kind == "general"


async def test_long_documents_are_summarised_by_the_best_ai_and_failures_are_explained(home):
    path = home / "Documents" / "report.txt"
    path.write_text("Quarterly results. " * 2000)  # longer than the live model should hold
    router = Router()
    h = make_harness(*file_tools(router, lambda _t: None))
    out = await h.executor.execute(ToolCall("file_read", {"path": str(path)}))
    assert out.result.ok and router.tasks[0][1] == "summarize"
    broken = make_harness(*file_tools(Router(fail=True), lambda _t: None))
    failed = await broken.executor.execute(ToolCall("file_read", {"path": str(path)}))
    assert not failed.result.ok and "No connected AI" in failed.result.message
    missing = await h.executor.execute(ToolCall("files_find", {"query": "unicorn budget"}))
    assert not missing.result.ok and "Desktop, Documents or Downloads" in missing.result.message


def test_search_never_looks_inside_apps_and_open_needs_a_real_document(home, monkeypatch):
    bundle = home / "Desktop" / "JARVIS-0.1.0-Mac" / "JARVIS.app" / "Contents" / "Resources"
    bundle.mkdir(parents=True)
    (bundle / "client.json").write_text("{}")
    guide = home / "Desktop" / "JARVIS-0.1.0-Mac" / "Setup Guide.txt"
    guide.write_text("Steps")
    assert [f.path for f in files.find(".", folder="desktop")] == [guide]
    assert "hidden or system" in files.problem_with(bundle / "client.json")
    opened: list[list[str]] = []

    class Done:
        returncode = 0

    monkeypatch.setattr(files.sys, "platform", "darwin")
    monkeypatch.setattr(files.subprocess, "run", lambda args, **_: opened.append(args) or Done())
    files.open_document(guide)
    assert opened == [["open", str(guide)]]
    with pytest.raises(files.FileProblem):
        files.open_document(bundle / "client.json")
    with pytest.raises(files.FileProblem, match="can't find"):
        files.open_document(home / "Desktop" / "gone.txt")
