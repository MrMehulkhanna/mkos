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
        assert 0 <= f["protein"] <= (80 if "whey" in f["name"] else 40) and 0 <= f["fibre"] <= 15 and 0 <= f["kcal"] <= 900 and f["one"] > 0, f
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


# ── calories, junk, photos, habits ──
def ate(day=DAY): return plan.eaten(day)
def val(id, day): return next(h for h in plan.habits.view(day) if h["id"] == id)["value"]


def test_a_day_book_from_before_calories_is_kept(tmp_path, monkeypatch):
    c = plan._c()
    c.execute("DROP TABLE plan_food")
    c.execute("CREATE TABLE plan_food (id TEXT PRIMARY KEY, day TEXT, at INTEGER, name TEXT, amount TEXT, protein REAL NOT NULL, fibre REAL NOT NULL, kcal REAL, created_at REAL NOT NULL)")
    c.execute("INSERT INTO plan_food VALUES ('old',?,480,'roti','1 piece',4,5,155,1)", (DAY,)); c.commit()
    plan._ready.__dict__.clear()
    x = ate()["list"][0]
    assert x["name"] == "roti" and x["kcal"] == 155 and not x["junk"] and not x["est"]
    say("i had 300 calories"); say("i ate a samosa"); assert ate()["kcal"] == 765


def test_calories_by_number_and_by_total():
    say("i had 300 calories"); say("i ate a thali 700 calories 20 g protein")
    f = ate(); assert f["kcal"] == 1000 and f["protein"] == 20 and f["bare"] == 1
    assert "800 more" in say("my total today is 1800 calories") and ate()["kcal"] == 1800
    say("i ate a samosa"); say("my total today is 1900 calories")
    assert ate()["kcal"] == 1900 and sum(x["name"] == plan.REST for x in ate()["list"]) == 1
    assert "more than 500" in say("my total today is 500 calories") and ate()["kcal"] == 1900       # a refused total changes nothing
    assert all((x["kcal"] or 0) >= 0 for x in ate()["list"])


def test_yesterday_goes_to_yesterday():
    say("i ate pizza yesterday"); say("i walked for half an hour yesterday"); say("i had 200 calories yesterday")
    assert not ate()["list"] and len(ate("2026-12-27")["list"]) == 2
    assert val("exercise", "2026-12-27") == 30 and val("exercise", DAY) is None


def test_junk_is_remembered_and_a_week_starts_on_monday():
    say("i ate a samosa"); say("i ate pizza yesterday")          # yesterday was Sunday: last week
    assert ate()["junk"]["today"] == 1 == ate()["junk"]["week"]
    say("samosa is not junk"); assert ate()["junk"]["today"] == 0
    say("i ate a samosa"); assert ate()["junk"]["today"] == 0
    assert "Junk today: 0" in say("how much junk this week")


def test_exercise_counts_once():
    put("gym at 6am"); evening = NOW.replace(hour=20)
    assert "✓ Gym" in say("i exercised 45 minutes", evening) and val("exercise", DAY) == 45
    assert "already counted" in say("i exercised", evening) and val("exercise", DAY) == 45
    say("i exercised 60 minutes", evening); assert val("exercise", DAY) == 60


def test_yes_no_and_numbers():
    [plan.act(plan.understand(t, NOW, page=True), NOW) for t in ("track reading", "track pushups, goal 20")]
    assert plan.understand("reading done", NOW) is None         # only clear on the page itself
    assert "yes" in plan.act(plan.understand("reading done", NOW, page=True), NOW)
    assert "no" in say("i didn't do reading")
    assert "25 of 20" in plan.act(plan.understand("pushups 25", NOW, page=True), NOW)
    say("i drank 2 glasses of water"); assert "3 glasses" in say("i drank water")
    assert "7.5 hours" in say("i slept 7 and a half hours")
    said = say("how was my day"); assert "Reading: no" in said and "Water: 3" in said
    say("stop tracking reading"); assert "Reading" not in [h["name"] for h in plan.habits.view(DAY)]


@pytest.mark.parametrize("text", ["track my package", "i ran the script", "i trained a model for 3 hours", "i ran a benchmark for 10 minutes", "i need a 500 calorie recipe", "how many calories does running burn", "the total is 1800",
                                  "is pizza junk food?", "delete junk files", "i slept badly, any tips?", "i ran out of memory", "yes", "save it", "add 300 to 500", "workout plan for beginners", "how much water is on mars"])
def test_talk_that_is_not_a_diary(text): assert plan.understand(text, NOW) is None


FOODS = {"foods": [{"name": "rotis", "amount": "2 pieces", "grams": 100, "kcal_per_100g": 999, "protein_per_100g": 99, "fibre_per_100g": 0, "junk": False},
                   {"name": "momo", "amount": "6 pieces", "grams": 180, "kcal_per_100g": 200, "protein_per_100g": 8, "fibre_per_100g": 1, "junk": True},
                   {"name": "stone", "amount": "1", "grams": 100, "kcal_per_100g": 5000, "protein_per_100g": 1, "fibre_per_100g": 1, "junk": False},
                   {"name": "sea", "amount": "all", "grams": 1e9, "kcal_per_100g": 1, "protein_per_100g": 0, "fibre_per_100g": 0, "junk": False}]}


def test_the_table_wins_over_the_model():
    got = plan.from_model(FOODS)
    assert [(x["name"], x["est"]) for x in got] == [("roti", False), ("momo", True)] and got[0]["protein"] < 12 and got[1]["kcal"] == 360 and got[1]["junk"]


def test_a_photo_waits_for_a_yes(client, monkeypatch):
    import app as a
    seen = {}
    async def model(text, images=()): seen["n"] = len(images); return plan.from_model(FOODS)
    monkeypatch.setattr(a, "_food_model", model)
    r = client.post("/api/ask", json={"message": "i ate this", "images": ["/tmp/x.jpg"]}).text
    assert "add it" in r and seen["n"] == 1 and not plan.view()["food"]["list"] and len(plan.view()["draft"]["items"]) == 2
    assert "momo" in client.post("/api/ask", json={"message": "yes, add it"}).text
    v = plan.view(); assert len(v["food"]["list"]) == 2 and v["draft"] is None and v["food"]["junk"]["today"] == 1
    assert plan.understand("add it") is None                     # nothing waits any more


def test_unknown_food_is_estimated_and_marked(client, monkeypatch):
    import app as a
    async def model(text, images=()): assert text == "momos"; return plan.from_model({"foods": FOODS["foods"][1:2]})
    monkeypatch.setattr(a, "_food_model", model); monkeypatch.setattr(a, "LOCAL", object())
    r = client.post("/api/plan/say", json={"text": "i ate 2 rotis and momos"}).json()
    assert "estimated" in r["reply"] and [x["est"] for x in r["view"]["food"]["list"]] == [False, True]


def test_pictures_are_checked_and_made_small(tmp_path):
    import app as a, base64, subprocess
    with pytest.raises(ValueError): a._small_picture("https://example.com/a.jpg")
    if subprocess.run(["sh", "-c", "command -v ffmpeg"], capture_output=True).returncode: pytest.skip("no ffmpeg")
    with pytest.raises(ValueError): a._small_picture("/etc/passwd")
    p = tmp_path / "big.png"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=red:s=3000x2000", "-frames:v", "1", str(p)], check=True)
    for src in (str(p), "data:image/png;base64," + base64.b64encode(p.read_bytes()).decode()):
        out = a._small_picture(src)
        assert out.startswith("data:image/jpeg;base64,") and len(out) < 60_000


def test_the_forms(client):
    v = client.post("/api/plan/food", json={"items": [{"name": "Dosa", "kcal": 200, "junk": True}, {"name": "Shake", "protein": 24}]}).json()
    assert v["food"]["kcal"] == 200 and v["food"]["nokcal"] == 1 and v["food"]["junk"]["today"] == 1
    v = client.post("/api/plan/food/" + v["food"]["list"][0]["id"], json={"junk": False}).json(); assert v["food"]["junk"]["today"] == 0
    assert client.post("/api/plan/total", json={"name": "total", "kcal": 900}).json()["view"]["food"]["kcal"] == 900
    v = client.post("/api/plan/habit", json={"name": "Read"}).json(); h = v["habits"][-1]
    for body, want in (({"set": 1}, 1), ({"set": 0}, 0), ({"clear": True}, None)):
        assert client.post("/api/plan/habit", json={"id": h["id"], **body}).json()["habits"][-1]["value"] == want
    client.post("/api/plan/habit", json={"id": "water", "add": 1}); v = client.post("/api/plan/habit", json={"id": "water", "add": -5}).json()
    assert next(x for x in v["habits"] if x["id"] == "water")["value"] in (0, None)
    assert client.post("/api/plan/food", json={"items": [{"name": "x", "kcal": -5}]}).status_code == 422
    assert client.post("/api/plan/habit", json={"id": "nothing", "set": 1}).status_code == 404


def test_without_the_bedtime_card_eight_o_clock_asks_for_habits_once():
    plan.configure(bed_ask=False)
    say("i ate dal"); put("call mom at 9am")
    plan.change(plan.items(DAY, NOW)[0]["id"], NOW, done=True)
    at = NOW.replace(hour=20, minute=10)
    q = plan.due(at); assert q and q["tab"] == "habits" and "Water" in q["text"]
    assert plan.due(at.replace(minute=20)) is None


@pytest.mark.parametrize("words", ["i ate this", "I've eaten this", "i had this for lunch", "i had this", "my lunch", "how many calories in this?", "log this", "add this to my food", "we ate this today", "how much protein is in my plate"])
def test_a_photo_of_a_meal(words): assert plan.ate_this(words)


@pytest.mark.parametrize("words", ["i had this error, what does it mean?", "what is this", "make it night", "i had to restart, why?", "write protein powder ad copy for this", "count the people", "add this to my notes app how?", "track this package",
                                   "what does this chart about calories say", "i had this problem", "i ate this, is it safe for my dog?", "note the numbers in this table"])
def test_other_questions_about_a_picture(words): assert not plan.ate_this(words)


def test_a_picture_without_food_goes_on_to_the_assistant(client, monkeypatch):
    import app as a
    asked = []
    async def none(text, images=()): asked.append(text); return []
    monkeypatch.setattr(a, "_food_model", none)
    monkeypatch.setattr(a, "_pick", lambda *x, **k: ({"model": None, "reason": "the usual way"}, None))
    for path in ("/api/ask", "/api/agent"):
        asked.clear()
        assert "I see" not in client.post(path, json={"message": "i ate this", "images": ["/tmp/x.jpg"]}).text and asked
        asked.clear(); client.post(path, json={"message": "i had this error, what does it mean?", "images": ["/tmp/x.jpg"]}); assert not asked


def test_a_corrected_photo_list_stays_corrected(client):
    plan.draft({"items": plan.from_model(FOODS), "day": plan.view()["day"]})
    one = [{**plan.draft()["items"][1], "kcal": 720, "amount": "about 360 g"}]
    assert client.post("/api/plan/draft", json={"items": one}).json()["draft"]["items"][0]["kcal"] == 720
    client.post("/api/plan/food", json={"items": [{"name": "Tea", "kcal": 40}]})        # something else, by hand
    assert plan.draft()                                                                     # the photo still waits
    client.post("/api/plan/say", json={"text": "add it"})
    f = plan.view()["food"]; assert f["kcal"] == 760 and f["list"][1]["est"] and not plan.draft()
    client.post("/api/plan/draft", json={"items": one}); assert not plan.draft()           # too late: nothing waits


def test_yes_alone_is_only_for_the_page():
    plan.draft({"items": plan.from_model(FOODS), "day": DAY})
    assert plan.understand("yes", NOW) is None and plan.understand("save it", NOW) is None
    assert plan.understand("yes", NOW, page=True)["do"] == "keep" == plan.understand("yes, add it", NOW)["do"]


def test_habits_go_to_the_day_on_screen():
    plan.act(plan.understand("2 glasses of water", NOW, day="2026-12-26", page=True), NOW)
    assert val("water", "2026-12-26") == 2 and val("water", DAY) is None


def test_the_number_for_exercise_is_the_number():
    put("gym at 6am"); plan.change(plan.items(DAY, NOW)[0]["id"], NOW.replace(hour=9), done=True)
    assert val("exercise", DAY) == 60
    plan.habits.put("exercise", DAY, 90); assert val("exercise", DAY) == 90
    plan.habits.put("exercise", DAY, add=10); assert val("exercise", DAY) == 100


@pytest.mark.parametrize("text", ["a veg burger", "an aloo tikki burger", "a paneer sandwich", "a cheese sandwich"])
def test_the_table_does_not_guess_about_meat(text): assert not plan.foods_in(text)[0]


def test_burgers_with_meat():
    assert [plan.foods_in(t)[0][0]["name"] for t in ("a burger", "a chicken burger", "a cheeseburger")] == ["burger", "chicken sandwich", "cheeseburger"]
