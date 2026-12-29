"""AIOS — FastAPI server. One process, everything inside."""
import asyncio, base64, datetime, json, os, pathlib, re, subprocess, sys, time
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse, FileResponse, HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

from core.store  import db
from core.context import engine
from core.gateway.iface import Request as GReq
from core.gateway import gate
from core.perms import policy
from core import auth
from core.tools import exec as tools
from core import audit as pc_audit
from core import activity, router, providers, hardware, agent, maker, pilot, plan, rag, watch
from core.voice import live, transcribe as stt
from adapters.local.llama import LlamaAdapter, TooLong, boost_off, list_models, PROFILES, DEFAULT_MODEL

UI_FILE = pathlib.Path(__file__).parent / "ui" / "index.html"
LOCAL: LlamaAdapter | None = None

@asynccontextmanager
async def lifespan(app: FastAPI):
    global LOCAL
    # Create the token before anything can ask for it. Generating it lazily on
    # the first request meant a freshly booted machine had no token file, so
    # the shell, the CLI and voice all got 401s and the desktop looked offline
    # until someone happened to open the browser UI.
    auth.token()
    db.conn()
    LOCAL = LlamaAdapter()
    await asyncio.to_thread(boost_off)              # a crash while answering left the power profile lifted
    providers.init(LOCAL)
    tasks = [asyncio.create_task(LOCAL._reaper()), asyncio.create_task(stt.reaper()), asyncio.create_task(_plan_clock())]
    activity.emit(None, "system", "AIOS backend started")
    yield
    for t in tasks: t.cancel()
    await LOCAL.unload_now()

app = FastAPI(title="AIOS", lifespan=lifespan)

# ── front door ──────────────────────────────────────────────────────────
# Loopback is not a boundary: anything running as this user can reach the
# API, and the API reads the memory store and runs commands. See core/auth.
PUBLIC_PATHS = {"/", "/favicon.ico"}

@app.middleware("http")
async def front_door(request: Request, call_next):
    if not auth.host_ok(request.headers.get("host")):
        # 421: this server does not answer for that name (blocks DNS rebinding)
        return JSONResponse({"detail": "MKOS answers on loopback only."}, status_code=421)
    if not auth.origin_ok(request.headers.get("origin")):
        return JSONResponse({"detail": "Cross-origin requests from untrusted origins are blocked."}, status_code=403)
    cl = request.headers.get("content-length")
    if cl and cl.isdigit() and int(cl) > 10 * 1024 * 1024:
        return JSONResponse({"detail": "Payload too large (10 MB maximum)."}, status_code=413)
    if request.url.path not in PUBLIC_PATHS and not auth.verify(auth.presented(request.headers)):
        return JSONResponse(
            {"detail": "Missing or wrong token. Send 'Authorization: Bearer <token>' "
                       "from ~/aios/config/aios.token (OpenAI-compatible clients: use it as the API key)."},
            status_code=401)
    return await call_next(request)

# ── model registry / selection ──────────────────────────────────────────
def measured_speed() -> dict[str, dict]:
    """Effective tokens/sec per model — median of the last 20 real replies."""
    out: dict[str, dict] = {}
    rows = db.conn().execute(
        "SELECT model, out_tok, ms FROM runs WHERE status='ok' AND out_tok >= 20 AND ms > 0 "
        "AND capability IN ('chat','agent') ORDER BY created_at DESC").fetchall()
    per: dict[str, list] = {}
    for r in rows:
        per.setdefault(r["model"], []).append((r["out_tok"] * 1000.0 / r["ms"], r["ms"]))
    for model, samples in per.items():
        samples = samples[:20]
        rates = sorted(s[0] for s in samples); mid = len(rates) // 2
        median = rates[mid] if len(rates) % 2 else (rates[mid - 1] + rates[mid]) / 2
        out[model] = {"tok_per_s": round(median, 1), "avg_reply_ms": int(sum(s[1] for s in samples) / len(samples)), "runs": len(samples)}
    return out

def registry(is_online: bool | None = None) -> list[dict]:
    speed = measured_speed()
    sel = selected_model()
    out = []
    for m in providers.registry(list_models(), is_online):
        m["measured"] = speed.get(m["id"])
        m["selected"] = (m["id"] == sel)
        out.append(m)
    return out

def selected_model() -> str:
    m = db.kv_get("selected_model", "auto")
    if m == "auto" or "/" in m:
        return m
    if m in PROFILES and any(x["id"] == m and x["available"] for x in list_models()):
        return m
    # the chosen model isn't downloaded (yet): route among the ones that are
    return "auto"

# friendly aliases so IDE / CLI configs stay readable
ALIASES = {"aios": "auto", "aios-auto": "auto", "aios-code": "local-qwen3-8b", "aios-coder": "local-qwen3-8b",
           "aios-fast": "local-qwen3-4b", "aios-daily": "local-qwen3-4b", "aios-quality": "local-qwen3-8b",
           "aios-vision": "local-qwen3-vl-8b", "aios-vl": "local-qwen3-vl-8b",
           "aios-unfiltered": "local-qwen3-8b-abliterated", "aios-dolphin": "local-qwen3-8b-abliterated"}

def resolve(requested: str | None, text: str = "", loaded: str | None = None, needs_vision: bool = False) -> dict:
    """→ {model, provider, mode, reason, task}. Honors explicit ids; routes 'auto'."""
    if requested in ALIASES:
        requested = ALIASES[requested]
        # this PC may have been given another size: then the best one that is here
        if requested != "auto" and not any(m["id"] == requested and m["available"] for m in list_models()):
            requested = "auto"
    want = requested if requested and requested != "auto" else selected_model()
    cls = router.classify(text) if text else {"task": "general", "tokens": 0}
    if needs_vision and want != "auto":
        info = next((m for m in registry(False) if m["id"] == want), {})
        if not info.get("vision"):
            want = "auto"   # explicit model can't see; route to one that can
    if want == "auto":
        net = providers.online()
        r = router.choose(cls["task"], registry(net), loaded, gate.mode(), net,
                          router.prefer_cloud_for(), cls.get("tokens", 0), needs_vision=needs_vision, free=maker.uncensored())
        r["task"] = cls["task"]; r["auto"] = True
        return r
    prov = "local" if want.startswith("local-") else want.split("/", 1)[0]
    return {"model": want, "provider": prov, "mode": "LOCAL" if prov == "local" else "CLOUD",
            "reason": "selected manually", "task": cls["task"], "auto": False}

@app.get("/api/models")
def models():
    return registry()

@app.get("/api/route")
def route_preview(text: str = ""):
    return resolve(None, text, LOCAL._loaded if LOCAL else None)

@app.get("/api/settings")
def get_settings():
    return {
        "selected_model": selected_model(), "auto": selected_model() == "auto",
        "budget_mode": gate.mode(), "budget_modes": list(gate.MODES),
        "thinking": bool(db.kv_get("thinking", False)),
        "prefer_cloud_for": router.prefer_cloud_for(),
        "idle_unload": int(os.environ.get("AIOS_IDLE_UNLOAD", "300")),
    }

class SettingsPatch(BaseModel):
    selected_model:   str | None = None
    budget_mode:      str | None = None
    thinking:         bool | None = None
    prefer_cloud_for: list[str] | None = None

@app.post("/api/settings")
def set_settings(p: SettingsPatch):
    if p.selected_model is not None:
        ids = {m["id"] for m in registry(False)} | {"auto"}
        if p.selected_model not in ids:
            raise HTTPException(400, f"unknown model '{p.selected_model}'")
        db.kv_set("selected_model", p.selected_model)
        activity.emit(None, "settings", f"model → {p.selected_model}")
    if p.budget_mode is not None:
        try: gate.set_mode(p.budget_mode)
        except ValueError as e: raise HTTPException(400, str(e))
        activity.emit(None, "settings", f"budget → {p.budget_mode}")
    if p.thinking is not None:
        db.kv_set("thinking", bool(p.thinking))
    if p.prefer_cloud_for is not None:
        db.kv_set("prefer_cloud_for", [t for t in p.prefer_cloud_for if t in router.TASKS])
    return get_settings()

@app.post("/api/settings/approve")
def approve(data: dict):
    gate.approve_once(data.get("run_key", "next"))
    return {"approved": True}

# ── status / usage / providers ──────────────────────────────────────────
@app.get("/api/status")
def status():
    stats = db.db_stats()
    return {"loaded": LOCAL._loaded if LOCAL else None, "selected_model": selected_model(),
            "budget_mode": gate.mode(), "online": providers.online(), "whisper_loaded": stt.loaded(),
            "jobs": list(activity.jobs.values()), "idle_unload": os.environ.get("AIOS_IDLE_UNLOAD", "300"), **stats}

@app.get("/api/usage")
def usage():
    rows = db.conn().execute(
        "SELECT provider, model, COUNT(*) n, SUM(in_tok) in_tok, SUM(out_tok) out_tok, SUM(cost_est) cost, "
        "AVG(ms) avg_ms, SUM(CASE WHEN status!='ok' THEN 1 ELSE 0 END) failed, MAX(created_at) last "
        "FROM runs GROUP BY provider, model ORDER BY last DESC").fetchall()
    out = [{**dict(r), "mode": "LOCAL" if r["provider"] == "local" else "CLOUD",
            "failure_rate": round(r["failed"] / r["n"], 3) if r["n"] else 0, "quota": "n/a" if r["provider"] == "local" else "unknown"} for r in rows]
    tot = db.conn().execute("SELECT COUNT(*) n, SUM(in_tok) i, SUM(out_tok) o, SUM(cost_est) c FROM runs").fetchone()
    return {"by_model": out, "total": {"requests": tot["n"], "in_tok": tot["i"] or 0, "out_tok": tot["o"] or 0, "cost_est": tot["c"] or 0.0},
            "providers": providers.status_list()}

@app.get("/api/providers")
def provider_status():
    return providers.status_list()

@app.post("/api/providers/reload")
def provider_reload():
    providers.reload()
    return providers.status_list()

@app.post("/api/unload")
async def unload():
    if LOCAL: await LOCAL.unload_now()
    activity.emit(None, "system", "local model unloaded, VRAM freed")
    return {"unloaded": True}

# ── activity ────────────────────────────────────────────────────────────
@app.get("/api/activity")
def activity_recent(limit: int = 100):
    return {"events": activity.recent(limit), "jobs": list(activity.jobs.values())}

@app.get("/api/activity/stream")
async def activity_stream():
    return StreamingResponse(activity.stream(), media_type="text/event-stream")

# ── hardware ────────────────────────────────────────────────────────────
@app.get("/api/hardware")
def hw():
    return hardware.snapshot()

class HwSet(BaseModel):
    what: str
    value: str

@app.post("/api/hardware/set")
async def hw_set(p: HwSet):
    fn = {"profile": lambda v: hardware.set_platform_profile(v), "keyboard": lambda v: hardware.set_keyboard_backlight(int(v)),
          "charge_limit": lambda v: hardware.set_charge_limit(int(v)), "fan": lambda v: hardware.set_fan_mode(v),
          "gpu_mux": lambda v: hardware.set_gpu_mux(v)}.get(p.what)
    if not fn:
        raise HTTPException(400, "what must be profile|keyboard|charge_limit|fan|gpu_mux")
    ok, msg = await asyncio.to_thread(fn, p.value)
    activity.emit(None, "hardware", f"{p.what} → {p.value}: {msg}")
    tools._audit("user", f"hardware {p.what}={p.value}", p.what, "allow" if ok else "deny", msg)
    return {"ok": ok, "message": msg}

# ── voice ───────────────────────────────────────────────────────────────
class Wav(BaseModel):
    path: str

MAX_AUDIO_BYTES = 50 * 1024 * 1024

@app.post("/api/voice/transcribe")
async def voice_transcribe(w: Wav):
    rp = os.path.realpath(w.path)
    if any(rp.startswith(p) for p in ("/etc/", "/proc/", "/sys/", "/dev/", "/root/")):
        raise HTTPException(403, "forbidden path")
    if not os.path.isfile(rp):
        raise HTTPException(404, "no such file")
    if os.path.getsize(rp) > MAX_AUDIO_BYTES:
        raise HTTPException(413, "audio file exceeds 50 MiB limit")
    t0 = time.time()
    text = await stt.transcribe(w.path)
    activity.emit(None, "voice", f"heard: {text[:80]}" if text else "heard nothing", ms=int((time.time() - t0) * 1000))
    return {"text": text, "ms": int((time.time() - t0) * 1000)}

@app.post("/api/voice/warm")
async def voice_warm(think: bool = False):
    jobs = [stt.warm()] + ([LOCAL.preload(_task_model())] if think and LOCAL else [])
    for job in jobs:
        task = asyncio.create_task(job)
        _warming.add(task)                          # keep a reference, or it can be collected half way
        task.add_done_callback(_warming.discard)
    return {"warming": True}

_warming: set = set()

@app.post("/api/voice/live")
async def voice_live():
    """The words while they are spoken: events level (0..1), text (all so far), done, error. Ends when the page closes."""
    async def said():
        async for kind, value in live.listen():
            yield _sse(value, kind)
    return StreamingResponse(said(), media_type="text/event-stream")

@app.post("/api/voice/live/stop")
async def voice_live_stop():
    return {"stopped": live.stop()}

# ── the day planner ─────────────────────────────────────────────────────
class Say(BaseModel):
    text: str
    day: str = ""                                   # the day on screen
    asking: str = ""                                # the question of the planner this answers

class Task(BaseModel):
    id: str
    done: bool | None = None
    title: str | None = None
    start: int | None = None
    mins: int | None = None
    priority: int | None = None
    day: str | None = None
    daily: bool | None = None
    gone: bool | None = None
    free: bool | None = None
    at: str | None = None                           # a time as people write it: “7pm”, “half past six”

class PlanSet(BaseModel):
    start: int | None = None
    end: int | None = None
    protein: int | None = None
    fibre: int | None = None
    remind: bool | None = None
    food_ask: bool | None = None
    speak: bool | None = None
    bed_ask: bool | None = None
    bed_at: str | None = Field(None, max_length=20)  # “11:30 pm”
    kcal: int | None = None                         # 0: no goal
    model: str | None = None                        # “auto” or a model on this PC

class Meal(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    amount: str = Field("", max_length=60)
    protein: float | None = Field(None, ge=0, le=1000)
    fibre: float | None = Field(None, ge=0, le=1000)
    kcal: float | None = Field(None, ge=0, le=20000)
    junk: bool | None = None
    est: bool = False

class Meals(BaseModel):
    day: str = ""
    items: list[Meal] = Field(max_length=30)
    seen: bool = False                              # the list from a photo, so nothing waits any more

class Photo(BaseModel):
    images: list[str] = Field(min_length=1, max_length=4)
    text: str = Field("", max_length=300)
    day: str = ""

class Habit(BaseModel):
    id: str = ""                                    # empty: a new one
    day: str = ""
    set: float | None = None
    add: float = 0
    clear: bool = False
    name: str = Field("", max_length=40)
    kind: str = "yes"
    unit: str = Field("", max_length=16)
    goal: float | None = Field(None, ge=0, le=100000)
    gone: bool | None = None

def _date(s: str) -> str:
    try:
        return datetime.date.fromisoformat(s).isoformat() if s else ""
    except ValueError:
        raise HTTPException(400, "day must look like 2026-12-31")

def _plan_model(sees: bool = False) -> str | None:
    """The model the user chose for the planner, else the best one here. Always on this PC: what you eat is nobody's business."""
    here = [m for m in registry(False) if m["provider"] == "local" and m["available"] and (m.get("vision") or not sees)]
    want = plan.settings()["model"]
    if any(m["id"] == want for m in here):
        return want
    if not sees:
        return _task_model() if here else None
    return router.choose("general", here, LOCAL._loaded if LOCAL else None, "ZERO_COST", False, needs_vision=True, free=maker.uncensored()).get("model")

def _small_picture(p: str) -> str:
    """A photo from a phone is far bigger than a model looks at: 1024 pixels are enough to count rotis."""
    raw = base64.b64decode(p.split(",", 1)[1]) if p.startswith("data:image/") else None
    path = None if raw else pathlib.Path(p.removeprefix("file://")).expanduser()
    if not raw and not (p.startswith(("/", "~", "file://")) and path.is_file() and path.stat().st_size < 60_000_000):
        raise ValueError("That picture is no longer there.")
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", "pipe:0" if raw else str(path), "-frames:v", "1", "-vf", "scale='min(1024,iw)':'min(1024,ih)':force_original_aspect_ratio=decrease", "-f", "image2pipe", "-c:v", "mjpeg", "-q:v", "3", "pipe:1"],
                       input=raw, capture_output=True, timeout=30)
    if not r.stdout:
        raise ValueError("That file is not a picture I can read.")
    return "data:image/jpeg;base64," + base64.b64encode(r.stdout).decode()

async def _food_model(text: str, images: list[str] = ()) -> list[dict]:
    """What a local model sees in a photo or knows about a food. Numbers from the table where it can."""
    model = _plan_model(bool(images)) if LOCAL else None
    if not model:
        raise ValueError("No model here can look at pictures yet. Settings › AI › Image analysis has the one for this PC." if images else "no local model")
    jid = activity.new_job("plan", "looking at your food" if images else "estimating " + text[:60], model=model, mode="LOCAL")
    try:
        small = [await asyncio.to_thread(_small_picture, p) for p in images]
        req = GReq(system=plan.FOOD_SYSTEM, messages=[{"role": "user", "content": ("What food is in this photo?" + (f" The person says: {text}" if text else "")) if images else "I ate: " + text}], model=model,
                   max_tokens=1500, temperature=0.1, schema=plan.FOOD_SCHEMA, images=small)
        out = "".join([t async for t in activity.guard(jid, LOCAL.run(req))])
        found = plan.from_model(json.loads(re.sub(r"<think>.*?</think>", "", out, flags=re.S)))
        activity.end_job(jid)
        return found
    except BaseException as e:
        activity.end_job(jid, ok=False, msg=str(e))
        raise

async def _plan_photo(images: list[str], text: str, day: str) -> str:
    """A photo becomes a list that waits for a yes."""
    try:
        found = await _food_model(text, images)
    except (ValueError, KeyError) as e:
        return str(e) if not isinstance(e, json.JSONDecodeError) else "The model gave no clear answer. Try once more, or write what it was."
    if not found:
        plan.draft(clear=True)
        return "I see no food in this picture. Write what it was, for example “I ate 2 rotis and dal”."
    return _wait_for_yes(found, day)

def _wait_for_yes(found: list[dict], day: str) -> str:
    plan.draft({"items": found, "day": day or datetime.date.today().isoformat()})
    return "I see:\n" + plan.draft_text(found) + "\nAmounts in a photo are a guess. Say “add it” to count it, or write what is different."

async def _plan_do(u: dict) -> str:
    """Carry out what was understood. A model helps with long prose, to find the tasks in it, and with food that the table does not know."""
    drafts = None
    if u["do"] == "ate" and LOCAL:
        unknown = [x for x in (await asyncio.to_thread(plan.foods_in, u["text"]))[1] if not re.fullmatch(r"(?:some )?junk(?: food)?", x, re.I)]
        if unknown:
            try: u = {**u, "est": await _food_model(", ".join(unknown))}
            except Exception: pass                  # then it says that it does not know it
    if u["do"] == "plan" and u["text"]:
        now = datetime.datetime.now()
        drafts = plan.read(u["text"], now, u["day"])
        if plan.is_prose(u["text"], drafts) and LOCAL and any(m["available"] for m in list_models()):
            jid = activity.new_job("plan", "reading your day", model=_plan_model(), mode="LOCAL")
            try:
                req = GReq(system=plan.SYSTEM, messages=[{"role": "user", "content": u["text"]}], model=_plan_model(), max_tokens=1200, temperature=0.1, schema=plan.SCHEMA)
                out = "".join([t async for t in activity.guard(jid, LOCAL.run(req))])
                drafts = plan.checked(u["text"], json.loads(re.sub(r"<think>.*?</think>", "", out, flags=re.S)), now, u["day"]) or drafts
                activity.end_job(jid)
            except Exception as e:                  # the rules' reading still stands
                activity.end_job(jid, ok=False, msg=str(e))
    return await asyncio.to_thread(plan.act, u, None, drafts)

@app.get("/api/plan")
def plan_view(day: str = ""):
    return plan.view(_date(day))

@app.post("/api/plan/say")
async def plan_say(s: Say):
    day, text = _date(s.day), s.text.strip()[:3000]
    if not text:
        raise HTTPException(400, "nothing said")
    u = plan.understand(text, day=day, page=True)
    reply = None
    if s.asking.startswith("food") and not u and not re.match(r"\s*(?:no|nope|nothing|not yet)\b", text, re.I):
        u = {"do": "ate", "text": text}
    elif s.asking:
        reply = plan.answer(s.asking, text)
    # nothing was understood, or it asks on: the next sentence still answers this question
    again = bool(s.asking) and reply in (plan.evening.HELP, *plan.evening.AGAIN)
    if reply is None:                               # on this page a bare list is a list of tasks
        if not u and (text.endswith("?") or re.match(r"(?:what|who|why|when|where|how|which)\b", text, re.I)):
            return {"reply": "Here I look after your day. For a question, open the assistant (Super+I).", "view": plan.view(day)}
        reply = await _plan_do(u or {"do": "plan", "day": day or datetime.date.today().isoformat(), "text": text})
    return {"reply": reply, "view": plan.view(day), "again": again}

@app.post("/api/plan/task")
def plan_task(t: Task):
    new = {k: v for k, v in t.model_dump(exclude={"id"}).items() if v is not None}
    if "day" in new: new["day"] = _date(new["day"])
    if "at" in new:
        new["start"] = plan.when(new.pop("at"), t.id)
        if new["start"] is None:
            raise HTTPException(400, "I could not read that time. Write it like 7pm or 19:00.")
    i = plan.change(t.id, **new)
    if not i:
        raise HTTPException(404, "no such task")
    return plan.view(i["day"])

@app.post("/api/plan/mend")
def plan_mend():
    return {"reply": plan.act({"do": "mend", "late": 0}), "view": plan.view()}

@app.post("/api/plan/carry")
def plan_carry():
    return {"reply": plan.act({"do": "carry"}), "view": plan.view()}

@app.post("/api/plan/settings")
def plan_settings(s: PlanSet):
    if s.bed_at is not None:
        at = plan.evening.parse(s.bed_at)
        if at is None: raise HTTPException(400, "I could not read that bedtime. Write it like 11:30 pm.")
        plan.evening.set_bed(at, datetime.datetime.now(), tonight=False)
    plan.configure(**s.model_dump(exclude={"bed_at"}))
    return plan.view()

@app.delete("/api/plan/food/{id}")
def plan_uneat(id: str, day: str = ""):
    plan.uneat(id)
    return plan.view(_date(day))

@app.post("/api/plan/food")
def plan_food(m: Meals):
    """From the small form, or the list seen in a photo after the user has looked at it."""
    plan.eat([{**x.model_dump(), "amount": x.amount or "your number", "junk": plan.is_junk(x.name) if x.junk is None else x.junk} for x in m.items], _date(m.day))
    if m.seen: plan.draft(clear=True)
    return plan.view(_date(m.day))

class Mark(BaseModel):
    junk: bool
    day: str = ""

@app.post("/api/plan/food/{id}")
def plan_mark(id: str, m: Mark):
    if not plan.junk(id, m.junk):
        raise HTTPException(404, "that meal is not there")
    return plan.view(_date(m.day))

@app.post("/api/plan/photo")
async def plan_photo(p: Photo):
    reply = await _plan_photo(p.images, p.text.strip(), _date(p.day))
    return {"reply": reply, "view": plan.view(_date(p.day))}

@app.post("/api/plan/draft")
def plan_draft(m: Meals):
    """The list from the photo, as the user corrected it. Empty: not this."""
    plan.correct([x.model_dump() for x in m.items])
    return {"draft": plan.draft()}

@app.post("/api/plan/total")
def plan_total(m: Meal, day: str = ""):
    d = _date(day) or datetime.date.today().isoformat()
    return {"reply": plan.total(round(m.kcal or 0), d), "view": plan.view(d)}

@app.post("/api/plan/habit")
def plan_habit(h: Habit):
    day = _date(h.day) or datetime.date.today().isoformat()
    if not h.id:
        if not h.name.strip():
            raise HTTPException(400, "it needs a name")
        plan.habits.add(h.name, h.kind, h.unit, h.goal)
    elif h.gone is not None or (h.goal is not None and h.set is None and not h.add):
        plan.habits.edit(h.id, goal=h.goal, gone=h.gone)
    elif not plan.habits.put(h.id, day, None if h.clear else h.set, h.add):
        raise HTTPException(404, "no such habit")
    return plan.view(day)

@app.post("/api/plan/speak")
async def plan_speak(s: Say):
    """Read a question of the planner aloud. Without a voice on this PC it stays quiet."""
    def go():
        _phrases()                                  # puts the voice folder on the path
        from voice_speak import speak
        speak(s.text[:200])
    try:
        await asyncio.to_thread(go)
    except Exception as e:
        activity.emit(None, "error", f"voice: {e}")
    return {}

def _busy_screen() -> bool:
    """Locked, recorded or shared: not the moment for a question about your day."""
    for d in os.scandir("/proc"):
        if d.name.isdigit():
            try:
                if pathlib.Path(d.path, "comm").read_text().strip() in ("hyprlock", "wf-recorder", "obs"): return True
            except OSError: pass
    return False

async def _plan_clock():
    """Asks at the start and the end of a task, by the clock on the wall: a PC that slept catches up with one question."""
    while True:
        await asyncio.sleep(30)
        try:
            if not await asyncio.to_thread(plan.due, None, False) or await asyncio.to_thread(_busy_screen):
                continue
            tools.desktop_env()
            up = await asyncio.create_subprocess_exec("quickshell", "ipc", "show", stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
            if b"target day" not in (await up.communicate())[0]:
                continue                            # no desktop to ask on: it keeps for later
            if q := await asyncio.to_thread(plan.due):
                q["speak"] = plan.settings()["speak"]
                await (await asyncio.create_subprocess_exec("quickshell", "ipc", "call", "day", "ask", json.dumps(q), stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)).wait()
        except Exception as e:
            activity.emit(None, "error", f"planner: {e}")

# ── conversation history / ledgers ──────────────────────────────────────
@app.get("/api/history/{conversation_id}")
def history(conversation_id: str, limit: int = 50):
    return [{"role": r["role"], "body": r["body"], "created_at": r["created_at"]} for r in db.recent_messages(conversation_id, limit=limit)]

@app.get("/api/runs")
def runs(limit: int = 30):
    return [dict(r) for r in db.conn().execute("SELECT * FROM runs ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()]

@app.get("/api/audit")
def audit(limit: int = 50):
    return [dict(r) for r in db.conn().execute("SELECT * FROM audit ORDER BY at DESC LIMIT ?", (limit,)).fetchall()]

@app.get("/api/projects")
def projects():
    return [dict(r) for r in db.conn().execute("SELECT * FROM projects ORDER BY last_used_at DESC").fetchall()]

@app.post("/api/projects")
def create_project(data: dict):
    pid = db.nid()
    db.conn().execute("INSERT INTO projects (id,name,path,description,created_at,last_used_at) VALUES (?,?,?,?,?,?)",
                      (pid, data.get("name", "Unnamed"), data.get("path"), data.get("description"), db.now(), db.now()))
    db.conn().commit()
    return {"id": pid}

# ── PC control: propose → (confirm) → execute ───────────────────────────
class ToolRequest(BaseModel):
    request: str

# Everyday commands ("open Firefox and go to workspace 2") are recognised by the
# voice allow-list, in microseconds and without a model. The same list serves
# speech, the AI panel and `ai do`, so a phrase means the same thing everywhere.
def _phrases():
    d = str(pathlib.Path(__file__).resolve().parents[1] / "voice")
    if d not in sys.path:
        sys.path.append(d)
    import security
    return security

def _known_command(text: str) -> bool:
    try:
        return len(text) < 200 and _phrases().understood(text)
    except Exception as e:                          # a broken list must not take the AI down with it
        activity.emit(None, "error", f"voice allow-list: {e}")
        return False

async def _do_known(text: str) -> dict:
    tools.desktop_env()
    return await asyncio.to_thread(_phrases().run, text)

# asks for something to be done on this PC, in words the list above does not know
_DO = re.compile(r"^(open|launch|close|turn|switch|set|connect|disconnect|enable|disable|mute|unmute|increase|decrease|"
                 r"raise|lower|kill|quit|rename|move|copy|delete|remove|erase|empty|trash|install|uninstall|send|email|download|(create|make) (a |an |the )?(new )?(folder|directory)|"
                 r"(google|search (the web|online|google|for))|go to|take|play|pause)\b", re.I)

def _wants_action(text: str) -> bool:
    if len(text) > 300 or "?" in text or "```" in text:
        return False
    return bool(_DO.match(_phrases().normalize(text)))

# For carrying out tasks, best first. Being pleasant to chat with says little about this.
# Measured with tools/agent_exam.py, 24 tasks: Qwen3 8B 23, Qwen3.5 9B 23 in both editions, Qwen3.5 4B 23. Gemma 4 E4B 5 of 12.
# Not measured: the 27B, 30B, 14B and Qwen3 4B, placed by size.
TASK_MODELS = ("local-qwen3.8-27b", "local-qwen3.8-27b-abliterated", "local-qwen3-30b-a3b", "local-qwen3-30b-a3b-abliterated", "local-qwen3-14b", "local-qwen3-14b-abliterated",
               "local-qwen3.5-9b", "local-qwen3.5-9b-abliterated", "local-qwen3-8b", "local-qwen3-8b-abliterated", "local-qwen3.5-4b", "local-qwen3.5-4b-abliterated",
               "local-qwen3-4b", "local-qwen3-4b-abliterated")

def _task_model() -> str:
    """The model for a task of several steps: the chosen one when it is good at them, else the best here."""
    here, chosen = {m["id"] for m in list_models() if m["available"]}, selected_model()
    if chosen in TASK_MODELS and chosen in here:    # the default may never have been downloaded
        return chosen
    return next((m for m in TASK_MODELS if m in here), None) or _local_model()

async def _steps(text: str, jid: str, model: str):
    """Plan and run a request, reporting each step to the activity feed."""
    activity.emit(jid, "generate", f"turning request into commands ({model})")
    async for st in tools.plan(text, LOCAL, model, jid):
        activity.emit(jid, {"auto": "executed", "confirm": "approval", "forbidden": "refused"}[st["tier"]], st["cmd"])
        yield st

def _local_model() -> str:
    # routing/classification is ALWAYS local — never spend cloud tokens on it
    if LOCAL and LOCAL._loaded in PROFILES:
        return LOCAL._loaded
    # nothing loaded (after a restart, or idle): the chosen one, or the best that is
    # really downloaded. The default may not be: then every spoken command failed.
    here = [m for m in list_models() if m["available"]]
    chosen = selected_model()
    if any(m["id"] == chosen for m in here):
        return chosen
    best = max(here, key=lambda m: (PROFILES[m["id"]].get("quality", 0), not PROFILES[m["id"]].get("vision")), default=None)
    return best["id"] if best else DEFAULT_MODEL

@app.post("/api/tool/propose")
async def tool_propose(req: ToolRequest):
    if _known_command(req.request):
        t0 = time.time()
        r = await _do_known(req.request)
        activity.emit(None, "executed", f"{req.request[:80]} → {r['reply'][:80]}", ms=int((time.time() - t0) * 1000))
        return {"cmd": req.request, "tier": "auto", "reason": "known command", "executed": r["executed"],
                "output": r["reply"], "rc": 0, "token": None}
    model = _local_model()
    jid = activity.new_job("control", req.request, model=model, mode="LOCAL")
    t0, status_, err, done = time.time(), "ok", None, []
    try:
        async for st in _steps(req.request, jid, model):
            done.append(st)
        ran = [st for st in done if st["executed"]]
        if not done:
            result = {"cmd": "", "tier": "noop", "reason": "Nothing to run for that request.", "executed": False, "output": "", "token": None}
        else:                                       # one result: how it ended, with what already ran
            result = {**done[-1]}
            if len(ran) > 1 or (ran and not done[-1]["executed"]):
                log = "\n".join(f"✓ {st['cmd']}" + (f"\n{st['output']}" if st["output"] else "") for st in ran)
                if result["tier"] == "auto":
                    result.update(cmd=f"{len(ran)} steps", output=log)
                else:
                    result["reason"] = f"{result['reason']}\nAlready done:\n{log}"
        activity.end_job(jid, ok=result["tier"] != "forbidden", msg=result.get("output", "")[:120] or result["tier"])
    except Exception as e:
        result = {"cmd": "", "tier": "error", "reason": str(e), "executed": False, "output": "", "token": None}
        activity.end_job(jid, ok=False, msg=str(e)); status_, err = "error", str(e)
    db.log_run(provider="local", model=model, capability="tool", conversation_id="tool", context_ids_json="[]",
               in_tok=db.est_tokens(req.request), out_tok=db.est_tokens(result.get("cmd", "")),
               cost_est=0.0, ms=int((time.time() - t0) * 1000), status=status_, error=err)
    return result

class ToolToken(BaseModel):
    token: str

@app.post("/api/tool/exec")
async def tool_exec(t: ToolToken):
    task = pilot.claim(t.token)
    if task:                                        # a task that waited for this OK: carry on to its end, or to the next question
        what, out, pending, ok = task.held["_say"], [], None, False
        async for ev in _pilot_events(task, task.goal):
            out.append(_pilot_text(ev))
            ok = ev.get("ok", ok)
            if ev["kind"] == "approve":
                pending = {"cmd": ev["cmd"], "token": ev["token"], "reason": ev["reason"], "tier": "confirm"}
        return {"executed": ok or bool(pending), "output": "".join(out).strip(), "cmd": what, "rc": 0 if ok else 1, "pending": pending}
    r = await tools.execute(t.token)
    activity.emit(None, "executed" if r.get("executed") else "error", r.get("cmd") or r.get("output", ""))
    return r

@app.post("/api/stop")
async def stop_everything():
    """The Stop key, and a spoken "stop": whatever the assistant is doing ends now."""
    ids = list(activity.jobs)
    return {"stopped": sum(activity.cancel_job(j) for j in ids)}

@app.post("/api/jobs/{jid}/cancel")
async def job_cancel(jid: str):
    """Stop a running generation (Activity panel ✕, AI panel stop button).
    async on purpose: the stop signal is an asyncio.Event on this loop."""
    if not activity.cancel_job(jid):
        raise HTTPException(404, "no such running job")
    return {"cancelled": jid}

@app.post("/api/tool/cancel")
def tool_cancel(t: ToolToken):
    activity.emit(None, "cancelled", "user cancelled a proposed command")
    return {"cancelled": pilot.refuse(t.token) or tools.cancel(t.token)}

# ── chat ────────────────────────────────────────────────────────────────
class ChatRequest(BaseModel):
    message:         str
    conversation_id: str  = "default"
    model:           str  = "auto"
    project_id:      str | None = None
    max_tokens:      int  = 1024
    temperature:     float = 0.7
    images:          list[str] = []
    make:            str  = ""      # picture | video: that model was picked in the list, so every message is for it
    progress: bool = False          # also send the plan's steps as data, for a client that draws them

def _pick(req_model: str, text: str, images: list | None = None):
    r = resolve(req_model, text, LOCAL._loaded if LOCAL else None, needs_vision=bool(images))
    adapter = providers.adapter_for(r["model"]) if r["model"] else None
    return r, adapter

async def _err_stream(msg: str):
    yield f"event: error\ndata: {json.dumps(msg)}\n\n"
    yield "event: done\ndata: {}\n\n"

# What was looked at last. "And what is he wearing?" is about the same clip, so it is shown again.
_shown: dict = {}
_LOOK = ("\n\nWith this message come pictures, or a video as pictures with the second each was taken at and the words spoken in it. "
         "Answer from what can be seen and heard there, and say so when something can't be made out. Start with the answer itself, not with how you got to see it or with what you can't do. "
         "Of a video, tell what happens in order and name the times; don't go through the pictures one by one.")

def _again(req: ChatRequest) -> list:
    """The pictures of a moment ago, when this question goes on about them."""
    if req.images or _shown.get("talk") != req.conversation_id or time.time() - _shown["at"] > 900:
        return []
    return _shown["parts"] if len(req.message) < 300 and watch.AGAIN.search(req.message) else []

@app.post("/api/chat")
async def chat(req: ChatRequest):
    t0 = time.time()
    msg_text = req.message.strip() if req.message else ""
    videos = [p for p in req.images if watch.is_video(p)]
    again = _again(req)
    shown = again or [p for p in req.images if p not in videos]
    if not msg_text and req.images:
        msg_text = "What happens in this video?" if videos else "Describe or analyze this image."
    gone = [p for p in req.images if isinstance(p, str) and p.startswith(("/", "~")) and not pathlib.Path(p).expanduser().is_file()]
    if gone:                                                # said, before a model makes something up about it
        return StreamingResponse(_err_stream("I can't find " + ", ".join(gone).replace(str(pathlib.Path.home()), "~") + "."), media_type="text/event-stream")
    r, adapter = _pick(req.model, msg_text, videos or shown)
    if not adapter or not r["model"]:
        return StreamingResponse(_err_stream(r.get("reason", "") if videos or shown else f"No usable model ({r.get('reason', 'none')})."), media_type="text/event-stream")
    model, cloud = r["model"], r["mode"] == "CLOUD"
    minfo = next((m for m in registry(False) if m["id"] == model), {})
    if cloud and not minfo.get("available", False):
        return StreamingResponse(_err_stream(f"'{model}' is not available: {minfo.get('note', 'provider not configured')}"), media_type="text/event-stream")

    jid = activity.new_job("chat", msg_text, model=model, mode=r["mode"])
    activity.emit(jid, "classified", r["task"] + " task")
    activity.emit(jid, "routed", f"{model} · {r['mode']} · {r['reason']}")
    uid = db.add_object("message", msg_text, conversation_id=req.conversation_id, project_id=req.project_id, role="user")

    ctx_window = minfo.get("ctx", 8192) // (2 if videos or shown else 1)       # the pictures need the other half
    pkg = engine.build(msg_text, req.conversation_id, ctx_window=min(ctx_window, 32768), project_id=req.project_id)
    est_cost = providers.estimate_cost(model, pkg["tokens"] + db.est_tokens(msg_text), req.max_tokens)
    try:
        gate.check(adapter, uid, est_cost, cloud=cloud, free=bool(minfo.get("free")))
    except gate.BudgetDenied as e:
        activity.end_job(jid, ok=False, msg="blocked by budget gate")
        return StreamingResponse(_err_stream(str(e)), media_type="text/event-stream")

    greq = GReq(system=engine.render_system(pkg, model) + (_LOOK if videos or shown else ""), messages=pkg["turns"] + [{"role": "user", "content": msg_text}],
                model=model, max_tokens=req.max_tokens, temperature=req.temperature, think=bool(db.kv_get("thinking", False)),
                images=shown)

    async def sse():
        meta = {"event": "meta", "model": model, "mode": r["mode"], "task": r["task"], "reason": r["reason"], "auto": r.get("auto", False),
                "context_tokens": pkg["tokens"], "budget": pkg["budget"], "retrieved": len(pkg["retrieved"]), "job": jid}
        yield f"event: meta\ndata: {json.dumps(meta)}\n\n"
        parts, status_, err = [], "ok", ""
        try:
            for path in videos:
                async for kind, what in activity.guard(jid, watch.watch(path, stt.told, len(videos))):
                    if kind == "note":
                        activity.emit(jid, "gather", what)
                        yield _sse(what, "note")
                    elif kind == "error":
                        raise RuntimeError(what)
                    else:
                        greq.images = greq.images + what
            if greq.images:
                if not again:                               # the time runs from the first look, or it would never end
                    _shown.update(talk=req.conversation_id, at=time.time(), parts=greq.images)
                yield _sse("Looking at it", "note")
            activity.emit(jid, "generate", f"{model} is answering")
            for spare in (True, True, False):
                try:
                    async for tok in activity.guard(jid, adapter.run(greq)):
                        parts.append(tok)
                        yield f"data: {json.dumps(tok)}\n\n"
                    break
                except TooLong:                             # this model needs more room for a picture than others: fewer of them
                    if parts or not spare or len(greq.images) < 4:
                        raise
                    greq.images = watch.thinner(greq.images)
                    _shown["parts"] = greq.images           # the next question about it fits at once
        except activity.Cancelled:
            status_ = "cancelled"
            yield f"data: {json.dumps(chr(10) * 2 + '⏹ stopped')}\n\n"
        except Exception as e:
            status_, err = "error", str(e)
            yield f"event: error\ndata: {json.dumps(err)}\n\n"
        full = "".join(parts)
        if status_ == "ok" and not req.images and (true := maker.boast(msg_text, full) or plan.boast(msg_text, full)):
            full += true
            yield _sse(true)
        if full:
            aid = db.add_object("message", full, conversation_id=req.conversation_id, project_id=req.project_id, role="assistant")
            db.link(aid, uid, "answers")
        out_tok = db.est_tokens(full)
        db.log_run(provider=r["provider"] or "local", model=model, capability="chat", conversation_id=req.conversation_id,
                   context_ids_json=json.dumps(pkg["ids"]), in_tok=pkg["tokens"], out_tok=out_tok,
                   cost_est=providers.estimate_cost(model, pkg["tokens"], out_tok), ms=int((time.time() - t0) * 1000),
                   status=status_, error=err or None)
        activity.end_job(jid, ok=status_ == "ok", msg=err or f"{out_tok} tokens")
        yield "event: done\ndata: {}\n\n"
    return StreamingResponse(sse(), media_type="text/event-stream")

# ── terminal agent ──────────────────────────────────────────────────────
@app.post("/api/agent")
async def agent_endpoint(req: ChatRequest):
    if not req.images and (u := plan.understand(req.message)):
        return StreamingResponse(_plan_stream(u), media_type="text/event-stream")
    if meal := await _meal_in(req):
        return meal
    r, adapter = _pick(req.model, req.message, req.images)
    if not adapter or not r["model"]:
        return StreamingResponse(_err_stream(f"No usable model ({r.get('reason', 'none')})."), media_type="text/event-stream")
    minfo = next((m for m in registry(False) if m["id"] == r["model"]), {})
    if r["mode"] == "CLOUD":
        try:
            gate.check(adapter, "agent", providers.estimate_cost(r["model"], 4000, 700), cloud=True, free=bool(minfo.get("free")))
        except gate.BudgetDenied as e:
            return StreamingResponse(_err_stream(str(e)), media_type="text/event-stream")
        if not minfo.get("available"):
            return StreamingResponse(_err_stream(f"'{r['model']}' unavailable: {minfo.get('note')}"), media_type="text/event-stream")
    return StreamingResponse(
        agent.run(req.message, adapter, r["model"], r["mode"], r["reason"], req.conversation_id, engine, GReq,
                  think=bool(db.kv_get("thinking", False)), images=req.images),
        media_type="text/event-stream")

# ── unified entry: do it when it is a command, look when it is about the machine, chat otherwise ──
def _sse(data, event: str = "") -> str:
    return (f"event: {event}\n" if event else "") + f"data: {json.dumps(data)}\n\n"

async def _command_stream(text: str):
    r = await _do_known(text)
    yield _sse({"model": "", "mode": "INSTANT", "task": "command", "reason": "no model needed"}, "meta")
    yield _sse(r["reply"])
    yield _sse({}, "done")

async def _plan_stream(u: dict):
    yield _sse({"model": "", "mode": "INSTANT", "task": "plan", "reason": "your day, on this PC"}, "meta")
    try:
        yield _sse(await _plan_do(u))
    except Exception as e:
        yield _sse(str(e), "error")
    yield _sse({}, "done")

async def _meal_in(req) -> StreamingResponse | None:
    """“I ate this”, with a photo. When there is no food in it, or nothing here can look, the assistant answers as always."""
    if not req.images or getattr(req, "make", None) or not plan.ate_this(req.message) or any(watch.is_video(p) for p in req.images):
        return None
    try:
        found = await _food_model(req.message[:300], req.images[:4])
    except Exception:
        return None
    if not found:
        return None
    async def told():
        yield _sse({"model": _plan_model(True) or "", "mode": "LOCAL", "task": "plan", "reason": "your food, on this PC"}, "meta")
        yield _sse(_wait_for_yes(found, ""))
        yield _sse({}, "done")
    return StreamingResponse(told(), media_type="text/event-stream")

async def _action_stream(req: ChatRequest):
    model = _local_model()
    jid = activity.new_job("control", req.message, model=model, mode="LOCAL")
    yield _sse({"model": model, "mode": "LOCAL", "task": "control", "reason": "carrying out a request", "job": jid}, "meta")
    n, ok = 0, True
    try:
        async for st in _steps(req.message, jid, model):
            n += 1
            if st["tier"] == "confirm":
                yield _sse({k: st[k] for k in ("cmd", "token", "reason", "tier")}, "pending")
                yield _sse("This needs your OK first.")
            elif st["tier"] == "forbidden":
                ok = False
                yield _sse(f"Not done: {st['reason']}.")
            else:
                ok = not st["rc"]
                out = f": {st['output'].splitlines()[0][:200]}" if st["output"] and not ok else ""
                yield _sse(("✓ " if ok else "✗ ") + st["cmd"] + out + "\n")
    except activity.Cancelled:
        yield _sse("⏹ stopped")
    except Exception as e:
        ok = False
        yield _sse(str(e), "error")
    activity.end_job(jid, ok=ok)
    if not n and ok:                                # a fixed answer: a chat model asked to "do" things pretends it did
        yield _sse("I can't do that, so nothing was changed. I can open apps, move and arrange windows, set volume and "
                   "brightness, control music, make folders, search the web, and check what is wrong with this PC.")
    yield _sse({}, "done")

async def _pilot_events(task: pilot.Task, title: str):
    """Run a task as a job that shows in the activity feed and can be stopped."""
    task.jid = activity.new_job("task", title, model=task.model, mode="LOCAL")
    pilot.running[task.jid] = task
    ok = False
    try:
        async for ev in task.run():
            if ev["kind"] == "plan": activity.emit(task.jid, "generate", "plan: " + " → ".join(ev["steps"]))
            if ev["kind"] == "approve": activity.emit(task.jid, "approval", ev["cmd"])
            ok = ev.get("ok", ok) or ev["kind"] == "approve"
            yield ev
    except activity.Cancelled:
        yield {"kind": "end", "ok": False, "text": "⏹ Stopped. " + task.summary()}
    finally:
        pilot.running.pop(task.jid, None)
        activity.end_job(task.jid, ok=ok)

class Tell(BaseModel):
    message: str

@app.post("/api/tell")
async def tell(req: Tell):
    """Say something to a task while it works: it changes its plan. → its goal, or null when nothing is running."""
    task = next(reversed(pilot.running.values()), None)
    if not task or not req.message.strip():
        return {"told": None}
    task.told.append(req.message.strip()[:400])
    activity.emit(task.jid, "received", f"told: {req.message[:80]}")
    return {"told": task.goal}

def _pilot_text(ev: dict) -> str:
    if ev["kind"] == "plan":
        return "Plan: " + " → ".join(ev["steps"]) + "\n\n"
    if ev["kind"] == "step":
        return ("✓ " if ev["ok"] else "✗ ") + ev["what"] + ("" if ev["ok"] else f" ({ev['happened']})") + "\n"
    if ev["kind"] == "told":
        return f"You said: {ev['text']}\n"
    return "\n" + ev["text"] if ev["kind"] == "end" else "This step needs your OK first."

async def _pilot_stream(req: ChatRequest):
    goal, model = pilot.goal(req.message), _task_model()
    task = pilot.Task(goal, LOCAL, model, "")
    started = False
    try:
        async for ev in _pilot_events(task, goal):
            if not started:                         # the job id, for the Stop button
                started = True
                yield _sse({"model": model, "mode": "LOCAL", "task": "task", "reason": "doing it step by step", "job": task.jid}, "meta")
            if ev["kind"] == "approve":
                yield _sse({"cmd": ev["cmd"], "token": ev["token"], "reason": ev["reason"], "tier": "confirm"}, "pending")
            if req.progress:
                yield _sse({"steps": task.steps, "at": task.at, "what": ev.get("what", "")}, "task")
            yield _sse(_pilot_text(ev))
    except Exception as e:
        yield _sse(str(e), "error")
    yield _sse({}, "done")

async def _make_stream(job: dict, title: str, conversation: str = ""):
    """A picture or a video, made here. The chat model leaves the graphics card meanwhile."""
    jid = activity.new_job("make", title, mode="LOCAL")
    yield _sse({"model": "", "mode": "LOCAL", "task": job["kind"], "reason": "made on this PC", "job": jid}, "meta")
    ok = False
    try:
        if why := maker.ready(job):
            yield _sse(why)
        else:
            yield _sse(f"Making your {job['kind']}: {job['prompt'][:200]}\n\n")
            async for kind, said in maker.run(job, jid):
                if kind == "note":
                    activity.emit(jid, "generate", said)
                    yield _sse(f"· {said}\n")
                elif kind == "file":
                    ok = True
                    maker.remember(conversation, job, said)
                    home = str(pathlib.Path.home())
                    yield _sse({"path": said}, "file")
                    yield _sse(f"\nSaved in {said.replace(home, '~', 1)}")
                else:
                    yield _sse(f"\n{said}")
    except activity.Cancelled:
        yield _sse("\n⏹ Stopped.")
    except Exception as e:
        yield _sse(str(e), "error")
    finally:
        activity.end_job(jid, ok=ok)
    yield _sse({}, "done")

async def _audit_stream(req: ChatRequest):
    jid = activity.new_job("audit", req.message, mode="INSTANT")
    yield _sse({"model": "", "mode": "INSTANT", "task": "audit", "reason": "measured, not guessed", "job": jid}, "meta")
    yield _sse({"stage": "gather", "msg": "checking services, disk, memory, network, security and the log"}, "step")
    try:
        yield _sse(pc_audit.report(await pc_audit.findings()))
        activity.end_job(jid)
    except Exception as e:
        activity.end_job(jid, ok=False, msg=str(e))
        yield _sse(f"The check could not finish: {e}", "error")
    yield _sse({}, "done")

@app.post("/api/ask")
async def ask(req: ChatRequest):
    if not req.images and _known_command(req.message):
        return StreamingResponse(_command_stream(req.message), media_type="text/event-stream")
    if not req.images and not req.make and (u := plan.understand(req.message)):        # before “move …” and “make …” mean something else
        return StreamingResponse(_plan_stream(u), media_type="text/event-stream")
    if meal := await _meal_in(req):                 # a photo of your lunch
        return meal
    if not req.images and (seen := await asyncio.to_thread(watch.named, req.message)):      # "what happens in party.mp4?"
        req.images = [seen]
    if req.make in ("picture", "video") and req.message.strip() and maker.making:
        job = maker.chosen(req.message, [p for p in req.images if not watch.is_video(p)], req.conversation_id, req.make)
        return StreamingResponse(_make_stream(job, req.message, req.conversation_id), media_type="text/event-stream")
    if job := maker.wants(req.message, [p for p in req.images if not watch.is_video(p)], "" if req.images else req.conversation_id):
        return StreamingResponse(_make_stream(job, req.message, req.conversation_id), media_type="text/event-stream")
    if not req.images and pc_audit.wants(req.message):
        return StreamingResponse(_audit_stream(req), media_type="text/event-stream")
    if not req.images and LOCAL and pilot.wants(req.message):
        return StreamingResponse(_pilot_stream(req), media_type="text/event-stream")
    if not req.images and _wants_action(req.message):
        return StreamingResponse(_action_stream(req), media_type="text/event-stream")
    cls = router.classify(req.message)
    if cls["diagnostic"] and not req.images:
        return await agent_endpoint(req)
    return await chat(req)

# ── OpenAI-compatible gateway for coding tools ──────────────────────────
# Point Continue / Cline / Aider / Zed / any OpenAI client at
# http://127.0.0.1:8778/v1 (any api key). It goes through the same routing
# and cost gate, but does NOT touch the personal memory graph — an IDE sends
# its own file context, so we pass the messages straight through.
def _oai_model_list():
    data = [{"id": "auto", "object": "model", "created": int(time.time()), "owned_by": "aios",
             "aios": {"role": "router", "note": "picks the best available model per request"}}]
    for alias in ("aios-code", "aios-fast", "aios-quality", "aios-vision", "aios-unfiltered"):
        data.append({"id": alias, "object": "model", "created": int(time.time()), "owned_by": "aios",
                     "aios": {"role": "alias", "maps_to": ALIASES[alias]}})
    for m in registry():
        if m["available"]:
            data.append({"id": m["id"], "object": "model", "created": int(time.time()),
                         "owned_by": m["provider"],
                         "aios": {"role": m["role"], "vision": m.get("vision", False),
                                  "quality": m["quality"], "ctx": m["ctx"], "where": "local" if m["provider"] == "local" else ("free" if m.get("free") else "paid")}})
    return data

@app.get("/v1/models")
def oai_models():
    data = _oai_model_list()
    # `data` for OpenAI clients; `models` so Codex CLI's model-refresh is happy too
    return {"object": "list", "data": data, "models": [{"name": m["id"], "model": m["id"]} for m in data]}

@app.get("/api/tags")   # Ollama-compatible discovery (some tools probe this)
def ollama_tags():
    return {"models": [{"name": m["id"], "model": m["id"]} for m in _oai_model_list()]}

class OAIRequest(BaseModel):
    model: str = "auto"
    messages: list
    stream: bool = False
    max_tokens: int | None = None
    temperature: float = 0.4
    top_p: float | None = None

def _oai_extract(messages: list) -> tuple[str, list, str]:
    """→ (system, non-system messages, last user text for routing)."""
    system, rest, last_user = "", [], ""
    for m in messages:
        role = m.get("role")
        content = m.get("content", "")
        text = content if isinstance(content, str) else " ".join(
            p.get("text", "") for p in content if isinstance(p, dict) and p.get("type") == "text")
        if role == "system":
            system = (system + "\n" + text).strip() if system else text
        else:
            rest.append(m)
            if role == "user":
                last_user = text
    return system, rest, last_user

@app.post("/v1/chat/completions")
async def oai_chat(req: OAIRequest):
    system, msgs, last_user = _oai_extract(req.messages)
    # coding tools mostly want code → bias routing toward the code model, but honour an explicit id
    r = resolve(req.model, last_user, LOCAL._loaded if LOCAL else None,
                needs_vision=any(isinstance(m.get("content"), list) for m in msgs))
    model = r["model"]
    adapter = providers.adapter_for(model) if model else None
    if not adapter or not model:
        raise HTTPException(503, f"no usable model ({r.get('reason', 'none')})")
    minfo = next((m for m in registry(False) if m["id"] == model), {})
    cloud = r["mode"] == "CLOUD"
    if cloud and not minfo.get("available"):
        raise HTTPException(503, f"'{model}' unavailable: {minfo.get('note')}")
    try:
        gate.check(adapter, "oai", providers.estimate_cost(model, db.est_tokens(last_user), req.max_tokens or 1024),
                   cloud=cloud, free=bool(minfo.get("free")))
    except gate.BudgetDenied as e:
        raise HTTPException(402, str(e))

    greq = GReq(system=system or "You are a precise coding assistant.", messages=msgs, model=model,
                max_tokens=req.max_tokens or 2048, temperature=req.temperature, think=False)
    created, cid, t0 = int(time.time()), "chatcmpl-" + db.nid(), time.time()
    jid = activity.new_job("ide", last_user[:80] or "completion", model=model, mode=r["mode"])

    if req.stream:
        async def gen():
            head = {"id": cid, "object": "chat.completion.chunk", "created": created, "model": model,
                    "choices": [{"index": 0, "delta": {"role": "assistant"}, "finish_reason": None}]}
            yield f"data: {json.dumps(head)}\n\n"
            out, status_, err = [], "ok", None
            activity.emit(jid, "generate", f"{model} · IDE")
            try:
                async for tok in activity.guard(jid, adapter.run(greq)):
                    out.append(tok)
                    chunk = {"id": cid, "object": "chat.completion.chunk", "created": created, "model": model,
                             "choices": [{"index": 0, "delta": {"content": tok}, "finish_reason": None}]}
                    yield f"data: {json.dumps(chunk)}\n\n"
            except Exception as e:
                status_, err = "error", str(e)
            tail = {"id": cid, "object": "chat.completion.chunk", "created": created, "model": model,
                    "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]}
            yield f"data: {json.dumps(tail)}\n\n"
            yield "data: [DONE]\n\n"
            db.log_run(provider=r["provider"] or "local", model=model, capability="ide", conversation_id="ide",
                       context_ids_json="[]", in_tok=db.est_tokens(last_user), out_tok=db.est_tokens("".join(out)),
                       cost_est=providers.estimate_cost(model, db.est_tokens(last_user), db.est_tokens("".join(out))),
                       ms=int((time.time() - t0) * 1000), status=status_, error=err)
            activity.end_job(jid, ok=status_ == "ok")
        return StreamingResponse(gen(), media_type="text/event-stream")

    # non-streaming
    out = []
    try:
        async for tok in activity.guard(jid, adapter.run(greq)):
            out.append(tok)
    except Exception as e:
        activity.end_job(jid, ok=False, msg=str(e))
        raise HTTPException(502, str(e))
    text = "".join(out)
    it, ot = db.est_tokens(last_user), db.est_tokens(text)
    db.log_run(provider=r["provider"] or "local", model=model, capability="ide", conversation_id="ide",
               context_ids_json="[]", in_tok=it, out_tok=ot, cost_est=providers.estimate_cost(model, it, ot),
               ms=int((time.time() - t0) * 1000), status="ok", error=None)
    activity.end_job(jid, ok=True, msg=f"{ot} tokens")
    return {"id": cid, "object": "chat.completion", "created": created, "model": model,
            "choices": [{"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": it, "completion_tokens": ot, "total_tokens": it + ot}}

# ── OpenAI Responses API (for Codex CLI 0.155+, which dropped chat wire_api) ──
def _responses_extract(body: dict) -> tuple[str, list, str]:
    """Parse a Responses request → (system, messages, last_user_text)."""
    system = body.get("instructions") or ""
    inp = body.get("input", [])
    msgs, last_user = [], ""
    if isinstance(inp, str):
        msgs.append({"role": "user", "content": inp}); last_user = inp
        return system, msgs, last_user
    for item in inp:
        if not isinstance(item, dict):
            continue
        if item.get("type") in (None, "message"):
            role = item.get("role", "user")
            content = item.get("content", "")
            if isinstance(content, list):
                text = " ".join(p.get("text", "") for p in content
                                if isinstance(p, dict) and p.get("type") in ("input_text", "output_text", "text"))
            else:
                text = content
            if role in ("system", "developer"):
                system = (system + "\n" + text).strip() if system else text
            else:
                msgs.append({"role": "assistant" if role == "assistant" else "user", "content": text})
                if role == "user":
                    last_user = text
    return system, msgs, last_user

@app.post("/v1/responses")
async def oai_responses(body: dict):
    system, msgs, last_user = _responses_extract(body)
    r = resolve(body.get("model", "auto"), last_user, LOCAL._loaded if LOCAL else None)
    model = r["model"]
    adapter = providers.adapter_for(model) if model else None
    if not adapter or not model:
        raise HTTPException(503, f"no usable model ({r.get('reason', 'none')})")
    minfo = next((m for m in registry(False) if m["id"] == model), {})
    cloud = r["mode"] == "CLOUD"
    if cloud and not minfo.get("available"):
        raise HTTPException(503, f"'{model}' unavailable: {minfo.get('note')}")
    try:
        gate.check(adapter, "codex", providers.estimate_cost(model, db.est_tokens(last_user), 2048),
                   cloud=cloud, free=bool(minfo.get("free")))
    except gate.BudgetDenied as e:
        raise HTTPException(402, str(e))

    greq = GReq(system=system or "You are a precise coding assistant.", messages=msgs, model=model,
                max_tokens=body.get("max_output_tokens") or 2048, temperature=body.get("temperature", 0.4), think=False)
    rid, created, t0 = "resp_" + db.nid(), int(time.time()), time.time()
    stream = body.get("stream", False)
    jid = activity.new_job("codex", last_user[:80] or "responses", model=model, mode=r["mode"])

    if stream:
        async def gen():
            def ev(t, d): return f"event: {t}\ndata: {json.dumps({'type': t, **d})}\n\n"
            base_resp = {"id": rid, "object": "response", "created_at": created, "model": model, "status": "in_progress"}
            yield ev("response.created", {"response": base_resp})
            yield ev("response.output_item.added", {"output_index": 0,
                     "item": {"id": "msg_0", "type": "message", "role": "assistant", "content": []}})
            yield ev("response.content_part.added", {"item_id": "msg_0", "output_index": 0, "content_index": 0,
                     "part": {"type": "output_text", "text": ""}})
            out, err = [], None
            activity.emit(jid, "generate", f"{model} · Codex")
            try:
                async for tok in activity.guard(jid, adapter.run(greq)):
                    out.append(tok)
                    yield ev("response.output_text.delta", {"item_id": "msg_0", "output_index": 0, "content_index": 0, "delta": tok})
            except Exception as e:
                err = str(e)
            full = "".join(out)
            yield ev("response.output_text.done", {"item_id": "msg_0", "output_index": 0, "content_index": 0, "text": full})
            item = {"id": "msg_0", "type": "message", "role": "assistant",
                    "content": [{"type": "output_text", "text": full}]}
            yield ev("response.output_item.done", {"output_index": 0, "item": item})
            it, ot = db.est_tokens(last_user), db.est_tokens(full)
            done_resp = {**base_resp, "status": "completed" if not err else "failed", "output": [item],
                         "usage": {"input_tokens": it, "output_tokens": ot, "total_tokens": it + ot}}
            yield ev("response.completed", {"response": done_resp})
            db.log_run(provider=r["provider"] or "local", model=model, capability="codex", conversation_id="codex",
                       context_ids_json="[]", in_tok=it, out_tok=ot,
                       cost_est=providers.estimate_cost(model, it, ot), ms=int((time.time() - t0) * 1000),
                       status="ok" if not err else "error", error=err)
            activity.end_job(jid, ok=not err)
        return StreamingResponse(gen(), media_type="text/event-stream")

    out = []
    try:
        async for tok in activity.guard(jid, adapter.run(greq)):
            out.append(tok)
    except Exception as e:
        activity.end_job(jid, ok=False, msg=str(e)); raise HTTPException(502, str(e))
    text = "".join(out)
    it, ot = db.est_tokens(last_user), db.est_tokens(text)
    db.log_run(provider=r["provider"] or "local", model=model, capability="codex", conversation_id="codex",
               context_ids_json="[]", in_tok=it, out_tok=ot, cost_est=providers.estimate_cost(model, it, ot),
               ms=int((time.time() - t0) * 1000), status="ok", error=None)
    activity.end_job(jid, ok=True, msg=f"{ot} tokens")
    return {"id": rid, "object": "response", "created_at": created, "model": model, "status": "completed",
            "output": [{"id": "msg_0", "type": "message", "role": "assistant",
                        "content": [{"type": "output_text", "text": text}]}],
            "usage": {"input_tokens": it, "output_tokens": ot, "total_tokens": it + ot}}

# ── RAG (retrieval-augmented) ───────────────────────────────────────────
class RagIngest(BaseModel):
    path: str
    project_id: str | None = None
    tag: str = "rag"
    embed: bool = True

class RagQuery(BaseModel):
    q: str
    k: int = 5
    project_id: str | None = None

@app.post("/api/rag/add")
def rag_add(req: RagIngest):
    try:
        return rag.ingest_path(req.path, req.project_id, req.tag, req.embed)
    except FileNotFoundError:
        raise HTTPException(404, f"not found: {req.path}")
    except Exception as e:
        raise HTTPException(500, f"ingest failed: {e}")

@app.post("/api/rag/query")
def rag_query(req: RagQuery):
    return {"hits": rag.query(req.q, req.k, req.project_id)}

@app.get("/api/rag/stats")
def rag_stats():
    return rag.stats()

@app.post("/api/rag/embed")
def rag_embed_now():
    return rag.embed_pending()

# ── memory control ──────────────────────────────────────────────────────
class ForgetReq(BaseModel):
    scope: str = "conversations"      # conversations | all

@app.post("/api/memory/forget")
def memory_forget(req: ForgetReq):
    """Delete remembered content; settings, grants, audit and ledger are kept."""
    try:
        return db.forget(req.scope)
    except ValueError as e:
        raise HTTPException(400, str(e))

# ── serve UI ────────────────────────────────────────────────────────────
# The page is served without a token (it is how you get one) and hands the
# token to its own fetches. Safe because the Host check above means a rebound
# origin never reaches this handler, and no CORS headers are ever sent.
_TOKEN_SHIM = """<script>
(() => {
  const T = "%TOKEN%", f = window.fetch;
  window.fetch = (input, init = {}) => {
    const u = String(typeof input === "string" ? input : input.url);
    if (u.startsWith("/") || u.startsWith(location.origin)) {
      init = { ...init, headers: { ...(init.headers || {}), "Authorization": "Bearer " + T } };
    }
    return f(input, init);
  };
})();
</script>"""

@app.get("/")
def root():
    if UI_FILE.exists():
        html = UI_FILE.read_text()
        shim = _TOKEN_SHIM.replace("%TOKEN%", auth.token())
        if "<script>" in html:
            html = html.replace("<script>", shim + "\n<script>", 1)
        else:
            html += shim
        return HTMLResponse(html)
    return {"status": "AIOS running"}
