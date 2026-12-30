"""The update window tells the truth about a new version, and the slides of an update arrive, once."""
import json, pathlib, re, subprocess

import pytest
from test_update_notice import UPDATER, git, pc  # noqa: F401

REPO = UPDATER.parents[5]
NEWS = REPO / "desktop/quickshell/news"


def window(pc, url=None):
    hub, home, version, _ = pc
    env = {"HOME": str(home), "PATH": "/usr/bin:/bin", "MKOS_UPDATE_REPO": str(url or hub), "MKOS_VERSION": str(version), "XDG_RUNTIME_DIR": str(home)}
    r = subprocess.run(["bash", str(home.parent / "mkos-update"), "--check-json"], env=env, capture_output=True, text=True, timeout=60)
    assert r.stdout, (r.returncode, r.stderr)
    return json.loads(r.stdout)


def test_the_window_says_the_same_as_the_notice(pc):
    hub, home, version, ask = pc
    assert ask().startswith("new "); assert window(pc)["upToDate"] is False          # a fresh PC that knows no version: 12.30 said "up to date" here
    version.write_text(git(hub, "rev-parse", "HEAD") + "\n"); assert window(pc)["upToDate"] is True
    git(hub, "commit", "-q", "--allow-empty", "-m", "two"); w = window(pc)
    assert (w["state"], w["upToDate"], w["latest"]) == ("new", False, git(hub, "rev-parse", "HEAD")[:7])
    assert window(pc, hub.parent / "nowhere")["state"] == "offline"


def test_from_the_stick_it_says_so_and_changes_nothing(pc, tmp_path):
    hub, home, version, ask = pc; ask(); (tmp_path / "live").mkdir()
    env = {"HOME": str(home), "PATH": "/usr/bin:/bin", "MKOS_UPDATE_REPO": str(hub), "MKOS_VERSION": str(version), "XDG_RUNTIME_DIR": str(home), "MKOS_LIVE": str(tmp_path / "live"), "MKOS_UPDATE_DETACHED": "1"}
    run = lambda *a: subprocess.run(["bash", str(home.parent / "mkos-update"), *a], env=env, capture_output=True, text=True, timeout=60)
    assert json.loads(run("--check-json").stdout)["state"] == "live" and "install stick" in run("--check").stdout


def test_looking_never_asks_for_admin_rights():
    head = UPDATER.read_text().split("exec sudo -n")[0]
    assert "--check|--check-new|--check-json|-n) looks=1" in head and '[ "$looks" = 0 ] && [ "$(id -u)" -ne 0 ]' in head


def test_what_changed_is_listed_when_the_checkout_can_be_read(pc):
    hub, home, version, ask = pc; ask()
    git(home, "clone", "-q", str(hub), "aios"); git(hub, "commit", "-q", "--allow-empty", "-m", "a new thing")
    assert window(pc)["incoming"] == ["a new thing"]
    (home / "aios/.mkos-dev").touch(); git(home / "aios", "pull", "-q"); git(home / "aios", "commit", "-q", "--allow-empty", "-m", "mine")
    assert window(pc)["upToDate"] is True                                              # a developer's PC that is ahead


def test_every_slide_is_complete():
    releases = json.loads((NEWS / "news.json").read_text())["releases"]
    ids = [r["id"] for r in releases]
    assert ids == sorted(ids, reverse=True) and len(set(ids)) == len(ids) and all(re.fullmatch(r"\d{4}-\d\d-\d\d[a-z]?", i) for i in ids)
    used = {s["picture"] for r in releases for s in r["slides"]}
    for s in (s for r in releases for s in r["slides"]):
        assert s["title"] and len(s["title"]) <= 48 and 20 < len(s["text"]) <= 210
        assert (NEWS / s["picture"]).read_bytes()[:3] == b"\xff\xd8\xff"                # Qt reads JPG without extra packages
    assert used == {p.name for p in NEWS.glob("*.jpg")} and sum(p.stat().st_size for p in NEWS.glob("*.jpg")) < 1_500_000


@pytest.fixture
def slides(tmp_path):
    text = UPDATER.read_text(); part = text[text.index('NEWS_DIR="${MKOS_NEWS_DIR'):text.index("news_bring\n\n")]
    src = tmp_path / "src/desktop/quickshell/news"; src.mkdir(parents=True); had = tmp_path / "had.json"; out = tmp_path / "out"
    def go(steps, new):
        (src / "news.json").write_text(json.dumps({"releases": [{"id": new, "slides": []}]})); (src / f"{new}.jpg").write_text("x")
        subprocess.run(["bash", "-uc", f'as_root() {{ "$@"; }}; info() {{ echo "$@"; }}; SRC_REPO={tmp_path}/src; {part}\n{steps}'], check=True,
                       env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "MKOS_NEWS_DIR": str(out), "MKOS_NEWS_HAD": str(had)})
        f = out / "updated.json"; return json.loads(f.read_text()) if f.exists() else None
    return go, had, out


def test_an_update_writes_down_what_was_new_in_it(slides):
    go, had, out = slides
    assert go("news_bring; news_done", "2026-12-30") == {"from": "", "to": "2026-12-30"}        # 12.30 had no slides yet
    had.write_text('{"releases": [{"id": "2026-12-30"}]}')
    assert go("news_bring; news_done", "2026-12-30")["from"] == ""                              # nothing new: what waits to be seen stays
    assert go("news_bring", "2027-01-05")["to"] == "2026-12-30"                                 # broke off halfway
    had.write_text('{"releases": [{"id": "2027-01-05"}]}')                                      # with the new files already in place
    assert go("news_bring; news_done", "2027-01-05") == {"from": "2026-12-30", "to": "2027-01-05"}
    assert not (out / "from").exists() and (out / "news.json").exists()


def test_the_desktop_starts_again_last_and_is_waited_for():
    end = UPDATER.read_text().split("\nnews_done\n")[1]
    assert re.search(r"^    mkos-restart-shell && ", end, re.M) and end.rstrip().endswith("exit 0")
    assert "watchFiles: false" in (REPO / "desktop/quickshell/shell.qml").read_text()
