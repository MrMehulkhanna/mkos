"""Several days in one sentence: “on Monday, Wednesday and Friday”, “for the next 5 days”, “every day until 10 January”,
“3 times this week”. Which days are meant is read from the words by rules; only for “3 times” the quietest days are picked."""
import datetime as dt
import itertools
import re

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]
_FULL = "(?:" + "|".join(DAYS) + ")"
_WD = r"(?:mon(?:day)?|tue(?:s(?:day)?)?|wed(?:nesday)?|thu(?:r(?:s(?:day)?)?)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?)s?"     # short names only inside a list or a range
_MON = "(?:" + "|".join(m[:3] + "(?:" + m[3:] + ")?" if len(m) > 3 else m for m in MONTHS) + ")"
_NUMDATE = rf"(?:(?:the )?\d{{1,2}}(?:st|nd|rd|th)?(?: of)? {_MON}|{_MON} \d{{1,2}}(?:st|nd|rd|th)?|20\d\d-\d\d-\d\d)"
_ONE = rf"(?:today|tomorrow|{_NUMDATE}|(?:this |next |coming )?{_WD})\b"
_NEAR = rf"(?:today|tomorrow|{_WD})\b"
_AND = r"(?:\s*,\s*and\s+|\s*,\s*|\s+and\s+|\s*&\s*|\s*\+\s*)"
_LIST = rf"{_NEAR}(?:{_AND}(?:on |also )?{_NEAR})+"
_STOP = r"(?=\s*(?:$|[,.;:\n]|(?:at|by|from|in|for|around|about|after|before|this|next|until|till)\b|\d|(?:morning|afternoon|evening|night)))"
_INLIST = re.compile(rf"(?P<pre>(?:^|[\n;]|\b(?:on|every|each)\s)\s*)(?P<l>{_LIST})|\b(?P<l2>{_LIST}){_STOP}", re.I)

_TO = r"\s*(?:-|–|to|till|until|through|thru)\s*"
_RANGE = re.compile(rf"\b(?:from |between )?(?P<a>{_ONE}){_TO}(?P<b>{_ONE})", re.I)
_SAMEMONTH = re.compile(rf"\b(?:from )?(?:the )?(?P<a>\d{{1,2}})(?:st|nd|rd|th)?{_TO}(?:the )?(?P<b>\d{{1,2}})(?:st|nd|rd|th)?(?: of)? (?P<m>{_MON})\b", re.I)
_NEXT_N = re.compile(r"\b(?:for |in |over )?(?:the |my )?(?:next|coming|following)\s+(?P<n>\d{1,2})\s+(?P<u>days?|weeks?)\b|\bfor (?:(?P<n2>\d{1,2})|(?P<a>a|one)) (?P<u2>days|weeks?|month)\b|\b(?P<n3>\d{1,2}) (?P<u3>days|weeks) in a row\b", re.I)
_WHOLE = re.compile(r"\b(?:all|the whole|the entire|the rest of (?:the|this)|every day|daily|each day)\s+(?P<w>(?:this |next )?week)\b", re.I)
_TIMES = re.compile(r"\b(?P<n>\d|once|twice|one|two|three|four|five|six)\s*(?:times?|x|days)?\s+(?P<w>this week|next week|(?:in )?the next 7 days|a week|per week|every week|each week|weekly)\b", re.I)
_UNTIL = re.compile(rf"\b(?:until|till|up ?to|through)\s+(?:(?P<e>the end of (?:the |this )?(?:week|month|year))|(?P<d>{_ONE}))", re.I)
_FROM = re.compile(rf"\b(?:starting|beginning|start|from)(?: from| on)?\s+(?P<d>{_ONE})", re.I)
_WEEK = re.compile(r"\b(?:for |in |during )?(?P<w>this|next) week\b", re.I)
_NUM = {"once": 1, "one": 1, "twice": 2, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}


def weekday(w: str) -> int:
    return next(i for i, d in enumerate(DAYS) if d[:3] == w.strip().lower()[:3])


def date(words: str, today: dt.date, same: bool = False) -> dt.date | None:
    """“tomorrow”, “friday”, “5 january” → the next such day; `same`: today counts when it is that weekday."""
    w = re.sub(r"^(?:the|this|next|coming)\s+", "", words.strip().lower())
    if w == "today": return today
    if w == "tomorrow": return today + dt.timedelta(1)
    try:
        if re.fullmatch(r"20\d\d-\d\d-\d\d", w): return dt.date.fromisoformat(w)
        n = re.search(r"\d{1,2}", w)
        if n:
            d = dt.date(today.year, next(i for i, m in enumerate(MONTHS, 1) if m[:3] in w), int(n[0]))
            return d if d >= today else d.replace(year=d.year + 1)
    except (ValueError, StopIteration): return None
    away = (weekday(w) - today.weekday()) % 7
    return today + dt.timedelta(away if away or same else 7)


def glue(text: str) -> str:
    """A list of days is one thing: “monday, wednesday and friday” → “monday & wednesday & friday”, so that no comma cuts it."""
    def one(m):
        got = m["l"] or m["l2"]
        return (m["pre"] or "") + re.sub(_AND + r"(?:on |also )?", " & ", got, flags=re.I)
    return _INLIST.sub(one, text)


def _cut(text: str, m: re.Match) -> str: return (text[:m.start()] + " " + text[m.end():])


def quiet(n: int, days: list[dt.date], load) -> list[dt.date]:
    """n of these days: the emptiest, and not one right after another if it can be helped."""
    if n >= len(days): return days
    cost = lambda c: sum(load(d) / 60 for d in c) + sum(1.5 for a, b in zip(c, c[1:]) if (b - a).days == 1)
    return list(min(itertools.combinations(days, n), key=cost))


def read(text: str, days: str, now: dt.datetime, day: str, load=lambda d: 0) -> tuple[dict | None, str]:
    """→ ({days, since, until}, the text without it), or (None, text) for one single day. `days`: what “every …” already said.
    `until` is the first day that no longer counts; None repeats for good."""
    today, base = now.date(), dt.date.fromisoformat(day)
    monday = today - dt.timedelta(today.weekday())
    mask = lambda ds: "".join(sorted({str(d.weekday()) for d in ds}))
    span = lambda a, n: {"days": days or mask([a + dt.timedelta(i) for i in range(min(n, 7))]), "since": a.isoformat(), "until": (a + dt.timedelta(n)).isoformat()}

    if not days and (m := _TIMES.search(text)):
        n, w = _NUM.get(m["n"].lower()) or int(m["n"]), m["w"].lower()
        if 1 <= n <= 7:
            if "this" in w:
                pool = [today + dt.timedelta(i) for i in range(7 - today.weekday())]
                if len(pool) < n: pool = [today + dt.timedelta(i) for i in range(7)]
            elif "next 7" in w: pool = [today + dt.timedelta(i) for i in range(7)]
            else: pool = [monday + dt.timedelta(7 + i) for i in range(7)]
            got = quiet(n, pool, load)
            if "next" in w or "this" in w: return {"days": mask(got), "since": got[0].isoformat(), "until": (got[-1] + dt.timedelta(1)).isoformat(), "picked": True}, _cut(text, m)
            return {"days": mask(got), "since": today.isoformat(), "until": None, "picked": True}, _cut(text, m)
    if m := _WHOLE.search(text):
        a = monday + dt.timedelta(7) if "next" in m["w"].lower() else today
        return span(a, (monday + dt.timedelta(14 if "next" in m["w"].lower() else 7) - a).days), _cut(text, m)
    if m := _SAMEMONTH.search(text):
        a, b = date(f"{m['a']} {m['m']}", today), date(f"{m['b']} {m['m']}", today)
        if a and b and a < b: return span(a, (b - a).days + 1), _cut(text, m)
    if m := _RANGE.search(text):
        a = date(m["a"], today, same=True)
        b = a and date(m["b"], a)
        if a and b and 0 < (b - a).days < 370 and not (days and re.fullmatch(_WD, m["a"], re.I)): return span(a, (b - a).days + 1), _cut(text, m)
    if m := _NEXT_N.search(text):
        n = int(m["n"] or m["n2"] or m["n3"] or 1)
        u = (m["u"] or m["u2"] or m["u3"]).lower()
        a = date(f["d"], today, same=True) if (f := _FROM.search(text)) else base
        rest = _cut(text, m)
        if f and (g := _FROM.search(rest)): rest = _cut(rest, g)
        n *= 7 if u.startswith("week") else 30 if u == "month" else 1
        if a and 1 <= n <= 366: return span(a, n), rest
    if not days and (m := re.search(rf"\b(?:on )?(?P<l>{_NEAR}(?: & {_NEAR})+)", text, re.I)):
        names = [x.strip().lower() for x in m["l"].split("&")]
        nxt = bool(re.match(r"\s*next week\b", text[m.end():], re.I))
        got = [monday + dt.timedelta(7 + weekday(x)) if nxt and x not in ("today", "tomorrow") else date(x, today, same=True) for x in names]
        rest = _cut(text, m)
        if (w := _WEEK.search(rest)): rest = _cut(rest, w)
        return {"days": mask(got), "since": min(got).isoformat(), "until": (max(got) + dt.timedelta(1)).isoformat(), "list": True}, rest
    if days:                                        # “every …”, with a beginning or an end
        since, until = base, None
        if m := _WEEK.search(text):
            nxt = m["w"].lower() == "next"
            return span(monday + dt.timedelta(7) if nxt else today, 7 if nxt else 7 - today.weekday()), _cut(text, m)
        if m := _FROM.search(text): since, text = date(m["d"], today, same=True) or base, _cut(text, m)
        if m := _UNTIL.search(text):
            if m["e"]:
                e = m["e"].lower()
                until = monday + dt.timedelta(7) if "week" in e else dt.date(today.year + (today.month == 12 or "year" in e), 1 if "year" in e else today.month % 12 + 1, 1)
            elif d := date(m["d"], since): until = d + dt.timedelta(1)
            text = _cut(text, m)
        return {"days": days, "since": since.isoformat(), "until": until.isoformat() if until else None}, text
    return None, text


def name(g: dict, today: dt.date) -> str:
    """How a task that comes on several days says so."""
    short = lambda d: d.strftime("%A %-d %B")
    if not g.get("until"):
        if g["days"] == "0123456": return "every day"
        if g["days"] == "01234": return "every weekday"
        got = [DAYS[int(x)].capitalize() for x in g["days"]]
        return "every " + (", ".join(got[:-1]) + " and " if len(got) > 1 else "") + got[-1]
    a, b = dt.date.fromisoformat(g["day"]), dt.date.fromisoformat(g["until"])
    all_ = [d for i in range((b - a).days) if str((d := a + dt.timedelta(i)).weekday()) in g["days"]]
    if not all_: return short(a)
    if len(all_) == 1: return "on " + short(all_[0])
    if len(all_) > 3 and len(all_) == (b - a).days: return f"every day from {short(all_[0])} to {short(all_[-1])}"
    if len(all_) > 7: return f"{len(all_)} times, from {short(all_[0])} to {short(all_[-1])}"
    return "on " + ", ".join(short(d) for d in all_[:-1]) + " and " + short(all_[-1])
