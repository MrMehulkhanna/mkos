"""The evening: two hours before bed “how was your day?”, one hour before bed “still going to bed at eleven?”.

Bedtime is minutes from midnight of the day that ends with it, so half past midnight is 24*60+30, and what is said at
one in the morning still belongs to the evening before. Moving tonight's bedtime moves the question with it."""
import datetime as dt
import re

from core import habits
from core.store import db

EARLIEST, LATEST = 19 * 60, 28 * 60                 # seven in the evening to four in the morning
_CL = r"(?:(?P<h>\d{1,2})(?:[:.](?P<m>\d{2}))?\s*(?P<a>a\.?m\b\.?|p\.?m\b\.?|o'?clock)?|(?P<mid>midnight))"
_WHO = r"(?:i|i'?ll|i will|i want to|i'?d like to|i'?m going to|i am going to|i usually|i normally|i always|i mostly)"
_BED = re.compile(rf"^(?:please |can you |ok(?:ay)?,? )*(?:(?P<my>(?:(?:set|change|move|make) )?(?:my |the )?(?:bed ?time|sleep(?:ing)? time)(?: (?:is|to|at|for|will be|:|=))*)|(?P<rem>remind me to (?:go to )?(?:sleep|bed))|"
                  rf"(?P<who>{_WHO}) (?P<v>(?:(?:usually|normally|always|will|want to) )*(?:go(?:ing)? to (?:bed|sleep)|sleep|be in bed))|(?P<bare>sleep|bed|go to (?:bed|sleep)))"
                  rf"\s*(?P<at>at|around|about|by|:)?\s*(?:around |about )?{_CL}(?P<z>(?: (?:tonight|today|every ?(?:day|night)|daily|at night|in the night|from now on))*)[.! ]*$", re.I)
_TIME = re.compile(rf"^(?:(?:no|yes|ok(?:ay)?|sure|maybe|make it|at|around|about|by|rather|more like)[, ]+)*{_CL}(?: tonight| today)?[.! ]*$", re.I)
_LATER = re.compile(r"^(?:(?:no|yes|ok(?:ay)?|sure|maybe)[, ]+)*(?:(?P<n>\d{1,3}) ?(?P<u>minutes?|mins?|hours?|h)|(?P<half>half an hour)|(?P<one>an? hour)) (?P<w>later|more|earlier)[.! ]*$", re.I)
DEFER = re.compile(r"^(?:please )?(?:move|push|shift|carry|bring|put|leave|do)\s+(?:the |all |all the |my )*(?:rest|others?|everything(?: (?:left|else|open|undone))?|remaining|unfinished|undone|open|left ?over)(?: (?:tasks?|ones|things|work|of (?:it|them|today)))?\s+(?:over )?(?:to|for|till|until)\s+tomorrow[.! ]*$|^(?:the )?rest (?:is for |for )?tomorrow[.! ]*$", re.I)
_BEDQ = re.compile(r"^(?:when (?:is|was) my bed ?time|when (?:do|should) i (?:go to )?(?:sleep|bed)(?: tonight)?|what(?:'?s| is) my (?:bed ?time|sleep(?:ing)? time)|my bed ?time)[?. ]*$", re.I)


def bed_at(h: str, m: str | None, ap: str | None) -> int | None:
    """“11”, “11:30 pm”, “1 am”, “23:15” as a bedtime, or None when nobody goes to bed then."""
    n, mm, ap = int(h), int(m or 0), (ap or "").lower().replace(".", "")
    if n > 24 or mm > 59: return None
    if ap == "am": at = 1440 + (n % 12) * 60 + mm
    elif ap == "pm": at = (n % 12) * 60 + 720 + mm
    elif n > 12: at = n * 60 + mm
    else: at = 1440 + (n % 12) * 60 + mm if n in (0, 1, 2, 3, 4, 12) else (n + 12) * 60 + mm
    return at if EARLIEST <= at <= LATEST else None


def _of(m) -> int | None: return 1440 if m["mid"] else bed_at(m["h"], m["m"], m["a"])


def parse(text: str) -> int | None:
    return _of(m) if (m := _TIME.match(text.strip())) else None


def night(now: dt.datetime) -> tuple[str, int]:
    """→ (the day this evening belongs to, the minutes since its midnight). Before five in the morning that is yesterday."""
    d, c = now.date(), now.hour * 60 + now.minute
    return ((d - dt.timedelta(1)).isoformat(), c + 1440) if c < 5 * 60 else (d.isoformat(), c)


def bedtime(day: str) -> int:
    from core import plan
    t = db.kv_get("plan_bed", {}) or {}
    return t["at"] if t.get("day") == day else plan.settings()["bed"]


def set_bed(at: int, now: dt.datetime, tonight: bool) -> None:
    from core import plan
    day, c = night(now)
    if tonight: db.kv_set("plan_bed", {"day": day, "at": at})
    else:
        plan.configure(bed=at); db.kv_set("plan_bed", {})
    memo = _asked(day)
    keys = set(memo["keys"]) - {"one"}
    if c >= at - 60: keys.add("one")                # it was said just now: no need to ask again
    if c >= at - 120: keys.add("two")
    db.kv_set("plan_night", {**memo, "keys": sorted(keys)})
    plan.fill(day, now)


def _asked(day: str) -> dict:
    t = db.kv_get("plan_night", {}) or {}
    return t if t.get("day") == day else {"day": day, "keys": [], "at": -999}


def understand(t: str, page: bool) -> dict | None:
    if DEFER.match(t): return {"do": "defer"}
    if _BEDQ.match(t): return {"do": "bed?"}
    if (m := _BED.match(t)) and (page or not m["bare"]):
        said = m["at"] or m["mid"] or m["m"] or (m["a"] or "").lower()[:1] in ("a", "p")
        if (at := _of(m)) is None or not (said or m["my"]): return None            # “I sleep 7 hours”, “sleep at 2 pm”
        z, who = (m["z"] or "").lower(), (m["who"] or "").lower()
        always = bool(re.search(r"every|daily|from now", z)) or not re.search(r"tonight|today", z) and (bool(m["my"]) or bool(m["rem"]) or who == "i" or bool(re.search(r"usual|normal|always|mostly", who + (m["v"] or "").lower())))
        return {"do": "bed", "at": at, "tonight": not always}
    return None


def open_tasks(day: str, now: dt.datetime) -> list[dict]:
    """What is not done, without what has its own time still ahead tonight."""
    from core import plan
    d, c = night(now)
    return [i for i in plan.items(day, now) if not i["done_at"] and not (day == d and i["fixed"] and i["start"] is not None and i["start"] > c)]


def defer(now: dt.datetime) -> list[str]:
    """What is still open goes to tomorrow, where it gets a free slot. What comes tomorrow anyway is not doubled."""
    from core import plan
    day, _ = night(now)
    nxt = (dt.date.fromisoformat(day) + dt.timedelta(1)).isoformat()
    there = {i["series"] for i in plan.items(nxt, now) if i["series"]}
    out = []
    for i in open_tasks(day, now):
        if i["series"] and i["series"] in there: continue
        plan.change(i["id"], now, free=True, day=nxt); out.append(i["title"])
    return out


def _names(xs: list[str], n: int = 3) -> str: return ", ".join(xs[:n]) + (f" and {len(xs) - n} more" if len(xs) > n else "")


def due(now: dt.datetime, mark: bool) -> dict | None:
    """The card for this moment of the evening. Asleep through the first one, only the second is shown."""
    from core import plan
    if not plan.settings()["bed_ask"]: return None
    day, c = night(now)
    bed, memo = bedtime(day), _asked(day)
    stage = "two" if bed - 120 <= c < bed - 60 else "one" if bed - 60 <= c < bed - 5 else ""
    if not stage or stage in memo["keys"]: return None
    if mark: db.kv_set("plan_night", {"day": day, "keys": sorted({*memo["keys"], stage, "two"}), "at": c})
    its, left, bed_ = plan.items(day, now), open_tasks(day, now), plan.clock(bed % 1440)
    miss = [h["name"] for h in habits.view(day) if h["value"] is None]
    if stage == "two":
        f = plan.eaten(day)
        out = [f"{sum(bool(i['done_at']) for i in its)} of {len(its)} tasks done." + (f" Open: {_names([i['title'] for i in left])}." if left else "")] if its else []
        out.append(f"Food: {f['kcal']} kcal, {f['protein']:.0f} g protein." if f["list"] else "No food is noted.")
        if miss: out.append(f"Not noted: {_names(miss)}.")
        out.append(f"Bed at {bed_}?")
        return {"key": "night:" + day, "title": "How was your day?", "text": "\n".join(out), "say": f"How was your day? And are you going to bed at {bed_}?", "buttons": ["answer"] + (["defer"] if left else []) + ["open"]}
    h = int(c >= bed - 65) and round((bed - c) / 5) * 5
    first = next((i for i in plan.items((dt.date.fromisoformat(day) + dt.timedelta(1)).isoformat(), now) if i["start"] is not None), None)
    return {"key": "bed:" + day, "title": "Bed in one hour" if h >= 55 else f"Bed in {h} minutes", "text": f"Still {bed_}?" + (f"\nTomorrow starts with {first['title']} at {plan.clock(first['start'])}." if first else ""),
            "say": f"Bedtime is at {bed_}. Is that still right?", "buttons": ["bedok", "bedlate", "answer"]}


def busy(now: dt.datetime) -> bool:
    """An evening card came just now: the next question waits, instead of covering it."""
    day, c = night(now)
    return 0 <= c - _asked(day).get("at", -999) < 3


_ALL = re.compile(r"^\s*(?:yes,? )?(?:(?:i(?:'ve| have)? )?(?:did|done|finished|completed)(?: with)? )?(?:(?:all|everything)(?: of (?:it|them))?(?: (?:is |are )?(?:done|finished))?|(?:all )?(?:done|finished))(?:,? (?:except|but(?: not)?|apart from|not)(?: for)? (?P<x>.+?))?[.! ]*$", re.I)
AGAIN = ("Thanks. What did you finish, and did you eat, drink or do anything that is not noted yet?",)
HELP = "I did not get that. Say what you finished, what you ate or drank, or when you go to bed, for example: “I finished the report, 6 glasses of water, bed at 11:30”."


def answer(kind: str, day: str, text: str, now: dt.datetime) -> str:
    """The answer to an evening card. It may hold several things at once; what was not understood is said, never made into a task."""
    from core import plan
    text, (today, c) = text.strip(), night(now)
    day = day or today
    bed = bedtime(day)
    at = parse(text)
    if m := _LATER.match(text):
        n = 30 if m["half"] else 60 if m["one"] else int(m["n"]) * (60 if m["u"][0].lower() == "h" else 1)
        at = max(EARLIEST, min(bed + (-n if m["w"].lower() == "earlier" else n), LATEST))
    if at is not None: return plan.act({"do": "bed", "at": at, "tonight": True}, now)
    if re.match(r"^\s*(?:it was |it'?s been |my day was |today was )?(?:a |an )?(?:very |really |so |quite |pretty )*(?:good|great|nice|fine|okay|ok|amazing|awesome|productive|normal|busy|long|tiring|bad|awful|terrible|hard|boring|not (?:so |that |too )?(?:good|bad|great))(?: day| one)?[.! ]*$", text, re.I) and kind == "night":
        return AGAIN[0]
    yes = re.match(r"^\s*(?:yes|yeah|yep|yup|sure|ok(?:ay)?|right|haan?|fine|good|great)[.! ]*$", text, re.I)
    if kind == "bed" and yes: return f"Good. Bed at {plan.clock(bed % 1440)}."
    if m := _ALL.match(text):
        but = [i["id"] for p in re.split(r",|\band\b", m["x"] or "") if p.strip() and (i := plan._named(p, day, now))]
        if m["x"] and not but: return f"I don't know which task you mean by “{m['x'].strip()}”, so nothing is ticked off."
        left = [i for i in open_tasks(day, now) if i["id"] not in but]
        for i in left: plan.change(i["id"], now, done=True)
        return f"✓ {_names([i['title'] for i in left], 9)}. " + ("All done today." if not but else "The rest stays open.") if left else "Everything was ticked off already."
    if yes or re.match(r"^\s*(?:no|nope|nothing|not (?:yet|really)|skip|later)[.! ]*$", text, re.I): return f"All right. Bed at {plan.clock(bed % 1440)}."
    out, lost, last = [], [], ""
    def one(s: str) -> bool:
        nonlocal last
        if (t := parse(re.sub(r"^(?:and )?(?:bed|sleep) ", "", s, flags=re.I))) and re.match(r"(?:and )?(?:bed|sleep)\b", s, re.I): out.append(plan.act({"do": "bed", "at": t, "tonight": True}, now)); return True
        u = plan.understand(s, now, day=day, page=True)
        if u is None and re.match(r"^(?:ate|had|drank|slept|exercised|walked|ran|did)\b", s, re.I): u = plan.understand("i " + s, now, day=day, page=True)
        if u is None and last == "tick" and (i := plan._named(s, day, now)): u = {"do": "tick", "id": i["id"], "done": True}
        if u is None and last == "ate" and (f := plan.foods_in(s))[0] and not f[1]: u = {"do": "ate", "text": s, "day": day}
        if u is None and re.match(r"^(?:for )?tomorrow\b", s, re.I): u = {"do": "plan", "day": today, "text": s}
        if u is None and last == "plan": u = {"do": "plan", "day": today, "text": "tomorrow " + s}
        if u is None: return False
        last = u["do"]; out.append(plan.act(u, now)); return True
    # sentences first, then their parts: “I ate 2 rotis, dal and curd. Slept 7 hours, bed at 11:30”
    for part in (p.strip() for p in re.split(r"[,;\n]+|\.\s+|\.$", text)):
        part = re.sub(r"^(?:(?:and|also|then|yes|no|but)\s+)+", "", part, flags=re.I)
        part = re.sub(r"\s+but not (?:the |my )?.+$", "", part, flags=re.I)                 # what is not done just stays open
        if not part or re.fullmatch(r"(?:not .+|yes|no|ok(?:ay)?|good|fine|great|it was .{1,20})", part, re.I) or one(part): continue
        for p in re.split(r"\s+and\s+", part):
            if p.strip() and not one(p.strip()): lost.append(p.strip())
    if not out: return HELP
    return "\n".join(out) + (f"\nI did not get: {', '.join(lost)}." if lost else "")
