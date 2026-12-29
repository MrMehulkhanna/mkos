"""The day planner: sentences into time slots, repairs, food, and what is not its business."""
import asyncio, datetime as dt, json, pathlib

import pytest
from fastapi.testclient import TestClient

from app import app
from core import auth, plan
from core.voice import live

NOW = dt.datetime(2026, 12, 28, 8, 0)               # a Monday
DAY, NEXT = "2026-12-28", "2026-12-29"


def put(text, now=NOW): return plan.add(plan.read(text, now), now)
def slots(now=NOW, day=DAY): return {i["title"]: i["start"] for i in plan.items(day, now)}
def say(text, now=NOW):
    u = plan.understand(text, now)
    assert u, text
    return plan.act(u, now, plan.read(u["text"], now, u["day"]) if u["do"] == "plan" else None)


def test_one_sentence_becomes_a_timetable():
    put("study physics 2 hours, gym at 6pm, call mom, important: finish the lab report")
    s = slots()
    assert s["Gym"] == 18 * 60 and s["Finish the lab report"] < s["Study physics"] and s["Call mom"] is not None
    its = sorted(plan.items(DAY, NOW), key=lambda i: i["start"])
    assert all(a["start"] + a["mins"] <= b["start"] for a, b in zip(its, its[1:])) and its[0]["start"] > 8 * 60


def test_spoken_sentences():
    got = plan.read("Study physics for two hours. Go to the gym at six in the evening. Call my mother and finish the lab report. It is important.", NOW)
    assert [g["title"] for g in got] == ["Study physics", "Go to the gym", "Call my mother", "Finish the lab report"]
    assert got[0]["mins"] == 120 and got[1]["start"] == 18 * 60 and got[3]["priority"] == plan.TOP and got[2]["priority"] == plan.NORMAL


@pytest.mark.parametrize("text,start,mins", [("class from 11 to 1", 660, 120), ("gym at 7", 19 * 60, 60), ("wake up at seven", None, None), ("meeting 14:30", 870, 30), ("lunch at noon", 720, 45), ("read for half an hour at 9 pm", 21 * 60, 30)])
def test_times(text, start, mins):
    g = plan.read(text, dt.datetime(2026, 12, 28, 10, 0) if start is not None else NOW)[0]
    if start is None: assert g["start"] == 7 * 60
    else: assert (g["start"], g["mins"]) == (start, mins)


def test_days_and_habits():
    assert plan.read("dentist tomorrow at 4 pm", NOW)[0]["day"] == NEXT
    put("evening walk every day")
    assert "Walk" in slots() and "Walk" in slots(day=NEXT)
    i = plan.items(NEXT, NOW)[0]
    plan.change(i["id"], NOW, daily=False)
    assert "Walk" not in slots(day="2026-12-30") and "Walk" in slots()


def test_said_twice_is_one_task():
    put("gym at 6pm"); put("go to the gym at 7pm")
    assert slots() == {"Gym": 19 * 60}


def test_if_time_comes_last():
    put("watch a movie if I have time, write essay, laundry")
    s = slots()
    assert s["Watch a movie"] == max(s.values())


def test_a_broken_day_is_mended():
    put("important: write essay, laundry, call mom, dinner at 8 pm")
    late = dt.datetime(2026, 12, 28, 15, 0)
    r = plan.mend(late)
    s = slots(late)
    assert s["Dinner"] == 20 * 60 and all(v > 15 * 60 for v in s.values()) and len(r["moved"]) == 3 and s["Write essay"] == min(s.values())
    plan.mend(late, 30)
    assert slots(late)["Dinner"] == 20 * 60 + 30


def test_unfinished_comes_along():
    put("write essay, evening walk every day")
    morning = NOW + dt.timedelta(1)
    assert [i["title"] for i in plan.open_before(NEXT)] == ["Write essay"]
    assert plan.carry(NEXT, morning) == 1 and "Write essay" in slots(morning, NEXT) and not plan.open_before(NEXT)


def test_talking_about_the_day():
    put("lab report, gym at 6pm")
    assert "Lab report" in say("i finished the lab report") and plan.view(DAY, NOW)["items"][0]["done_at"]
    say("move gym to 7pm"); assert slots()["Gym"] == 19 * 60
    say("make gym top priority"); assert next(i for i in plan.items(DAY, NOW) if i["title"] == "Gym")["priority"] == plan.TOP
    assert "Gym" in say("what's next")
    say("cancel gym"); assert "Gym" not in slots()


def test_removed_can_come_back():
    id = put("gym at 6pm")[0]
    plan.change(id, NOW, gone=True); assert not slots()
    plan.change(id, NOW, gone=False); assert slots() == {"Gym": 18 * 60}


@pytest.mark.parametrize("text", ["what is a good study plan", "open firefox", "plan a trip to Goa in five days", "move the window to the left", "how much protein is in a protein molecule", "write a poem about today", "add 5 and 7",
    "remove the background from photo.png", "how does a calendar work", "make a video of a cat", "stop the music", "what is the capital of France", "is the report done?", "make an image of my day at the beach", "add notes.txt to the archive", "delete old downloads"])
def test_not_its_business(text):
    put("gym at 6pm, lab report")
    assert plan.understand(text, NOW) is None


# ── food ──
def test_food_table_is_sane():
    names = []
    for f in plan.foods():
        names += [f["name"], *f["aka"]]
        assert 0 <= f["protein"] <= 40 and 0 <= f["fibre"] <= 15 and 0 <= f["kcal"] <= 900 and f["one"] > 0, f
        assert 4 * f["protein"] <= f["kcal"] * 1.25 + 2, f            # protein alone cannot hold more energy than the food
    assert len(names) == len(set(names)) and len(plan.foods()) > 80


def test_what_was_eaten():
    r = say("i ate 2 rotis and dal and a zorbacake")
    f = plan.eaten(DAY)
    assert [x["name"] for x in f["list"]] == ["roti", "dal"] and "zorbacake" in r and 18 < f["protein"] < 24 and f["fibre"] > 15
    assert "protein" in say("how much protein today")
    say("my protein shake has 24 g protein, 2 g fibre"); say("i drank a protein shake")
    assert abs(plan.eaten(DAY)["protein"] - f["protein"] - 24) < .1


@pytest.mark.parametrize("text,name,low,high", [("200 g paneer", "paneer", 31, 32), ("3 eggs", "egg", 18, 19), ("half a cup of milk", "milk", 3.9, 4.1), ("a glass of lassi", "lassi", 6, 7), ("10 almonds", "almonds", 2, 3), ("dal rice", "dal rice", 4.5, 5.5), ("a cup of dal", "dal", 20, 21), ("two slices of brown bread", "brown bread", 7, 8), ("aloo sabzi", "potato curry", 2, 3)])
def test_amounts(text, name, low, high):
    w = plan.weigh(text)
    assert w["name"] == name and low <= w["protein"] <= high


# ── questions ──
def test_one_question_and_only_once():
    assert plan.due(NOW) is None                                      # nothing planned, ever: it stays quiet
    put("lab report at 9 am for 30 minutes")
    at = lambda h, m: dt.datetime(2026, 12, 28, h, m)
    assert plan.due(at(9, 0))["key"].startswith("start:") and plan.due(at(9, 1)) is None
    q = plan.due(at(9, 31))
    assert "Lab report" in q["title"] and plan.due(at(9, 32)) is None
    assert "moved" in plan.answer(q["key"], "not yet", at(9, 32)) and slots(at(9, 32))["Lab report"] > 9 * 60 + 32
    q = plan.due(at(14, 0)) if not (e := plan.due(at(13, 0))) else plan.due(at(14, 0))
    assert q and (q["key"] == "food:" or e)
    plan.configure(remind=False); assert plan.due(at(21, 0)) is None


def test_yes_ticks_it_off():
    id = put("lab report at 9 am")[0]
    plan.answer("end:" + id, "yes", NOW)
    assert plan.get(id)["done_at"]


def test_the_model_cannot_invent():
    text = "Honestly I am tired but the bank thing cannot wait so I have to call the bank before noon and maybe tidy my desk"
    got = plan.checked(text, {"tasks": [{"title": "Call the bank", "words": "call the bank before noon"}, {"title": "Meditate for calm", "words": "meditate"}]}, NOW, DAY)
    assert [g["title"] for g in got] == ["Call the bank"] and got[0]["hi"] == 720


def test_a_false_promise_is_corrected():
    assert plan.boast("remind me about my calendar", "Sure, I have added it to your calendar.") and not plan.boast("what is fibre", "Fibre is a carbohydrate.")


# ── over the wire ──
@pytest.fixture
def client(): return TestClient(app, base_url="http://127.0.0.1:8778", headers={"Authorization": f"Bearer {auth.token()}"})


def test_the_page(client):
    tomorrow = (dt.date.today() + dt.timedelta(1)).isoformat()
    r = client.post("/api/plan/say", json={"text": "gym at 6pm, call mom", "day": tomorrow}).json()
    gym = next(i for i in r["view"]["items"] if i["title"] == "Gym")
    assert r["view"]["day"] == tomorrow and gym["start"] == 18 * 60
    v = client.post("/api/plan/task", json={"id": gym["id"], "at": "half past seven pm"}).json()
    assert next(i for i in v["items"] if i["id"] == gym["id"])["start"] == 19 * 60 + 30
    assert client.post("/api/plan/task", json={"id": gym["id"], "at": "soonish"}).status_code == 400
    assert client.post("/api/plan/task", json={"id": "nope", "done": True}).status_code == 404
    assert client.get("/api/plan?day=yesterday").status_code == 400
    assert "after your day" in client.post("/api/plan/say", json={"text": "who was Newton?"}).json()["reply"]
    assert client.post("/api/plan/settings", json={"protein": 90}).status_code == 200 and plan.settings()["protein"] == 90


def test_ask_answers_without_a_model(client):
    body = client.post("/api/ask", json={"message": "plan my day: gym at 6pm", "conversation": "t"}).text
    assert "Gym" in body and '"plan"' in body


# ── words while speaking ──
def test_finished_words_leave_the_sound():
    segs = [(0, 4, "One."), (4, 8, "Two."), (8, 13, "Three.")]
    assert live.settle(segs, 14) == ("One. Two.", 8) and live.settle(segs, 9) == ("", 0.0)


def test_live_words(monkeypatch, tmp_path):
    f = tmp_path / "s.raw"
    f.write_bytes((b"\x00\x20\x00\xe0" * 8000) * 3)                    # three seconds of a loud tone
    monkeypatch.setenv("AIOS_LISTEN_CMD", f"cat {f}")
    async def ready(): pass
    monkeypatch.setattr(live.stt, "warm", ready)
    monkeypatch.setattr(live, "_segments", lambda data: [(0, 1, "plan my day")])
    async def run(): return [e async for e in live.listen()]
    got = asyncio.run(run())
    assert got[-1] == ("done", "plan my day") and any(k == "level" and v > 0 for k, v in got) and not live._now


def test_live_without_speech_recognition_says_so(monkeypatch, tmp_path):
    f = tmp_path / "s.raw"; f.write_bytes(b"\x00\x20\x00\xe0" * 8000)
    monkeypatch.setenv("AIOS_LISTEN_CMD", f"cat {f}")
    async def broken(): raise RuntimeError("no model")
    monkeypatch.setattr(live.stt, "warm", broken)
    async def run(): return [e async for e in live.listen()]
    assert asyncio.run(run())[-1][0] == "error" and not live._now


def test_the_microphone_ends_when_told(monkeypatch):
    """A real microphone never ends by itself: the second click does it, and the next listener can begin."""
    monkeypatch.setenv("AIOS_LISTEN_CMD", "cat /dev/zero")
    async def ready(): pass
    monkeypatch.setattr(live.stt, "warm", ready)
    async def run():
        got = []
        async for e in live.listen():
            got.append(e)
            if len(got) == 3: assert live.stop()
        return got
    for _ in range(2): assert asyncio.run(run())[-1] == ("done", "") and not live._now
