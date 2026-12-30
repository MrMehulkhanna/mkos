"""The App Store's helper: what it takes from the catalogue, what it refuses, and that it never needs root."""
import importlib.machinery, importlib.util, json, pathlib, re, subprocess

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
TOOL = REPO / "iso/airootfs/usr/local/bin/mkos-store"
QS = REPO / "desktop/quickshell"


@pytest.fixture
def store(monkeypatch, tmp_path):
    for k in ("XDG_CACHE_HOME", "XDG_RUNTIME_DIR"): monkeypatch.setenv(k, str(tmp_path))
    loader = importlib.machinery.SourceFileLoader("mkos_store", str(TOOL))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader("mkos_store", loader)); loader.exec_module(m)
    return m


@pytest.mark.parametrize("id", ["org.videolan.VLC", "com.obsproject.Studio", "io.github.some_one.App-Name", "org.7zip.A7"])
def test_names_of_apps(store, id): assert store.app_id(id) == id


@pytest.mark.parametrize("id", ["", "vlc", "org.vlc", "org.x.y;rm -rf ~", "--user", "org.x.y z", "../../x.y.z", "org.x.y/../z", "org.x.y\n", "$(id).a.b", "a" * 300 + ".b.c"])
def test_anything_else_is_not_a_name(store, id):
    with pytest.raises(store.Problem): store.app_id(id)


def test_the_catalogue_is_somebody_elses_text(store, monkeypatch):
    monkeypatch.setattr(store, "native", lambda: {"firefox": "firefox"})
    out = store.short([{"app_id": "org.mozilla.firefox", "name": "Firefox", "summary": "<b>Fast</b>\n &amp; safe<script>x</script>", "icon": "https://dl.flathub.org/a.png", "verification_verified": True},
                       {"app_id": "org.x.Bad", "name": "Bad", "icon": "file:///etc/passwd", "verification_verified": "yes"}, {"app_id": "not an id", "name": "No"}])
    assert [a["id"] for a in out] == ["org.mozilla.firefox", "org.x.Bad"]
    assert out[0]["native"] == "firefox" and out[0]["verified"] and "<" not in out[0]["summary"] and "& safe" in out[0]["summary"]
    assert out[1]["icon"] == "" and out[1]["verified"] is False
    for bad in ("http://dl.flathub.org/a.png", "https://dl.flathub.org.evil.com/a.png", 'https://dl.flathub.org/a"b.png', None): assert store.picture(bad) == ""


def test_what_an_app_may_do_is_said(store):
    said = lambda **p: [x[1] for x in store.may(p)]
    assert said(filesystems=["host"], shared=["network"], devices=["all"], sockets=["pulseaudio"]) == \
        ["Can open all your files", "Uses the internet", "Can use the camera and connected devices", "Can play and record sound"]
    assert said(filesystems=["home:ro"]) == ["Can open all your files"]
    assert said(filesystems=["xdg-download", "xdg-music/a:ro"]) == ["Can open your Downloads, Music"]
    assert said(filesystems=["!host", "xdg-run/gvfs"]) == ["Sees only the files you open with it"] == said()
    assert said(filesystems=["/mnt"]) == ["Can open some folders on this PC"]


def test_a_language_pack_does_not_count_in_full(store):
    class Op:
        def __init__(s, paths): s.p = paths
        def get_subpaths(s): return s.p
        def get_download_size(s): return 400
        def get_installed_size(s): return 1600
    assert store.cost(Op([])) == (400, 1600) and store.cost(Op(["/en"])) == (20, 80)


def test_the_live_usb_and_a_second_job_are_refused(store, monkeypatch):
    monkeypatch.setattr(store, "live", lambda: True)
    with pytest.raises(store.Problem, match="live USB"): store.start("install", "org.x.App")
    monkeypatch.setattr(store, "live", lambda: False); monkeypatch.setattr(store, "running", lambda: True)
    with pytest.raises(store.Problem, match="One at a time"): store.start("install", "org.x.App")


def test_a_job_that_vanished_is_not_shown_forever(store, monkeypatch):
    monkeypatch.setattr(store, "running", lambda: False)
    store.say(state="working", what="install", id="org.x.App"); assert store.job()["state"] == "working"
    j = json.loads(open(store.STATE).read()); j["at"] -= 60; open(store.STATE, "w").write(json.dumps(j))
    assert store.job()["state"] == "failed"


def test_errors_are_sentences(store):
    assert "try again" in store.words(Exception("While fetching: [6] Could not resolve hostname"))
    assert "full" in store.words(Exception("No space left on device"))


def test_it_works_in_the_users_account_and_ships_whole():
    text = TOOL.read_text()
    assert "new_user" in text and "sudo" not in text and "new_system" not in text and "shell=True" not in text
    assert re.search(r"^flatpak$", (REPO / "iso/packages.x86_64").read_text().split("# @live-only")[0], re.M)
    key = (REPO / "iso/airootfs/usr/share/mkos/flathub.flatpakrepo").read_text()
    assert "GPGKey=" in key and "Url=https://dl.flathub.org/repo/" in key
    assert "flathub.flatpakrepo" in (REPO / "iso/airootfs/usr/local/bin/mkos-update").read_text()
    assert "flatpak/exports/share" in (REPO / "desktop/hypr/hyprland.lua").read_text()


def test_the_window_shows_plain_text_and_runs_no_shell():
    window, service = (QS / "windows/StoreWindow.qml").read_text(), (QS / "Services/Store.qml").read_text()
    assert "component Words: Text { textFormat: Text.PlainText" in window and not re.search(r"(?<!component Words: )\bText \{", window)
    assert "bash" not in service and "Shell.run" not in service + window
    for name in re.findall(r'icon: "([a-z-]+)"', service + window) + [w for w in re.findall(r'out\.append\(\["([a-z-]+)"', TOOL.read_text())]:
        assert f'case "{name}"' in (QS / "components/Icon.qml").read_text(), name


def test_the_calls_fit_the_real_library():
    """Found on a real PC: a wrong number of arguments stopped every removal, and the progress stayed at 0."""
    import subprocess
    code = """
import gi
try: gi.require_version('Flatpak', '1.0')
except ValueError: raise SystemExit(5)
from gi.repository import Flatpak
T = Flatpak.Transaction
print(*(len(getattr(T, f).get_arguments()) for f in ('add_uninstall', 'add_update', 'add_install')))
"""
    r = subprocess.run(["/usr/bin/python3", "-c", code], capture_output=True, text=True)
    if r.returncode: pytest.skip("no Flatpak library here")
    text = TOOL.read_text()
    assert r.stdout.split() == ["1", "3", "3"] and "add_uninstall(r.format_ref())" in text and "format_ref(), None)" not in text
    assert "def new(tr, op, progress, *_)" in text and "def done(tr, op, *_)" in text


def test_an_unexpected_error_never_leaves_it_working():
    text = TOOL.read_text(); body = text[text.index("def work("):text.index("def main(")]
    assert body.rindex("except Exception as e:") > body.rindex("except GLib.Error as e:") and 'state="failed"' in body[body.rindex("except Exception as e:"):]
