"""Several days in one sentence, bedtime, and the questions of the evening."""
import datetime as dt

import pytest
from fastapi.testclient import TestClient

from app import app
from core import auth, evening, plan, span
from core.store import db

WED = dt.datetime(2026, 12, 30, 9, 0)               # a Wednesday
DAY, NEXT = "2026-12-30", "2026-12-31"
at = lambda h, m=0, d=0: dt.datetime(2026, 12, 30, h, m) + dt.timedelta(d)


def put(text, now=WED): return plan.add(plan.read(text, now), now)
def days(title, n=40):
    all_ = [(WED.date() + dt.timedelta(k)).isoformat() for k in range(n)]
    return [d[5:] for d in all_ if any(i["title"] == title for i in plan.items(d, WED))]
def say(text, now=WED):
    u = plan.understand(text, now, page=True) or {"do": "plan", "day": now.date().isoformat(), "text": text}
    return plan.act(u, now)
def tasks(day, now): return {i["title"]: i for i in plan.items(day, now)}


@pytest.mark.parametrize("text,title,want", [
    ("gym on monday, wednesday and friday at 6pm", "Gym", "12-30 01-01 01-04"),
    ("gym on monday, wednesday and friday at 6am", "Gym", "01-01 01-04 01-06"),          # six is over today: next Wednesday
    ("study physics for the next 5 days", "Study physics", "12-30 12-31 01-01 01-02 01-03"),
    ("study maths from monday to friday at 5", "Study maths", "01-04 01-05 01-06 01-07 01-08"),
    ("study mon-fri from 5 to 7", "Study", "01-04 01-05 01-06 01-07 01-08"),
    ("exam prep from 3 to 5 january at 10", "Exam prep", "01-03 01-04 01-05"),
    ("revise from 31 december to 2 january", "Revise", "12-31 01-01 01-02"),
    ("gym tomorrow and on friday", "Gym", "12-31 01-01"),
    ("study every day until friday", "Study", "12-30 12-31 01-01"),
    ("yoga every day next week at 7am", "Yoga", "01-04 01-05 01-06 01-07 01-08 01-09 01-10"),
    ("study all week", "Study", "12-30 12-31 01-01 01-02 01-03"),
    ("piano every monday until 20 january at 5", "Piano", "01-04 01-11 01-18"),
    ("exam on 5 january at 10", "Exam", "01-05"), ("submit report by friday", "Submit report", "01-01"), ("call mom this weekend", "Call mom", "01-02"),
    ("send the monday report", "Send the monday report", "12-30")])
def test_which_days(text, title, want):
    put(text); assert days(title) == want.split()


def test_every_without_an_end_goes_on():
    put("gym every monday, wednesday and friday at 6pm")
    assert days("Gym", 14) == ["12-30", "01-01", "01-04", "01-06", "01-08", "01-11"]


def test_a_week_in_one_sentence():
    r = say("plan my week: gym monday, study tuesday at 5, laundry sunday")
    assert "Monday, 4 January" in r and days("Gym") == ["01-04"] and days("Study") == ["01-05"] and days("Laundry") == ["01-03"]
    assert "Monday, 4 January" in say("my next week") and "Study" in say("show my next week") and "Laundry" in say("my week")


def test_one_list_of_days_for_several_tasks():
    put("on monday and friday: gym, study 1 hour"); assert days("Gym") == days("Study") == ["01-01", "01-04"]


def test_three_times_takes_the_quiet_days():
    put("project on thursday for 6 hours"); put("project on friday for 6 hours", WED)
    r = say("gym 3 times next week"); got = days("Gym")
    assert len(got) == 3 and got[0] >= "01-04" and "least on them" in r
    put("trip on saturday for 10 hours")
    say("swim twice this week"); assert "01-02" not in days("Swim") and len(days("Swim")) == 2


def test_the_reply_names_the_days(): assert "Wednesday 30 December, Friday 1 January and Monday 4 January, 6:00 PM" in say("gym on monday, wednesday and friday at 6pm")
def test_a_list_of_things_is_not_a_list_of_days(): assert [g["title"] for g in plan.read("buy milk, eggs and bread, call bob on friday, gym at 6", WED)] == ["Buy milk", "Eggs and bread", "Call bob", "Gym"]


def test_stopping_a_series_ends_it():
    put("study for the next 5 days"); say("stop study"); assert days("Study") == []


def test_said_again_it_moves_and_does_not_double():
    put("gym on monday, wednesday and friday at 6pm"); days("Gym"); r = say("gym on monday, wednesday and friday at 7pm")
    assert "replaces the one at 6:00 PM" in r
    for d in ("2026-12-30", "2027-01-01", "2027-01-04"): assert [i["start"] for i in plan.items(d, WED)] == [19 * 60]


def test_other_days_keep_the_old_time():
    put("gym every day at 6pm"); put("gym for the next 2 days at 8pm"); put("gym on 4 january at 7am")
    at_ = lambda d: [i["start"] // 60 for i in plan.items(d, WED)]
    assert [at_(d) for d in (DAY, NEXT, "2027-01-01", "2027-01-04", "2027-01-05")] == [[20], [20], [18], [7], [18]]


def test_twice_a_day_stays_twice():
    put("medicine every day at 9 am, medicine every day at 9 pm"); put("walk at 10am, walk at 6pm")
    assert [(i["title"], i["start"] // 60) for i in plan.items(NEXT, WED)] == [("Medicine", 9), ("Medicine", 21)] and [i["start"] // 60 for i in plan.items(DAY, WED) if i["title"] == "Walk"] == [10, 18]


# ── bedtime ──
@pytest.mark.parametrize("text,bed,tonight", [
    ("i sleep at 11 pm", 1380, False), ("my bedtime is 11:30", 1410, False), ("i go to bed at midnight", 1440, False), ("remind me to sleep at 11", 1380, False), ("set my sleep time to 12:30", 1470, False),
    ("i'll sleep at 1", 1500, True), ("i will go to bed at 10:30 tonight", 1350, True), ("my bedtime is 11 tonight", 1380, True), ("i usually go to sleep around 2 am", 1560, False)])
def test_bedtime(text, bed, tonight): assert plan.understand(text, WED) == {"do": "bed", "at": bed, "tonight": tonight}


@pytest.mark.parametrize("text", ["i slept 7 hours", "i sleep 7 hours", "i sleep at 2 pm", "make the pc sleep", "sleep", "i will sleep for 2 hours", "remind me to sleep more", "sleep at 11"])
def test_not_a_bedtime(text): assert (plan.understand(text, WED) or {}).get("do") != "bed"


def test_nothing_is_planned_after_bedtime():
    say("my bedtime is 9 pm"); put("a 3 hours, b 3 hours, c 3 hours, d 3 hours, e 3 hours")
    assert all(i["start"] is None or i["start"] + i["mins"] <= 21 * 60 for i in plan.items(DAY, WED))


# ── the two cards ──
def test_the_evening_with_everything_at_once():
    put("report at 8 pm for 1 hour, gym at 7am tomorrow"); say("i ate dal")
    plan.due(at(20)); q = plan.due(at(21))          # a task ends, food, habits and two hours before bed, all at nine
    assert q["key"] == "night:" + DAY and "Report" in q["text"] and "0 of 1" in q["text"] and "Water" in q["text"] and "11:00 PM" in q["text"] and q["buttons"] == ["answer", "defer", "open"]
    assert all(plan.due(at(21, m)) is None for m in (1, 2, 5, 30, 59))
    q = plan.due(at(22)); assert q["key"] == "bed:" + DAY and q["title"] == "Bed in one hour" and "Gym at 7:00 AM" in q["text"]
    assert plan.due(at(22, 1)) is None and plan.due(at(23, 30)) is None


def test_what_ends_at_the_last_reminder_is_asked_after_it():
    put("movie at 9:30 pm for 30 minutes"); plan.due(at(20)); plan.due(at(21)); plan.due(at(21, 30))
    assert plan.due(at(22))["key"].startswith("bed:") and plan.due(at(22, 1)) is None and "Movie" in plan.due(at(22, 3))["title"]


@pytest.mark.parametrize("text", ["next week", "this week", "week"])
def test_a_bare_week_is_only_for_the_page(text): assert plan.understand(text, WED) is None and plan.understand(text, WED, page=True)["do"] == "days" and plan.understand("show my week", WED)["do"] == "days"


def test_the_question_stays_until_it_is_answered(client_):
    n = lambda: len(plan.items(dt.date.today().isoformat())); before, key = n(), "night:" + evening.night(dt.datetime.now())[0]
    r = client_.post("/api/plan/say", json={"text": "it was good", "asking": key}).json(); assert r["again"] and "finish" in r["reply"]
    r = client_.post("/api/plan/say", json={"text": "blue elephants", "asking": key}).json(); assert r["again"]
    r = client_.post("/api/plan/say", json={"text": "6 glasses of water, bed at 11:30", "asking": key}).json(); assert not r["again"] and "11:30" in r["reply"] and n() == before


def test_a_look_does_not_use_the_question_up():
    put("report at 5 pm"); plan.due(at(20)); assert plan.due(at(21), mark=False)["key"] == plan.due(at(21))["key"]


@pytest.mark.parametrize("bed,two,one", [("midnight", at(22), at(23)), ("1:30 am", at(23, 30), at(0, 30, 1)), ("8:30 pm", at(18, 30), at(19, 30))])
def test_late_bedtimes(bed, two, one):
    put("report at 10"); plan.due(at(12)); say(f"my bedtime is {bed}"); plan.due(two - dt.timedelta(minutes=1))
    assert plan.due(two)["key"] == "night:" + DAY and plan.due(one)["key"] == "bed:" + DAY and plan.due(one + dt.timedelta(minutes=5)) is None


def test_asleep_through_the_first_card():
    put("report at 10"); assert plan.due(at(22, 20))["title"] == "Bed in 40 minutes" and plan.due(at(22, 21)) is None


def test_moving_bedtime_moves_the_card():
    put("report at 10"); plan.due(at(20)); q = plan.due(at(21))
    assert "12:30 AM" in plan.answer(q["key"], "12:30", at(21, 5))
    assert plan.due(at(22)) is None
    q = plan.due(at(23, 30)); assert q["key"].startswith("bed:")
    assert "1:00 AM" in plan.answer(q["key"], "30 minutes later", at(23, 31)) and plan.due(at(23, 40)) is None and plan.due(at(0, 0, 1))["key"] == "bed:" + DAY
    assert plan.settings()["bed"] == 1380 and evening.bedtime(NEXT) == 1380                  # tonight only


def test_one_answer_for_everything():
    put("report at 10, gym at 11, call mom at 12"); q = plan.due(at(21))
    r = plan.answer(q["key"], "I finished the report and gym, 6 glasses of water, ate 2 eggs, i'll sleep at 12", at(21, 1))
    t = tasks(DAY, WED); v = plan.view(DAY, at(21, 1))
    assert t["Report"]["done_at"] and t["Gym"]["done_at"] and not t["Call mom"]["done_at"], r
    assert v["bed"] == 1440 and v["food"]["list"] and next(h for h in v["habits"] if h["id"] == "water")["value"] == 6, r


@pytest.mark.parametrize("text,done,open_", [("finished everything except gym", {"Report", "Call mom"}, {"Gym"}), ("done", {"Report", "Call mom", "Gym"}, set()), ("I did the report but not gym", {"Report"}, {"Gym", "Call mom"}),
                                             ("all done but not the gym", {"Report", "Call mom"}, {"Gym"}), ("everything except the zoo", set(), {"Gym", "Report", "Call mom"})])
def test_all_but_one(text, done, open_):
    put("report at 10, gym at 11, call mom at 12"); r = plan.answer("night:" + DAY, text, at(21))
    assert {k for k, i in tasks(DAY, WED).items() if i["done_at"]} == done and open_ == {k for k, i in tasks(DAY, WED).items() if not i["done_at"]}, r


def test_several_sentences_at_once():
    put("report at 10"); r = plan.answer("night:" + DAY, "Ate 2 rotis, dal and curd. Slept 7 hours, bed at 11:30. Tomorrow gym at 6, study", at(21))
    v = plan.view(DAY, at(21)); assert len(v["food"]["list"]) == 3 and v["bed"] == 1410 and next(h for h in v["habits"] if h["id"] == "sleep")["value"] == 7 and set(tasks(NEXT, WED)) == {"Gym", "Study"} and "did not" not in r, r


def test_the_rest_goes_to_tomorrow_once():
    put("report at 10, read every day at 8am, movie at 22:15"); q = plan.due(at(21))
    r = plan.answer(q["key"], "move the rest to tomorrow", at(21, 1))
    assert "Report" in r and "Movie" not in r and list(tasks(NEXT, at(21, 1))).count("Read") == 1 and "Report" in tasks(NEXT, at(21, 1)) and "Report" not in tasks(DAY, at(21, 1))


def test_after_midnight_it_is_still_the_same_evening():
    say("my bedtime is 2 am"); put("report at 10"); now = at(0, 30, 1)
    q = plan.due(now); assert q["key"] == "night:" + DAY
    plan.answer(q["key"], "all done", now); assert tasks(DAY, now)["Report"]["done_at"]


def test_small_talk_does_not_become_a_task():
    put("report at 10"); q = plan.due(at(21)); n = len(plan.items(DAY, WED))
    assert "did not get" in plan.answer(q["key"], "it was a strange one", at(21, 1)) and len(plan.items(DAY, WED)) == n
    assert "Bed at 11:00 PM" in plan.answer("bed:" + DAY, "yes", at(22))


def test_turned_off():
    put("report at 10"); plan.configure(bed_ask=False); plan.due(at(20)); q = plan.due(at(21)); assert not q or q["key"] == "food:"
    plan.configure(bed_ask=True, remind=False); assert plan.due(at(22)) is None


def test_bedtime_on_the_setup_page(client_):
    assert client_.post("/api/plan/settings", json={"bed_at": "11:30 pm"}).json()["settings"]["bed"] == 1410
    assert client_.post("/api/plan/settings", json={"bed_at": "noon-ish"}).status_code == 400 and plan.settings()["bed"] == 1410


@pytest.fixture
def client_(): return TestClient(app, base_url="http://127.0.0.1:8778", headers={"Authorization": f"Bearer {auth.token()}"})
