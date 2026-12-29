"""`mkos-update --check-new`: is a newer version out? It must be right for a user who cannot read root's checkout."""
import pathlib, subprocess

import pytest

UPDATER = pathlib.Path(__file__).resolve().parents[1] / "iso/airootfs/usr/local/bin/mkos-update"


def git(where, *a): return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-C", str(where), *a], check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def pc(tmp_path):
    hub, home = tmp_path / "hub", tmp_path / "home"
    hub.mkdir(); home.mkdir(); git(hub, "init", "-q", "-b", "main"); git(hub, "commit", "-q", "--allow-empty", "-m", "one")
    def ask(url=None):
        env = {"HOME": str(home), "PATH": "/usr/bin:/bin", "MKOS_UPDATE_REPO": str(url or hub), "MKOS_VERSION": str(tmp_path / "version"), "XDG_RUNTIME_DIR": str(tmp_path)}
        # other people's checkouts on this PC are not part of the test
        text = UPDATER.read_text().replace("/home/*/aios", str(tmp_path / "none/*")).replace("/opt/aios", str(tmp_path / "opt"))
        (tmp_path / "mkos-update").write_text(text)
        return subprocess.run(["bash", str(tmp_path / "mkos-update"), "--check-new"], env=env, capture_output=True, text=True, timeout=60).stdout.strip()
    return hub, home, tmp_path / "version", ask


def test_the_version_written_down_by_the_last_update(pc):
    hub, home, version, ask = pc
    version.write_text(git(hub, "rev-parse", "HEAD") + "\n"); assert ask() == "current"
    git(hub, "commit", "-q", "--allow-empty", "-m", "two"); assert ask() == "new " + git(hub, "rev-parse", "HEAD")


def test_no_version_known_yet(pc): assert pc[3]().startswith("new ")
def test_without_a_connection(pc): assert pc[3](pc[0].parent / "nowhere") == "offline"


def test_a_developers_checkout_that_is_ahead(pc):
    hub, home, version, ask = pc
    git(home, "clone", "-q", str(hub), "aios"); (home / "aios/.mkos-dev").touch(); version.write_text("0" * 40)
    git(home / "aios", "commit", "-q", "--allow-empty", "-m", "mine"); assert ask() == "current"
    git(hub, "commit", "-q", "--allow-empty", "-m", "two"); assert ask().startswith("new ")


def test_an_older_updater_is_never_started_by_the_look(tmp_path):
    """It does not know --check-new and would run a whole update."""
    import re
    qml = (UPDATER.parents[5] / "desktop/quickshell/Services/Updates.qml").read_text()
    look = re.search(r"'(grep -q -- .+?)'\]", qml)[1]
    old = tmp_path / "mkos-update"; old.write_text(f"#!/bin/bash\ntouch {tmp_path}/updated\n"); old.chmod(0o755)
    run = lambda: subprocess.run(["bash", "-c", look], env={"PATH": f"{tmp_path}:/usr/bin:/bin"}, capture_output=True, text=True)
    run(); assert not (tmp_path / "updated").exists()
    old.write_text('#!/bin/bash\n[ "$1" = --check-new ] && echo current\n'); assert run().stdout.strip() == "current"
    assert "--check-new" in UPDATER.read_text()
