"""
The day planner: tasks in time slots, what is done, and what was eaten.

    “plan my day: study 2 hours, gym at 6, call mom, important: finish the report”

Words are read by rules first. A local model helps only with long prose, and
only to take the tasks out of it: nothing it says counts unless the user's own
words say it too. Where a task goes in the day is worked out here, never by a
model. What is in a food comes from a table (foods.json, USDA FoodData Central)
or from the user. Only for food that neither knows, and for photos, a local model
estimates; such lines are marked, and a photo counts only after a yes.
"""
import datetime as dt, json, pathlib, re, threading, time

from core import evening, habits, span
from core.store import db

STEP, BREATH = 15, 10                       # the grid of the day, and the pause between two tasks (minutes)
TOP, NORMAL, LOW = 1, 2, 3
# goals until the user sets their own: the daily values on US food labels (FDA)
DEFAULTS = {"start": 7 * 60, "end": 22 * 60 + 30, "protein": 50, "fibre": 28, "kcal": 0, "model": "auto", "remind": True, "food_ask": True, "speak": False, "bed": 23 * 60, "bed_ask": True}
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]

_ready = threading.local()


def _c():
    c = db.conn()
    if getattr(_ready, "c", None) is not c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS plan_items (id TEXT PRIMARY KEY, day TEXT NOT NULL, title TEXT NOT NULL, start INTEGER, mins INTEGER NOT NULL,
            priority INTEGER NOT NULL DEFAULT 2, fixed INTEGER NOT NULL DEFAULT 0, lo INTEGER, hi INTEGER, done_at REAL, series TEXT,
            gone INTEGER NOT NULL DEFAULT 0, created_at REAL NOT NULL);
        CREATE INDEX IF NOT EXISTS plan_items_day ON plan_items(day);
        CREATE TABLE IF NOT EXISTS plan_series (id TEXT PRIMARY KEY, title TEXT NOT NULL, start INTEGER, mins INTEGER NOT NULL, priority INTEGER NOT NULL,
            lo INTEGER, hi INTEGER, days TEXT NOT NULL, since TEXT NOT NULL, until TEXT);
        CREATE TABLE IF NOT EXISTS plan_food (id TEXT PRIMARY KEY, day TEXT NOT NULL, at INTEGER NOT NULL, name TEXT NOT NULL, amount TEXT NOT NULL,
            protein REAL NOT NULL, fibre REAL NOT NULL, kcal REAL, created_at REAL NOT NULL);
        CREATE INDEX IF NOT EXISTS plan_food_day ON plan_food(day);
        CREATE TABLE IF NOT EXISTS plan_my_food (name TEXT PRIMARY KEY, protein REAL NOT NULL, fibre REAL NOT NULL, kcal REAL);
        """)
        # tables from before calories, junk and estimates were kept
        for table, cols in {"plan_food": ("junk INTEGER NOT NULL DEFAULT 0", "est INTEGER NOT NULL DEFAULT 0", "bare INTEGER NOT NULL DEFAULT 0")}.items():
            have = {x["name"] for x in c.execute(f"PRAGMA table_info({table})").fetchall()}
            for col in cols:
                if col.split()[0] not in have: c.execute(f"ALTER TABLE {table} ADD COLUMN {col}")
        c.execute("CREATE TABLE IF NOT EXISTS plan_junk (name TEXT PRIMARY KEY, junk INTEGER NOT NULL)")
        c.commit()
        _ready.c = c
    return c


def settings() -> dict:
    return {**DEFAULTS, **(db.kv_get("plan", {}) or {})}


def configure(**new) -> dict:
    s = settings()
    for k, v in new.items():
        if k not in DEFAULTS or v is None:
            continue
        s[k] = bool(v) if isinstance(DEFAULTS[k], bool) else str(v)[:120] if isinstance(DEFAULTS[k], str) else int(v)
    s["start"] = max(0, min(s["start"], 22 * 60)); s["end"] = max(s["start"] + 60, min(s["end"], 24 * 60))
    s["protein"] = max(1, min(s["protein"], 500)); s["fibre"] = max(1, min(s["fibre"], 200)); s["kcal"] = max(0, min(s["kcal"], 20000))      # 0: no goal for calories
    s["bed"] = max(evening.EARLIEST, min(s["bed"], evening.LATEST))
    db.kv_set("plan", s)
    return s


# ── words into times ───────────────────────────────────────────────────
_NUM = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve".split())}
_NUM |= {"fifteen": 15, "twenty": 20, "thirty": 30, "forty five": 45, "forty-five": 45, "forty": 40, "fifty": 50, "sixty": 60, "ninety": 90}
_WORDNUM = "|".join(sorted(_NUM, key=len, reverse=True))
_PART = {"morning": (None, 12 * 60), "afternoon": (12 * 60, 17 * 60), "evening": (17 * 60, 21 * 60 + 30), "tonight": (19 * 60, 24 * 60), "night": (19 * 60, 24 * 60)}
_CLOCK = r"(?P<{0}h>\d{{1,2}})(?:[:.](?P<{0}m>\d{{2}}))?\s*(?P<{0}a>a\.?m\b\.?|p\.?m\b\.?|o'?clock)?"
_RANGE = re.compile(r"\b(?:from |between |at )?" + _CLOCK.format("x") + r"\s*(?:-|–|to|till|until|and)\s*" + _CLOCK.format("y") + r"(?!\s*(?:min|hour|hr|h\b|\d))", re.I)
_AT = re.compile(r"(?P<pre>\b(?:at|by|before|around|about|after|from|until|till|to|@)\s*|@\s*)?\b" + _CLOCK.format("x") + r"(?!\s*(?:min|hour|hr|h\b|%|\d|/|times|km|pages|g\b))", re.I)
_LONG = re.compile(r"\b(?:for |about |takes? )*(?:(?P<h>\d+(?:\.\d+)?)\s*(?:hours?|hrs?|h)\b(?:\s*(?:and )?(?P<hm>\d{1,2})\s*(?:minutes?|mins?|m)\b|\s*and (?:a )?(?P<half>half))?|(?P<m>\d{1,3})\s*(?:minutes?|mins?)\b)", re.I)
_USUAL = [(r"call|phone|ring|text|email|mail|reply|message|water|medicine|tablet|pill|bed\b", 15), (r"breakfast|snack|tea|coffee|shower|bath|meditat|pray|walk", 30),
          (r"lunch|dinner|cook|shop|groceries|clean|laundry", 45), (r"gym|workout|work out|exercise|run|swim|yoga|study|revis|class|lecture|practi[cs]e|homework|assignment|report|project|movie|code|coding", 60)]


def _say_numbers(t: str) -> str:
    t = re.sub(r"\bhalf past (\d{1,2}|" + _WORDNUM + r")\b", lambda m: f"{_NUM.get(m[1].lower(), m[1])}:30", t, flags=re.I)
    t = re.sub(r"\bquarter past (\d{1,2}|" + _WORDNUM + r")\b", lambda m: f"{_NUM.get(m[1].lower(), m[1])}:15", t, flags=re.I)
    t = re.sub(r"\b(?:an|one) hour and a half\b|\bone and a half hours?\b", "90 minutes", t, flags=re.I)
    t = re.sub(r"\bhalf an? hour\b|\bhalf hour\b", "30 minutes", t, flags=re.I)
    t = re.sub(r"\ban hour\b", "1 hour", t, flags=re.I)
    t = re.sub(r"\b(?:a )?couple of hours\b", "2 hours", t, flags=re.I)
    # number words only where a number belongs: “at seven”, “two hours”, “seven pm”
    t = re.sub(r"\b(at|by|before|after|around|from|until|till|to|for)\s+(" + _WORDNUM + r")\b(?=\s*(?:$|[,.;]|am\b|pm\b|a\.m|p\.m|o'?clock|to\b|until\b|till\b|in the\b|tonight|tomorrow|today|every|and\b))", lambda m: f"{m[1]} {_NUM[m[2].lower()]}", t, flags=re.I)
    t = re.sub(r"\b(" + _WORDNUM + r")(?=[\s-]*(?:hours?|hrs?|minutes?|mins?|am\b|pm\b|a\.m|p\.m|o'?clock))", lambda m: str(_NUM[m[1].lower()]), t, flags=re.I)
    said = lambda clock: lambda m: f"{m[1] or 'at'} {clock}"
    t = re.sub(r"\b(?:(at|by|before|after|around|from|until|till|to)\s+)?(?:noon|midday)\b", said("12:00 pm"), t, flags=re.I)
    return re.sub(r"\b(?:(at|by|before|around|until|till|to)\s+)?midnight\b", said("11:59 pm"), t, flags=re.I)


def _minutes(h: int, m: int, ap: str, part: str, now: int, today: bool) -> int | None:
    if h > 24 or m > 59:
        return None
    ap = (ap or "").lower().replace(".", "")
    if ap == "pm": return (h % 12) * 60 + m + 720
    if ap == "am": return (h % 12) * 60 + m
    if h > 12 or h == 0: return min(h * 60 + m, 1439)
    early, late = (h % 12) * 60 + m, (h % 12) * 60 + m + 720
    if part == "morning": return early if h != 12 else late
    if part in ("afternoon", "evening", "tonight", "night"): return late
    if today:                                   # “at 7”, said at eight in the morning, is this evening
        return next((t for t in (early, late) if t >= now and t >= 5 * 60), late)
    return late if h < 7 or h == 12 else early


def _day(text: str, now: dt.datetime) -> tuple[str | None, str]:
    """→ (the day named in the text, the text without it)"""
    low, today = text.lower(), now.date()
    def out(d, m): return d.isoformat(), (text[:m.start()] + " " + text[m.end():]).strip()
    if m := re.search(r"\b(?:on |for )?(?:the )?day after tomorrow\b", low): return out(today + dt.timedelta(2), m)
    if m := re.search(r"\b(?:on |for |by )?tomorrow(?:'?s)?\b", low): return out(today + dt.timedelta(1), m)
    if m := re.search(r"\b(?:for )?today(?:'?s)?\b", low): return out(today, m)
    if m := re.search(r"\b(?:on |for )?(20\d\d-\d\d-\d\d)\b", low):
        try: return out(dt.date.fromisoformat(m[1]), m)
        except ValueError: pass
    names = "|".join(x[:3] + "(?:" + x[3:] + ")?" for x in MONTHS)
    for pat, a, b in ((rf"\b(?:on |for )?(?:the )?(\d{{1,2}})(?:st|nd|rd|th)?(?: of)? ({names})\b", 1, 2), (rf"\b(?:on |for )?({names}) (\d{{1,2}})(?:st|nd|rd|th)?\b", 2, 1)):
        if m := re.search(pat, low):
            try:
                d = dt.date(today.year, next(i for i, x in enumerate(MONTHS, 1) if x.startswith(m[b][:3])), int(m[a]))
                return out(d if d >= today else d.replace(year=d.year + 1), m)
            except ValueError: pass
    if m := re.search(r"\b(?:on |for |this |next |coming )+(" + "|".join(DAYS) + r")\b", low):
        return out(today + dt.timedelta((DAYS.index(m[1]) - today.weekday()) % 7 or 7), m)
    if m := re.search(r"(?<=\w )(" + "|".join(DAYS) + r")(?=\s*(?:$|[,.;!]|(?:at|by|from|around|after|before|for)\b|\d|(?:morning|afternoon|evening|night)\b))", low):      # “study tuesday at 5”
        return out(today + dt.timedelta((DAYS.index(m[1]) - today.weekday()) % 7 or 7), m)
    if m := re.search(r"\b(?:on |for |in )?next week\b", low): return out(today + dt.timedelta(7 - today.weekday()), m)
    if m := re.search(r"\b(?:on |for |at )?(?:this|the) weekend\b", low): return out(today if today.weekday() > 4 else today + dt.timedelta(5 - today.weekday()), m)
    return None, text


def _repeat(text: str) -> tuple[str, str]:
    """→ (weekdays as “0123456”, the text without them)"""
    low = text.lower()
    if m := re.search(r"\b(?:every|each|on) (?:working day|week ?days?)\b", low): return "01234", text[:m.start()] + " " + text[m.end():]
    if m := re.search(r"\b(?:every|each|on) weekends?\b", low): return "56", text[:m.start()] + " " + text[m.end():]
    if m := re.search(r"\b(?:every|each) (?:single )?day\b|\bdaily\b", low): return "0123456", text[:m.start()] + " " + text[m.end():]
    if m := re.search(r"\b(?:every|each) (?=morning|afternoon|evening|night)", low): return "0123456", text[:m.start()] + " in the " + text[m.end():]
    one = "(?:" + "|".join(DAYS) + ")"
    if (m := re.search(rf"\b(?:every|each) ({one}s?(?:(?:,| and|, and| &) (?:every )?{one}s?)*)\b", low)) or (m := re.search(rf"\b(?:on )?({one}s(?:(?:,| and|, and| &) (?:on )?{one}s)*)\b", low)):
        return "".join(sorted(str(DAYS.index(d)) for d in set(re.findall(one, m[1])))), text[:m.start()] + " " + text[m.end():]
    return "", text


_TOP = re.compile(r"\b(?:(?:it'?s |it is |this is |very |really |most |is )*(?:important|urgent)(?:ly)?|(?:my |as |a )*(?:top|high(?:est)?|first|number one) priority|asap|first of all|must do)\b:?|!+", re.I)
_LOWP = re.compile(r"\b(?:if (?:there is|there'?s|i have|i get)(?: any| some)? time(?: left)?|(?:with |as )?low(?:est)? priority|optional(?:ly)?|maybe|not (?:so |that )?(?:important|urgent))\b:?", re.I)
_LEAD = re.compile(r"^(?:[\s\-*•·]+|\d+[.)]\s+|(?:and|then|also|after that|next|please|so|first|finally|okay|ok)\b[\s,:]*|(?:today|tomorrow),?\s+(?=i\b)|"
                   r"(?:i|we)(?:'ll| will|'d| would)?\s+(?:also\s+)?(?:need|have|want|must|should|got|like|plan|am going|'m going|going)?(?:\s+to\b|\s+(?=\w))|"
                   r"remind me (?:to|about|of|that i have)?\s*|don'?t (?:let me )?forget (?:to|about)?\s*|(?:add|put|schedule|note)\s+(?:a |an |the )?(?:task|reminder|slot)?\s*(?:to |for |:)?\s*|to\s+|my\s+(?=\w+$))", re.I)
_TAIL = re.compile(r"[\s,.;:\-]+$|\s+(?:to|in|into|on|onto|for) (?:my |the )?(?:day|calendar|tasks?|task list|to-?do(?: list)?|timetable|time table|schedule|plan|planner|list|routine)$|\s+(?:at|on|for|in|by|from|around|to|of|and|then|with|every|the|is|it'?s)$", re.I)
_VERBS = (r"study|read|write|finish|complete|submit|call|phone|email|reply|buy|get|go|gym|run|walk|cook|clean|wash|pay|meet|attend|watch|practi[cs]e|revise|review|prepare|pack|work|code|"
          r"exercise|workout|do|make|have|eat|sleep|rest|visit|book|send|check|fix|learn|play|meditate|pray|shop|pick|drop|take|start|plan|breakfast|lunch|dinner|meeting|class|yoga|shower|laundry|homework|assignment|then|important|urgent")


def _pieces(text: str) -> list[str]:
    text = re.sub(r"\b(a|p)\.m\.?", r"\1m", text, flags=re.I)
    text = span.glue(re.sub(r"(?<=\d),(?=\d{3}\b)", "", text))
    out = []
    for part in re.split(r"[\n;]+|,|\.\s+|\bafter that\b|\bthen\b", text, flags=re.I):
        halves = re.split(r"\s+and\s+(?=(?:also\s+|then\s+|i\s+|to\s+|a\s+|my\s+)*(?:" + _VERBS + r")\b)", part, flags=re.I)
        out += halves
    # a piece that only says when or how belongs to the one before: “gym, at 6 pm”, “the report, it's urgent”
    joined: list[str] = []
    for p in out:
        if not p.strip(" .,-*•"):
            continue
        if joined and not _title(p):
            joined[-1] += " " + p
        else:
            joined.append(p)
    return joined


def _title(piece: str) -> str:
    return _one(piece, dt.datetime(2026, 1, 5, 9), "2026-01-05")["title"]


def _one(piece: str, now: dt.datetime, day: str) -> dict:
    t = " " + _say_numbers(piece.strip()) + " "
    days, t = _repeat(t)
    many, t = span.read(t, days, now, day, _load)
    if many: days, day = many["days"], many["since"]
    else:
        named, t = _day(t, now)
        day = named or day
    pr = NORMAL
    if _LOWP.search(t): pr, t = LOW, _LOWP.sub(" ", t)
    elif _TOP.search(t): pr, t = TOP, _TOP.sub(" ", t)
    part = ""
    if m := re.search(r"\b(?:in the |at |this |during the )?(morning|afternoon|evening|tonight|night)\b", t, re.I):
        part, t = m[1].lower(), t[:m.start()] + " " + t[m.end():]
    if not part and re.search(r"\b(?:wake|waking|get) up\b|\bbreakfast\b", t, re.I) and re.search(r"\d", t): part = "morning"
    today, clock = day == now.date().isoformat(), now.hour * 60 + now.minute
    start = mins = lo = hi = None
    if m := _LONG.search(t):
        mins = int(m["m"]) if m["m"] else int(float(m["h"]) * 60) + int(m["hm"] or 0) + (30 if m["half"] else 0)
        t = t[:m.start()] + " " + t[m.end():]
    if (m := _RANGE.search(t)) and int(m["xh"]) < 25 and int(m["yh"]) < 25:
        ap = m["xa"] or (m["ya"] if (m["ya"] or "").lower().startswith("p") and int(m["xh"]) <= int(m["yh"]) % 12 + (12 if int(m["yh"]) == 12 else 0) and int(m["xh"]) != 12 else "") or ""
        start = _minutes(int(m["xh"]), int(m["xm"] or 0), ap, part, clock, today)
        end = _minutes(int(m["yh"]), int(m["ym"] or 0), m["ya"] or "", part, start or 0, True)
        if start is not None and end is not None:
            mins = mins or (end - start) % 1440 or None
            t = t[:m.start()] + " " + t[m.end():]
        else: start = None
    if start is None:
        for m in _AT.finditer(t):
            pre = (m["pre"] or "").strip().lower()
            if not (m["xm"] or m["xa"] or pre in ("at", "by", "before", "around", "after", "@", "from", "until", "till")):
                continue
            when = _minutes(int(m["xh"]), int(m["xm"] or 0), m["xa"] or "", part, clock, today)
            if when is None: continue
            if pre in ("by", "before", "until", "till"): hi = when
            elif pre == "after": lo = when
            else: start = when
            t = t[:m.start()] + " " + t[m.end():]
            break
    if part and start is None and hi is None and lo is None:
        lo, hi = _PART[part]
    title = re.sub(r"\s+", " ", t).strip()
    for _ in range(6):
        new = _TAIL.sub("", _LEAD.sub("", title)).strip(" ,.;:-")
        if new == title: break
        title = new
    title = title[:1].upper() + title[1:120]
    if mins is None:
        mins = next((m for pat, m in _USUAL if re.search(r"\b(?:" + pat + ")", title, re.I)), 30)
    until = many["until"] if many else None
    if until and day == now.date().isoformat() and start is not None and start < clock:       # that time is over today
        first = now.date() + dt.timedelta(1)
        if many.get("list"): until = max(until, (first + dt.timedelta(7)).isoformat())         # “monday and friday” still means both
        day = first.isoformat()
        if day >= until: until = (first + dt.timedelta(1)).isoformat()
    return {"title": title, "start": start, "mins": max(5, min(int(mins), 720)), "priority": pr, "days": days, "day": day, "lo": lo, "hi": hi, "until": until, **({"picked": True} if many and many.get("picked") else {})}


def _load(d: dt.date) -> int:
    """Minutes already planned for a day, repeating tasks that nobody has opened yet included."""
    c, day = _c(), d.isoformat()
    n = c.execute("SELECT COALESCE(SUM(mins),0) n FROM plan_items WHERE day=? AND gone=0", (day,)).fetchone()["n"]
    for s in c.execute("SELECT id, days, mins FROM plan_series WHERE since<=? AND (until IS NULL OR until>?)", (day, day)).fetchall():
        if str(d.weekday()) in s["days"] and not c.execute("SELECT 1 FROM plan_items WHERE series=? AND day=?", (s["id"], day)).fetchone(): n += s["mins"]
    return n


def read(text: str, now: dt.datetime | None = None, day: str = "") -> list[dict]:
    """The tasks in a sentence or a list, by rules alone."""
    now = now or dt.datetime.now()
    day = day or now.date().isoformat()
    text, names = span.glue(text), "|".join(DAYS)
    several = len(re.findall(rf"\b(?:{names})\b", text, re.I)) > 1
    head = re.match(rf"\s*(?P<l>(?:on )?(?:today|tomorrow|{names})(?: & (?:today|tomorrow|{names}))+)\s*[:,\-–]\s*(?=\S)", text, re.I)
    if head:                                        # “monday & friday: gym, study”: for each of them
        got = [_one(f"{p} on {re.sub('^on ', '', head['l'].strip(), flags=re.I)}" if not re.search(rf"\b(?:every|daily|{names})\b", p, re.I) else p, now, day) for p in _pieces(text[head.end():])]
        return [g for g in got if re.search(r"\w{2}", g["title"])][:40]
    head = re.match(rf"\s*(?:(?:for|on|this|next|coming) )*(?:(?:the )?day after tomorrow|today|tomorrow|(?P<w>{names})(?P<c>\s*:(?=\s))?)(?:'?s)?(?!\w)(?! &)(?!{span._TO}{span._ONE})", text, re.I)
    if head and (not head["w"] or head["c"] or not several and re.match(r"\s*(?:for|on|this|next|coming) ", head[0], re.I)):      # a day at the very start is for all of it
        named, _ = _day("x " + head[0].rstrip(" :"), now)
        if named and not re.match(r"\s*(?:and|&)\s+(?:on )?(?:today|tomorrow)", text[head.end():], re.I): day, text = named, re.sub(r"^\s*[:,]\s*", "", text[head.end():])
    got = []
    for p in _pieces(text):
        if several and (m := re.match(rf"\s*(?P<w>{names})\s*[:\-–]?\s+(?=\w)(?!(?:to|till|until|and|at|by)\b)", p, re.I)) and " & " not in p: p = p[m.end():] + " on " + m["w"]       # “monday gym, tuesday study”
        got.append(_one(p, now, day))
    return [g for g in got if re.search(r"\w{2}", g["title"])][:40]


# ── long prose: a local model takes the tasks out, the user's words decide ──
SCHEMA = {"type": "object", "properties": {"tasks": {"type": "array", "maxItems": 20, "items": {"type": "object", "properties": {
    "title": {"type": "string", "maxLength": 80}, "words": {"type": "string", "maxLength": 200}}, "required": ["title", "words"]}}}, "required": ["tasks"]}
SYSTEM = """You take the tasks out of what a person says about their day. Another program puts them into time slots, so you do not choose times.

For each thing the person still has to do, give:
- title: two to six words, starting with what to do. "Finish the lab report", "Call the bank".
- words: the exact part of their text about this task, copied word for word, with every time, duration, day or list of days ("on Monday and Friday", "for the next 5 days", "every day until 10 January"), and word like important or urgent that belongs to it.

Rules:
- Only things they say they want or need to do. Never add ideas, breaks, meals or advice of your own.
- Not things they already did, and not feelings, reasons or background.
- One task each. "Study maths and physics" is two tasks only if they get separate times.
- Keep the person's own order. If there is nothing to do in the text, give an empty list."""


def is_prose(text: str, got: list[dict]) -> bool:
    return len(text) > 60 and any(len(g["title"].split()) > 8 for g in got)


def checked(text: str, answer: dict, now: dt.datetime, day: str) -> list[dict]:
    """What the model took out, kept only where the user's text really says it."""
    said = lambda s: set(re.findall(r"[a-z0-9]{3,}", s.lower()))
    all_, out = said(text), []
    flat = re.sub(r"\s+", " ", text.lower())
    for t in answer.get("tasks", []):
        title, words = str(t.get("title", "")).strip(), re.sub(r"\s+", " ", str(t.get("words", "")).strip())
        have = said(title)
        if not have or len(have & all_) < 0.6 * len(have):
            continue
        g = _one(words, now, day) if words and words.lower().strip(" .,") in flat else _one(title, now, day)
        g["title"] = (title[:1].upper() + title[1:])[:80]
        out.append(g)
    return out


# ── the day ────────────────────────────────────────────────────────────
def _row(r) -> dict:
    return {k: r[k] for k in ("id", "day", "title", "start", "mins", "priority", "fixed", "lo", "hi", "done_at", "series")}


def _unfold(day: str, today: str):
    """Put what repeats onto this day, once. Not onto days that are over."""
    if day < today: return
    c, wd = _c(), str(dt.date.fromisoformat(day).weekday())
    for s in c.execute("SELECT * FROM plan_series WHERE since<=? AND (until IS NULL OR until>?) ORDER BY rowid DESC", (day, day)).fetchall():
        # said again for some days, with another time: there the newer one counts
        if wd in s["days"] and not _DOSE.search(s["title"]) and any(_core(i["title"]) == _core(s["title"]) for i in c.execute("SELECT title FROM plan_items WHERE day=? AND gone=0 AND COALESCE(series,'')<>?", (day, s["id"])).fetchall()): continue
        if wd in s["days"] and not c.execute("SELECT 1 FROM plan_items WHERE series=? AND day=?", (s["id"], day)).fetchone():
            c.execute("INSERT INTO plan_items (id,day,title,start,mins,priority,fixed,lo,hi,series,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                      (db.nid(), day, s["title"], s["start"], s["mins"], s["priority"], int(s["start"] is not None), s["lo"], s["hi"], s["id"], time.time()))
            c.commit()
            fill(day)


def items(day: str, now: dt.datetime | None = None) -> list[dict]:
    _unfold(day, (now or dt.datetime.now()).date().isoformat())
    rows = _c().execute("SELECT * FROM plan_items WHERE day=? AND gone=0", (day,)).fetchall()
    return sorted((_row(r) for r in rows), key=lambda i: (i["start"] is None, i["start"] or 0, i["priority"]))


def fill(day: str, now: dt.datetime | None = None):
    """Give every open task without a time of its own a slot: what matters most first, nothing in the past, nothing on top of another."""
    now, s, c = now or dt.datetime.now(), settings(), _c()
    clock = now.hour * 60 + now.minute if day == now.date().isoformat() else -1
    if day < now.date().isoformat(): return
    first = max(s["start"], -(-(clock + 1) // STEP) * STEP) if clock >= 0 else s["start"]
    bed = min(evening.bedtime(day), 24 * 60)
    last = next((x for x in (min(s["end"], bed), bed) if first < x), 24 * 60)        # planning late at night still works, up to bedtime
    all_ = [_row(r) for r in c.execute("SELECT * FROM plan_items WHERE day=? AND gone=0 ORDER BY created_at, rowid", (day,)).fetchall()]
    stays = lambda i: i["start"] is not None and (i["fixed"] or i["done_at"] or i["start"] <= clock < i["start"] + i["mins"])
    busy = [(i["start"], i["start"] + i["mins"]) for i in all_ if stays(i) and not i["done_at"]]      # done early: that time is free
    behind = 0
    def slot(mins, lo, hi, pause):
        t = -(-max(first, lo or 0) // STEP) * STEP
        while t + mins <= min(last, hi or last):
            if all(t + mins + pause <= a or t >= b + pause for a, b in busy): return t
            t += STEP
    for i in sorted((i for i in all_ if not stays(i) and not i["done_at"]), key=lambda i: (i["priority"], i["hi"] is None, i["lo"] is None)):
        at = None
        if i["priority"] == LOW and i["lo"] is None and i["hi"] is None: at = slot(i["mins"], behind, None, BREATH)       # after the real work
        for lo, hi in ((i["lo"], i["hi"]), (None, None) if i["hi"] is None or i["lo"] is not None else (None, i["hi"])):    # “in the morning” is a wish, “by 5” a limit
            for pause in (BREATH, 0):
                if at is None: at = slot(i["mins"], lo, hi, pause)
        if at is not None:
            busy.append((at, at + i["mins"]))
            behind = max(behind, at + i["mins"])
        if at != i["start"]: c.execute("UPDATE plan_items SET start=? WHERE id=?", (at, i["id"]))
    c.commit()


_DOSE = re.compile(r"\b(?:medicines?|medication|tablets?|pills?|insulin|drops|syrup|antibiotics?|vitamins?|dose|brush)\b", re.I)      # several times a day on purpose


def _core(title: str) -> tuple:
    """What makes a title the same task: “Gym” and “Go to the gym”."""
    w = re.findall(r"\w+", title.lower())
    return tuple(x for x in w if x not in ("go", "to", "the", "a", "an", "my")) or tuple(w)


def add(drafts: list[dict], now: dt.datetime | None = None) -> list[str]:
    """Put tasks into their days. → their ids"""
    now, c, ids, days, mine = now or dt.datetime.now(), _c(), [], set(), []
    today, clock = now.date().isoformat(), now.hour * 60 + now.minute
    for g in drafts:
        start, day, series = g.get("start"), g["day"], None
        if g.get("days"):
            series = db.nid()
            c.execute("INSERT INTO plan_series (id,title,start,mins,priority,lo,hi,days,since,until) VALUES (?,?,?,?,?,?,?,?,?,?)",
                      (series, g["title"], start, g["mins"], g["priority"], g.get("lo"), g.get("hi"), g["days"], day, g.get("until")))
            while str(dt.date.fromisoformat(day).weekday()) not in g["days"] or (day == today and start is not None and start < clock):      # its first day still to come
                day = (dt.date.fromisoformat(day) + dt.timedelta(1)).isoformat()
                if g.get("until") and day >= g["until"]: break
            if g.get("until") and day >= g["until"]:                                       # none of its days is left: once, then
                c.execute("DELETE FROM plan_series WHERE id=?", (series,)); series, day = None, max(g["day"], today)
            else:
                c.execute("UPDATE plan_series SET since=? WHERE id=?", (day, series)); g["day"] = day
                for o in c.execute("SELECT * FROM plan_series WHERE id<>? AND (until IS NULL OR until>?)", (series, day)).fetchall():      # the same routine said again: the new one takes its place
                    if o["id"] in mine or _core(o["title"]) != _core(g["title"]) or _DOSE.search(g["title"]) or not set(o["days"]) <= set(g["days"]): continue
                    if g.get("until") and (not o["until"] or o["until"] > g["until"]): continue
                    stop(o["id"], day); g["instead"] = o["start"]
                mine.append(series)
        if day == today and start is not None and start < clock: start = None              # that time is over: a free slot instead
        c.commit(); _unfold(day, today)
        same = next((i for i in c.execute("SELECT id, title, start, series FROM plan_items WHERE day=? AND gone=0 AND done_at IS NULL", (day,)).fetchall()
                     if _core(i["title"]) == _core(g["title"]) and not (start is not None and i["start"] not in (None, start) and (i["id"] in ids or _DOSE.search(g["title"])))), None)
        if same:                                                                           # said again, with a new time: the same task
            c.execute("UPDATE plan_items SET start=COALESCE(?,start), fixed=MAX(fixed,?), mins=?, priority=?, series=COALESCE(?,series) WHERE id=?",
                      (start, int(start is not None), g["mins"], g["priority"], series, same["id"]))
            ids.append(same["id"])
        else:
            ids.append(db.nid())
            c.execute("INSERT INTO plan_items (id,day,title,start,mins,priority,fixed,lo,hi,series,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                      (ids[-1], day, g["title"], start, g["mins"], g["priority"], int(start is not None), g.get("lo"), g.get("hi"), series, time.time()))
        days.add(day)
    c.commit()
    for d in days: fill(d, now)
    return ids


def get(id: str) -> dict | None:
    r = _c().execute("SELECT * FROM plan_items WHERE id=?", (id,)).fetchone()
    return _row(r) if r else None


def change(id: str, now: dt.datetime | None = None, **new) -> dict | None:
    """Tick, move, rename, re-rank or remove one task. `start` set by hand stays; `free` hands it back to the planner."""
    i, c, now = get(id), _c(), now or dt.datetime.now()
    if not i: return None
    if "done" in new:
        c.execute("UPDATE plan_items SET done_at=? WHERE id=?", (time.time() if new["done"] else None, id)); c.commit()
        return get(id)                              # the rest of the day stays where it is
    if new.get("title", "").strip(): c.execute("UPDATE plan_items SET title=? WHERE id=?", (new["title"].strip()[:120], id))
    if new.get("mins"): c.execute("UPDATE plan_items SET mins=? WHERE id=?", (max(5, min(int(new["mins"]), 720)), id))
    if new.get("priority") in (TOP, NORMAL, LOW): c.execute("UPDATE plan_items SET priority=? WHERE id=?", (new["priority"], id))
    if new.get("start") is not None: c.execute("UPDATE plan_items SET start=?, fixed=1 WHERE id=?", (max(0, min(int(new["start"]), 1435)), id))
    if new.get("free"): c.execute("UPDATE plan_items SET fixed=0, start=NULL, lo=NULL, hi=NULL WHERE id=?", (id,))
    if new.get("day") and new["day"] != i["day"]:
        dt.date.fromisoformat(new["day"])
        if i["series"]:                             # today's one moves; the habit stays
            c.execute("INSERT INTO plan_items (id,day,title,mins,priority,series,gone,created_at) VALUES (?,?,?,?,?,?,1,?)", (db.nid(), i["day"], i["title"], i["mins"], i["priority"], i["series"], time.time()))
        c.execute("UPDATE plan_items SET day=?, series=NULL, start=CASE WHEN fixed THEN start END WHERE id=?", (new["day"], id))
    if "gone" in new: c.execute("UPDATE plan_items SET gone=? WHERE id=?", (int(bool(new["gone"])), id))
    if "daily" in new:
        if new["daily"] and not i["series"]:
            s = db.nid(); j = get(id)
            c.execute("INSERT INTO plan_series (id,title,start,mins,priority,lo,hi,days,since) VALUES (?,?,?,?,?,?,?,?,?)",
                      (s, j["title"], j["start"] if j["fixed"] else None, j["mins"], j["priority"], j["lo"], j["hi"], "0123456", j["day"]))
            c.execute("UPDATE plan_items SET series=? WHERE id=?", (s, id))
        elif not new["daily"] and i["series"]: stop(i["series"], i["day"], keep=id)
    c.commit()
    for d in {i["day"], get(id)["day"]}: fill(d, now)
    return get(id)


def when(text: str, id: str, now: dt.datetime | None = None) -> int | None:
    """A time typed for one task."""
    i = get(id)
    return _one("x at " + text, now or dt.datetime.now(), i["day"])["start"] if i else None


def stop(series: str, day: str, keep: str = ""):
    """End a habit from this day on. What was done stays in the past."""
    c = _c()
    c.execute("UPDATE plan_series SET until=? WHERE id=?", (day, series))
    c.execute("UPDATE plan_items SET gone=1 WHERE series=? AND day>=? AND done_at IS NULL AND id<>?", (series, day, keep))
    c.execute("UPDATE plan_items SET series=NULL WHERE id=?", (keep,)); c.commit()


def open_before(day: str) -> list[dict]:
    """What stayed undone in the week before, habits left out: they come again by themselves."""
    since = (dt.date.fromisoformat(day) - dt.timedelta(7)).isoformat()
    return [_row(r) for r in _c().execute("SELECT * FROM plan_items WHERE day<? AND day>=? AND gone=0 AND done_at IS NULL AND series IS NULL ORDER BY day, priority", (day, since)).fetchall()]


def carry(day: str, now: dt.datetime | None = None) -> int:
    left = open_before(day)
    for i in left: _c().execute("UPDATE plan_items SET day=?, fixed=0, start=NULL, lo=NULL, hi=NULL WHERE id=?", (day, i["id"]))
    _c().commit(); fill(day, now)
    return len(left)


def mend(now: dt.datetime | None = None, late: int = 0) -> dict:
    """The day went differently: everything still open moves into the time that is left, what matters first.
    Appointments that are still to come keep their time, unless the user says how late they are."""
    now = now or dt.datetime.now()
    day, clock, c = now.date().isoformat(), now.hour * 60 + now.minute, _c()
    before = {i["id"]: i["start"] for i in items(day, now)}
    for i in items(day, now):
        if i["done_at"] or i["start"] is None: continue
        if i["fixed"] and i["start"] >= clock:
            if late: c.execute("UPDATE plan_items SET start=? WHERE id=?", (min(i["start"] + late, 1435), i["id"]))
        elif i["start"] <= clock or not i["fixed"]:
            c.execute("UPDATE plan_items SET fixed=0, start=NULL WHERE id=?", (i["id"],))      # “in the evening” still holds
    c.commit()
    fill(day, now + dt.timedelta(minutes=late))
    after = items(day, now)
    return {"moved": [i for i in after if not i["done_at"] and i["start"] is not None and i["start"] != before.get(i["id"])], "none": [i for i in after if i["start"] is None and not i["done_at"]]}


def clashes(day_items: list[dict]) -> list[str]:
    a = sorted((i for i in day_items if i["start"] is not None and not i["done_at"]), key=lambda i: i["start"])
    return [f"{x['title']} and {y['title']}" for x, y in zip(a, a[1:]) if x["start"] + x["mins"] > y["start"]]


def streak(today: str) -> int:
    """Days in a row, up to yesterday or today, on which at least half the plan got done."""
    rows = {r["day"]: (r["n"], r["d"]) for r in _c().execute("SELECT day, COUNT(*) n, SUM(done_at IS NOT NULL) d FROM plan_items WHERE gone=0 AND day<=? GROUP BY day", (today,)).fetchall()}
    good = lambda d: d in rows and rows[d][1] * 2 >= rows[d][0]
    d = dt.date.fromisoformat(today)
    n = int(good(today)); d -= dt.timedelta(1)
    while good(d.isoformat()): n += 1; d -= dt.timedelta(1)
    return n


def view(day: str = "", now: dt.datetime | None = None) -> dict:
    now = now or dt.datetime.now()
    today = now.date().isoformat()
    day = day or today
    its, month = items(day, now), day[:7]
    marks = {r["day"]: [r["n"], r["d"]] for r in _c().execute("SELECT day, COUNT(*) n, SUM(done_at IS NOT NULL) d FROM plan_items WHERE gone=0 AND day LIKE ? GROUP BY day", (month + "%",)).fetchall()}
    for s in _c().execute("SELECT days, since, until FROM plan_series").fetchall():      # habits show on days that nobody has opened yet
        for n in range(1, 32):
            try: d = dt.date.fromisoformat(f"{month}-{n:02d}")
            except ValueError: break
            if d.isoformat() > today and d.isoformat() >= s["since"] and (not s["until"] or d.isoformat() < s["until"]) and str(d.weekday()) in s["days"]: marks.setdefault(d.isoformat(), [1, 0])
    return {"day": day, "today": today, "now": now.hour * 60 + now.minute, "items": its, "clashes": clashes(its), "left": open_before(today) if day == today else [],
            "marks": marks, "streak": streak(today), "food": eaten(day), "habits": habits.view(day), "week": week(day), "draft": draft(), "settings": settings(), "bed": evening.bedtime(evening.night(now)[0])}


def week(day: str) -> dict:
    """Monday to Sunday around this day, one number a day."""
    days, c = habits.week_of(day), _c()
    marks = ",".join("?" * 7)
    t = {r["day"]: r for r in c.execute(f"SELECT day, COUNT(*) n, SUM(done_at IS NOT NULL) d FROM plan_items WHERE gone=0 AND day IN ({marks}) GROUP BY day", days).fetchall()}
    f = {r["day"]: r for r in c.execute(f"SELECT day, SUM(protein) p, SUM(fibre) f, SUM(COALESCE(kcal,0)) k, SUM(junk) j, SUM(junk*COALESCE(kcal,0)) jk FROM plan_food WHERE day IN ({marks}) GROUP BY day", days).fetchall()}
    got = lambda src, k: [round(src[d][k] or 0) if d in src else None for d in days]
    return {"days": days, "tasks": [[t[d]["d"], t[d]["n"]] if d in t else None for d in days], "protein": got(f, "p"), "fibre": got(f, "f"), "kcal": got(f, "k"), "junk": got(f, "j"), "junk_kcal": got(f, "jk")}


def used() -> bool:
    return bool(_c().execute("SELECT 1 FROM plan_items LIMIT 1").fetchone() or _c().execute("SELECT 1 FROM plan_food LIMIT 1").fetchone())


# ── food ───────────────────────────────────────────────────────────────
_foods: list | None = None


def foods() -> list[dict]:
    global _foods
    if _foods is None:
        f = pathlib.Path(__file__).with_name("foods.json")
        _foods = json.loads(f.read_text())["foods"] if f.exists() else []
    return _foods


# words that may follow the name of a food without making it another one: “paneer cubes”, but not “chicken roll”
_AFTER = set("piece pieces slice slices cube cubes stick sticks bowl plate cup glass small medium large big fresh hot cold cooked boiled fried roasted grilled baked raw plain sweet homemade home made style only each food juice water total or so".split()) - {"juice", "water"}


def _find_food(text: str, sure: bool = False) -> dict | None:
    """The food named in the text. The last name counts, then the longest: “paneer pizza” is a pizza, “dal rice” is not rice.
    `sure`: nothing may follow that we do not know, else it is another food (“banana shake”)."""
    low, best = " " + re.sub(r"[^a-z ]+", " ", text.lower()) + " ", None
    mine = [{"name": r["name"], "aka": [], "own": True, "protein": r["protein"], "fibre": r["fibre"], "kcal": r["kcal"]} for r in _c().execute("SELECT * FROM plan_my_food").fetchall()]
    for f in mine + foods():
        for n in [f["name"], *f["aka"]]:
            for m in re.finditer(r"\b" + re.escape(n.lower()) + r"(?:s|es)?\b", low):
                if f.get("not") and set(low[:m.start()].split()[-2:]) & set(f["not"]): continue       # a veg burger is not a hamburger
                if best is None or (m.end(), len(n)) > best[0]: best = ((m.end(), len(n)), f)
    if best and sure and set(low[best[0][0]:].split()) - _AFTER: return None
    return best[1] if best else None


_JUNK = re.compile(r"\b(?:junk|burgers?|pizzas?|fries|chips|crisps|nuggets?|nachos|samosas?|pakoras?|kachori|vada pav|pani ?puri|golgappa|chaat|momos?|cola|coke|pepsi|sprite|fanta|soda|soft drinks?|cold drinks?|energy drinks?|ice ?cream|chocolates?|cand(?:y|ies)|toffees?|cakes?|past(?:ry|ries)|do(?:ugh)?nuts?|cookies|brownies?|gulab jamuns?|jalebis?|laddoos?|barfi|maggi|instant noodles|hot ?dogs?|milk ?shakes?|kurkure|lays)\b", re.I)


def is_junk(name: str, f: dict | None = None) -> bool:
    """What the user called it last time, else what most people call it."""
    r = _c().execute("SELECT junk FROM plan_junk WHERE name=?", (name.lower(),)).fetchone()
    return bool(r["junk"]) if r else bool((f or {}).get("junk")) or bool(_JUNK.search(name))


_AMT = re.compile(r"^\s*(?:about |around |some )?(?P<n>\d+(?:\.\d+)?|\d+/\d+|half(?: an?)?|an?|" + _WORDNUM + r")?\s*(?P<u>g|gm|gms|grams?|kg|ml|cups?|bowls?|katoris?|glass(?:es)?|plates?|slices?|pieces?|scoops?|tablespoons?|tbsps?|teaspoons?|tsps?|spoons?|handfuls?)?\b\s*(?:of )?", re.I)


def weigh(text: str) -> dict | None:
    """“2 rotis” → what is in it. The numbers are the table's; the amount is the user's."""
    f = _find_food(text, True)
    if not f: return None
    m = _AMT.match(_say_numbers(text.strip()))
    raw, unit = (m["n"] or "1").lower(), (m["u"] or "").lower()
    n = 0.5 if raw.startswith("half") else 1.0 if raw in ("a", "an") else float(_NUM[raw]) if raw in _NUM else (lambda a, b: a / b if b else 1.0)(*map(float, raw.split("/"))) if "/" in raw else float(raw)
    if n <= 0 or n > 5000: return None
    say = lambda x: f"{x:g}"
    if f.get("own"):
        return {"name": f["name"], "amount": say(n) + " ×", "protein": n * f["protein"], "fibre": n * f["fibre"], "kcal": None if f["kcal"] is None else n * f["kcal"], "junk": is_junk(f["name"])}
    if re.match(r"g|kg|ml", unit) and not unit.startswith("glass"): grams, amount = n * (1000 if unit == "kg" else 1), f"{say(n)} {'ml' if unit == 'ml' else 'kg' if unit == 'kg' else 'g'}"
    else:
        kind = "tbsp" if re.match(r"tab|tbsp|spoon", unit) else "tsp" if re.match(r"tea|tsp", unit) else "one" if unit.startswith(("katori", "bowl")) else "cup" if re.match(r"cup|glass|plate", unit) else "one"
        per = {"tbsp": 15, "tsp": 5}.get(kind) or f.get("cup" if kind == "cup" else "one") or f.get("one") or f.get("cup")
        grams = n * per
        word = unit or f.get("unit", "")
        if not unit and n > 1 and word: word += "s"
        amount = f"{say(n)} {word}".strip() + f", about {grams:.0f} g"
    return {"name": f["name"], "amount": amount, "protein": grams * f["protein"] / 100, "fibre": grams * f["fibre"] / 100, "kcal": grams * f["kcal"] / 100, "junk": is_junk(f["name"], f)}


def foods_in(text: str) -> tuple[list[dict], list[str]]:
    """→ (the foods we know, with their amounts; the words we do not know)"""
    text = re.sub(r"\b(?:for|at|in|with) (?:my |the )?(?:breakfast|lunch|dinner|snacks?|supper|morning|afternoon|evening)\b|\b(?:today|just now|just|now|also|only|yesterday)\b", " ", text, flags=re.I)
    known, unknown = [], []
    for whole in re.split(r",|;|\n|\bplus\b|&|\.\s", text, flags=re.I):
        parts = [whole] if _is_name(whole) else re.split(r"\band\b|\bwith\b", whole, flags=re.I)      # “bread and butter” may be one food
        for p in parts:
            p = p.strip(" .!")
            if not re.search(r"[a-z]{3}", p, re.I): continue
            w = weigh(p)
            if w: known.append(w)
            else: unknown.append(re.sub(r"\s+", " ", _AMT.sub("", p)).strip() or p)
    return known, unknown


def _is_name(p: str) -> bool:
    f = _find_food(p)
    return bool(f) and any(re.search(r"\b(?:and|with)\b", n) and n.lower() in p.lower() for n in [f["name"], *f["aka"]])


def eat(list_: list[dict], day: str = "", now: dt.datetime | None = None) -> list[str]:
    now, ids = now or dt.datetime.now(), []
    for w in list_:
        ids.append(db.nid())
        _c().execute("INSERT INTO plan_food (id,day,at,name,amount,protein,fibre,kcal,created_at,junk,est,bare) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                     (ids[-1], day or now.date().isoformat(), now.hour * 60 + now.minute, w["name"], w["amount"], w["protein"] or 0, w["fibre"] or 0, w["kcal"], time.time(),
                      int(w.get("junk", False)), int(w.get("est", False)), int(w["protein"] is None)))
    _c().commit()
    return ids


def uneat(id: str):
    _c().execute("DELETE FROM plan_food WHERE id=?", (id,)); _c().commit()


def junk(id: str, on: bool) -> bool:
    """The user says what counts as junk, for this meal and for the next time."""
    r = _c().execute("SELECT name FROM plan_food WHERE id=?", (id,)).fetchone()
    if not r: return False
    _c().execute("UPDATE plan_food SET junk=? WHERE id=?", (int(on), id))
    _c().execute("INSERT OR REPLACE INTO plan_junk VALUES (?,?)", (r["name"].lower(), int(on))); _c().commit()
    return True


def eaten(day: str) -> dict:
    rows, s = [dict(r) for r in _c().execute("SELECT * FROM plan_food WHERE day=? ORDER BY created_at, rowid", (day,)).fetchall()], settings()
    days = habits.week_of(day)
    wk = _c().execute("SELECT COUNT(*) n, SUM(COALESCE(kcal,0)) k FROM plan_food WHERE junk=1 AND day BETWEEN ? AND ?", (days[0], days[6])).fetchone()
    bad = [r for r in rows if r["junk"]]
    return {"list": rows, "protein": round(sum(r["protein"] for r in rows), 1), "fibre": round(sum(r["fibre"] for r in rows), 1), "kcal": round(sum(r["kcal"] or 0 for r in rows)),
            "nokcal": sum(r["kcal"] is None for r in rows), "bare": sum(r["bare"] for r in rows),
            "junk": {"today": len(bad), "kcal": round(sum(r["kcal"] or 0 for r in bad)), "week": wk["n"], "week_kcal": round(wk["k"] or 0)},
            "goal": {"protein": s["protein"], "fibre": s["fibre"], "kcal": s["kcal"]}}


REST = "Rest of the day"


def total(kcal: int, day: str, now: dt.datetime | None = None) -> str:
    """The user knows the sum of the day: what the list does not show becomes one line. Said again, it is worked out again."""
    listed = round(sum(x["kcal"] or 0 for x in eaten(day)["list"] if x["name"] != REST))
    if kcal < listed: return f"The food on the list already has {listed} kcal, more than {kcal}. Take off what is wrong there, then say it again."
    _c().execute("DELETE FROM plan_food WHERE day=? AND name=?", (day, REST)); _c().commit()
    if kcal > listed: eat([{"name": REST, "amount": "to reach your total", "protein": None, "fibre": None, "kcal": kcal - listed}], day, now)
    return f"{kcal} kcal for the day" + (f": {listed} from the list and {kcal - listed} more." if listed and kcal > listed else ".")


# ── a local model looks at a photo, or knows a food that the table does not ──
FOOD_SCHEMA = {"type": "object", "properties": {"foods": {"type": "array", "maxItems": 12, "items": {"type": "object", "properties": {
    "name": {"type": "string", "maxLength": 40}, "amount": {"type": "string", "maxLength": 40}, "grams": {"type": "number"},
    "kcal_per_100g": {"type": "number"}, "protein_per_100g": {"type": "number"}, "fibre_per_100g": {"type": "number"}, "junk": {"type": "boolean"}},
    "required": ["name", "amount", "grams", "kcal_per_100g", "protein_per_100g", "fibre_per_100g", "junk"]}}}, "required": ["foods"]}
FOOD_SYSTEM = """You estimate what is in food, for somebody who tracks what they eat. Many meals are Indian home food.

For each food or drink give:
- name: its usual short name in the singular. "roti", "dal", "rice", "samosa", "veg burger". One entry per food, not per piece.
- amount: how much of it, as people say it. "2 pieces", "1 bowl", "1 plate".
- grams: the weight of that whole amount. A roti is about 50 g, a small bowl of dal 150 g, a samosa 100 g.
- kcal_per_100g, protein_per_100g, fibre_per_100g: typical values for 100 g of it as eaten.
- junk: true for fast food, deep-fried snacks, sweets, sweet drinks and packet snacks; false for ordinary meals.

In a photo, list only what you can see, and count the pieces. Ignore plates, hands, menus and packets you cannot read. If the photo shows no food, give an empty list."""


def from_model(answer: dict) -> list[dict]:
    """The model says what and how much. What is in it comes from the table when the food is there; the model's own numbers are marked as estimates."""
    out = []
    for x in answer.get("foods", [])[:12]:
        try: name, g, k, p, f = str(x["name"]).strip()[:40], float(x["grams"]), float(x["kcal_per_100g"]), float(x["protein_per_100g"]), float(x["fibre_per_100g"])
        except (KeyError, TypeError, ValueError): continue
        if not re.search(r"[a-z]{2}", name, re.I) or not 1 <= g <= 3000: continue
        amount = re.sub(r"\s+", " ", str(x.get("amount", ""))).strip()[:40]
        amount = (amount + ", " if amount and not re.fullmatch(r"\d+ ?g(?:rams?)?", amount) else "") + f"about {g:.0f} g"
        words = lambda s: {re.sub(r"(?:es|s)$", "", w) for w in re.findall(r"[a-z]{3,}", s.lower())} - _AFTER
        known = _find_food(name, True)
        if known and not known.get("own") and any(words(name) == words(n) for n in [known["name"], *known["aka"]]):
            out.append({"name": known["name"], "amount": amount, "protein": g * known["protein"] / 100, "fibre": g * known["fibre"] / 100, "kcal": g * known["kcal"] / 100, "junk": is_junk(known["name"], known), "est": False})
        elif 0 <= k <= 900 and 0 <= p <= 90 and 0 <= f <= 50 and 4 * p <= k * 1.3 + 5:
            out.append({"name": name.lower(), "amount": amount, "protein": g * p / 100, "fibre": g * f / 100, "kcal": g * k / 100, "junk": is_junk(name, {"junk": bool(x.get("junk"))}), "est": True})
        else: continue
        for n in ("protein", "fibre", "kcal"): out[-1][n] = round(out[-1][n], 1)
    return out


def draft(new: dict | None = None, clear: bool = False) -> dict | None:
    """What was seen in a photo and waits for a yes. It is forgotten after half an hour."""
    if clear: db.kv_set("plan_draft", None); return None
    if new is not None: db.kv_set("plan_draft", {**new, "at": time.time()})
    d = db.kv_get("plan_draft", None)
    return d if d and d.get("items") and time.time() - d["at"] < 1800 else None


def correct(items_: list[dict]) -> None:
    """What the user changed in the list from the photo. Only while it still waits."""
    if d := draft(): db.kv_set("plan_draft", {**d, "items": items_}) if items_ else draft(clear=True)


def draft_text(items_: list[dict]) -> str:
    return "\n".join(f"{x['name']} ({x['amount']}): " + _nums(x) + (", estimated" if x["est"] else "") for x in items_)


_MEAL = r"(?:food|meal|breakfast|lunch|dinner|snack|plate|thali|tiffin)"
_ATE_THIS = re.compile(r"\b(?:i|we)(?:'ve| have)? (?:just |also |only )*(?:ate|eaten|drank)\b"
                       r"|^(?:i|we)(?:'ve| have)? (?:just |also )*had (?:this|these|that|it)(?: (?:for|at|as|in) (?:my |the )?(?:breakfast|lunch|dinner|snack|morning|evening|afternoon|work|home))?(?: (?:today|now|just now))*[.! ]*$"
                       rf"|\bhad (?:this |it )?(?:for )?(?:my )?{_MEAL}\b"
                       rf"|^(?:please )?(?:log|track|count|add|note)\b.{{0,30}}\b(?:{_MEAL[3:-1]}|calories|protein)\b|^(?:please )?(?:log|track|count) (?:this|it)[.! ]*$"
                       rf"|\b(?:how (?:much|many)|estimate|count|what(?:'s| is| are) the) (?:the )?(?:\w+ )?(?:calories|kcal|protein|fib(?:re|er))\b.*\b(?:this|these|here|my|{_MEAL[3:-1]})\b"
                       rf"|^(?:my |this is my |here is my )?{_MEAL}[.! ]*$", re.I)


def ate_this(words: str) -> bool:
    """Said with a photo: is it about the meal in it? Any other question about a picture belongs to the assistant."""
    m = _ATE_THIS.search(words.strip())
    return bool(m) and ("?" not in words or bool(re.search(r"\bhow (?:much|many)\b|\bcalories\b|\bprotein\b", words, re.I)))



def learn(name: str, protein: float, fibre: float, kcal: float | None):
    _c().execute("INSERT OR REPLACE INTO plan_my_food (name,protein,fibre,kcal) VALUES (?,?,?,?)", (name.lower().strip()[:60], protein, fibre, kcal)); _c().commit()


# ── what people say ────────────────────────────────────────────────────
def clock(m: int | None) -> str:
    return "no time" if m is None else f"{(m // 60) % 12 or 12}:{m % 60:02d} {'AM' if m < 720 else 'PM'}"


def _named(words: str, day: str, now: dt.datetime, done: bool | None = False) -> dict | None:
    """The one task of the day these words mean, or None. Never a guess between two."""
    skip = {"the", "my", "a", "an", "task", "to", "for", "with", "of", "today", "and", "it", "this", "that", "is", "on", "morning", "afternoon", "evening", "night"}
    root = lambda w: re.sub(r"(?:ing|ed|es|s)$", "", w) if len(w) > 4 else w
    want = {root(w) for w in re.findall(r"[a-z0-9]+", words.lower())} - skip
    if not want: return None
    best = []
    for i in items(day, now):
        if done is not None and bool(i["done_at"]) != done: continue
        have = {root(w) for w in re.findall(r"[a-z0-9]+", i["title"].lower())} - skip
        hit = len(want & have)
        if hit and hit >= 0.6 * len(want): best.append((hit / len(want | have), i))
    best.sort(key=lambda b: -b[0])
    return best[0][1] if best and (len(best) == 1 or best[0][0] > best[1][0]) else None


_NOUN = r"(?:day|(?:this |next |whole )?week(?! ?day)|today|tomorrow|week ?day|timetable|time table|routine|schedule|to-?dos?(?: list)?|tasks?(?: list)?|calendar|plan(?:ner)?)"
_PLAN = re.compile(rf"^(?:please |can you |could you |help me )*(?:plan|organi[sz]e|arrange|schedule|make|create|set up|build|fill)\s+(?:me )?(?:a |an |the |my )?(?:daily |weekly |new |proper |better )*(?:plan |timetable |schedule |routine )?(?:for |of )?(?:my )?(?P<d>today'?s? |tomorrow'?s? )?(?P<n>{_NOUN})(?P<rest>\s*(?:$|[:,.\-–]|for (?:today|tomorrow)\b|with\b|i (?:have|need|want|must|will)\b|i'?ll\b).*)$", re.I | re.S)
_ADD = re.compile(rf"^(?:please |can you )*(?:add|put|schedule|note|insert|write)\s+(?P<t>.+?)\s+(?:to|in|into|on|onto|for)\s+(?:my |the )?(?:today'?s |tomorrow'?s |daily )?(?P<n>{_NOUN})\b(?P<rest>.*)$", re.I | re.S)
_TASK = re.compile(r"^(?:please )?(?:(?:add|create|make|new|set)\s+)?(?:a |an |my )?(?:new )?(?:tasks?|to-?dos?|reminder)(?: for (?P<d>today|tomorrow))?\s*(?:are|is)?\s*(?::|to\b|-|–)\s*(?P<t>.+)$", re.I | re.S)
_REMIND = re.compile(r"^(?:please |can you )*remind me\b\s*(?P<t>.+)$", re.I | re.S)
_TODAY = re.compile(r"^(?P<t>(?:today|tomorrow),? (?:i|we) (?:also )?(?:have|need|want|must|should|will|am going|got)(?: to)? .+)$", re.I | re.S)
_SHOW = re.compile(rf"^(?:please |can you )*(?:(?:show|open|read|list|tell)(?: me)?|what(?:'?s| is| are)?|how(?:'?s| is))\s+(?:on |in |left (?:on |in |of |for )?)?(?:my |the )?(?:today'?s |tomorrow'?s )?(?:{_NOUN}|agenda)(?:\s+(?:for )?(?:like |looking |today|tomorrow))*[?.! ]*$|"
                   r"^what(?:'?s| is) (?:left|still (?:left|open)|next)(?: (?:for |to do )?(?:me |today|on my (?:list|plan|day)|in my (?:day|plan)))+[?. ]*$|^what (?:do|should) i (?:have to |need to |have |still have )?(?:do |to do )?(?:left )?(?:next|now|first|today|tomorrow)[?. ]*$|"
                   r"^what (?:tasks? )?(?:have i|did i) (?:done|finish|finished|complete|completed|do)(?: so far)?(?: today)?[?. ]*$|^(?:what are )?my (?:top )?priorit(?:y|ies)(?: (?:for )?today)?[?. ]*$", re.I)
_DONE = re.compile(r"^(?:i(?:'ve| have|'m| am)? )?(?:just |already )*(?:finished|completed|done with|did|ticked off|finished with)\s+(?P<t>.+?)[.! ]*$|^(?:mark|tick|set|check off|tick off)\s+(?P<a>.+?)\s*(?:as )?(?P<not>not |un)?(?:done|complete|completed|finished)[.! ]*$|^(?P<b>.+?) is (?:done|finished|complete|completed)[.! ]*$", re.I)
_MOVE = re.compile(r"^(?:please )?(?:move|shift|reschedule|change|push|postpone|delay|bring)\s+(?P<t>.+?)\s+(?:to|for|until|till|by)\s+(?P<w>.+?)[.! ]*$", re.I)
_RANK = re.compile(r"^(?:please )?(?:make|set|mark)\s+(?P<t>.+?)\s+(?:as |to |a |my )*(?P<p>top|high(?:est)?|first|number one|low(?:est)?|normal)[ -]priority[.! ]*$|^prioriti[sz]e\s+(?P<b>.+?)(?: (?:first|today))*[.! ]*$|^(?P<c>.+?) is (?:my )?(?:top|first) priority[.! ]*$", re.I)
_DROP = re.compile(rf"^(?:please )?(?:delete|remove|cancel|drop|skip|stop)\s+(?P<t>.+?)(?:\s+from (?:my |the )?(?:today'?s )?{_NOUN})?(?P<all> every ?day| for good| forever)?[.! ]*$", re.I)
_MEND = re.compile(r"^(?:please )?(?:(?:fix|repair|re-?plan|re-?do|re-?arrange|re-?fill|refill|rebuild|save|update)\s+(?:my |the )?(?:day|plan|timetable|time table|schedule|routine|today)|(?:my (?:day|plan|routine|flow|schedule) (?:is|got|has been) (?:broken|off|messed up|ruined|late))|(?:i(?:'?m| am) )?(?:running )?(?:late|behind)(?: (?:today|on my (?:plan|day|schedule)))?)(?:\s+by\s+(?P<l>.+?))?[.! ]*$|^i(?:'?m| am) (?:running )?(?P<k>\d+ ?\w+|half an hour|an hour) (?:late|behind)[.! ]*$", re.I)
_CARRY = re.compile(r"^(?:bring|move|carry|take|add)\s+(?:over )?(?:yesterday'?s|the|my)?\s*(?:unfinished|undone|open|left ?over|missed|yesterday'?s)\s*(?:tasks?|things|work)?.*?(?:today|over)?[.! ]*$", re.I)
_ATE = re.compile(r"^(?:for (?:breakfast|lunch|dinner|snacks?),? )?i(?:'ve| have)? (?:just |also )*(?P<v>ate|eaten|eat|drank|drunk|had|have had|have eaten|took|consumed)\s+(?P<t>.+?)[.! ]*$|^(?:log|track|note)(?: (?:my )?(?:food|meal|breakfast|lunch|dinner))?\s*:?\s+(?P<b>.+?)[.! ]*$|^(?:my )?(?:breakfast|lunch|dinner|snack)\s*(?:was|:)\s*(?P<c>.+?)[.! ]*$", re.I | re.S)
_KCAL = r"(\d[\d,]*)\s*(?:k?cal(?:ories|orie|s)?)\b"
_ENTRY = re.compile(rf"^(?:please )?(?:(?:i(?:'ve| have)? (?:just |also )*(?:ate|had|eaten|drank)|add|log|track|\+)\s*)?(?P<a>.*?)\s*(?:\(|with |of |was |is |had |has |:|,|-|=)*\s*{_KCAL}(?P<z>.*)$", re.I)
_TOTAL = re.compile(r"^(?:please )?(?:set |make )?(?:my |the )?(?:(?:today'?s|yesterday'?s|day'?s) (?:total |calories |kcal |intake )*|total (?:calories |kcal |intake )*|calories )(?:(?:for|of) )?(?:today |yesterday |so far )*(?:is |was |are |were |to |= ?|: ?)*(\d[\d,]*)\s*(?:k?cal(?:ories|orie|s)?)?(?: (?:in total|today|yesterday|so far))*[.! ]*$|"
                    r"^i (?:ate|had|have eaten|have had) (?:a total of (\d[\d,]*) k?cal\w*|(\d[\d,]*) k?cal\w* (?:in total|altogether|overall))(?: (?:today|yesterday|so far))*[.! ]*$", re.I)
_JUNKQ = re.compile(r"^(?:how much|what|how many|show(?: me)?|any)?\s*(?:my )?junk(?: food)?(?: (?:did i|have i|i))?(?: (?:eat|eaten|ate|had|have))?(?P<w> (?:in )?this week| today)?[?. ]*$|^did i (?:eat|have) (?:any )?junk(?: food)?(?P<v> this week| today)?[?. ]*$", re.I)
_JUNKSET = re.compile(r"^(?:please )?(?:mark|count|call) (?P<t>.+?) (?P<n>not )?as (?P<m>not )?junk(?: food)?[.! ]*$|^(?P<u>.+?) is (?P<o>not |n'?t |no )?junk(?: food)?[.! ]*$", re.I)
_NUTRI = r"(?:protein|fib(?:re|er)|calories|kcal)"
_HOWFOOD = re.compile(rf"^(?:how (?:much|many)|what(?:'s| is) my|show (?:me )?my)\s+{_NUTRI}(?:\s+and\s+{_NUTRI})*(?P<r>.*?)[?. ]*$|^what (?:have i eaten|did i eat)(?: today)?[?. ]*$", re.I)
_GOAL = re.compile(rf"^(?:please )?(?:set|make|change)?\s*(?:my )?(?:daily )?(?P<n>protein|fib(?:re|er)|calories|calorie|kcal) (?:goal|target|limit)\s*(?:to|is|=|:|of)?\s*(?P<g>\d+)\s*(?:g|grams?|kcal|calories)?[.! ]*$", re.I)
_FACT = re.compile(r"^(?:my |one |a |1 )?(?P<f>[a-z][a-z '\-]{2,40}?)\s+(?:has|have|contains?|is|=|:)\s+(?P<x>.*\d.*)$", re.I)
_HOW = re.compile(r"^how (?:do|can|to|should) (?:i |you )?(?:use|work with) (?:the |my )?(?:planner|day planner|my day|today page|timetable)[?. ]*$", re.I)


_WEEKQ = re.compile(r"^(?:please |can you )*(?:(?:show|open|read|tell|list)(?: me)? |what(?:'?s| is| are) (?:on |in |left )?|how(?:'?s| is) )?(?:my |the )?(?:(?:plan|schedule|tasks|calendar|timetable)(?: for)? )?(?:my |the |this |(next |coming ))*week(?: (?:look(?:ing)? like|plan|schedule))?[?.! ]*$", re.I)


def _late(s: str | None) -> int:
    m = _LONG.search(_say_numbers(s or ""))
    return 0 if not m else int(m["m"]) if m["m"] else int(float(m["h"]) * 60) + int(m["hm"] or 0)


def _facts(x: str) -> dict:
    get_ = lambda p: (lambda m: float(m[1]) if m else None)(re.search(r"(\d+(?:\.\d+)?)\s*(?:g|gm|grams?)?\s*(?:of )?" + p, x, re.I))
    return {"protein": get_("protein"), "fibre": get_("fib(?:re|er)"), "kcal": get_(r"(?:k?cal(?:ories)?)")}


def understand(text: str, now: dt.datetime | None = None, day: str = "", page: bool = False) -> dict | None:
    """What of the planner this sentence asks for, or None: then it is for someone else. `day` is the one on screen."""
    now, t = now or dt.datetime.now(), re.sub(r"\s+", " ", text.strip()) if "\n" not in text else text.strip()
    today = now.date().isoformat()
    tomorrow = (now.date() + dt.timedelta(1)).isoformat()
    here = day or today
    when = lambda s: tomorrow if re.search(r"\btomorrow", s or "", re.I) else today if re.search(r"\btoday", s or "", re.I) else here
    named = lambda w, done=False: next((i for d in dict.fromkeys((here, today, tomorrow)) if (i := _named(w, d, now, done))), None)
    if not t or len(t) > 3000 or "```" in t: return None
    if _HOW.match(t): return {"do": "how"}
    if u := evening.understand(t, page): return u
    if (m := _WEEKQ.match(t)) and (page or re.search(r"\b(?:my|show|plan|schedule|calendar|tasks|timetable)\b", t, re.I)): return {"do": "days", "next": bool(m[1])}
    if m := _GOAL.match(t): return {"do": "goal", "what": {"f": "fibre", "p": "protein"}.get(m["n"][0].lower(), "kcal"), "to": int(m["g"])}
    if re.match(r"^what(?:'?s| is) next[?. ]*$|^what now[?. ]*$", t, re.I) and items(today, now): return {"do": "show", "day": today, "next": True}
    if _SHOW.match(t): return {"do": "show", "day": when(t), "done": bool(re.search(r"\b(done|finish|complete|did i|have i)", t, re.I)), "next": bool(re.search(r"\b(next|now|first|priorit)", t, re.I))}
    if re.match(r"^how many tasks?\b.*\b(?:today|left|done|to do|open|finished)\b.*$|^(?:tasks? (?:left|done)|how was my day|my day so far|what(?:'s| is) my score)[?. ]*$", t, re.I): return {"do": "sum", "day": here}
    if m := _MEND.match(t): return {"do": "mend", "late": _late(m["l"] or m["k"])}
    if _CARRY.match(t) and open_before(today): return {"do": "carry"}
    if m := _HOWFOOD.match(t):
        rest = m["r"] or ""
        if (k := re.search(r"\b(?:is |are )?(?:there )?in (.+)$", rest, re.I)) and _find_food(k[1]): return {"do": "infood", "text": k[1]}
        if not rest.strip() or re.search(r"\b(i|my|today|left|so far)\b", rest, re.I): return {"do": "food?"}
        return None
    back = (now.date() - dt.timedelta(1)).isoformat() if re.search(r"\byesterday\b|\blast night\b", t, re.I) else here
    if re.match(r"^(?:yes,? )?(?:please )?add (?:it|them|that|these|this|all)(?: all)?(?: (?:to|in|for) (?:my )?(?:day|food|today|plan))?[.! ]*$" + (r"|^yes[.! ]*$|^(?:yes,? )?(?:save|log|count) (?:it|them|that|these|this|all)[.! ]*$" if page else ""), t, re.I) and draft(): return {"do": "keep"}
    if (m := _TOTAL.match(t)) and (page or re.search(r"\bmy\b|\bi\b|today|yesterday|cal", t, re.I)):
        return {"do": "total", "kcal": int((m[1] or m[2] or m[3]).replace(",", "")), "day": back}
    if m := _JUNKQ.match(t): return {"do": "junk?", "week": "week" in (m["w"] or m["v"] or "")}
    if (m := _JUNKSET.match(t)) and (n := (m["t"] or m["u"]).strip().lower()) and (_find_food(n) or any(n in x["name"].lower() for x in eaten(here)["list"])):
        return {"do": "junkset", "name": n, "on": not (m["n"] or m["m"] or m["o"])}
    if (h := habits.understand(t, _late, page)): return {**h, "day": here}
    if (m := _ENTRY.match(t)) and "?" not in t and len(t) < 160:
        name, verb = re.sub(r"^(?:a|an|some|my|of)\b\s*", "", m["a"].strip(" .,:"), flags=re.I), bool(re.match(r"^(?:please )?(?:i(?:'ve| have)? (?:just |also )*(?:ate|had|eaten|drank)\b|add|log|track|\+)", t, re.I))
        f = _facts(t[m.end("a"):])
        rest = re.sub(r"[\d.,;+&()]+|\b(?:g|gm|grams?|of|and|with|protein|fib(?:re|er)|today|yesterday|k?cal\w*|for|breakfast|lunch|dinner|snack|worth|in|junk)\b", "", m["z"], flags=re.I)
        if not rest.strip(" !") and len(name.split()) < 8 and not re.search(r"\b(?:goal|target|limit|burn(?:t|ed)?|run|walk|workout|recipe|deficit|diet)\b", t, re.I) and (verb or page or not name) and not re.search(r"\b(?:has|have|contains?)\b", t[m.end("a"):m.end("a") + 12], re.I):
            return {"do": "entry", "name": name or "Food", "kcal": float(m[2].replace(",", "")), "protein": f["protein"], "fibre": f["fibre"], "day": back}
    if m := _ATE.match(t):
        what = m["t"] or m["b"] or m["c"]
        sure = (m["v"] or "").lower() in ("ate", "eaten", "drank", "drunk", "have eaten") or bool(m["c"])
        if re.search(r"[a-z]", what, re.I) and (_find_food(what) or (sure and len(what) < 120)) and "?" not in t: return {"do": "ate", "text": what, "day": back}
    if (m := _FACT.match(t)) and "?" not in t and ((f := _facts(m["x"]))["protein"] is not None or f["kcal"] is not None) and not re.search(r"\b(?:goal|target|total)\b", m["f"], re.I): return {"do": "learn", "name": m["f"], **_facts(m["x"])}
    if "?" in t and not re.match(r"(?:can|could) you ", t, re.I): return None
    if (m := _PLAN.match(t)):
        rest = re.sub(r"^\s*(?:for (?:today|tomorrow)\b)?\s*(?:[:,.\-–]|with\b)?\s*", "", m["rest"], flags=re.I)
        return {"do": "plan", "day": when((m["d"] or "") + m["n"] + m["rest"][:16]), "text": rest}
    if m := _REMIND.match(t): return {"do": "plan", "day": here, "text": m["t"]}
    if (m := _TASK.match(t)): return {"do": "plan", "day": when(m["d"]), "text": m["t"]}
    if (m := _ADD.match(t)) and not re.search(r"\w\.\w{2,4}\b", t): return {"do": "plan", "day": when(t), "text": m["t"] + " " + re.sub(r"^\W+", "", m["rest"])}
    if m := re.match(r"^(?:please )?(?:add|schedule|plan)\s+(?P<t>.+)$", t, re.I | re.S):
        got = read(m["t"], now)                     # “add gym at 7”: a time makes it a task
        if got and all(g["start"] is not None or g["days"] for g in got) and not re.search(r"\w\.\w{2,4}\b", t): return {"do": "plan", "day": here, "text": m["t"]}
    if m := _TODAY.match(t): return {"do": "plan", "day": when(m["t"][:9]), "text": m["t"]}
    if m := _DONE.match(t):
        off = bool(m["not"])
        if i := named(m["t"] or m["a"] or m["b"], off): return {"do": "tick", "id": i["id"], "done": not off}
    if m := _RANK.match(t):
        p = (m["p"] or "top").lower()
        if i := named(m["t"] or m["b"] or m["c"]): return {"do": "rank", "id": i["id"], "to": LOW if p.startswith("low") else NORMAL if p == "normal" else TOP}
    if m := _MOVE.match(t):
        if i := named(m["t"]):
            g = _one("x at " + m["w"] if re.match(r"\d|" + _WORDNUM, m["w"], re.I) else "x " + m["w"], now, i["day"])
            if g["start"] is not None or g["day"] != i["day"] or g["lo"] is not None: return {"do": "move", "id": i["id"], "start": g["start"], "day": g["day"], "lo": g["lo"], "hi": g["hi"]}
    if m := _DROP.match(t):
        if i := named(m["t"]):
            if len(re.findall(r"\w+", m["t"])) <= len(re.findall(r"\w+", i["title"])) + 3: return {"do": "drop", "id": i["id"], "all": bool(m["all"]) or t.lower().startswith("stop")}
    return None


HOW = """Your day in the planner:

Morning: say what you have to do. “Plan my day: study 2 hours, gym at 6, call mom, important: finish the report”
A task with a time keeps it. The others get free slots, what matters most first.

During the day: “what's next”, “I finished the report”, “move gym to 7”, “make study top priority”

Food: “I ate 2 rotis and dal”, “I had 300 calories”, “my total today is 1800 calories”
Or a photo: the picture button in the line. You see the list first and take off what is wrong.
A food of your own: “my protein shake has 24 g protein, 150 kcal”. I remember it.
“How much junk this week”, “samosa is not junk”

Every day: “I exercised 30 minutes”, “I drank 2 glasses of water”, “I slept 7 hours”
Your own: “track reading”, then “reading done” or “reading no”. “How was my day” sums it up.

When the day goes wrong: “fix my day” or “I'm 30 minutes late”
Yesterday's rest: “bring over unfinished tasks”

Several days: “gym on monday, wednesday and friday at 6”, “study for the next 5 days”, “run 3 times this week”
Routine: add “every day”, “every weekday” or “every monday until 20 january”. “My week” shows it.

Evening: “I sleep at 11”. Two hours before, I ask how the day went. One hour before, I remind you.
Answer in one go: “I finished the report, 6 glasses of water, bed at 11:30”, or “move the rest to tomorrow”"""


def _line(i: dict) -> str:
    return f"{clock(i['start'])}  {i['title']}" + (" (top priority)" if i["priority"] == TOP else "") + (" ✓" if i["done_at"] else "")


def _nums(x: dict) -> str:
    """“8 g protein, 10 g fibre, 270 kcal”, and only what is known."""
    out = [] if x.get("bare") or x["protein"] is None else [f"{x['protein']:.0f} g protein", f"{x['fibre'] or 0:.0f} g fibre"]
    return ", ".join(out + ([f"{x['kcal']:.0f} kcal"] if x["kcal"] is not None else [])) or "nothing known about it"


def _food_line(f: dict, word: str = "Today") -> str:
    g = f["goal"]
    s = f"{word}: {f['protein']:.0f} of {g['protein']} g protein, {f['fibre']:.0f} of {g['fibre']} g fibre, {f['kcal']}" + (f" of {g['kcal']}" if g["kcal"] else "") + " kcal."
    return s + (f" {f['nokcal']} without calories." if f["nokcal"] else "")


def act(u: dict, now: dt.datetime | None = None, drafts: list[dict] | None = None) -> str:
    """Do what understand() found. → the answer, from what is really in the plan now"""
    now = now or dt.datetime.now()
    today, minute, do = now.date().isoformat(), now.hour * 60 + now.minute, u["do"]
    name = lambda d: "today" if d == today else "tomorrow" if d == (now.date() + dt.timedelta(1)).isoformat() else dt.date.fromisoformat(d).strftime("%A, %-d %B")
    if do == "how": return HOW
    if do == "goal":
        configure(**{u["what"]: u["to"]})
        n = settings()[u["what"]]
        return (f"Your calorie goal is {n} kcal a day now." if n else "No calorie goal any more.") if u["what"] == "kcal" else f"Your {u['what']} goal is {n} g a day now."
    if do == "plan":
        got = drafts if drafts is not None else read(u["text"], now, u["day"])
        if not got:
            fill(u["day"], now)
            its = items(u["day"], now)
            return ("Your plan for " + name(u["day"]) + ":\n" + "\n".join(_line(i) for i in its)) if its else "Tell me what you have to do, for example: plan my day: study 2 hours, gym at 6, call mom, important: finish the report."
        ids = add(got, now)
        new = [i for i in (get(x) for x in ids) if i]
        out = []
        for g, i in zip(got, new):
            if not g["days"] or not i["series"]: continue
            out.append(f"{i['title']}: {span.name(g, now.date())}" + (f", {clock(g['start'])}" if g["start"] is not None else "") + "." + (" I took the days with the least on them." if g.get("picked") else "") + (f" It replaces the one at {clock(g['instead'])}." if g.get("instead") is not None and g["instead"] != g["start"] else ""))
        once = [i for g, i in zip(got, new) if not (g["days"] and i["series"])]
        for d in sorted({i["day"] for i in once}):
            mine = sorted((i for i in once if i["day"] == d), key=lambda i: (i["start"] is None, i["start"] or 0))
            out.append(f"Added for {name(d)}:\n" + "\n".join(_line(i) for i in mine if i["start"] is not None))
            if none := [i["title"] for i in mine if i["start"] is None]: out.append("No free time left for: " + ", ".join(none) + ". Kept on the list without a time.")
            if c := clashes(items(d, now)): out.append("At the same time: " + "; ".join(c) + ".")
        late = [g["title"] for g in got if g["day"] == today and g["start"] is not None and g["start"] < minute and not g["days"]]
        if late: out.append("That time is already over for " + ", ".join(late) + ", so it got the next free one.")
        return "\n".join(o for o in out if not o.endswith(":\n"))
    if do == "show":
        its = items(u["day"], now)
        if u.get("done"):
            d = [i for i in its if i["done_at"]]
            return f"Done today, {len(d)} of {len(its)}:\n" + "\n".join("✓ " + i["title"] for i in d) if d else "Nothing is ticked off yet today."
        left = [i for i in its if not i["done_at"]]
        if not left: return "Everything is done." if its else f"Nothing is planned for {name(u['day'])}. Say “plan my day” and what you have to do."
        if u.get("next") and u["day"] == today:
            i = next((i for i in left if i["start"] is not None and i["start"] + i["mins"] > minute), left[0])
            return f"Next: {i['title']}, {clock(i['start'])} for {i['mins']} minutes." + (f" {len(left) - 1} more after that." if len(left) > 1 else "")
        return f"Your plan for {name(u['day'])}:\n" + "\n".join(_line(i) for i in its)
    if do == "bed":
        evening.set_bed(u["at"], now, u["tonight"])
        s = settings()
        return f"Bedtime {'tonight ' if u['tonight'] else ''}is {clock(u['at'] % 1440)}." + ("" if u["tonight"] or not s["bed_ask"] or not s["remind"] else f" I ask about your day at {clock((u['at'] - 120) % 1440)} and remind you at {clock((u['at'] - 60) % 1440)}.")
    if do == "bed?": return f"Tonight at {clock(evening.bedtime(evening.night(now)[0]) % 1440)}. Say “I sleep at 11:30” to change it."
    if do == "defer":
        got = evening.defer(now)
        return f"Moved to tomorrow: {', '.join(got)}." if got else "Nothing is left to move."
    if do == "days":
        a = now.date() + dt.timedelta(7 - now.weekday() if u["next"] else 0)
        n, out = 7 if u["next"] else 7 - now.weekday() or 7, []
        for d in (a + dt.timedelta(k) for k in range(n)):
            if its := items(d.isoformat(), now): out.append(d.strftime("%A, %-d %B") + ":\n" + "\n".join(_line(i) for i in its))
        return "\n\n".join(out) or ("Nothing is planned for next week." if u["next"] else "Nothing is planned for this week.")
    if do == "tick":
        i = change(u["id"], now, done=u["done"])
        left = [x for x in items(today, now) if not x["done_at"]]
        if not u["done"]: return f"{i['title']} is open again."
        return f"✓ {i['title']}. " + (f"Next: {left[0]['title']}, {clock(left[0]['start'])}." if left else "That was the last one for today.")
    if do == "rank":
        i = change(u["id"], now, priority=u["to"])
        return f"{i['title']} is {'top' if u['to'] == TOP else 'low' if u['to'] == LOW else 'normal'} priority now, {clock(i['start'])}."
    if do == "move":
        if u["start"] is None and u["day"] == get(u["id"])["day"]:
            _c().execute("UPDATE plan_items SET fixed=0, start=NULL, lo=?, hi=? WHERE id=?", (u["lo"], u["hi"], u["id"])); _c().commit(); fill(u["day"], now)
        else: change(u["id"], now, start=u["start"], day=u["day"])
        i = get(u["id"])
        c = clashes(items(i["day"], now))
        return f"{i['title']} is {name(i['day'])} at {clock(i['start'])} now." + (" At the same time: " + "; ".join(c) + "." if c else "")
    if do == "drop":
        i = get(u["id"])
        if u["all"] and i["series"]: stop(i["series"], i["day"]); fill(i["day"], now); return f"{i['title']} no longer repeats."
        change(u["id"], now, gone=True)
        return f"{i['title']} is off your plan for {name(i['day'])}." + (" It comes back on its next day; say “stop " + i["title"].lower() + "” to end it." if i["series"] else "")
    if do == "mend":
        r = mend(now, u["late"])
        if not r["moved"] and not r["none"]: return "Your plan still fits, nothing had to move."
        return ("Moved into the time you have left:\n" + "\n".join(_line(i) for i in r["moved"]) if r["moved"] else "") + ("\nNo time left today for: " + ", ".join(i["title"] for i in r["none"]) + ". Say “move … to tomorrow”, or make one top priority." if r["none"] else "")
    if do == "carry":
        n = carry(today, now)
        return f"{n} unfinished task{'s' if n != 1 else ''} moved to today:\n" + "\n".join(_line(i) for i in items(today, now) if not i["done_at"])
    if do == "sum":
        its, f, hs = items(u["day"], now), eaten(u["day"]), habits.view(u["day"])
        d = sum(bool(i["done_at"]) for i in its)
        out = [f"{d} of {len(its)} tasks done" + "." if its else "No tasks planned."]
        if left := [i["title"] for i in its if not i["done_at"]]: out.append("Still to do: " + ", ".join(left) + ".")
        if f["list"]: out.append(_food_line(f, name(u["day"]).capitalize()))
        return "\n".join(out + [habits.say(h) for h in hs if h["value"] is not None])
    if do == "learn":
        learn(u["name"], u["protein"] or 0, u["fibre"] or 0, u["kcal"])
        return f"Remembered: one {u['name'].lower()} has {_nums({**u, 'protein': u['protein'] or 0})}. Now say “I had {u['name'].lower()}”."
    if do == "food?":
        f = eaten(today)
        return (_food_line(f) + "\n" + "\n".join(f"{x['name']} ({x['amount']}): " + _nums(x) + (", estimated" if x["est"] else "") for x in f["list"])) if f["list"] else "No food is noted for today. Say “I ate 2 rotis and dal”."
    if do == "infood":
        k, _ = foods_in(u["text"])
        return "\n".join(f"{x['name']} ({x['amount']}): {x['protein']:.1f} g protein, {x['fibre']:.1f} g fibre" + (f", {x['kcal']:.0f} kcal" if x["kcal"] is not None else "") for x in k) or "I don't know that food."
    if do in ("ate", "entry", "keep"):
        day, unknown, est = u.get("day") or today, [], []
        if do == "entry": known = [{"name": u["name"], "amount": "your number", "protein": u["protein"], "fibre": u["fibre"], "kcal": u["kcal"], "junk": is_junk(u["name"])}]
        elif do == "keep":
            d = draft() or {"items": [], "day": today}
            known, day = d["items"], d["day"]
            draft(clear=True)
            if not known: return "There is nothing waiting to be added."
        else:
            known, unknown = foods_in(re.sub(r"\blast night\b", " ", u["text"], flags=re.I))
            if any(re.fullmatch(r"(?:some )?junk(?: food)?", x, re.I) for x in unknown):       # said without saying what
                known.append({"name": "junk food", "amount": "no details", "protein": None, "fibre": None, "kcal": None, "junk": True})
                unknown = [x for x in unknown if not re.fullmatch(r"(?:some )?junk(?: food)?", x, re.I)]
            if unknown and (est := u.get("est") or []): unknown = []
        eat(known + est, day, now)
        out = [f"Noted: {x['name']} ({x['amount']}): " + _nums(x) + (", estimated by the AI" if x.get("est") else "") + (" · junk" if x.get("junk") else "") for x in known + est]
        if unknown: out.append(f"I don't know what is in {', '.join(unknown)}, so it is not counted. Tell me from the packet: “{unknown[0]} has 10 g protein, 3 g fibre, 200 kcal”.")
        return "\n".join(out + ([_food_line(eaten(day), name(day).capitalize() if day != (now.date() - dt.timedelta(1)).isoformat() else "Yesterday")] if known or est else []))
    if do == "total": return total(u["kcal"], u["day"], now)
    if do == "junk?":
        j, f = eaten(today)["junk"], eaten(today)
        what = [x["name"] for x in f["list"] if x["junk"]]
        return f"Junk today: {j['today']}" + (f" ({', '.join(what)}), {j['kcal']} kcal" if what else "") + f". This week: {j['week']}" + (f", {j['week_kcal']} kcal." if j["week"] else ".")
    if do == "junkset":
        hits = [x for x in eaten(today)["list"] if u["name"] in x["name"].lower()]
        for x in hits: junk(x["id"], u["on"])
        if not hits: _c().execute("INSERT OR REPLACE INTO plan_junk VALUES (?,?)", ((_find_food(u["name"]) or {"name": u["name"]})["name"].lower(), int(u["on"]))); _c().commit()
        return f"{u['name'].capitalize()} counts as junk from now on." if u["on"] else f"{u['name'].capitalize()} no longer counts as junk."
    back = lambda: (now.date() + dt.timedelta(u.get("back") or 0)).isoformat() if u.get("back") else u.get("day") or today
    if do == "moved":
        day, word = back(), u["word"].lower()
        its = [i for i in items(day, now) if habits.SPORT.search(i["title"])]
        general = bool(re.match(r"exercis|work|train", word))
        same = [i for i in its if general or habits._root(re.sub(r"^played ", "", word))[:3] in i["title"].lower()]
        open_ = [i for i in same if not i["done_at"]]
        if len(open_) == 1 and not any(i["done_at"] for i in same):      # it was in the plan: that one is done, and counts
            if u["mins"]: _c().execute("UPDATE plan_items SET mins=? WHERE id=?", (max(5, min(u["mins"], 720)), open_[0]["id"])); _c().commit()
            change(open_[0]["id"], now, done=True)
            return f"✓ {open_[0]['title']}. " + habits.say(next((h for h in habits.view(day) if h["id"] == "exercise"), {"name": "Exercise", "kind": "num", "value": habits.sport_minutes(day), "goal": None, "unit": "min"}), "that day" if day != today else "today")
        ticked = [i for i in same if i["done_at"]]
        if ticked and (not u["mins"] or u["mins"] <= sum(i["mins"] for i in ticked)): return f"That is already counted: {', '.join(i['title'] for i in ticked)}, {sum(i['mins'] for i in ticked)} minutes."
        if not u["mins"]: return "How long? Say it with the time, for example “I exercised 30 minutes”."
        habits.edit("exercise", gone=False)
        h = habits.put("exercise", day, add=u["mins"] - sum(i["mins"] for i in ticked))
        return habits.say(h, "that day" if day != today else "today")
    if do == "habit":
        h = habits.put(u["id"], back(), u.get("set"), u.get("add") or 0)
        return habits.say(h, "yesterday" if u.get("back") else "today" if back() == today else "")
    if do == "habit+":
        h = habits.add(u["name"], u["kind"], u["unit"], u["goal"])
        return f"{h['name']} is on your daily list now. Say “{h['name'].lower()} " + ("done” or “no”." if h["kind"] == "yes" else "20”.")
    if do == "habit-":
        h = next(h for h in habits.all_() if h["id"] == u["id"]); habits.edit(u["id"], gone=True)
        return f"{h['name']} is off your daily list. Its past is kept."
    if do == "habitgoal":
        habits.edit(u["id"], goal=u["goal"]); h = next(h for h in habits.all_() if h["id"] == u["id"])
        return f"{h['name']}: {u['goal']:g} {h['unit']} a day is the goal now."
    if do == "habit?":
        h = next(h for h in habits.view(today) if h["id"] == u["id"])
        n = sum(bool(v) for v in h["week"])
        if u["week"]: return f"{h['name']} this week: {n} day{'s' if n != 1 else ''}" + (f", {sum(v or 0 for v in h['week']):g} {h['unit']} in all." if h["kind"] == "num" else ".")
        return habits.say(h, "today") + f" This week: {n} day{'s' if n != 1 else ''}."
    return ""


def answer(asking: str, text: str, now: dt.datetime | None = None) -> str | None:
    """An answer to a question the planner asked: “yes” only counts for that question."""
    kind, _, id = asking.partition(":")
    yes = re.match(r"^\s*(?:yes|yeah|yep|yup|done|finished|i did|i have|sure|haan?|ha)\b", text, re.I)
    no = re.match(r"^\s*(?:no|nope|not yet|not really|later|nahi+n?)\b", text, re.I)
    if kind == "end" and (i := get(id)):
        if yes: return act({"do": "tick", "id": id, "done": True}, now)
        if no: change(id, now, free=True); i = get(id); return f"No problem. {i['title']} moved to {clock(i['start'])}." if i["start"] is not None else f"No problem. There is no free time left for {i['title']} today; it stays on the list."
    if kind in ("night", "bed"): return evening.answer(kind, id, text, now or dt.datetime.now())
    if kind == "food":
        if no: return "All right."
        if not understand(text, now): return act({"do": "ate", "text": text}, now)
    return None


# ── what the desktop should ask now ────────────────────────────────────
def due(now: dt.datetime | None = None, mark: bool = True) -> dict | None:
    """One question at most; `mark`: it is asked now, so not again. What was missed while the PC slept becomes a single one, not a row of them."""
    now, s = now or dt.datetime.now(), settings()
    day, clock_ = now.date().isoformat(), now.hour * 60 + now.minute
    if not s["remind"] or not used(): return None
    late = evening.due(now, mark)
    if not late and evening.busy(now): return None
    memo = db.kv_get("plan_asked", {}) or {}
    asked = set(memo.get("keys", [])) if memo.get("day") == day else set()
    its, new = items(day, now), []
    for i in its:
        if i["done_at"] or i["start"] is None: continue
        end = i["start"] + i["mins"]
        # a task that got a new time is asked about again
        for kind, at in (("start", i["start"]), ("end", end)):
            if at <= clock_ and f"{kind}:{i['id']}:{at}" not in asked: new.append((at, kind, i, f"{kind}:{i['id']}:{at}"))
    if s["food_ask"] and s["start"] <= clock_ < s["end"] + 30:
        for at in (14 * 60,) if s["bed_ask"] else (14 * 60, 21 * 60):          # the evening question asks about food too
            if at <= clock_ < at + 90 and f"food:{at}" not in asked: new.append((at, "food", None, f"food:{at}"))
    todo = [h for h in habits.view(day) if h["value"] is None] if not s["bed_ask"] and 20 * 60 <= clock_ < 21 * 60 and "habits" not in asked else []
    if todo: new.append((20 * 60, "habits", None, "habits"))
    if not its and s["start"] <= clock_ < s["start"] + 180 and "morning" not in asked: new.append((s["start"], "morning", None, "morning"))
    # the evening card names what is open, so those are asked with it; everything else waits its turn behind the card
    if late: new = [n for n in new if n[1] == "end" and late["key"].startswith("night:")]
    if not new and not late: return None
    if mark and new: db.kv_set("plan_asked", {"day": day, "keys": sorted(asked | {n[3] for n in new})})
    if late: return late
    fresh = [n for n in new if clock_ - n[0] <= 5 or n[1] in ("food", "morning", "habits")]
    ends = [n[2] for n in new if n[1] == "end"]
    if len(ends) > 1: return {"key": "many", "title": "How did it go?", "text": ", ".join(i["title"] for i in ends[:4]) + (" and more" if len(ends) > 4 else ""), "say": f"{len(ends)} tasks are over. How did it go?", "buttons": ["open"]}
    if ends: return {"key": "end:" + ends[0]["id"], "title": f"Did you finish {ends[0]['title']}?", "text": "If not, it gets the next free time.", "say": f"Did you finish {ends[0]['title']}?", "buttons": ["done", "later", "answer"]}
    if begin := next((n[2] for n in fresh if n[1] == "start"), None):
        return {"key": "start:" + begin["id"], "title": begin["title"], "text": f"Now, until {clock(begin['start'] + begin['mins'])}", "say": f"Time for {begin['title']}.", "buttons": ["open"]}
    if todo:
        names = ", ".join(h["name"] for h in todo[:4])
        return {"key": "habits:", "title": "What about today?", "text": names, "say": f"What about {names} today?", "buttons": ["open", "skip"], "tab": "habits"}
    if any(n[1] == "food" for n in fresh):
        f = eaten(day)
        return {"key": "food:", "title": "What did you eat?" if not f["list"] else "Anything else you ate?", "text": _food_line(f), "say": "What did you eat so far today?" if not f["list"] else "Did you eat anything else?", "buttons": ["answer", "skip"]}
    if any(n[1] == "morning" for n in fresh):
        n = len(open_before(day))
        return {"key": "morning:", "title": "What do you want to get done today?", "text": f"{n} unfinished from before" if n else "One sentence is enough.", "say": "Good morning. What do you want to get done today?", "buttons": ["answer", "skip"]}
    return None


# ── a chat model that says it did this did not ─────────────────────────
_ASKED = re.compile(r"\b(remind|calendar|timetable|schedule|to-?do|task list|my tasks?|my day|planner|protein|fib(?:re|er))\b", re.I)
_CLAIM = re.compile(r"\b(?:i(?:'ve| have|'ll| will)?\s+(?:just |now |also )?(?:added?|scheduled?|set|created?|put|noted?|logged?|saved?|remind|updated?|marked?)\b|(?:has|have) been (?:added|scheduled|set|saved|logged|updated)|reminder (?:is )?set)", re.I)


def boast(asked: str, reply: str) -> str:
    if not (_ASKED.search(asked) and _CLAIM.search(reply)): return ""
    return "\n\nCorrection: nothing was put into your day by this answer. Say it like this: “plan my day: gym at 6, study 2 hours”, or open Today from the calendar."
