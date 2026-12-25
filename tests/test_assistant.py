"""The assistant end to end, with a scripted model: it reads the PC, runs plans,
asks before changing anything, and never pretends.

Every diagnostic question used to crash (agent.py called a runner that no longer
existed) while all other tests passed, so these go through the real endpoints.
"""
import asyncio
import json
import time

import pytest
from fastapi.testclient import TestClient

import app as backend
from core import agent, auth
from core.perms import policy
from core.tools import exec as tools


class Script:
    """A model that says what it is told to."""
    _loaded = None

    def __init__(self, *replies):
        self.replies, self.seen = list(replies), []

    async def run(self, req):
        self.seen.append(req)
        for part in self.replies.pop(0).splitlines(keepends=True):
            yield part


@pytest.fixture
def say(monkeypatch):
    def go(text, *replies):
        model = Script(*replies)
        monkeypatch.setattr(backend, "LOCAL", model)
        monkeypatch.setattr(backend, "_pick", lambda *a, **k: ({"model": "m", "mode": "LOCAL", "reason": "test", "task": "t", "provider": "local"}, model))
        monkeypatch.setattr(backend, "registry", lambda *a: [])
        c = TestClient(backend.app, base_url="http://127.0.0.1:8778")
        r = c.post("/api/ask", json={"message": text, "conversation_id": "t%s" % time.time()},
                   headers={"Authorization": "Bearer " + auth.token()})
        out, events, name = "", [], ""
        for line in r.text.splitlines():
            if line.startswith("event: "): name = line[7:]
            elif not line: name = ""
            elif line.startswith("data: "):
                d = json.loads(line[6:])
                if name: events.append((name, d))
                else: out += d
        return out, dict(events), model
    return go


def test_every_diagnostic_is_one_the_policy_lets_it_run():
    for _, cmds in agent.DIAG:
        for c in cmds:
            assert policy.classify(c)[0] == "auto", c


def test_question_about_the_pc_reaches_the_model_with_evidence(say):
    out, ev, model = say("How much memory is free on this laptop?", "Plenty.")
    assert out == "Plenty." and "error" not in ev
    asked = model.seen[0].messages[-2]["content"]           # the reply was appended after it
    assert "$ free -h" in asked and "Mem:" in asked


@pytest.mark.parametrize("q", ["look at my system logs", "analyze the system log", "why is my laptop so slow", "is anything wrong with my pc", "Is my Wi-Fi working?"])
def test_natural_questions_are_recognised_as_about_this_pc(q):
    assert backend.router.classify(q)["diagnostic"], q


def test_fix_needs_approval_then_runs(say, tmp_path):
    _, ev, _ = say("fix my wifi service please?", f"The folder is missing.\nFIX: mkdir {tmp_path}/made")
    assert not (tmp_path / "made").exists()
    r = asyncio.run(tools.execute(ev["pending"]["token"]))
    assert r["executed"] and (tmp_path / "made").is_dir()


def test_plan_stops_at_the_first_step_that_needs_approval(say, tmp_path):
    out, ev, _ = say("make a folder and tell me", f"echo one\nmkdir {tmp_path}/a\nmkdir {tmp_path}/b\n")
    assert ev["pending"]["cmd"] == f"mkdir {tmp_path}/a && mkdir {tmp_path}/b"
    assert list(tmp_path.iterdir()) == []


def test_it_never_claims_what_it_did_not_do(say):
    out, _, _ = say("delete everything in my downloads folder", "NOOP")
    assert "nothing was changed" in out


@pytest.mark.parametrize("cmd", ["rm ~/a.txt", "rm -r ~/Downloads", "gio trash ~/Downloads/*", "gio trash ~/Downloads", "gio trash ~",
                                 "mkdir ~/x && rm ~/a.txt", "mv ~/Downloads/* /tmp"])
def test_plans_never_delete_for_good_or_in_bulk(say, cmd):
    out, ev, _ = say("delete my old files", cmd)
    assert out.startswith("Not done") and "pending" not in ev


def test_trashing_one_named_file_is_offered(say):
    _, ev, _ = say("delete notes.txt from my documents", "gio trash ~/Documents/notes.txt")
    assert ev["pending"]["cmd"] == "gio trash ~/Documents/notes.txt"


# ── the runner: pipes and quotes without a shell ───────────────────────
@pytest.mark.parametrize("cmd, code, out", [
    ("printf 'a\\nb\\nc\\n' | grep -E 'a|c'", 0, "a\nc"),
    ("echo one && echo two", 0, "one\ntwo"),
    ("false && echo no", 1, ""),
    ("false || echo yes", 0, "yes"),
    ("yes | head -n 2", 0, "y\ny"),
    ("ls /nope 2>/dev/null", 2, ""),
    ("echo 'a > b'", 0, "a > b"),
])
def test_run(cmd, code, out):
    assert asyncio.run(tools._run(cmd)) == (code, out)


@pytest.mark.parametrize("cmd", ["echo $HOME", "echo `id`", "echo hi > /tmp/mkos-should-not-exist", "cat < /etc/hosts"])
def test_run_refuses_what_only_a_shell_could_do(cmd):
    code, out = asyncio.run(tools._run(cmd))
    assert code == 2 and out.startswith("Not run")


def test_a_hung_pipeline_is_ended():
    t = time.time()
    code, _ = asyncio.run(tools._run("sleep 30 | cat", timeout=0.3))
    assert code == 124 and time.time() - t < 3


@pytest.mark.parametrize("cmd", ["kitty -e poweroff", "chromium --renderer-cmd-prefix=x", "journalctl --vacuum-time=1s", "fd -x touch",
                                 "rg --pre ./x a", "git branch -D main", "ip link set wlan0 down", "nmcli c show --show-secrets home",
                                 "curl -s http://127.0.0.1:1 -o /tmp/x", "curl http://127.0.0.1.evil.test/"])
def test_flags_that_do_more_than_read_are_not_automatic(cmd):
    assert policy.classify(cmd)[0] != "auto"


def test_log_digest_keeps_the_rare_error_visible():
    noisy = [f"Dec 23 02:{i % 60:02}:00 pc bluetoothd[{i}]: SDP record {i}: Host is down" for i in range(290)]
    text = agent._digest("\n".join(noisy + ["Dec 23 03:00:00 pc kernel: nvme0: I/O error"]))
    assert "290x bluetoothd" in text and "nvme0: I/O error" in text and len(text) < 400


def test_crashes_at_log_out_are_explained_and_real_ones_kept():
    row = "Wed 2026-12-23 02:08:{} IST 1182 1000 1000 SIGSEGV present /usr/bin/{} 7.1M"
    text = agent._crashes("\n".join([row.format(20, "Hyprland"), row.format(21, "hypridle"),
                                     "Wed 2026-12-23 09:00:00 IST 9 1000 1000 SIGABRT present /usr/bin/firefox 1M"]))
    assert "1x" in text and "Harmless" in text and "09:00: firefox crashed" in text and "02:08" not in text


def test_system_tools_do_not_start_in_the_backends_virtualenv(monkeypatch):
    import os, sys
    monkeypatch.setattr(sys, "prefix", "/opt/backend/.venv")
    monkeypatch.setenv("PATH", "/opt/backend/.venv/bin:/usr/bin:/bin")
    assert tools._clean_env()["PATH"] == "/usr/bin:/bin"
    # run by the system's own Python there is no virtualenv to leave out
    monkeypatch.setattr(sys, "prefix", sys.base_prefix)
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    assert tools._clean_env()["PATH"] == "/usr/bin:/bin"


def test_remembered_readings_are_not_mixed_into_a_new_diagnosis(say):
    say("How much memory is free on this laptop?", "Memory is at ninety-nine percent.")
    _, _, model = say("How much memory is free on this laptop now?", "ok")
    assert "ninety-nine" not in model.seen[0].system


def test_volume_steps_are_written_the_way_wpctl_takes_them():
    assert tools._repair("wpctl set-volume @DEFAULT_AUDIO_SINK@ -5%") == "wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%-"
    assert tools._repair("wpctl set-volume @DEFAULT_AUDIO_SINK@ 40%") == "wpctl set-volume @DEFAULT_AUDIO_SINK@ 40%"


def test_a_terminal_is_not_offered_for_a_missing_app():
    assert tools._stand_in("kitty", "open Photoshop")
    assert not tools._stand_in("kitty", "open a terminal")
    assert not tools._stand_in("firefox", "open the browser")


def test_battery_wear_is_not_mistaken_for_its_charge():
    from core import agent
    out = agent._battery("""  battery
    state:               discharging
    energy-rate:         79.6554 W
    charge-cycles:       833
    percentage:          64%
    capacity:            72.6718%
""")
    assert "charge now: 64% (discharging)" in out
    assert "holds 73% of the capacity it had when new (worn" in out
    assert "charge cycles: 833" in out
    assert agent._battery("no battery") == "no battery"


def test_log_names_a_model_confuses_are_explained():
    from core import agent
    assert "nvme is the SSD" in agent._glossary("3x kernel: nvme nvme0: I/O timeout")
    assert agent._glossary("1x kernel: usb 1-1: reset") == "1x kernel: usb 1-1: reset"


@pytest.mark.parametrize("cmd,tier", [
    ("mkdir -p ~/Documents/Trips", "auto"), ("mkdir ~/x", "auto"), ('mkdir -p "~/My Trips/2026"', "auto"),
    ("mkdir -p ~/.config/autostart", "confirm"), ("mkdir ~/a/../../etc", "confirm"), ("mkdir /etc/x", "confirm"),
    ("mkdir ~/x ~/.ssh2", "confirm"), ("mkdir -p ~/a && rm ~/b", "confirm"), ("mkdir -m 777 ~/x", "confirm")])
def test_new_folders_in_home_need_no_approval(cmd, tier):
    assert policy.classify(cmd)[0] == tier


def test_commands_use_a_model_that_is_downloaded(monkeypatch):
    # after a restart nothing is loaded; the default model may never have been downloaded
    ids = list(backend.PROFILES)[:3]
    monkeypatch.setattr(backend, "LOCAL", None)
    monkeypatch.setattr(backend, "list_models", lambda: [{"id": i, "available": i == ids[1]} for i in ids])
    for chosen in ("auto", ids[1], "openrouter/x"):
        monkeypatch.setattr(backend, "selected_model", lambda c=chosen: c)
        assert backend._local_model() == ids[1]


@pytest.mark.parametrize("chosen,here,used", [
    ("local-gemma-4-e4b", ["local-gemma-4-e4b", "local-qwen3-8b-abliterated"], "local-qwen3-8b-abliterated"),   # nice to chat with, poor at tasks
    ("local-qwen3-4b", ["local-qwen3-4b", "local-qwen3-8b"], "local-qwen3-4b"),                                 # chosen and able: respected
    ("auto", ["local-qwen3-4b", "local-qwen3-14b"], "local-qwen3-14b"),
    ("local-qwen3-8b", ["local-qwen3-4b"], "local-qwen3-4b"),                                                   # chosen but not downloaded
    ("local-gemma-4-e4b", ["local-gemma-4-e4b"], "local-gemma-4-e4b"),                                          # nothing better here
])
def test_tasks_run_on_a_model_that_can_do_them(monkeypatch, chosen, here, used):
    monkeypatch.setattr(backend, "LOCAL", None)
    monkeypatch.setattr(backend, "list_models", lambda: [{"id": m, "available": True} for m in here])
    monkeypatch.setattr(backend, "PROFILES", {m: {} for m in here})
    monkeypatch.setattr(backend, "selected_model", lambda: chosen)
    assert backend._task_model() == used
