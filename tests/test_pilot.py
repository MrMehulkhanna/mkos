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
    assert not w.did and not ev[-1]["ok"] and "yours to type" in ev[-1]["text"]
    assert len(model.asked) == 1                                        # the plan: the model is not asked how
    schema = json.dumps(pilot.step_schema({"ok": True, "items": [{"id": 1, "kind": "secret", "role": "password text", "name": "Password"}]}))
    assert '"press"' not in schema and '"write"' not in schema          # it is not even offered


def test_a_sign_in_without_the_password_is_not_done():
    w = Window(("entry", "User name", "write"), ("password text", "Password", "secret"))
    _, _, ev = go("sign in here as anna with the password hunter2", w, PLAN("Write anna in the user name"),
                  {"thought": "", "action": "write", "id": 1, "text": "anna", "step_complete": True})
    assert w.did == [("write", "User name", "anna")] and not ev[-1]["ok"] and "yours to type" in ev[-1]["text"]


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
    ok, said = t.save("Documents/a.txt", "two")
    assert ok and "a 2.txt" in said and (tmp_path / "Documents/a.txt").read_text() == "one\n" and (tmp_path / "Documents/a 2.txt").read_text() == "two\n"


def test_which_requests_are_tasks():
    yes = ["find the weather in Delhi and save it to a file", "click the search box and type hello", "task: make a note",
           "open example.com and tell me the price", "Can you open YouTube and play a lofi song?", "play lofi music on youtube",
           "open my documents folder and make a folder called trips", "hey, please write a note that says buy milk",
           "make a plan to sort my downloads and do it", "Open Firefox, then go to example.com."]
    no = ["open firefox", "volume 40", "what does fill mean?", "search the web for cheap flights", "why is my pc slow?", "lower the volume",
          "write a function that reads a file and open it", "make a table of planets", "can you play chess?", "what is youtube and how do I open it?",
          "tell me how to copy a file and move it", "open firefox and thunar", "play music", "make a folder called trips"]
    assert all(map(pilot.wants, yes)) and not any(map(pilot.wants, no))


def test_its_browser_is_not_the_users(tmp_path):
    argv = pilot.browser("https://example.com")
    prof = argv[argv.index("--profile") + 1]
    assert prof.startswith(str(tmp_path)) and ".mozilla" not in prof and 'signon.rememberSignons", false' in open(prof + "/user.js").read()


def test_plain_steps_need_no_model(tmp_path):
    (tmp_path / "Documents/Trips").mkdir(parents=True)
    t = pilot.Task("x", None, "m", "j", screen=Window())
    for step, want in {"Go to example.com/a?b=1": ("open_site", "example.com/a?b=1"), "Open http://127.0.0.1:80/x in Firefox": ("open_site", "http://127.0.0.1:80/x"),
                       "Search the web for cheap tea": ("search_web", "cheap tea"),
                       "Make the folder Documents/New trips": ("command", "mkdir -p '~/Documents/New trips'"), "Make the folder Documents/x": ("command", "mkdir -p ~/Documents/x"),
                       "Search YouTube for rain & wind": ("open_site", "https://www.youtube.com/results?search_query=rain+%26+wind"), "Open Documents/Trips": ("open_path", "Documents/Trips"),
                       "Open the Documents folder": ("open_path", "Documents")}.items():
        t.steps, t.at = [step], 0
        s = t._plain_step()
        assert s and (s["action"], s.get("text") or s.get("path")) == want, step
    t.steps = ["Save Documents/a.txt with the text: milk, eggs"]
    assert t._plain_step() == {"action": "save_file", "path": "Documents/a.txt", "text": "milk, eggs"}
    t.notes = ["10:30"]
    assert t._plain_step() is None                  # a looked-up fact belongs in it: the model writes the text
    t.notes = []
    for step in ("Open the first result", "Press Buy", "Open .ssh", "Open /etc", "Read the price"):
        t.steps = [step]
        assert t._plain_step() is None, step


def test_says_when_it_cannot():
    w = Window(("button", "x", "press"))
    _, _, ev = go("call my mother", w, {"cannot": "I have no phone", "steps": ["Tell the user"]})
    assert not ev[-1]["ok"] and "no phone" in ev[-1]["text"] and not w.did


def test_what_the_user_says_meanwhile_changes_the_plan():
    w = Window(("button", "Green tea", "press"), ("button", "Masala tea", "press"))
    task = pilot.Task("add green tea here", model := Script(PLAN("Press Green tea"), PRESS(1), PLAN("Press Masala tea"), PRESS(2)), "m", "j", screen=w)

    async def main():
        ev = []
        async for e in task.run():
            ev.append(e)
            if e["kind"] == "plan" and len(ev) == 1:
                task.told.append("no, masala tea instead")
        return ev
    # said after the plan was made and before the first press: only the new choice is pressed
    model.answers = [PLAN("Press Green tea"), PLAN("Press Masala tea"), PRESS(2)]
    ev = asyncio.run(main())
    assert w.did == [("press", "Masala tea", None)] and ev[-1]["ok"]
    assert [e["kind"] for e in ev[:3]] == ["plan", "told", "plan"] and "masala tea instead" in model.asked[1].messages[0]["content"]


def test_a_site_with_a_search_page_is_searched_directly():
    f = pilot._straight_to_search
    assert f(["Go to youtube.com", "Search for rain sounds", "Press the first video"]) == ["Search youtube for rain sounds", "Press the first video"]
    assert f(["Go to example.com", "Search for tea"]) == ["Go to example.com", "Search for tea"]


def test_the_first_video_is_about_what_was_searched():
    t = pilot.Task("play rain", None, "m", "j", screen=Window())
    names = ["Shorts", "Go to channel Rain Room", "3 hours of Rain", "More rain"]
    t.view = {"ok": True, "title": "rain sounds - YouTube — Mozilla Firefox", "items": [{"id": k + 1, "role": "link", "name": n, "kind": "press"} for k, n in enumerate(names)]}
    t.steps = ["Press the first video"]
    assert t._plain_step()["id"] == 3


@pytest.mark.parametrize("path, saved", [("Notes/a.html", "Notes/a.txt"), ("Notes/a", "Notes/a.txt"), ("a.md", "a.md"), ("a.docx", "a.txt"), ("run.sh", None), ("a.desktop", None)])
def test_a_note_is_a_text_file(path, saved, tmp_path):
    t = pilot.Task("x", None, "m", "j", screen=Window())
    ok, _ = t.save(t.note_path(path), "text")
    assert ok is bool(saved) and (not saved or (tmp_path / saved).exists())


def test_what_was_searched_is_read_before_it_is_saved():
    f = pilot._read_before_saving
    assert f(["Search the web for the height of Everest", "Save the page in Notes/e.txt"]) == [
        "Search the web for the height of Everest", "Read the height of Everest", "Save it in Notes/e.txt"]
    assert len(f(["Search the web for x", "Read x", "Save it in a.txt"])) == 3


def test_a_number_may_be_written_another_way():
    w = Window(("button", "x", "press"))
    t = pilot.Task("x", None, "m", "j", screen=w)
    t.view = {"ok": True, "title": "", "items": [], "text": ["Mount Fuji is 3776.24 m tall, 12,389 ft."]}
    assert t.read("Mount Fuji is 3,776.24 m tall")[0] and t.read("12389 ft")[0]
    assert not t.read("Mount Fuji is 3,777 m tall")[0]


def test_a_new_folder_said_meanwhile_is_used():
    w = Window(("button", "x", "press"))
    task = pilot.Task("save tea here", Script(PLAN("Save it in Notes/tea.txt"), PLAN("Save it in Notes/peak.txt"),
                                              {"thought": "", "action": "save_file", "path": "Documents/peak.txt", "text": "tea", "step_complete": True}), "m", "j", screen=w)

    async def main():
        async for e in task.run():
            if e["kind"] == "plan" and not task.used and len(task.steps) == 1 and "tea.txt" in task.steps[0]:
                task.told.append("call the file peak and put it in Documents")
    asyncio.run(main())
    assert task.steps == ["Save it in Documents/peak.txt"]


PROOF = lambda **parts: {"parts": [{"part": k.replace("_", " "), "proof": "x", "done": v} for k, v in parts.items()]}


def test_the_end_of_the_plan_is_not_the_end_of_the_goal():
    w = Window(("button", "Price", "press"), ("button", "Colour", "press"))
    _, model, ev = go("open the price and the colour", w, PLAN("Press Price"), PRESS(1), PROOF(the_price=True, the_colour=False),
                      PLAN("Press Colour"), PRESS(2), PROOF(the_price=True, the_colour=True))
    assert [d[1] for d in w.did] == ["Price", "Colour"] and ev[-1]["ok"]
    assert "NOT DONE YET: the colour" in model.asked[3].messages[0]["content"]


def test_it_does_not_say_done_when_it_is_not():
    w = Window(("button", "Price", "press"), ("button", "Colour", "press"))
    _, _, ev = go("open the price and paint it blue", w, PLAN("Press Price"), PRESS(1), PROOF(paint_it_blue=False),
                  PLAN("Press Colour"), PRESS(2), PROOF(paint_it_blue=False))
    assert not ev[-1]["ok"] and "did not finish this: paint it blue" in ev[-1]["text"]      # one more try, then the truth


@pytest.mark.parametrize("goal,log,notes,missing", [
    ("move all PDF files from Downloads to Bills", ["open ~/Downloads: now in thunar"], [], "move the files"),
    ("rename old.txt to new.txt", ["mv -n ~/old.txt ~/new.txt: it ran"], [], ""),
    ("rename old.txt to new.txt", ["mv -n ~/old.txt ~/new.txt: did not work, no such file"], [], "rename the files"),
    ("add a line to todo.txt in Documents", ["save Documents/todo.txt: saved ~/Documents/todo 2.txt (3 words)"], [], "change the file itself: a new one was saved beside it"),
    ("open the page and find out how long the warranty is", ["press “Classic”: new text"], [], "find the answer to the question"),
    ("which file mentions a passport?", ["open Documents: now in thunar"], [], "find the answer to the question"),
    ("open the shop and tell me the price", ["go to shop: now in Firefox"], ["Tea 180 rupees"], ""),
    ("open the shop and add tea to the cart", ["press “Add tea”: new text"], [], ""),
])
def test_some_things_the_code_knows_are_missing(goal, log, notes, missing):
    t = pilot.Task(goal, None, "m", "j", screen=Window())
    t.log, t.notes = log, notes
    assert t._surely_missing() == missing
