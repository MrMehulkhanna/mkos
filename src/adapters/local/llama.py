"""
Local llama-server adapter.

Starts llama-server on demand and offloads as much of the model to the GPU as
this machine's free VRAM allows (llama.cpp's -fit), so the same setup suits a
4 GB laptop GPU and a 24 GB desktop card. Auto-unloads after idle — this is
what keeps Hyprland smooth.

KV cache at q8_0 = half the VRAM of fp16 cache.
Flash attention on = faster, lower VRAM for long contexts.
"""
import asyncio, glob, json, os, pathlib, re, shutil, subprocess, time
import httpx
from core.gateway.iface import Capability, Request, attach_images

HOME     = pathlib.Path(os.environ.get("AIOS_HOME", pathlib.Path.home() / "aios"))
# A locally built server (AIOS_HOME/llama-server, e.g. a CUDA build) wins;
# otherwise use the distribution's llama-server (Arch: `llama-cpp` + a
# `ggml-vulkan`/`ggml-cuda` backend), so a fresh install works out of the box.
_LOCAL_BIN = HOME / "llama-server"
BIN = _LOCAL_BIN if _LOCAL_BIN.exists() else pathlib.Path(shutil.which("llama-server") or _LOCAL_BIN)
PORT     = int(os.environ.get("LLAMA_PORT", "8779"))
IDLE_SEC = int(os.environ.get("AIOS_IDLE_UNLOAD", "300"))
# generation threads: about half the CPU, leaving the rest for the desktop
THREADS  = int(os.environ.get("AIOS_THREADS", max(2, min(8, (os.cpu_count() or 4) // 2 - 2))))
# on battery: half of that, and no busy-polling between work items — a laptop
# in power-saver mode otherwise spends its whole CPU budget on the model and
# the desktop stops responding while an answer is generated
THREADS_BATTERY = int(os.environ.get("AIOS_THREADS_BATTERY", max(2, THREADS // 2)))
LOG = HOME / "logs" / "llama-server.log"
# another model is asked for while one is answering: wait at most this long for it
SWITCH_WAIT = 180
# On battery an idle model gives the GPU back sooner, so a hybrid laptop's
# NVIDIA GPU can power down between questions.
IDLE_SEC_BATTERY = int(os.environ.get("AIOS_IDLE_UNLOAD_BATTERY", "30"))

def _on_battery() -> bool:
    for status in glob.glob("/sys/class/power_supply/BAT*/status"):
        try:
            if pathlib.Path(status).read_text().strip() == "Discharging":
                return True
        except OSError:
            pass
    return False

def _log_tail(n: int = 6) -> str:
    """Last lines llama-server wrote — the real reason a load failed."""
    try:
        lines = [l for l in LOG.read_text(errors="replace").splitlines() if l.strip()]
    except OSError:
        return ""
    return " | ".join(lines[-n:])[-600:]

# ── model registry ───────────────────────────────────────────────────────
# ngl = layers on GPU (99 = everything). These are only fallbacks for an older
# llama-server without -fit, tuned for a 6 GB GPU next to a compositor; a
# current one sizes the offload to the free VRAM of whatever GPU it finds.
# Setting the profile's env var (e.g. AIOS_8B_NGL) forces a fixed value.
#
# quality: relative local ranking 1–5. No local model on this GPU is
# frontier-class — that tier only exists as a cloud adapter (paid, opt-in).
PROFILES: dict[str, dict] = {
    "local-qwen3-4b": {
        "dir": "qwen3-4b", "ngl": 99, "ctx": 8192,
        "label": "Qwen3 4B", "role": "Daily",
        "quality": 3, "speed": "fast", "vram": "~2.6 GB", "ram": "~0.5 GB",
        "note": "Quick answers, small enough for most graphics cards.",
    },
    "local-qwen3-8b": {
        "dir": "qwen3-8b", "ngl": int(os.environ.get("AIOS_8B_NGL", "28")), "ngl_env": "AIOS_8B_NGL", "ctx": 6144,
        "label": "Qwen3 8B", "role": "Quality",
        "quality": 4, "speed": "medium", "vram": "~4.2 GB", "ram": "~2 GB",
        "note": "Better answers and code. Fits a 6 GB card.",
    },
    "local-qwen3-8b-abliterated": {
        "dir": "qwen3-8b-abliterated", "ngl": int(os.environ.get("AIOS_UNFILTERED_NGL", "28")), "ngl_env": "AIOS_UNFILTERED_NGL", "ctx": 8192,
        "label": "Qwen3 8B Uncensored", "role": "Unfiltered", "suits": "Quality",
        "quality": 4, "speed": "medium", "vram": "~5 GB", "ram": "~1 GB",
        "min_bytes": 4_500_000_000,
        "note": "Qwen3 8B with its refusal behaviour removed: strong at code and long questions, answers directly.",
    },

    "local-qwen3-vl-8b": {
        "dir": "qwen3-vl-8b", "ngl": int(os.environ.get("AIOS_VL_NGL", "24")), "ngl_env": "AIOS_VL_NGL", "ctx": 8192,
        "label": "Qwen3-VL 8B", "role": "Vision", "vision": True,
        "quality": 4, "speed": "medium", "vram": "~4.5 GB", "ram": "~2.5 GB",
        "note": "Sees images & video frames (Apache-2.0). Fits an 8 GB card; slower on smaller ones.",
    },
}
DEFAULT_MODEL = "local-qwen3-4b"

ROLES = ("Code", "Quality", "Daily", "Vision", "Unfiltered")

def _role(meta: dict, vision: bool) -> str:
    """What the automatic choice may use a model for. Files written by an older
    mkos-models have no role, only tags."""
    if meta.get("by_hand"):
        return "Custom"                                 # bigger than the card: only when the user picks it
    if meta.get("role") in ROLES:
        return meta["role"]
    if meta.get("censored") is False:
        return "Unfiltered"
    tags = meta.get("tags", [])
    if vision:
        return "Vision"
    return "Code" if "coding" in tags and "chat" not in tags else "Custom"

def _parts(path: str) -> list[str]:
    """A big model can come in several files. All of them, first one first."""
    m = re.search(r"-\d{5}-of-(\d{5})\.gguf$", str(path))
    return [f"{str(path)[:m.start()]}-{i:05d}-of-{m[1]}.gguf" for i in range(1, int(m[1]) + 1)] if m else [str(path)]

def _size(path: str) -> int:
    return sum(os.path.getsize(p) for p in _parts(path) if os.path.exists(p))

def _name(folder: str) -> str:
    """A readable name for a model that came without a description: qwen3.5-9b-abliterated -> Qwen3.5 9B Uncensored."""
    if "-" not in folder or " " in folder:
        return folder
    words = ["Uncensored" if w.lower() in ("abliterated", "uncensored") else w.upper() if re.fullmatch(r"e?\d+(\.\d+)?b|gguf|it|vl", w.lower()) else w[:1].upper() + w[1:]
             for w in folder.split("-")]
    return " ".join(words)

def _discover() -> None:
    """Anything else in ~/aios/models — downloaded with mkos-models or dropped in by
    hand — becomes selectable too, labelled from its mkos-model.json when present."""
    known = {p["dir"] for p in PROFILES.values()}
    for d in sorted((HOME / "models").glob("*")):
        if not d.is_dir() or d.name in known or d.name.startswith("piper"):
            continue
        ggufs = [g for g in d.glob("*.gguf") if "mmproj" not in g.name.lower()]
        if not ggufs:
            continue
        try:
            meta = json.loads((d / "mkos-model.json").read_text())
        except (OSError, ValueError):
            meta = {}
        if "embed" in d.name or "embed" in meta.get("tags", []):
            continue                                    # embedders aren't chat models
        size_gb = max(_size(g) for g in ggufs) / 1e9
        vision = bool(meta.get("vision")) or any(d.glob("mmproj*.gguf"))
        PROFILES[f"local-{d.name}"] = {
            "dir": d.name, "ngl": 99, "ctx": int(meta.get("ctx", 8192)),
            "label": meta.get("label") or _name(d.name), "role": _role(meta, vision), "suits": meta.get("suits", ""),
            "quality": max(1, min(5, int(meta.get("quality", 3)))), "speed": "fast" if size_gb < 3.5 else "medium",
            "vram": f"~{size_gb + 0.7:.1f} GB", "ram": "—", "vision": vision,
            "note": meta.get("desc") or "Added from ~/aios/models.",
        }

def list_models() -> list[dict]:
    _discover()
    out = []
    for mid, p in PROFILES.items():
        hits = [h for h in glob.glob(str(HOME / "models" / p["dir"] / "*.gguf")) if "mmproj" not in os.path.basename(h).lower()]
        complete = any(_size(h) >= p.get("min_bytes", 1) and all(map(os.path.exists, _parts(h))) for h in hits)
        out.append({
            "id": mid, "provider": "local", "paid": False,
            "label": p["label"], "role": p["role"], "suits": p.get("suits", ""),
            "quality": p["quality"], "speed": p["speed"],
            "vram": p["vram"], "ram": p["ram"], "ctx": p["ctx"], "vision": bool(p.get("vision")),
            "note": p["note"], "available": complete and (not p.get("vision") or bool(glob.glob(str(HOME / "models" / p["dir"] / "mmproj*.gguf")))),
        })
    return out

# ── finish fast, then rest ────────────────────────────────────────────────
# Battery saver holds the GPU at its lowest clock. An answer then takes minutes
# at 8 W instead of seconds at 26 W: 20x slower and about 6x the energy
# (measured: 8B model, RTX 4050). So the profile is lifted to "balanced" while
# the model works, and only then.
BOOST = os.environ.get("AIOS_BATTERY_BOOST", "1") != "0"
_BOOST_MARK = pathlib.Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp")) / "aios-power-boost"

def _profile(new: str | None = None) -> str:
    try:
        r = subprocess.run(["powerprofilesctl", *(["set", new] if new else ["get"])],
                           capture_output=True, text=True, timeout=5,
                           env={**os.environ, "PATH": "/usr/local/bin:/usr/bin:/bin"})   # it is Python: not with our virtualenv
        return r.stdout.strip() if r.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""

def boost_on():
    if BOOST and _on_battery() and _profile() == "power-saver":
        _BOOST_MARK.touch()                       # so a crash in between is put right at the next start
        _profile("balanced")

def boost_off():
    if not _BOOST_MARK.exists():
        return
    _BOOST_MARK.unlink(missing_ok=True)
    # plugged in, or someone chose another profile meanwhile: theirs stays
    if _on_battery() and _profile() == "balanced":
        _profile("power-saver")

_help: str | None = None

def _has(flag: str) -> bool:
    """Whether this llama-server knows a flag (its --help is read once)."""
    global _help
    if _help is None:
        try:
            r = subprocess.run([str(BIN), "--help"], capture_output=True, text=True, timeout=15)
            _help = r.stdout + r.stderr
        except (OSError, subprocess.SubprocessError):
            _help = ""
    return flag in _help

# VRAM -fit leaves free for the desktop. llama.cpp keeps 1 GB, which on a 6 GB
# card pushes the last layers of an 8B model onto the CPU (17 tok/s instead of
# 22); the compositor needs far less than that.
FIT_MARGIN_MB = int(os.environ.get("AIOS_FIT_MARGIN_MB", "384"))

def _find_gguf(sub: str) -> str:
    hits = sorted(
        [h for h in glob.glob(str(HOME / "models" / sub / "*.gguf")) if "mmproj" not in os.path.basename(h).lower()],
        key=_size
    )
    if not hits:
        raise FileNotFoundError(
            f"No .gguf file found in {HOME}/models/{sub}/ — model not downloaded yet"
        )
    profile = next((p for p in PROFILES.values() if p["dir"] == sub), {})
    parts = _parts(hits[-1])
    if _size(hits[-1]) < profile.get("min_bytes", 1) or not all(map(os.path.exists, parts)):
        raise FileNotFoundError(f"Model download in {HOME}/models/{sub}/ is incomplete — wait for it to finish before loading it")
    return parts[0]   # largest = best quality when multiple exist

class TooLong(RuntimeError):
    """The question, with everything that came along, is more than the model can take in at once."""


def _refusal(code: int, body: bytes) -> RuntimeError:
    try:
        e = json.loads(body)["error"]
        said, kind = str(e.get("message", "")), str(e.get("type", ""))
    except (ValueError, KeyError, TypeError):
        said, kind = body.decode("utf-8", "replace")[:200], ""
    if "context" in kind or "context size" in said:
        return TooLong("That is more than this model can take in at once. Try a shorter text or fewer files.")
    return RuntimeError(f"The model could not answer ({said or code}).")


def _shows(req: Request | None) -> bool:
    """Do pictures come with this request?"""
    return bool(req) and (bool(req.images) or any(isinstance(c, dict) and c.get("type") not in (None, "text")
                                                  for m in req.messages if isinstance(m.get("content"), list) for c in m["content"]))


class LlamaAdapter:
    id   = "local"
    paid = False

    def __init__(self):
        self._proc:      asyncio.subprocess.Process | None = None
        self._loaded:    str | None = None
        self._sees = False                # the loaded model was started with its picture reader
        self._last_used: float = 0.0
        self._active = 0                  # requests waiting or streaming right now
        self._answering = 0               # of those, the ones the loaded model is answering
        self._lock = asyncio.Lock()

    def capabilities(self) -> Capability:
        return Capability(chat=True, vision=any(p.get("vision") for p in PROFILES.values()))

    async def health(self) -> bool:
        return BIN.exists()

    async def _reaper(self):
        """Background task that unloads the model after IDLE_SEC silence.

        Never while a model is loading or a request is in flight: a long prompt
        on a laptop on battery can take more than the 30 s battery limit before
        the first token, and unloading then killed the answer half-way."""
        while True:
            await asyncio.sleep(15)
            if self._idle_expired(time.time()):
                await self._unload()

    def _idle_expired(self, now: float) -> bool:
        if not self._proc or self._active or self._lock.locked():
            return False
        limit = IDLE_SEC_BATTERY if _on_battery() else IDLE_SEC
        return now - self._last_used > limit

    async def _unload(self):
        if self._proc:
            try:
                self._proc.terminate()
                await asyncio.wait_for(self._proc.wait(), timeout=10)
            except (asyncio.TimeoutError, ProcessLookupError):
                try: self._proc.kill()
                except ProcessLookupError: pass
        self._proc, self._loaded = None, None

    async def _ensure(self, model: str, see: bool = False):
        """`see`: pictures come with the request. The reader takes about 1 GB of the graphics card, and without
        it more of the model fits there and answers come faster, so it is loaded only when it is needed."""
        async with self._lock:
            if (
                self._loaded == model
                and (self._sees or not see)
                and self._proc is not None
                and self._proc.returncode is None
            ):
                self._answering += 1
                return  # already running, nothing to do

            # another model is wanted: let the answers in progress finish first.
            # Stopping the server under them broke whatever they were part of,
            # a task half-way through its steps for example.
            waited = time.time()
            while self._answering > 0 and self._proc is not None and self._proc.returncode is None \
                    and time.time() - waited < SWITCH_WAIT:
                await asyncio.sleep(0.05)
            await self._unload()
            self._last_used = time.time()
            p = PROFILES[model]
            gguf = _find_gguf(p["dir"])

            args = [
                str(BIN),
                "-m", gguf,
                "--port", str(PORT),
                "--host", "127.0.0.1",
                "-c",   str(p["ctx"]),
                "--cache-type-k", "q8_0",
                "--cache-type-v", "q8_0",
                "--flash-attn", "on",
                "--parallel", "1",
                "--no-warmup",
            ]
            if _on_battery():
                args += ["-t", str(THREADS_BATTERY), "--poll", "0"]
            else:
                args += ["-t", str(THREADS)]
            if _has("--load-mode"):
                args += ["--load-mode", "dio"]           # straight from disk: 6 s instead of 23 s for 5 GB, and no page cache used
            if _has("--fit") and not os.environ.get(p.get("ngl_env", "")):
                args += ["-fit", "on"]                   # as many layers as this GPU's free VRAM allows
                if _has("--fit-target"):
                    args += ["--fit-target", str(FIT_MARGIN_MB)]
            else:
                args += ["-ngl", str(p["ngl"])]
            self._sees = False
            if see and p.get("vision"):
                mm = sorted(glob.glob(str(HOME / "models" / p["dir"] / "mmproj*.gguf")), key=os.path.getsize)
                if mm:
                    args += ["--mmproj", mm[0]]
                    self._sees = True
                    if _has("--image-max-tokens"):
                        args += ["--image-max-tokens", "2048"]       # a whole 4K screenshot would fill its memory
            # keep what the server says (fresh file per load), so a failure can be explained
            try:
                LOG.parent.mkdir(parents=True, exist_ok=True)
                log = open(LOG, "wb")
            except OSError:
                log = None
            try:
                self._proc = await asyncio.create_subprocess_exec(
                    *args,
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=log or asyncio.subprocess.DEVNULL,
                )
            finally:
                if log:
                    log.close()                   # the child has its own copy of the fd

            # wait up to 120 s for server to be ready (8B partial offload is slower)
            async with httpx.AsyncClient() as c:
                for _ in range(240):
                    if self._proc is None:
                        raise RuntimeError(f"loading {model} was cancelled (the model was unloaded meanwhile)")
                    if self._proc.returncode is not None:
                        tail = _log_tail()
                        hint = (f"Out of GPU memory — force fewer GPU layers with {p.get('ngl_env') or 'AIOS_8B_NGL'} "
                                f"in ~/aios/config/aios.env, or pick a smaller model."
                                if "out of memory" in tail.lower() or "alloc" in tail.lower()
                                else f"Details: {LOG}")
                        raise RuntimeError(
                            f"llama-server exited with code {self._proc.returncode} while loading {model}. "
                            f"{hint}" + (f" Last output: {tail}" if tail else "")
                        )
                    try:
                        r = await c.get(f"http://127.0.0.1:{PORT}/health")
                        if r.status_code == 200:
                            self._loaded = model
                            self._answering += 1
                            return
                    except Exception:
                        pass
                    await asyncio.sleep(0.5)

            raise RuntimeError(
                "llama-server did not start within 120 s. "
                "Check GPU drivers and model path."
            )

    async def run(self, req: Request):
        model = req.model if req.model in PROFILES else DEFAULT_MODEL
        self._active += 1
        try:
            if self._active == 1:
                await asyncio.to_thread(boost_on)
            async for tok in self._run(model, req):
                yield tok
        finally:
            self._active -= 1
            self._last_used = time.time()
            if self._active == 0:
                boost_off()                       # not awaited: this also runs when the request is cancelled

    async def _run(self, model: str, req: Request):
        await self._ensure(model, _shows(req))      # counts this request as being answered
        try:
            async for tok in self._stream(req):
                yield tok
        finally:
            self._answering -= 1

    async def _stream(self, req: Request):
        self._last_used = time.time()

        body = {
            "stream": True,
            "max_tokens": req.max_tokens,
            "temperature": req.temperature,
            "chat_template_kwargs": {"enable_thinking": bool(req.think)},
            "messages": [
                {"role": "system", "content": req.system},
                *attach_images(req.messages, req.images),
            ],
        }
        if req.schema:                              # enforced while generating, so it always parses
            body["response_format"] = {"type": "json_schema", "json_schema": {"name": "answer", "schema": req.schema}}
        async with httpx.AsyncClient(timeout=httpx.Timeout(None, connect=5)) as c:
            async with c.stream(
                "POST",
                f"http://127.0.0.1:{PORT}/v1/chat/completions",
                json=body,
            ) as resp:
                if resp.status_code >= 400:         # said out loud: it used to end as an empty answer
                    raise _refusal(resp.status_code, await resp.aread())
                async for line in resp.aiter_lines():
                    if not line.startswith("data: "):
                        continue
                    payload = line[6:].strip()
                    if payload == "[DONE]":
                        break
                    try:
                        delta = json.loads(payload)["choices"][0]["delta"]
                        tok = delta.get("content")
                        if tok:
                            self._last_used = time.time()
                            yield tok
                    except Exception:
                        continue

    async def preload(self, model: str):
        """Load a model before it is asked anything: the voice key was pressed, so
        words are coming, and loading takes as long as saying them. Not on
        battery, where most spoken commands never need the model."""
        if model not in PROFILES or _on_battery():
            return
        try:
            await self._ensure(model)
        except Exception:                           # the request itself will say what is wrong
            return
        self._answering -= 1
        self._last_used = time.time()

    async def unload_now(self):
        await self._unload()
