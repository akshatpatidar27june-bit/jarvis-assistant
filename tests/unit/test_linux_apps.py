"""Linux app list: freedesktop .desktop files (pure parsing, runs on every OS)."""

from shilex.platform.linux.apps import read_desktop_file


def write(tmp_path, name, body):
    path = tmp_path / name
    path.write_text("[Desktop Entry]\n" + body, encoding="utf-8")
    return path


def test_visible_apps_are_listed_and_hidden_ones_skipped(tmp_path):
    app = read_desktop_file(write(tmp_path, "firefox.desktop", "Type=Application\nName=Firefox\n"))
    assert app is not None and (app.name, app.identifier) == ("Firefox", "firefox")
    hidden = write(tmp_path, "x.desktop", "Type=Application\nName=X\nNoDisplay=true\n")
    link = write(tmp_path, "l.desktop", "Type=Link\nName=Docs\n")
    assert read_desktop_file(hidden) is None and read_desktop_file(link) is None
    assert read_desktop_file(tmp_path / "missing.desktop") is None
