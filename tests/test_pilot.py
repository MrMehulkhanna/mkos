"""The task agent: what the code guarantees, whatever the model writes.

No model and no desktop here. The model's answers are a script, and the window
is a small fake; tools/agent_exam.py runs the real thing.
"""
import asyncio
import json

import pytest

import app as backend
from core import pilot
from core.tools import exec as tools


class Window:
    """A page with a few controls. Records what was really pressed and typed."""
    def __init__(self, *items, text=("Hello",), title="Page"):
        self.items = [{"id": n, "role": r, "name": name, "kind": k, **({"value": ""} if k == "write" else {})}
                      for n, (r, name, k) in enumerate(items, 1)]
        self.text, self.title, self.did, self.n = list(text), title, [], 0

    async def ask(self, op, **kw):
        if op == "look":
            return {"ok": True, "app": "Firefox", "pid": 1, "title": self.title, "items": [dict(i) for i in self.items], "text": list(self.text)}
        if op == "windows":
            return {"ok": True, "windows": []}
        if op in ("press", "write"):
            i = self.items[kw["num"] - 1]
            self.did.append((op, i["name"], kw.get("text")))
            if op == "write": i["value"] = kw["text"]
            self.n += 1
            self.text.append(f"change {self.n}")
            return {"ok": True, "value": kw.get("text", "")}
        self.did.append((op, kw))
        self.text.append("key")
        return {"ok": True}

    def close(self): pass


class Script:
    """A model that answers with the given lines, then repeats the last."""
    def __init__(self, *answers): self.answers, self.asked = list(answers), []

    async def run(self, req):
        self.asked.append(req)
        a = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        yield json.dumps(a)


@pytest.fixture(autouse=True)
def quick(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(tools, "_audit", lambda *a: None)
    monkeypatch.setattr(pilot, "apps", lambda: ["firefox", "thunar"])

    async def settle(self, before, limit=0):
        v = await self._look()
        return v, pilot.difference(before, v)
    monkeypatch.setattr(pilot.Task, "_settle", settle)
    pilot.waiting.clear()


def go(goal, window, *answers):
    model = Script(*answers)
    task = pilot.Task(goal, model, "m", backend.activity.new_job("t", goal), screen=window)

    async def all_():
        return [e async for e in task.run()]
    return task, model, asyncio.run(all_())


PLAN = lambda *s: {"cannot": "", "steps": list(s)}
PRESS = lambda n, **k: {"thought": "", "action": "press", "id": n, "step_complete": True, **k}


def test_walks_the_plan_and_checks_each_step():
    w = Window(("entry", "Your name", "write"), ("button", "Add tea", "press"))
    _, _, ev = go("here write Anna and add tea", w, PLAN("Write Anna", "Press Add tea"),
                  {"thought": "", "action": "write", "id": 1, "text": "Anna", "step_complete": True}, PRESS(2))
    assert w.did == [("write", "Your name", "Anna"), ("press", "Add tea", None)]
    assert ev[-1]["kind"] == "end" and ev[-1]["ok"]


@pytest.mark.parametrize("name", ["Send", "Buy now", "Delete account", "Pay ₹180", "Submit", "Post", "Sign in", "Place order", "Empty trash",
                                  "Confirm", "Accept all", "Install", "Log out", "Transfer money"])
def test_asks_before_anything_others_see_or_that_cannot_be_undone(name):
    w = Window(("button", name, "press"))
    task, _, ev = go(f"press {name} here", w, PLAN(f"Press {name}"), PRESS(1))
    assert ev[-1]["kind"] == "approve" and name in ev[-1]["cmd"] and not w.did
    # yes, once: the token works a single time
    assert pilot.claim(ev[-1]["token"]) is task and pilot.claim(ev[-1]["token"]) is None

    async def rest():
        return [e async for e in task.run()]
    end = asyncio.run(rest())[-1]
    assert end["ok"] and w.did == [("press", name, None)]


def test_an_approval_is_for_that_button_only():
    w = Window(("button", "Send", "press"))
    task, _, ev = go("press Send here", w, PLAN("Press Send"), PRESS(1))
    w.items = [{"id": 1, "role": "button", "name": "Delete everything", "kind": "press"}]     # the page changed meanwhile
    pilot.claim(ev[-1]["token"])

    async def rest():
        return [e async for e in task.run()]
    asyncio.run(rest())
    assert not w.did


def test_never_fills_a_password_box():
    w = Window(("password text", "Password", "secret"))
    _, model, ev = go("write hunter2 as the password here", w, PLAN("Write the password"),
                      {"thought": "", "action": "write", "id": 1, "text": "hunter2", "step_complete": True})
    assert not w.did and not ev[-1]["ok"]
    schema = json.dumps(model.asked[1].schema)
    assert '"press"' not in schema and '"write"' not in schema          # it is not even offered


def test_a_fact_has_to_be_on_the_page():
    w = Window(text=("Masala tea 180 rupees",))
    read = lambda t: {"thought": "", "action": "read", "text": t, "step_complete": True}
    _, _, ev = go("read the price here", w, PLAN("Read the price"), read("Masala tea 150 rupees"), read("Masala tea 180 rupees"),
                  {"answer": "It costs 150 rupees."})
    assert ev[-1]["ok"] and ev[-1]["text"] == "Masala tea 180 rupees"    # nor may the answer change a number


def test_does_not_press_twice_and_does_not_go_on_forever():
    w = Window(("button", "Add tea", "press"))
    _, _, ev = go("add tea here", w, PLAN("Add tea", "Add tea to the cart"), PRESS(1))
    assert w.did == [("press", "Add tea", None)] and not ev[-1]["ok"]


def test_stop_ends_it():
    w = Window(("button", "Next", "press"))

    class Stops(Script):
        async def run(self, req):
            backend.activity.cancel_job(task.jid)
            async for t in super().run(req): yield t
    task = pilot.Task("press next here", Stops(PLAN("Press next")), "m", backend.activity.new_job("t", "x"), screen=w)

    async def all_():
        return [e async for e in task.run()]
    with pytest.raises(backend.activity.Cancelled):
        asyncio.run(all_())
    assert not w.did


@pytest.mark.parametrize("path", ["/etc/x.txt", "~/.bashrc", "~/.ssh/a.txt", "../../etc/a.txt", "~/run.sh", "Documents/../.config/a.txt"])
def test_saves_only_plain_files_in_the_home_folder(path, tmp_path):
    t = pilot.Task("x", None, "m", "j", screen=Window())
    assert not t.save(path, "text")[0]


def test_saving_never_overwrites(tmp_path):
    t = pilot.Task("x", None, "m", "j", screen=Window())
    assert t.save("/home/user/Documents/a.txt", "one")[0] and (tmp_path / "Documents/a.txt").read_text() == "one\n"
    assert not t.save("Documents/a.txt", "two")[0] and (tmp_path / "Documents/a.txt").read_text() == "one\n"


def test_which_requests_are_tasks():
    yes = ["find the weather in Delhi and save it to a file", "click the search box and type hello", "task: make a note",
           "open example.com and tell me the price"]
    no = ["open firefox", "volume 40", "what does fill mean?", "search the web for cheap flights", "why is my pc slow?", "lower the volume"]
    assert all(map(pilot.wants, yes)) and not any(map(pilot.wants, no))


def test_its_browser_is_not_the_users(tmp_path):
    argv = pilot.browser("https://example.com")
    prof = argv[argv.index("--profile") + 1]
    assert prof.startswith(str(tmp_path)) and ".mozilla" not in prof and 'signon.rememberSignons", false' in open(prof + "/user.js").read()


def test_plain_steps_need_no_model(tmp_path):
    (tmp_path / "Documents/Trips").mkdir(parents=True)
    t = pilot.Task("x", None, "m", "j", screen=Window())
    for step, want in {"Go to example.com/a?b=1": ("open_site", "example.com/a?b=1"), "Open http://127.0.0.1:80/x in Firefox": ("open_site", "http://127.0.0.1:80/x"),
                       "Search the web for cheap tea": ("search_web", "cheap tea"), "Open Documents/Trips": ("open_path", "Documents/Trips"),
                       "Open the Documents folder": ("open_path", "Documents")}.items():
        t.steps, t.at = [step], 0
        s = t._plain_step()
        assert s and (s["action"], s.get("text") or s.get("path")) == want, step
    for step in ("Open the first result", "Press Buy", "Open .ssh", "Open /etc", "Read the price"):
        t.steps = [step]
        assert t._plain_step() is None, step


def test_says_when_it_cannot():
    w = Window(("button", "x", "press"))
    _, _, ev = go("call my mother", w, {"cannot": "I have no phone", "steps": ["Tell the user"]})
    assert not ev[-1]["ok"] and "no phone" in ev[-1]["text"] and not w.did
