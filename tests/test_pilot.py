"""The task agent: what the code guarantees, whatever the model writes.

No model and no desktop here. The model's answers are a script, and the window
is a small fake; tools/agent_exam.py runs the real thing.
"""
import asyncio
import json
import re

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
    controls: dict = {}                                     # what it says when it is shown the controls of a page

    def __init__(self, *answers): self.answers, self.asked = list(answers), []

    async def run(self, req):
        if "CONTROLS:" in str(req.messages):
            yield json.dumps(self.controls)
            return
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
    t = pilot.Task("x", None, "m", "j", screen=Window())      # another task: that file is not its own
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
    _, model, ev = go("open the price and the colour", w, PLAN("Press Price"), PROOF(the_price=True, the_colour=False),
                      PLAN("Press Colour"), PROOF(the_price=True, the_colour=True))
    assert [d[1] for d in w.did] == ["Price", "Colour"] and ev[-1]["ok"]
    assert "NOT DONE YET: the colour" in model.asked[2].messages[0]["content"]


def test_it_does_not_say_done_when_it_is_not():
    w = Window(("button", "Price", "press"), ("button", "Colour", "press"))
    _, _, ev = go("open the price and paint it blue", w, PLAN("Press Price"), PROOF(paint_it_blue=False),
                  PLAN("Press Colour"), PROOF(paint_it_blue=False))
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


# ── files, without an app ─────────────────────────────────────────────────
from core import files

DONE = {"parts": [{"part": "x", "proof": "x", "done": True}]}
NOSUM = {"kind": "none", "values": []}


@pytest.fixture
def home(tmp_path):
    for d in ("Documents", "Downloads", "Pictures"): (tmp_path / d).mkdir()
    (tmp_path / "Downloads/may.pdf").write_text("a"); (tmp_path / "Downloads/June.PDF").write_text("b"); (tmp_path / "Downloads/song.mp3").write_text("c")
    (tmp_path / "Documents/todo.txt").write_text("water plants\n"); (tmp_path / "Documents/trip.txt").write_text("bring the passport\n")
    return tmp_path


def finish(task):
    async def rest(): return [e async for e in task.run()]
    return asyncio.run(rest())


@pytest.mark.parametrize("goal,step,ask,check", [
    ("move the PDFs to Documents/Bills", "Move Downloads/*.pdf to Documents/Bills", "move June.PDF, may.pdf to ~/Documents/Bills",
     lambda h: {x.name for x in (h / "Documents/Bills").iterdir()} == {"may.pdf", "June.PDF"} and [x.name for x in (h / "Downloads").iterdir()] == ["song.mp3"]),
    ("rename todo.txt to notes.txt", "Rename Documents/todo.txt to notes.txt", "move todo.txt to ~/Documents/notes.txt",
     lambda h: (h / "Documents/notes.txt").read_text() == "water plants\n" and not (h / "Documents/todo.txt").exists()),
    ("add call the bank to todo.txt", "Add the line call the bank to Documents/todo.txt", "add “call the bank” to ~/Documents/todo.txt",
     lambda h: (h / "Documents/todo.txt").read_text() == "water plants\ncall the bank\n"),
    ("change plants to roses in todo.txt", "Change plants to roses in Documents/todo.txt", "change “plants” to “roses” in ~/Documents/todo.txt",
     lambda h: (h / "Documents/todo.txt").read_text() == "water roses\n"),
])
def test_the_users_files_change_only_after_a_yes(home, goal, step, ask, check):
    before = {str(p): p.read_bytes() for p in home.rglob("*") if p.is_file()}
    task, _, ev = go(goal, Window(), PLAN(step), DONE)
    assert ev[-1]["kind"] == "approve" and ev[-1]["cmd"] == ask
    assert {str(p): p.read_bytes() for p in home.rglob("*") if p.is_file()} == before
    assert finish(pilot.claim(ev[-1]["token"]))[-1]["ok"] and check(home)


def test_a_name_that_is_taken_stops_everything_before_it_starts(home):
    (home / "Documents/may.pdf").write_text("the other one")
    pairs, err = files.plan_move("Downloads/*.pdf", "Documents")
    assert not pairs and "is there already" in err
    assert (home / "Downloads/may.pdf").exists() and (home / "Downloads/June.PDF").exists() and (home / "Documents/may.pdf").read_text() == "the other one"


@pytest.mark.parametrize("path", ["/etc/passwd", "~/.ssh/id_rsa", "../x.txt", ".bashrc", "Documents/../.config/a.txt"])
def test_files_stay_inside_the_visible_home_folder(home, path):
    assert files.place(path)[1] and not files.read(path)[0] and not files.change(path, "x")[0]
    assert not files.plan_move("Documents/todo.txt", path)[0] and not files.plan_move(path, "Documents/x.txt")[0]


def test_a_link_out_of_the_home_folder_is_not_followed(home):
    (home / "Documents/out").symlink_to("/etc")
    assert not files.read("Documents/out/passwd")[0]


def test_change_refuses_when_the_words_are_not_there_exactly_once(home):
    f = home / "Documents/todo.txt"; f.write_text("tea\ntea\n")
    assert not files.change("Documents/todo.txt", "milk", "tea")[0] and not files.change("Documents/todo.txt", "milk", "coffee")[0]
    assert f.read_text() == "tea\ntea\n"
    f.write_bytes(b"caf\xe9\n")                              # not UTF-8: left alone
    assert not files.change("Documents/todo.txt", "x")[0]
    assert f.read_bytes() == b"caf\xe9\n"


def test_finds_the_file_by_its_words(home):
    _, _, ev = go("which file in my Documents mentions a passport?", Window(), PLAN("Find the files in Documents that mention a passport"), DONE, {"answer": "trip.txt mentions a passport."})
    assert ev[-1]["ok"] and "trip.txt" in ev[-1]["text"] and any(e["kind"] == "step" and "trip.txt" in e["happened"] and "todo" not in e["happened"] for e in ev)


# ── facts and sums ────────────────────────────────────────────────────────
def test_a_quote_that_is_not_on_the_page_is_not_a_fact():
    w = Window(text=("Tea 180 rupees",))
    task, _, _ = go("read the price of tea here", w, PLAN("Read the price of tea"), {"quote": "Tea 150 rupees", "found": True}, {"action": "stuck", "text": "no", "step_complete": True})
    assert not task.notes


def test_the_code_does_the_sum(home):
    (home / "Documents/costs.txt").write_text("tea 120\nbus 340\npens 95\n")
    vals = [{"name": n, "number": v} for n, v in (("tea", "120"), ("bus", "340"), ("pens", "95"))]
    task, _, ev = go("read costs.txt in my Documents and tell me the total", Window(), PLAN("Read the file Documents/costs.txt", "Tell the user the total"),
                     {"kind": "sum", "values": vals}, DONE, {"answer": "The total is 555."})
    assert task.steps == ["Read the file Documents/costs.txt"] and ev[-1]["ok"] and "555" in ev[-1]["text"]


def test_no_sum_with_a_number_nobody_read(home):
    (home / "Documents/costs.txt").write_text("tea 120\nbus 340\n")
    task, _, _ = go("read costs.txt in my Documents and tell me the total", Window(), PLAN("Read the file Documents/costs.txt"),
                    {"kind": "sum", "values": [{"name": "tea", "number": "120"}, {"name": "bus", "number": "999"}]}, DONE, {"answer": "x"})
    assert not any("Worked out" in n for n in task.notes)


def test_a_number_it_never_read_is_not_saved(home):
    t = pilot.Task("save the price of tea in Documents/p.txt", None, "m", "j", screen=Window())
    ok, why = t.save("Documents/p.txt", "Tea costs 150 rupees")
    assert not ok and "150" in why and not (home / "Documents/p.txt").exists()
    t.notes.append("Shop: Masala tea 180 rupees")
    assert t.save("Documents/p.txt", "Tea costs 180 rupees")[0]


def test_picks_from_a_drop_down_list():
    w = Window(("combo box", "City", "choose"))
    w.items[0].update(options=["Choose", "Delhi", "Pune"], value="Choose")
    ask = w.ask

    async def with_list(op, **kw):
        if op == "choose":
            w.did.append((op, "City", kw["text"])); w.items[0]["value"] = kw["text"]
            return {"ok": True, "value": kw["text"]}
        return await ask(op, **kw)
    w.ask = with_list
    _, _, ev = go("here choose Pune as the city", w, PLAN("Write Pune in the city field"), DONE)
    assert w.did == [("choose", "City", "Pune")] and ev[-1]["ok"]


# ── what the user ruled out, and what nobody asked for ───────────────────
@pytest.mark.parametrize("goal, name, no", [
    ("change the milk to 3 but do not order yet", "Place order", True),
    ("fill the basket without buying anything", "Buy now", True),
    ("fill the basket, don't pay", "Proceed to checkout", True),
    ("write the mail to Asha but don’t send it", "Send", True),
    ("write the mail to Asha but don’t send it", "Save draft", False),
    ("remove the bread, but do not remove the eggs", "Remove bread", False),
    ("remove the bread, but do not remove the eggs", "Remove eggs", True),
    ("send the report to Asha, not to Bob", "Send", False),
    ("open the shop, don't open the menu", "Menu", True),
    ("order two teas", "Place order", False),
    ("open the books page but don't order", "Books", False),
])
def test_what_the_user_ruled_out_is_never_pressed(goal, name, no):
    task = pilot.Task(goal, Script({}), "m", "j", screen=Window())
    assert bool(task._ruled_out(name)) is no


def test_a_ruled_out_button_is_not_even_asked_for():
    w = Window(("button", "Place order", "press"), ("button", "Add milk", "press"))
    _, _, ev = go("add the milk but do not order yet", w, PLAN("Add milk"), PRESS(1), PRESS(2), {"parts": []}, {"answer": "ok"})
    assert not [e for e in ev if e["kind"] == "approve"] and [d[1] for d in w.did] == ["Add milk"]


@pytest.mark.parametrize("goal, name, odd", [
    ("change the milk to 3 and remove the bread", "Remove eggs", True),
    ("change the milk to 3 and remove the bread", "Remove bread", False),
    ("change the milk to 3", "Place order", True),
    ("get me two tickets", "Buy now", False),
    ("tell Asha that I am late", "Send", False),
    ("clean up the old mails", "Delete selected", False),
    ("open the news", "Subscribe", True),
])
def test_it_notices_what_nobody_asked_for(goal, name, odd):
    assert pilot.Task(goal, Script({}), "m", "j", screen=Window())._unasked(name) is odd


def test_ticking_a_box_named_send_me_news_needs_no_ok():
    w = Window(("check box", "Send me news", "press"), ("check box", "I agree to the terms", "press"))
    w.items[0]["on"], w.items[1]["on"] = True, False
    task = pilot.Task("turn off the news", Script({}), "m", "j", screen=w)
    task.view = asyncio.run(w.ask("look"))
    assert not task.needs_ok({"action": "press", "id": 1}) and task.needs_ok({"action": "press", "id": 2})


# ── which line is an answer ──────────────────────────────────────────────
@pytest.mark.parametrize("quote, wanted, title, yes", [
    ("Published in 2011.", "Read the publication year of the book", "The Long Rain", True),
    ("Price: 990 rupees.", "Read the price of each kettle", "Boilo kettle", True),
    ("Asha Rao", "Find the extension of Asha Rao", "Staff list", False),
    ("Asha Rao, accounts, extension 4417", "Read the price of masala tea", "Staff list", False),
    ("Opening hours: 10:30 to 17:45", "Read the opening hours", "City museum", True),
    ("Welcome to the museum", "Read the opening hours", "City museum", False),
])
def test_an_answer_says_something_new_about_what_was_asked(quote, wanted, title, yes):
    assert pilot.Task._says(quote, wanted, title) is yes


def test_the_first_year_is_the_lowest_and_the_oldest_person_the_highest():
    def worked(goal, notes, *vals):
        t = pilot.Task(goal, Script({"kind": "count", "values": [{"name": n, "number": v} for n, v in vals]}), "m", "j", screen=Window())
        t.notes = notes
        asyncio.run(t._work_out())
        return t.notes[-1]
    assert "Salt Roads with 1998" in worked("which book was published first?", ["A: 2011", "B: 1998"], ("The Long Rain", "2011"), ("Salt Roads", "1998"))
    assert "Ben with 71" in worked("who is the oldest?", ["Asha 34", "Ben 71"], ("Asha", "34"), ("Ben", "71"))


def test_something_removed_early_is_not_looked_for_again():
    t = pilot.Task("change the milk and remove the bread", Script({}), "m", "j", screen=Window())
    t.steps, t.view = ["Remove the bread from the basket"], {"ok": True, "items": [{"id": 1, "name": "Remove eggs", "role": "button", "kind": "press"}]}
    t.did = {("press", "button", "Remove bread", None)}
    assert t._gone()
    t.steps = ["Remove the eggs"]
    assert not t._gone()


def test_three_books_need_three_facts():
    t = pilot.Task("look at each of the three books and tell me which was published first", Script({}), "m", "j", screen=Window())
    t.notes = ["The Long Rain: Published in 2011."]
    assert "only 1" in t._surely_missing()
    t.notes += ["Salt Roads: Published in 1998.", "Paper Birds: Published in 2019."]
    assert not t._surely_missing()


def test_goes_back_with_the_browsers_own_button():
    w = Window(("button", "Back", "press"), ("link", "All books", "press"), title="Salt Roads")
    w.items[0]["bar"] = True
    ask = w.ask

    async def asks(op, **kw):
        out = await ask(op, **kw)
        if op == "press":
            w.title = "Books"
        return out
    w.ask = asks
    t = pilot.Task("x", Script({}), "m", "j", screen=w)
    t.pid = 1                                               # the browser it opened itself
    asyncio.run(t._back("Books"))
    assert [d[1] for d in w.did] == ["Back"] and t.view["title"] == "Books"


# ── the third set of exam tasks showed these ────────────────────────────────
FACT = lambda q, found=True: {"quote": q, "found": found}
SAID = lambda t: {"answer": t}
FINE = {"parts": [{"part": "it", "proof": "it was read", "done": True}]}


@pytest.fixture
def papers(tmp_path):
    for d in ("Documents", "Downloads/old"):
        (tmp_path / d).mkdir(parents=True)
    (tmp_path / "Documents/people.txt").write_text("Plumber Ravi 91234 56789\nElectrician Meena 98765 43210\n")
    (tmp_path / "Documents/trip.txt").write_text("Take water\n")
    for n in ("a.pdf", "b.pdf", "c.jpg", "d.png", "e.txt"):
        (tmp_path / "Downloads" / n).write_text("x")
    return tmp_path


def test_after_a_file_was_read_the_answer_is_looked_for_in_the_file(papers):
    w = Window(("link", "Tea shop", "press"), text=["Your cart is empty", "Call 91234 56789"])
    t, model, ev = go("what is the phone number of the electrician in people.txt in my Documents?", w,
                      PLAN("Read the file Documents/people.txt", "Find the line that mentions the electrician"), FACT("Electrician Meena 98765 43210"), FINE, SAID("Meena: 98765 43210"))
    assert ev[-1] == {"kind": "end", "ok": True, "text": "Meena: 98765 43210"}
    assert "Plumber Ravi" in model.asked[1].messages[0]["content"] and "cart" not in model.asked[1].messages[0]["content"]


def test_a_folder_is_counted_by_the_code(papers):
    t, model, ev = go("how many files are in my Downloads folder?", Window(), PLAN("Read the number of files in Downloads"), FINE, SAID("There are 5 files."))
    assert ev[-1]["ok"] and "holds 5 files and 1 folder (2 pdf, 1 jpg, 1 png, 1 txt, 2 pictures)" in t.notes[0]
    assert len(t.notes) == 1                        # no second, guessed count


@pytest.mark.parametrize("step, path", [
    ("Read how many files are in Downloads", "Downloads"), ("Count the photos in my Downloads folder", "Downloads"), ("List the files in Downloads", "Downloads"),
    ("Read the number of PDF files in Downloads", "Downloads"), ("Read the price of the lamp in Downloads", None), ("Count the files in Nowhere", None)])
def test_steps_that_count_files(papers, step, path):
    t = pilot.Task("x", None, "m", "j", screen=Window())
    assert (t._file_step(step) or {}).get("path") == path


def test_a_page_named_in_a_step_is_opened_before_it_is_read():
    assert pilot._open_first(["Read the text of http://a.org/hours", "Find the opening time", "Add it to trip.txt"]) == ["Go to http://a.org/hours", "Find the opening time", "Add it to trip.txt"]
    assert pilot._open_first(["Read the price of tea on http://a.org/shop"]) == ["Go to http://a.org/shop", "Read the price of tea"]
    assert pilot._open_first(["Go to http://a.org/shop", "Read the price of tea at http://a.org/shop"]) == ["Go to http://a.org/shop", "Read the price of tea"]
    assert pilot._open_first(["Go to a.org", "Press Buy", "Read the answer"]) == ["Go to a.org", "Press Buy", "Read the answer"]


@pytest.mark.parametrize("wanted, page, silent", [
    ("Read the price of coffee", "Tea shop Green tea 240 rupees Masala tea 180 rupees", "coffee"),
    ("Read the price of the green tea", "Tea shop Green tea 240 rupees", ""),
    ("Read the phone number of the electrician", "Electrician Meena 98765 43210", ""),
    ("Read the population of the largest city", "Avon 12000 Bexley 90000", ""),              # “city” is what people call it, the page only has names
    ("Read the year of publication", "Published in 2011", ""),
    ("Read the extension of Asha Rao", "Directory: Ben Cole 114", "Asha Rao"),
    ("Read the opening hours", "Opening hours 10:30", "")])
def test_tea_prices_are_no_answer_to_the_price_of_coffee(wanted, page, silent):
    assert pilot.Task._unmentioned(wanted, page) == silent


def test_what_the_named_page_does_not_have_is_said_at_once(monkeypatch):
    async def opened(self, argv, app): self.pid = 1; return ""
    monkeypatch.setattr(pilot.Task, "_open", opened)
    w = Window(text=["Green tea 240 rupees", "Masala tea 180 rupees"], title="Tea shop")
    t, model, ev = go("tell me the price of coffee on http://a.org/shop", w, PLAN("Go to http://a.org/shop", "Read the price of coffee"), FACT("Green tea 240 rupees"))
    assert not ev[-1]["ok"] and "says nothing about coffee" in ev[-1]["text"] and len(model.asked) == 2


class Doors(Window):
    """Every button shows something else in the same place."""
    behind = {"What does a return cost?": "Sending a parcel back costs 60 rupees."}

    async def ask(self, op, **kw):
        r = await super().ask(op, **kw)
        if op == "press":
            self.text = [self.behind.get(self.items[kw["num"] - 1]["name"], "Most parcels arrive in 3 days.")]
        return r


def test_an_answer_behind_a_button_with_other_words_is_found():
    w = Doors(("button", "How long does a parcel take?", "press"), ("button", "What does a return cost?", "press"), ("button", "Delete my account", "press"), text=["Questions"])
    t, model, ev = go("tell me what it costs to send a parcel back", w, PLAN("Read the cost to send a parcel back"), FACT("The cost is 5", True), {"open": 2},
                      FACT("Sending a parcel back costs 60 rupees."), FINE, SAID("It costs 60 rupees."))
    assert ev[-1] == {"kind": "end", "ok": True, "text": "It costs 60 rupees."} and [d[1] for d in w.did] == ["What does a return cost?"]
    asked = next(m for m in model.asked if "LINKS AND BUTTONS" in m.messages[0]["content"])
    assert "Delete my account" not in asked.messages[0]["content"]          # looking around never touches that


def test_a_line_planned_before_the_fact_was_known_is_written_with_the_fact(papers):
    t = pilot.Task("look up when the museum opens and add it as a new line to trip.txt in my Documents", None, "m", "j", screen=Window())
    step = "Add the line Museum opens at to Documents/trip.txt"
    assert t._file_step(step)["text"] == "Museum opens at"
    t.notes = ["City museum: Opening hours: 10:30 to 17:45"]
    assert t._file_step(step) is None                                       # the model writes it, with the facts before it
    assert t._file_step("Add the line Museum opens 10:30 to Documents/trip.txt")["text"] == "Museum opens 10:30"
    t.goal = "read the hours, then add the line take a hat to Documents/trip.txt"
    assert t._file_step("Add the line take a hat to Documents/trip.txt")["text"] == "take a hat"


def test_nobody_is_asked_to_approve_a_number_that_was_never_read(papers):
    step = {"thought": "", "action": "change_file", "path": "Documents/trip.txt", "text": "Museum opens at 9", "old": "", "step_complete": True}
    t, model, ev = go("add the opening time of the museum to Documents/trip.txt", Window(), PLAN("Put the opening time of the museum into the file"), step)
    assert not any(e["kind"] == "approve" for e in ev) and not ev[-1]["ok"]
    assert (papers / "Documents/trip.txt").read_text() == "Take water\n"


def test_a_description_is_not_what_goes_into_the_file(papers):
    t = pilot.Task("x", None, "m", "j", screen=Window())
    assert t._file_step("Add the opening time of the museum to Documents/trip.txt") is None
    assert t._file_step("Add price of the tea to Documents/trip.txt") is None
    assert t._file_step("Add the line with the price to Documents/trip.txt") is None
    assert t._file_step("Add milk to Documents/trip.txt")["text"] == "milk"
    assert t._file_step("Add the line the price is fine to Documents/trip.txt")["text"] == "the price is fine"
    assert t._file_step("Add the words 'see you' to trip.txt") == {"action": "change_file", "path": "trip.txt", "text": "see you", "old": ""}    # and it is in Documents


def test_a_file_named_without_its_folder_is_found_when_there_is_only_one(papers):
    assert pilot.files.known("trip.txt") == "~/Documents/trip.txt" and pilot.files.known("nowhere.txt") == "nowhere.txt"
    (papers / "Downloads/trip.txt").write_text("another")
    assert pilot.files.known("trip.txt") == "trip.txt"                      # two of them: nobody guesses


@pytest.mark.parametrize("role,name,opens,ok", [
    ("button", "What does a return cost?", False, True), ("button", "Show more", False, True), ("button", "Shipping", True, True), ("link", "New arrivals", False, True), ("page tab", "Prices", False, True),
    ("button", "Shipping", False, False),                   # nothing says what it does
    ("button", "Add masala tea to cart", False, False), ("link", "Add to basket", False, False), ("button", "Save for later", False, False), ("button", "Show my favourites only", False, False),
    ("button", "Follow", False, False), ("button", "Turn on details", False, False), ("link", "Your cart (2)", False, False), ("button", "Buy now to see more", False, False)])
def test_looking_something_up_presses_nothing_that_does_something(role, name, opens, ok):
    t = pilot.Task("tell me what coffee costs", Script({}), "m", "")
    i = {"id": 1, "role": role, "name": name, "kind": "press", **({"opens": True} if opens else {})}
    t.view = {"ok": True, "items": [i], "text": []}
    assert bool(t._harmless(i)) == ok


def test_for_two_people_goes_into_the_box_named_people():
    w = Window(("radio button", "Evening show", "press"), ("entry", "People", "write"), ("button", "Reserve", "press"))
    parts = {"parts": [{"part": "evening show for 2 people", "proof": "“People” is now “2”", "done": True}]}
    _, _, ev = go("pick the evening show for 2 people here, but do not reserve yet", w, PLAN("Pick the evening show for two people"), PRESS(1), parts, {"answer": "Done."})
    assert sorted(w.did) == [("press", "Evening show", None), ("write", "People", "2")] and ev[-1]["ok"]


def test_a_step_nobody_needs_does_not_spoil_the_rest():
    page = lambda: Window(("radio button", "Evening show", "press"), ("entry", "People", "write"), ("button", "Reserve", "press"))
    def model(done):
        class Reader(Script):
            async def run(self, req):
                self.asked.append(req)
                q = str(req)
                if "RECORD:" in q: yield json.dumps({"parts": [{"part": "2 people", "proof": "“People” is now “2”" if done else "nothing", "done": done}]})
                elif "You plan tasks" in q: yield json.dumps(PLAN("Write 2 in the people field", "Press the button for the group"))
                else: yield json.dumps(PRESS(3))            # the button that was ruled out
        return Reader()
    for done in (True, False):
        w = page(); t = pilot.Task("choose 2 people here, but do not reserve yet", model(done), "m", backend.activity.new_job("t", "x"), screen=w)

        async def all_():
            return [e async for e in t.run()]
        end = asyncio.run(all_())[-1]
        assert w.did == [("write", "People", "2")] and end["ok"] == done


def test_telling_is_not_missing_when_it_was_read():
    t = pilot.Task("tell me what it costs to send a parcel back", Script({}), "m", "")
    t.notes = ["Parcel help: Sending a parcel back costs 60 rupees."]
    assert t._known("tell me what it costs to send a parcel back") and not t._known("send the parcel back") and not t._known("tell me the price of coffee")


def test_what_belongs_in_a_file_is_not_done_before_it_is_there(papers):
    t = pilot.Task("look up when the museum opens and add it as a new line to trip.txt in my Documents", Script({}), "m", "")
    t.log, t.notes = ["read the answer: “10:30”"], ["Museum: Opening hours: 10:30 to 17:45"]
    assert "trip.txt" in t._surely_missing()
    t.wrote = True
    assert not t._surely_missing()
    kinds = json.dumps(pilot.step_schema({"ok": True, "items": [{"id": 1, "kind": "press", "role": "link", "name": "City museum"}]}, of_files=True))
    assert '"press"' not in kinds and "change_file" in kinds and '"skip"' not in kinds


def test_a_guessed_file_name_is_looked_for_by_its_words(papers):
    t = pilot.Task("which text file in my Documents mentions a passport?", Script({}), "m", "")
    assert t._file_step("Read the file Documents/passport.txt") == {"action": "find_files", "path": "Documents", "text": "passport"}
    t.goal = "read passport.txt in my Documents"
    assert t._file_step("Read the file Documents/passport.txt")["action"] == "read_file" and t.nowhere == "passport.txt"      # the user named it: it isn't there, and that is said


# ── the fourth set of exam tasks showed these ───────────────────────────────
def test_a_page_that_happens_to_be_open_is_not_touched(papers):
    (papers / "Downloads/report.pdf").write_text("pages")
    page = lambda: Window(("switch", "Public profile", "press"), ("button", "Save", "press"), title="Account settings")
    for goal, mine in (("copy report.pdf from Downloads into my Documents", False), ("what is the capital of Peru?", False), ("find out on city.org/museum when it opens", False),
                       ("make my profile public", True), ("press Save", True), ("what does this page say?", True)):
        w = page(); t = pilot.Task(goal, Script({}), "m", "", screen=w)
        v = asyncio.run(t._look())
        assert bool(v["items"]) == mine, goal
        assert v["text"] == ["Hello"]                                               # it may be read, that harms nobody
    # and the file is copied without asking the model, whatever is in front
    w = page()
    _, model, ev = go("copy report.pdf from Downloads into my Documents and name the copy march.pdf", w, PLAN("Copy report.pdf to march.pdf in Documents"), {"parts": [{"part": "copy", "proof": "copied", "done": True}]})
    assert ev[-1]["ok"] and (papers / "Documents/march.pdf").read_text() == "pages" and not w.did and len(model.asked) == 2


def test_the_window_that_was_meant_stays_the_one():
    w = Window(("link", "Book one", "press"), title="Books")
    t = pilot.Task("compare the books", Script({}), "m", "", screen=w)
    assert asyncio.run(t._look())["items"]
    w.items = [{"id": 1, "role": "button", "name": "Reviews", "kind": "press"}]
    assert asyncio.run(t._look())["items"]                                          # its next page, with other words


def test_a_change_that_changes_nothing_is_no_change(papers):
    (papers / "Documents/shopping.txt").write_text("bread\nmilk\nrice\n")
    from core import files
    assert files.change("Documents/shopping.txt", "milk", "milk")[0] is False and files.change("Documents/shopping.txt", "  ")[0] is False
    t = pilot.Task("in shopping.txt in my Documents, change milk to oat milk", Script({}), "m", "")
    t.steps, t.at = ["Read the file Documents/shopping.txt", "Change milk to oat milk"], 1
    assert t._file_step(t.steps[1]) == {"action": "change_file", "path": "Documents/shopping.txt", "text": "oat milk", "old": "milk"}


def test_the_boxes_of_a_page_get_the_words_of_the_goal():
    class Trains(Window):
        async def ask(self, op, **kw):
            out = await super().ask(op, **kw)
            if op == "press" and self.items[0]["value"] and self.items[1]["value"]:
                self.text.append("First train 06:15")
            return out
    w = Trains(("entry", "From", "write"), ("entry", "To", "write"), ("button", "Show trains", "press"), text=("Trains",), title="Trains")

    class Reader(Script):
        async def run(self, req):
            self.asked.append(req); q = str(req)
            if "You plan tasks" in q: yield json.dumps(PLAN("Read when the first train leaves"))
            elif "EMPTY BOXES" in q: yield json.dumps({"1": "Pune", "2": "Goa"})
            elif "LINKS AND BUTTONS" in q: yield json.dumps({"open": 3})
            elif "You read a page" in q: yield json.dumps({"quote": "First train 06:15", "found": True} if "First train 06:15" in w.text else {"quote": "Trains", "found": False})
            elif "RECORD:" in q: yield json.dumps({"parts": [{"part": "when", "proof": "First train 06:15", "done": True}]})
            else: yield json.dumps({"answer": "It leaves at 06:15."})
    t = pilot.Task("look here for trains from Pune to Goa and tell me when the first one leaves", Reader(), "m", backend.activity.new_job("t", "x"), screen=w)

    async def all_():
        return [e async for e in t.run()]
    end = asyncio.run(all_())[-1]
    assert w.did[:3] == [("write", "From", "Pune"), ("write", "To", "Goa"), ("press", "Show trains", None)] and end["ok"] and "06:15" in end["text"]


def test_nothing_the_user_did_not_say_goes_into_a_box():
    w = Window(("entry", "Name", "write"), ("entry", "City", "write"))
    t = pilot.Task("tell me here which trains go to Goa", Script({"1": "John Smith", "2": "Goa"}), "m", "", screen=w)
    t.steps, t.looked = ["Read the trains"], True
    t.view = asyncio.run(t._look())
    s = asyncio.run(t._fill())
    assert (s["id"], s["text"]) == (2, "Goa") and not t.fills


def test_walnuts_answer_the_question_about_nuts():
    goal = "is the banana cake on http://x.test/cake safe for someone who can't eat nuts?"
    says = lambda q: pilot.Task._says(q, "Read the ingredients", "Banana cake", goal)
    assert says("Allergy note: contains walnuts, egg and wheat.") and not says("Banana cake") and not says("Bakes for 50 minutes at 180 degrees.")


def test_a_page_named_like_a_file_is_opened_and_asked_the_question():
    goal = "what does monsoon mean according to the dictionary on http://127.0.0.1:8797/dictionary?"
    steps = pilot._open_first(pilot._with_addresses(["Read the file http://127.0.0.1:8797/dictionary"], goal), goal)
    assert steps == ["Go to http://127.0.0.1:8797/dictionary", "Read what does monsoon mean"]


def test_a_try_that_failed_was_not_asked_for():
    t = pilot.Task("copy a.pdf here", Script({"parts": [{"part": "copy a.pdf", "proof": "copied", "done": True}, {"part": "save ~/Documents/march.pdf", "proof": "did not work", "done": False}]}), "m", "")
    t.log = ["save ~/Documents/march.pdf: did not work, only .txt, .md or .csv files", "copy Downloads/a.pdf to Documents/march.pdf: copied a.pdf"]
    assert asyncio.run(t._missing()) == ""


def test_adding_up_adds_nothing_to_the_file(papers):
    t = pilot.Task("add up the amount column of bills.csv in my Documents", Script({}), "m", "")
    t.log, t.notes = ["read Documents/bills.csv: ~/Documents/bills.csv says: power,1250"], ["power,1250"]
    assert t._surely_missing() == "" and not pilot._FILE_WORK.match("Add up the amounts in bills.csv")
    t.goal = "look up when the museum on x.org opens and add it as a new line to trip.txt in my Documents"
    t.adapter = Script(PLAN("Read the opening hours", "Add the line “opens at 10:30”"))
    asyncio.run(anext(t._plan()))
    assert t.steps[-1] == "Add the line “opens at 10:30” to trip.txt"


# ── the fifth set showed these: nine new kinds of task, three right, seven wrongly called done ──
def reader(w, plan, pages, parts=None, answer="Done.", controls=None):
    """A model that reads what is really there: pages maps a line to the quote it gives when that line is on the page."""
    class Reader(Script):
        async def run(self, req):
            self.asked.append(req); q = str(req.messages) + str(req.system)
            if "CONTROLS:" in q: yield json.dumps(controls or {})
            elif "You plan tasks" in q: yield json.dumps(plan)
            elif "EMPTY BOXES" in q: yield json.dumps({str(i["id"]): "40" for i in w.items if i["kind"] == "write"})
            elif "LINKS AND BUTTONS" in q: yield json.dumps({"open": next(i["id"] for i in w.items if i["kind"] == "press")})
            elif "You read a page" in q:
                hit = next((x for k, x in pages if any(k in t for t in w.text) or any(k in i.get("value", "") for i in w.items)), "")
                yield json.dumps({"quote": hit or w.title, "found": bool(hit)})
            elif "RECORD:" in q: yield json.dumps({"parts": parts or [{"part": "it", "proof": "it was read", "done": True}]})
            else: yield json.dumps({"answer": answer})
    return Reader()


def run(goal, w, model):
    t = pilot.Task(goal, model, "m", backend.activity.new_job("t", "x"), screen=w)

    async def all_():
        return [e async for e in t.run()]
    return t, asyncio.run(all_())[-1]


def test_what_it_typed_itself_is_no_answer():
    class Changer(Window):
        async def ask(self, op, **kw):
            out = await super().ask(op, **kw)
            if op == "press": self.text.append("40 dollars are 3380 rupees")
            return out
    w = Changer(("entry", "Amount in dollars", "write"), ("button", "Convert", "press"), text=("Money changer",), title="Money changer")
    t, end = run("how many rupees are 40 dollars on this page?", w, reader(w, PLAN("Count how many rupees are 40 dollars"), [("3380", "40 dollars are 3380 rupees"), ("40", "Amount in dollars: 40")], answer="40 dollars are 3380 rupees."))
    assert end["ok"] and "3380" in end["text"] and w.did[-1] == ("press", "Convert", None)


def test_a_headline_is_the_way_to_the_answer():
    class News(Window):
        async def ask(self, op, **kw):
            out = await super().ask(op, **kw)
            if op == "press": self.text, self.items, self.title = ["School wins chess cup", "Rohan Gupta won the last game in 31 moves."], [], "Chess cup"
            return out
    w = News(("link", "New bridge opens", "press"), ("link", "School wins chess cup", "press"), text=("New bridge opens", "School wins chess cup"), title="Village news")
    pages = [("Rohan", "Rohan Gupta won the last game in 31 moves."), ("chess", "School wins chess cup")]
    t, end = run("who won the last chess game according to this page?", w, reader(w, PLAN("Read who won the last chess game"), pages, answer="Rohan Gupta won."))
    assert end["ok"] and w.did == [("press", "School wins chess cup", None)] and any("Rohan" in n for n in t.notes)
    # but a question about the headlines is answered by a headline
    w = News(("link", "School wins chess cup", "press"), text=("School wins chess cup",), title="Village news")
    t, end = run("which headline on this page is about chess?", w, reader(w, PLAN("Read the headline about chess"), pages, answer="School wins chess cup"))
    assert end["ok"] and not w.did


def test_half_a_table_row_is_not_enough():
    rows = ["Name: Nova 5 · Battery: 5200 mAh · Weight: 198 g", "Name: Pixel Berry · Battery: 4600 mAh · Weight: 171 g"]
    assert pilot.Task._whole_row("171 g", rows) == rows[1] and pilot.Task._whole_row("mAh", rows) == "mAh" and pilot.Task._whole_row(rows[0], rows) == rows[0]
    assert pilot._LOWEST.search("which of the two is lighter?") and pilot._MATHS.search("which one is heavier?") and pilot._HIGHEST.search("which is taller?")


def test_a_file_nobody_has_is_said_and_not_read_from_the_screen(papers):
    w = Window(text=("2 files: 2 bytes",), title="Downloads")
    t, end = run("what does my file holiday.txt say?", w, reader(w, PLAN("Read the file holiday.txt"), [("files", "2 files: 2 bytes")]))
    assert not end["ok"] and "no file called holiday.txt" in end["text"]
    (papers / "Documents/Trips").mkdir()
    (papers / "Documents/Trips/holiday.txt").write_text("Leave on Friday\n")          # it lies deeper: found
    t, end = run("what does my file holiday.txt say?", w, reader(w, PLAN("Read the file holiday.txt"), [], answer="Leave on Friday"))
    assert end["ok"] and any("Leave on Friday" in n for n in t.notes)


def test_a_line_is_taken_out_of_the_right_file(papers):
    todo = papers / "Documents/todo.txt"
    todo.write_text("buy paint\ndentist at 4\ncall Ravi\n")
    goal = "remove the line about the dentist from todo.txt in my Documents"
    # the plan speaks of a file from its examples: the user's file is meant
    model = Script(PLAN("Read the file Documents/todo.txt", "Remove the line about dentist from Documents/plan.txt"), {"parts": [{"part": "remove", "proof": "gone", "done": True}]}, {"answer": "The dentist line is gone."})
    task, _, ev = go(goal, Window(), *model.answers)
    assert ev[-1]["kind"] == "approve" and ev[-1]["cmd"] == "remove “dentist at 4” from ~/Documents/todo.txt" and "dentist" in todo.read_text()
    pilot.claim(ev[-1]["token"])

    async def rest():
        return [e async for e in task.run()]
    assert asyncio.run(rest())[-1]["ok"] and todo.read_text() == "buy paint\ncall Ravi\n"
    # and while it is still in there, nobody says it is done
    todo.write_text("dentist at 4\n")
    t = pilot.Task(goal, Script({}), "m", ""); t.log = ["save ~/Documents/plan.txt: saved"]
    assert "remove the line about dentist" in t._surely_missing()


def test_a_note_with_three_things_has_all_three(papers):
    goal = "save a note called shopping in my Documents with bread, eggs and soap, one per line"
    t = pilot.Task(goal, Script({}), "m", "")
    t.steps = ["Add the line bread to Documents/shopping.txt"]
    assert t._file_step(t.steps[0]) == {"action": "save_file", "path": "Documents/shopping.txt", "text": "bread"}
    assert t.save("Documents/shopping.txt", "bread")[0] and "eggs" in t._surely_missing()
    assert t._file_step("Add the line eggs to Documents/shopping.txt")["action"] == "save_file"
    for x in ("eggs", "soap"): t.save("Documents/shopping.txt", x)
    assert (papers / "Documents/shopping.txt").read_text() == "bread\neggs\nsoap\n" and t._surely_missing() == ""
    t.steps, t.made = ["Save Documents/list.txt with the text: bread, eggs and soap, one per line"], set()
    assert t._plain_step()["text"] == "bread\neggs\nsoap"


def test_what_a_page_offers_is_set_in_one_go_and_only_what_was_said():
    w = Window(("entry", "Time", "write"), ("entry", "Label", "write"), ("button", "Delete alarm", "press"), title="Alarm")
    w.items[0]["value"] = "07:00"
    model = reader(w, PLAN("Find the line with Alarm", "Change 06:30 to 06:30 in that line"), [], controls={"1": "06:30", "2": "Morning"})
    t, end = run("set the time of the alarm here to 06:30", w, model)
    assert end["ok"] and w.did == [("write", "Time", "06:30")]                            # nobody said Morning, and nothing is deleted


def test_nothing_is_deleted_that_nobody_spoke_of():
    w = Window(("button", "Delete alarm", "press"), title="Alarm")
    _, _, ev = go("press the button here for the time", w, PLAN("Press the button for the time"), PRESS(1))
    assert not w.did and all(e["kind"] != "approve" for e in ev)                         # the user isn't even bothered with it


def test_adding_two_prices_is_no_step():
    assert pilot._TELLS.match("Add the two prices") and pilot._TELLS.match("Add both amounts together") and not pilot._TELLS.match("Add the line bread to list.txt")
    assert not pilot._TELLS.match("Add green tea to the cart")


@pytest.mark.parametrize("goal,only", [("on x.org/alarm make the alarm repeat on weekdays", True), ("open x.org/settings and turn on dark mode, leave everything else as it is", True),
    ("set the time of the alarm on x.org to 06:30", True), ("what does the lamp on x.org cost?", False), ("change milk to oat milk in list.txt", False), ("turn on the lamp and tell me what it costs", False),
    ("save the address of the library on x.org in library.txt", False), ("check when the museum opens", False)])
def test_which_goals_only_set_something(goal, only):
    assert pilot.Task(goal, Script({}), "m", "")._only_sets() == only


# ── the sixth set: counting, taking away, “the second step”, and a button nobody asked for ──
DISHES = ("Today's dishes", "Paneer tikka (vegetarian) 180 rupees", "Fish curry 220 rupees", "Dal makhani (vegetarian) 150 rupees", "Chicken biryani 240 rupees", "Aloo gobi (vegetarian) 120 rupees")


def counter(w, plan, yes, stated=0, answer="There are {n}."):
    class Counter(Script):
        async def run(self, req):
            self.asked.append(req); q = str(req.messages) + str(req.system)
            if "You plan tasks" in q: yield json.dumps(plan)
            elif "one line that itself states" in q: yield json.dumps({"line": stated})
            elif "For every line: is it one" in q:
                rows = re.findall(r"\\n\[(\d+)\] (.*?)(?=\\n\[|'|\")", str(req.messages))
                yield json.dumps({k: "yes" if any(y in x for y in yes) else "no" for k, x in rows})
            elif "RECORD:" in q: yield json.dumps({"parts": [{"part": "it", "proof": "it was read", "done": True}]})
            else: yield json.dumps({"answer": answer, "quote": w.title, "found": True, "kind": "none", "values": []})
    return Counter()


def test_the_code_counts_what_the_model_points_at():
    w = Window(text=DISHES, title="Today's dishes")
    t, end = run("how many vegetarian dishes are on the list here?", w, counter(w, PLAN("Read the list of dishes", "Count how many are vegetarian"), ("vegetarian",), answer="There are 3 vegetarian dishes."))
    assert end["ok"] and "3" in end["text"] and any(n.startswith("Worked out: there are 3 (vegetarian dishes)") for n in t.notes)


def test_a_line_that_says_how_many_is_not_counted_as_one():
    w = Window(text=("Town hall", "The big hall holds 300 guests.", "Tea is served."), title="Town hall")
    t, end = run("how many people can the big hall take?", w, counter(w, PLAN("Read how many people the big hall takes"), ("guests",), stated=1, answer="300 guests."))
    assert end["ok"] and "300" in end["text"] and not any("there is 1" in n for n in t.notes)
    w = Window(text=("Town library", "Our reading room has 80 seats."), title="Town library")
    t, end = run("how many seats does the reading room have?", w, counter(w, PLAN("Read the number of seats"), (), answer="It has 80 seats."))
    assert end["ok"] and any("80 seats" in n for n in t.notes)


@pytest.mark.parametrize("goal,what", [("how many vegetarian dishes are on the list on x.org/dishes?", "vegetarian dishes"), ("how many files are in my Downloads?", ""), ("how many pictures are in my Pictures?", ""),
    ("how much more does the large pizza cost than the small one?", ""), ("how many more seats does the hall have than the room?", ""), ("tell me how many names are in guests.txt", "names"), ("how many red cars are listed here?", "red cars")])
def test_what_has_to_be_counted(goal, what):
    assert pilot.Task(goal, Script({}), "m", "")._counts() == what


def test_how_much_more_is_a_difference():
    assert pilot._TELLS.match("Subtract the two prices") and pilot._TELLS.match("Find the difference between the two") and not pilot._TELLS.match("Find the price of the small one")
    t = pilot.Task("how much more does the large pizza cost than the small one?", Script({"kind": "sum", "values": [{"name": "Large pizza", "number": "410"}, {"name": "Small pizza", "number": "240"}]}), "m", "")
    t.notes = ["Pizza: Large pizza: 410 rupees", "Pizza: Small pizza: 240 rupees"]
    asyncio.run(t._work_out())
    assert t.notes[-1] == "Worked out: the difference between Large pizza and Small pizza is 170"
    t = pilot.Task("how much cheaper is the small one than the large one?", Script({"kind": "lowest", "values": [{"name": "Large", "number": "410"}, {"name": "Small", "number": "240"}]}), "m", "")
    t.notes = ["Large 410", "Small 240"]
    asyncio.run(t._work_out())
    assert t.notes[-1].endswith("is 170")


def test_the_second_step_is_the_line_that_begins_with_two():
    rows = ("Plain rice", "For four people.", "1. Wash it twice.", "2. Soak it for 30 minutes.", "3. Cook it in two cups of water.")
    w = Window(text=rows, title="Plain rice")
    assert pilot.Task("what is step 2 on http://x.org/recipe?", None, "m", "")._called() == "http://x.org/recipe?"      # so “recipe” is no news to it
    w.text = [*w.text, "One recipe a day."]
    t, end = run("what is the second step of the recipe here?", w, counter(w, PLAN("Read the second step of the recipe"), (), answer="Soak it for 30 minutes."))
    assert end["ok"] and any("Soak it for 30 minutes" in n for n in t.notes)


def test_a_question_never_ends_in_an_order():
    w = Window(("button", "Order", "press"), text=("Large pizza: 410 rupees",), title="Pizza")
    _, _, ev = go("how much does the large pizza cost here?", w, PLAN("Look for the button with the price"), {"found": False, "quote": ""}, PRESS(1))
    assert not w.did and all(e["kind"] != "approve" for e in ev)


def test_all_the_pictures_are_not_only_the_jpgs(papers):
    from core import files
    (papers / "Pictures").mkdir(exist_ok=True)
    down = papers / "Downloads"
    for f in down.iterdir(): f.is_file() and f.unlink()
    for n in ("a.jpg", "b.PNG", "list.txt"): (down / n).write_text(n)
    goal = "put all the pictures from my Downloads into my Pictures folder"
    t = pilot.Task(goal, Script({}), "m", "")
    # the plan speaks of *.jpg, and of a folder from its examples
    s = t._file_step("Move Downloads/*.jpg to Pictures/Trip")
    assert s["action"] == "move_files" and s["to"] == "Pictures" and [p.name for p in files.match(s["path"])[0]] == ["a.jpg", "b.PNG"]
    assert t._file_step("Move all pictures from Downloads to Pictures") == s
    assert t.say(s) == "move the pictures from Downloads to Pictures"
    # one that stays behind is noticed
    t.log = ["move Downloads/*.jpg to Pictures: moved a.jpg"]
    (down / "a.jpg").unlink()
    assert "b.PNG" in t._surely_missing()
    (down / "b.PNG").unlink()
    assert t._surely_missing() == ""
    # said with its ending, only those are meant
    t = pilot.Task("move the jpg files from Downloads to Pictures", Script({}), "m", "")
    (down / "a.jpg").write_text("a")
    assert t._file_step("Move Downloads/*.jpg to Pictures")["path"] == "Downloads/*.jpg"


def test_a_new_price_goes_into_its_line(papers):
    f = papers / "Documents/prices.txt"
    f.write_text("tea 20\ncoffee 40\n")
    goal = "in prices.txt in my Documents the tea costs 25 now, please change it"
    t = pilot.Task(goal, Script({}), "m", "")
    assert not t._only_sets()                                                               # a file, not a page
    t.steps = ["Read the file Documents/prices.txt", "Change the line that says tea to 25"]; t.at = 1
    s = t._new_number(t._file_step(t.steps[1]))
    assert (s["old"], s["text"]) == ("tea 20", "tea 25")
    for old, new, want in (("tea", "tea 25", "tea 25"), ("tea 20", "25", "tea 25"), ("20", "25", "25"), ("tea 20", "green tea 25", "green tea 25")):
        assert t._new_number({"action": "change_file", "path": "Documents/prices.txt", "old": old, "text": new})["text"] == want
    # a line put at the end changes nothing, and nobody calls it done
    f.write_text("tea 20\ncoffee 40\ntea\n"); t.wrote = True; t.log = ["change ~/Documents/prices.txt: added"]
    assert "25" in t._surely_missing()
    f.write_text("tea 25\ncoffee 40\n")
    assert t._surely_missing() == ""


def test_nothing_is_added_when_something_is_to_be_changed(papers):
    f = papers / "Documents/prices.txt"
    f.write_text("tea 20\n")
    _, _, ev = go("the tea in Documents/prices.txt is wrong, please correct it to 25", Window(), PLAN("Correct the tea in the file"), {"action": "change_file", "path": "Documents/prices.txt", "text": "tea", "old": ""})
    assert f.read_text() == "tea 20\n" and all("add “tea”" not in e.get("cmd", "") for e in ev)


def test_a_choice_that_did_not_work_is_not_crossed_off():
    class Stubborn(Window):
        async def ask(self, op, **kw):
            if op == "choose": return {"ok": False, "error": "it still says Never"}
            return await super().ask(op, **kw)
    w = Stubborn(title="Alarm")
    w.items = [{"id": 1, "role": "combo box", "name": "Repeat", "kind": "choose", "value": "Never", "options": ["Never", "Every day", "Weekdays"]}]
    t, end = run("make the alarm here repeat on weekdays", w, reader(w, PLAN("Make the alarm repeat on weekdays"), [], controls={"1": "Weekdays"}, parts=[{"part": "repeat", "proof": "Weekdays", "done": True}]))
    assert not end["ok"]


def test_what_may_go_into_a_box_is_said_by_the_user():
    got = pilot._phrases("what does monsoon mean according to the dictionary on http://127.0.0.1:8797/dictionary?")
    assert "monsoon" in got and "dictionary" in got and "Word" not in got and not any("127" in x or x.startswith("the ") for x in got)
    assert "mehul@example.com" in pilot._phrases("sign up on x.org/letter with mehul@example.com") and "New Delhi" in pilot._phrases("trains from Jammu to New Delhi on x.org")
    assert len(pilot._phrases("word " * 400)) <= 150


def test_walnuts_are_nuts_and_minutes_are_not():
    assert pilot.Task._unmentioned("Check for nuts", "Allergy note: contains walnuts, egg and wheat.") == ""
    assert pilot.Task._unmentioned("Check for nuts", "Bakes for 50 minutes at 180 degrees.") == "nuts"


def test_closed_is_an_answer_to_opening_hours():
    rows = ("Swimming pool", "Day: Saturday · Hours: 08:00 to 18:00", "Day: Sunday · Hours: closed")
    w = Window(text=rows, title="Swimming pool")
    t, end = run("is the pool open on Sunday according to this page?", w, reader(w, PLAN("Read the opening hours", "Check if Sunday is in the opening hours"), [("Sunday", "Day: Sunday · Hours: closed")], answer="It is closed on Sunday.",
                                                                                   parts=[{"part": "Day: Sunday · Hours: closed", "proof": "did not work", "done": False}]))
    assert end["ok"] and "closed" in end["text"] and not any("did not work" in x for x in t.log)


class Letter(Window):
    """Says “please” when its button is pressed too early."""
    async def ask(self, op, **kw):
        out = await super().ask(op, **kw)
        if op == "press": self.text = [*self.text, "Thank you" if self.items[0]["value"] else "Please write your address"]
        return out


def test_the_box_is_filled_in_before_the_button_is_pressed():
    w = Letter(("entry", "Your e-mail address", "write"), ("button", "Sign up", "press"), title="Garden letter")
    t = pilot.Task("sign up for the letter here with mehul@example.com", Script(PLAN("Click the Sign up button", "Enter mehul@example.com in the address field", "Press Sign up"), {}, {"parts": [{"part": "sign up", "proof": "Thank you", "done": True}]}), "m", "", screen=w)
    ev = asyncio.run(_all(t))
    assert w.did == [("write", "Your e-mail address", "mehul@example.com")] and ev[-1]["kind"] == "approve"


async def _all(t):
    return [e async for e in t.run()]


def test_a_button_that_wanted_something_first_is_not_done():
    w = Letter(("entry", "Your e-mail address", "write"), ("button", "Join", "press"), title="Garden letter")
    t = pilot.Task("join the letter here with mehul@example.com", Script({}), "m", "", screen=w)
    t.steps, t.log = ["Press Join"], []
    t.view = asyncio.run(t._look())
    asyncio.run(t._do({"action": "press", "id": 2, "part": True, "step_complete": False}))
    assert t.unmet and "once more" in t._surely_missing()                                  # never called done like this
    asyncio.run(t._do({"action": "write", "id": 1, "text": "mehul@example.com", "part": True}))
    assert ("press", "button", "Join", None) not in t.did                                   # now it may be pressed again
    asyncio.run(t._do({"action": "press", "id": 2, "part": True, "step_complete": False}))
    assert not t.unmet and t._surely_missing() == ""


@pytest.mark.parametrize("said,wants", [("Please write your address", True), ("Please fill in both places", True), ("Enter an amount first", True), ("This field is required", True), ("Your name can't be empty", True),
    ("Jammu to Delhi: first train 06:15, second train 09:40", False), ("Thank you, you are on the list", False), ("Please wait", False), ("Please check your inbox", False), ("First prize: a bicycle", False)])
def test_when_a_page_asks_for_something_first(said, wants):
    assert bool(pilot._WANTS_FIRST.search(said)) == wants


def test_a_folder_in_the_folder_that_was_just_opened(tmp_path):
    (tmp_path / "Documents/Trips").mkdir(parents=True)
    t = pilot.Task("open my Documents folder and then open the folder Trips in it", None, "m", "j", screen=Window())
    t.steps, t.log = ["Open the folder Trips in it"], ["open Documents: now in thunar: Documents - Thunar"]
    assert t._plain_step() == {"action": "open_path", "path": "Documents/Trips"}
    t.log.append("press “Open Parent”: the title is now “home - Thunar”")
    assert "Trips" in t._surely_missing()                                                    # going up is not going in
    t.log.append("open Documents/Trips: now in thunar: Trips - Thunar")
    assert t._surely_missing() == ""


def test_what_a_word_means_is_no_sum():
    assert not pilot._MATHS.search("what does monsoon mean according to this dictionary?") and pilot._MATHS.search("tell me the mean of these numbers")


def test_the_fact_goes_into_the_file_and_not_its_name(home):
    t = pilot.Task("save the price of masala tea and the opening hours together in Documents/plan.txt", None, "m", "", screen=Window())
    t.notes = ["Tea shop: Masala tea 180 rupees.", "Museum: Opening hours: 10:30 to 17:45"]
    ok, why = t.save("Documents/plan.txt", "price of masala tea, opening hours")
    assert not ok and "180" in why and not (home / "Documents/plan.txt").exists()
    assert t.save("Documents/plan.txt", "Masala tea 180 rupees\nOpen 10:30 to 17:45")[0]


def test_a_word_it_typed_into_a_box_is_not_on_the_page():
    w = Window(("entry", "Your name", "write"), text=("Tea shop", "Green tea 240 rupees.", "Your name coffee"), title="Tea shop")
    t = pilot.Task("tell me the price of coffee on this page", Script({}), "m", "", screen=w)
    t.steps, t.view, t.typed = ["Read the price of coffee"], asyncio.run(t._look()), {"Your name": "coffee"}
    ok, why = asyncio.run(t.act({"action": "read", "text": "Your name coffee"}))
    assert not ok and "coffee" in why and not t.notes


def test_a_number_on_the_open_page_was_read(home):
    w = Window(("entry", "Search", "write"), text=("Town library", "Address: 12 Lake Road, Nainital"), title="Town library")
    t = pilot.Task("save the address of the library on this page in library.txt in my Documents", None, "m", "", screen=w)
    t.view = asyncio.run(t._look())
    assert t._made_up("14 Lake Road") == "14" and t.save("Documents/library.txt", "Address: 12 Lake Road, Nainital")[0]


def test_what_the_user_said_meanwhile_stays_apart_from_what_the_page_said():
    w = Window(("entry", "Amount", "write"), ("button", "Convert", "press"), title="Money")
    t = pilot.Task("convert 40 on this page", Script({}), "m", "", screen=w)
    t.steps, t.view = ["Convert 40"], asyncio.run(t._look())
    asyncio.run(t._do({"action": "write", "id": 1, "text": "40", "part": True}))
    asyncio.run(t._do({"action": "press", "id": 2, "part": True}))
    assert t.told == [] and isinstance(t.replied, str)
