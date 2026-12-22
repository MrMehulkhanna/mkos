"""Voice commands: natural phrasing must reach the allow-list, and nothing
outside it may run. Handlers are replaced by recorders — nothing executes.

Found by feeding Piper-spoken phrases through Whisper: "Turn the volume up."
and "Open Firefox." fell through to the AI as questions.
"""
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "voice"))
import security  # noqa: E402


@pytest.fixture
def ran(monkeypatch, tmp_path):
    calls = []
    for name in list(security.HANDLERS):
        monkeypatch.setitem(security.HANDLERS, name,
                            (lambda n: lambda m, man: calls.append(n) or f"ran {n}")(name))
    monkeypatch.setattr(security, "PENDING_FILE", tmp_path / "pending.json")
    monkeypatch.setattr(security, "AUDIT_LOG", tmp_path / "audit.jsonl")
    return calls


@pytest.mark.parametrize("said, handler", [
    ("Turn the volume up.", "volume_up"),
    ("Please turn up the volume", "volume_up"),
    ("louder", "volume_up"),
    ("Hey MKOS, lower the volume.", "volume_down"),
    ("Mute the sound.", "mute_toggle"),
    ("Set brightness to 50%.", "brightness_set"),
    ("Switch to workspace 3.", "workspace_switch"),
    ("Open Firefox.", "open_app"),
    ("Can you open the file manager please?", "open_app"),
    ("Lock the screen.", "lock_screen"),
    ("Check my battery", "status_bat"),
    ("Switch to the coding model", "model_select"),
])
def test_natural_commands_run(ran, said, handler):
    r = security.route(said)
    assert r["kind"] == "command" and ran == [handler]


@pytest.mark.parametrize("said", [
    "What is using my GPU right now?",
    "Explain how volume knobs work",
    "Reboot the router settings page for me",
])
def test_questions_are_not_commands(ran, said):
    r = security.route(said)
    assert ran == [] and r["kind"] in ("question", "refused")


def test_dangerous_actions_ask_first(ran):
    r = security.route("Restart the computer.")
    assert r["kind"] == "confirm_pending" and ran == []


@pytest.fixture
def apps(monkeypatch):
    monkeypatch.setattr(security, "installed_apps", lambda: {
        "google chrome": "google-chrome", "chatgpt": "chatgpt", "files": "thunar", "disks": "gnome-disks"})


@pytest.mark.parametrize("said, entry", [
    ("Open Google Chrome", "google-chrome"), ("open chrome", "google-chrome"),
    ("Launch chat GPT.", "chatgpt"), ("open disks", "gnome-disks")])
def test_installed_apps_open_by_name(apps, monkeypatch, tmp_path, said, entry):
    started = []
    monkeypatch.setattr(security, "_spawn", started.append)
    monkeypatch.setattr(security, "PENDING_FILE", tmp_path / "p")
    monkeypatch.setattr(security, "AUDIT_LOG", tmp_path / "a")
    assert security.route(said)["kind"] == "command"
    assert started == [["gtk-launch", entry]]           # an id from the app menu, never the spoken words


@pytest.mark.parametrize("said", ["Open antigravity", "open a bank account", "open files; rm -rf ~", "launch $(reboot)"])
def test_other_names_do_not_launch(ran, apps, said):
    r = security.route(said)
    assert ran == [] and r["kind"] != "command"


def test_several_commands_in_one_sentence(ran, apps, monkeypatch):
    monkeypatch.setattr(security.time, "sleep", lambda s: None)
    r = security.run("Open Firefox, then go to workspace two and mute.")
    assert ran == ["open_app", "workspace_switch", "mute_toggle"] and r["kind"] == "command"


@pytest.mark.parametrize("said", [
    "Open Firefox and tell me a joke",                  # half known: nothing runs, the AI gets all of it
    "Restart the computer and open Firefox",            # a confirmation may only come last
    "What is wrong with my Wi-Fi and how do I fix it?"])
def test_mixed_sentences_are_never_half_executed(ran, apps, said):
    assert security.steps(said) == [said]
    security.run(said)
    assert ran == []


def test_spoken_numbers(ran):
    m = security._load_manifest()
    assert security.match("volume thirty", m)[1].group(3) == "30"
    assert security.match("workspace four", m)[1].group(2) == "4"


def test_spoken_approval_runs_the_parked_command_once(ran, monkeypatch):
    sent = []
    monkeypatch.setattr(security, "_api", lambda path, data=None, timeout=8: sent.append((path, data)) or {"executed": True, "rc": 0})
    security.arm_token("mkdir ~/x", "tok")
    assert security.understood("Confirm.") and security.route("Confirm.")["reply"] == "Done"
    assert sent == [("/api/tool/exec", {"token": "tok"})]
    assert not security.understood("Confirm.")


def test_normalize_strips_only_courtesy():
    assert security.normalize("Hey MKOS, could you mute please?") == "mute"
    assert security.normalize("Delete my files now") == "delete files"   # the verb survives
