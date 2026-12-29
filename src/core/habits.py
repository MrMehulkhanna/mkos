"""
Things you do every day and want to see: yes or no, or a number.

Exercise, water and sleep are there from the start; the rest is what the user adds. Minutes of a ticked
“Gym” or “Walk” in the plan count as exercise by themselves, so nobody has to write it twice.
"""
import datetime as dt, re, threading

from core.store import db

SPORT = re.compile(r"\b(?:gym|work(?:ing)? ?out|exercis\w*|jog\w*|swim\w*|yoga|walk\w*|cycl(?:e|ing)|football|cricket|badminton|tennis|basketball|push-?ups?|cardio|run(?:ning)?(?!\s+(?:the|a|an|my|errands?|to|out)\b))\b", re.I)
SEED = [("Exercise", "num", "min", 10), ("Water", "num", "glasses", 1), ("Sleep", "num", "hours", 0.5)]
_seen = threading.local()


def _c():
    c = db.conn()
    if getattr(_seen, "c", None) is not c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS plan_habit (id TEXT PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL, goal REAL, unit TEXT NOT NULL DEFAULT '', step REAL NOT NULL DEFAULT 1,
            pos INTEGER NOT NULL, gone INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS plan_habit_day (habit TEXT NOT NULL, day TEXT NOT NULL, value REAL NOT NULL, PRIMARY KEY (habit, day));
        """)
        if not c.execute("SELECT 1 FROM plan_habit").fetchone():
            for n, (name, kind, unit, step) in enumerate(SEED):
                c.execute("INSERT INTO plan_habit (id,name,kind,unit,step,pos) VALUES (?,?,?,?,?,?)", (name.lower(), name, kind, unit, step, n))
        c.commit()
        _seen.c = c
    return c


def week_of(day: str) -> list[str]:
    d = dt.date.fromisoformat(day)
    return [(d + dt.timedelta(n - d.weekday())).isoformat() for n in range(7)]


def sport_minutes(day: str) -> int:
    """From the plan: what was ticked off there."""
    from core import plan                           # it owns the tasks, and makes their table on a new PC
    return sum(r["mins"] for r in plan._c().execute("SELECT title, mins FROM plan_items WHERE day=? AND gone=0 AND done_at IS NOT NULL", (day,)).fetchall() if SPORT.search(r["title"]))


def value(h: dict, day: str) -> float | None:
    r = _c().execute("SELECT value FROM plan_habit_day WHERE habit=? AND day=?", (h["id"], day)).fetchone()
    own = r["value"] if r else None
    if h["id"] == "exercise" and (m := sport_minutes(day)): return (own or 0) + m
    return own


def met(h: dict, v: float | None) -> bool:
    return bool(v) and (h["kind"] == "yes" or not h["goal"] or v >= h["goal"])


def all_() -> list[dict]:
    return [dict(r) for r in _c().execute("SELECT id,name,kind,goal,unit,step FROM plan_habit WHERE gone=0 ORDER BY pos").fetchall()]


def view(day: str) -> list[dict]:
    out = []
    for h in all_():
        v, wk = value(h, day), [value(h, d) for d in week_of(day)]
        out.append({**h, "value": v, "done": met(h, v), "week": wk, "days": [met(h, x) for x in wk]})
    return out


def put(id: str, day: str, v: float | None = None, add: float = 0) -> dict | None:
    h = next((h for h in all_() if h["id"] == id), None)
    if not h: return None
    from_plan = sport_minutes(day) if id == "exercise" else 0
    now = value(h, day) or 0
    new = (now + add if v is None and add else v)
    if new is None: _c().execute("DELETE FROM plan_habit_day WHERE habit=? AND day=?", (id, day))
    else:
        new = min(1.0, max(0.0, new)) if h["kind"] == "yes" else max(0.0, min(float(new), 100000.0) - from_plan)
        _c().execute("INSERT OR REPLACE INTO plan_habit_day VALUES (?,?,?)", (id, day, new))
    _c().commit()
    return {**h, "value": value(h, day)}


def add(name: str, kind: str = "yes", unit: str = "", goal: float | None = None) -> dict:
    name = re.sub(r"\s+", " ", name).strip(" .,:")[:40]
    name = name[:1].upper() + name[1:]
    c = _c()
    old = c.execute("SELECT id FROM plan_habit WHERE lower(name)=lower(?)", (name,)).fetchone()
    id = old["id"] if old else db.nid()
    if old: c.execute("UPDATE plan_habit SET gone=0 WHERE id=?", (id,))                    # added again: its past is still there
    else: c.execute("INSERT INTO plan_habit (id,name,kind,goal,unit,step,pos) VALUES (?,?,?,?,?,?,(SELECT COALESCE(MAX(pos),0)+1 FROM plan_habit))",
                    (id, name, "num" if kind == "num" else "yes", goal, unit[:16], 5 if unit.startswith("min") else 1))
    if goal: c.execute("UPDATE plan_habit SET goal=? WHERE id=? AND kind='num'", (goal, id))
    c.commit()
    return next(h for h in all_() if h["id"] == id)


def edit(id: str, goal: float | None = None, gone: bool | None = None):
    if goal is not None: _c().execute("UPDATE plan_habit SET goal=? WHERE id=?", (goal or None, id))
    if gone is not None: _c().execute("UPDATE plan_habit SET gone=? WHERE id=?", (int(gone), id))
    _c().commit()


def say(h: dict, day_word: str = "") -> str:
    v = h["value"]
    if h["kind"] == "yes": s = f"{h['name']}: {'not answered yet' if v is None else 'yes' if v else 'no'}"
    else: s = f"{h['name']}: {v or 0:g}" + (f" of {h['goal']:g}" if h["goal"] else "") + (f" {h['unit']}" if h["unit"] else "")
    return s + (f" {day_word}" if day_word else "") + "."


# ── what people say ────────────────────────────────────────────────────
_root = lambda w: re.sub(r"(?:tion|ting|ing|ated|ate|ed|es|e|s)$", "", w) if len(w) > 4 else w


def named(words: str) -> dict | None:
    want = {_root(w) for w in re.findall(r"[a-z0-9]+", words.lower())} - {"my", "the", "a", "an", "some", "any", "did", "do", "today"}
    hits = [h for h in all_() if (have := {_root(w) for w in re.findall(r"[a-z0-9]+", h["name"].lower())}) and have <= want and len(want) <= len(have) + 1]
    return hits[0] if len(hits) == 1 else None


_N = r"(?P<n>\d+(?:\.\d+)?|an?|half an?)"
_I = r"^(?:yes,? )?i(?:'ve| have)? (?:just |also |already )*"
_WHEN = r"(?:\s+(?:today|yesterday|last night|this morning|so far))*[.! ]*$"
_MOVED = re.compile(_I + r"(?:did (?:some |my )?)?(?P<w>exercised?|exercises?|worked out|work ?out|trained|jogged|ran|swam|cycled|walked|yoga|cardio|played (?:football|cricket|badminton|tennis|basketball))(?P<r>\b.*)$", re.I)
_WATER = re.compile(r"^(?:" + _I[1:] + r"(?:drank|drunk|had) )?(?:" + _N + r"\s*(?P<u>glass(?:es)?|cups?|bottles?|lit(?:er|re)s?|l|ml)\s*(?:of )?)?water" + _WHEN, re.I)
_SLEPT = re.compile(_I + r"(?:slept|sleep) (?:for )?(?:about |around )?(?P<n>\d+(?:\.\d+)?)(?P<h1> and a half)?\s*(?:hours?|hrs?|h)(?P<half> and (?:a )?half)?" + _WHEN, re.I)
_GOAL = re.compile(r"^(?:please )?(?:set |make |change )?(?:my )?(?P<h>[a-z][a-z \-]{1,30}?) (?:goal|target)(?: to| is| =|:)? (?P<n>\d+(?:\.\d+)?)\s*[a-z]*[.! ]*$", re.I)
_TRACK = re.compile(r"^(?:please )?(?:start tracking|track|add (?:a |the )?(?:new )?(?:daily )?(?:habit|tracker)(?: for)?:?|new (?:daily )?habit:?)\s+(?:my )?(?P<h>[a-z][\w \-]{1,38}?)(?P<d> (?:every day|daily|each day))?(?:,? (?:with )?(?:a )?(?:goal|target)(?: of|:)? (?P<n>\d+(?:\.\d+)?)\s*(?P<u>[a-z]*))?[.! ]*$", re.I)
_UNTRACK = re.compile(r"^(?:please )?(?:stop tracking|untrack|(?:remove|delete) (?:the |my )?(?:habit|tracker))\s+(?P<h>.+?)[.! ]*$", re.I)
_ASK = re.compile(r"^(?:did i|have i|how (?:much|many|long)(?: \w+(?= did i| have i))?(?: did i| have i)?) (?P<h>[a-z][\w \-]{1,40}?)(?P<w> this week| in (?:this|the last) week)?(?: today| so far| yet| done)*[?. ]*$", re.I)
_YESNO = re.compile(r"^(?:yes,? )?i(?:'ve| have)? ?(?P<not>did not|didn'?t|haven'?t|have not|not|skipped)?\s*(?:just |already )*(?:did |do |done |took |take |taken |finished |had )?(?P<h>[a-z][\w \-]{1,40}?)" + _WHEN, re.I)
_SHORT = re.compile(r"^(?P<h>[a-z][\w \-]{1,38}?)\s*(?::|-|=)?\s+(?:(?P<yes>yes|done)|(?P<no>no|not done|skipped)|(?P<n>\d+(?:\.\d+)?)\s*(?P<u>[a-z]*))[.! ]*$", re.I)


def understand(t: str, minutes, page: bool) -> dict | None:
    """`minutes`: reads “half an hour”. `page`: said on the Today page, where short words are clear enough."""
    if re.search(r"\byesterday\b|\blast night\b", t, re.I) and not re.search(r"\bslept\b", t, re.I): day = -1
    else: day = 0
    num = lambda s: 1.0 if not s or s.lower() in ("a", "an") else 0.5 if s.lower().startswith("half") else float(s)
    if (m := _MOVED.match(t)) and "?" not in t:
        rest = re.sub(r"\b(?:for|about|around|today|yesterday|this morning|just now|in the (?:morning|evening|gym)|at the gym|at home|in the park|outside|with (?:my )?friends?|\d+(?:\.\d+)? ?(?:km|kilomet\w+)|some)\b", " ", m["r"], flags=re.I)
        long = minutes(rest)
        left = re.sub(r"\d+(?:\.\d+)?\s*(?:hours?|hrs?|minutes?|mins?|h|m)?\b|half an hour|an hour|and a half|and|[.!, ]", "", rest, flags=re.I)
        if not left.strip(): return {"do": "moved", "word": m["w"], "mins": long, "back": day}
    if (m := _WATER.match(t)) and (m["n"] or m["u"] or re.match(r"^(?:yes,? )?i\b", t, re.I)):
        u = (m["u"] or "glass").lower()
        n = num(m["n"]) * (4 if u.startswith("l") else 2 if u.startswith("bottle") else 1 / 250 if u == "ml" else 1)      # a glass is 250 ml, a bottle half a litre
        return {"do": "habit", "id": "water", "add": round(n, 1), "back": day} if any(h["id"] == "water" for h in all_()) else None
    if (m := _SLEPT.match(t)) and any(h["id"] == "sleep" for h in all_()): return {"do": "habit", "id": "sleep", "set": float(m["n"]) + (0.5 if m["half"] or m["h1"] else 0), "back": 0}
    if (m := _UNTRACK.match(t)) and (h := named(m["h"])): return {"do": "habit-", "id": h["id"]}
    if (m := _GOAL.match(t)) and (h := named(m["h"])) and h["kind"] == "num": return {"do": "habitgoal", "id": h["id"], "goal": float(m["n"])}
    if (m := _TRACK.match(t)) and (page or m["d"] or m["n"] or re.search(r"\bhabit\b|\btracker\b", t, re.I)):
        return {"do": "habit+", "name": m["h"], "kind": "num" if m["n"] else "yes", "goal": float(m["n"]) if m["n"] else None, "unit": m["u"] or ""}
    if (m := _ASK.match(t)) and (h := named(re.sub(r"\b(?:minutes|hours|glasses|days|times|of)\b", "", m["h"]))): return {"do": "habit?", "id": h["id"], "week": bool(m["w"])}
    if "?" in t: return None
    if (m := _YESNO.match(t)) and (h := named(m["h"])):
        if h["kind"] == "yes": return {"do": "habit", "id": h["id"], "set": 0 if m["not"] else 1, "back": day}
        if m["not"]: return {"do": "habit", "id": h["id"], "set": 0, "back": day}
    if page and (m := _SHORT.match(t)) and (h := named(m["h"])):
        if m["n"] and h["kind"] == "num":
            n = float(m["n"]) * (60 if h["unit"].startswith("min") and (m["u"] or "").lower() in ("h", "hour", "hours") else 1)
            return {"do": "habit", "id": h["id"], "set": n, "back": day}
        if not m["n"] and (h["kind"] == "yes" or m["no"]): return {"do": "habit", "id": h["id"], "set": 1 if m["yes"] else 0, "back": day}
    return None
