"""
Tool gateway: the ONLY place a model-proposed command touches the system.

propose()  — local model turns natural language into ONE structured operation,
             policy classifies it, auto-tier runs directly via subprocess_exec
             (NEVER through bash -c), confirm-tier is parked behind a
             cryptographically random, one-time token, forbidden is refused.
execute()  — runs a parked confirm-tier command once by token, consuming it atomically.
"""

import asyncio
import hashlib
import json
import os
import re
import secrets
import shutil
import signal
import sys
import time
from typing import Dict, List, Tuple, Optional

from core.store import db
from core.perms import policy

CONFIRM_WINDOW_S = 60
MAX_OUTPUT_BYTES = 65536  # 64 KB limit to prevent memory exhaustion

_pending: Dict[str, dict] = {}    # token -> {cmd, argv, tier, expires_at, request, request_id, action_hash}

def desktop_env():
    """Point this process at the desktop that is running now. The backend can
    outlive a session (log out, log in), and then its own values are stale."""
    run = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    try:
        live = sorted((d for d in os.scandir(f"{run}/hypr") if os.path.exists(f"{d.path}/.socket.sock")),
                      key=lambda d: d.stat().st_mtime)
        if live and os.environ.get("HYPRLAND_INSTANCE_SIGNATURE") not in [d.name for d in live]:
            os.environ["HYPRLAND_INSTANCE_SIGNATURE"] = live[-1].name
        if not os.path.exists(f"{run}/{os.environ.get('WAYLAND_DISPLAY') or 'none'}"):
            socks = [d.name for d in os.scandir(run) if re.fullmatch(r"wayland-\d+", d.name)]
            if socks:
                os.environ["WAYLAND_DISPLAY"] = sorted(socks)[-1]
    except OSError:
        pass                                        # no desktop (tests, a server)

PROMPT = (
    "You control an Arch Linux desktop (Hyprland, PipeWire, brightnessctl, "
    "playerctl, hyprctl, nmcli, bluetoothctl). Convert the user's request into "
    "command lines, ONE PER LINE, in the order they must run — usually one, never more than five. "
    "Output only commands — no explanation, no markdown, no comments. Never use sudo, $ or backticks. To launch an app, output just its "
    "executable name (firefox, kitty, thunar, antigravity, code). "
    "Volume: wpctl set-volume @DEFAULT_AUDIO_SINK@ 40%  (mute: wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle). "
    "Brightness: mkos-brightness set 60. Workspace: hyprctl dispatch 'hl.dsp.focus({ workspace = 3 })'. "
    "Move the window: hyprctl dispatch 'hl.dsp.window.move({ workspace = 2 })'. "
    "Web search: xdg-open 'https://duckduckgo.com/?q=words+to+find'. A website: xdg-open https://example.com. "
    "New folder: mkdir -p ~/Documents/name. Wi-Fi: nmcli radio wifi on|off. Bluetooth: bluetoothctl power on|off. "
    "Media: playerctl play-pause|next|previous. Lock: hyprlock. "
    "Delete a file: gio trash ~/path/file (never rm, never wildcards). "
    "Only open apps from the installed list below. If any part of the request is not possible with these tools, "
    "or you would have to guess a name, an address or a path, output exactly: NOOP"
)

SECRET_ENV = re.compile(r"(API_?KEY|_TOKEN$|^AIOS_TOKEN$|SECRET|PASSWORD|_PAT$|CREDENTIAL|AUTH)", re.IGNORECASE)

SAFE_ENV_VARS = {
    "PATH", "HOME", "USER", "LANG", "LC_ALL", "LC_CTYPE",
    "DISPLAY", "WAYLAND_DISPLAY", "XDG_RUNTIME_DIR", "XDG_SESSION_TYPE",
    "XDG_CURRENT_DESKTOP", "DBUS_SESSION_BUS_ADDRESS", "TERM",
    "HYPRLAND_INSTANCE_SIGNATURE",          # hyprctl finds the running desktop by it
}

def _clean_env() -> Dict[str, str]:
    """Sanitize environment: whitelist safe variables and strip secrets."""
    clean = {}
    for k, v in os.environ.items():
        if k in SAFE_ENV_VARS or (k.startswith("XDG_") and not SECRET_ENV.search(k)):
            if not SECRET_ENV.search(k):
                clean[k] = v
    if "PATH" not in clean:
        clean["PATH"] = "/usr/local/bin:/usr/bin:/bin"
    # not the backend's own virtualenv: system tools written in Python
    # (powerprofilesctl, …) would start with it and miss their modules
    own = os.path.join(sys.prefix, "bin") if sys.prefix != sys.base_prefix else None
    clean["PATH"] = ":".join(d for d in clean["PATH"].split(":") if d and d != own) or "/usr/bin"
    return clean

def _strip_fences(s: str) -> str:
    s = s.strip()
    # Strip <think> reasoning blocks from thinking models
    s = re.sub(r"<think>.*?</think>", "", s, flags=re.IGNORECASE | re.DOTALL).strip()
    s = re.sub(r"^```[a-zA-Z]*\s*", "", s)
    s = re.sub(r"\s*```$", "", s)
    s = re.sub(r"^\$\s+", "", s)
    return s.strip().splitlines()[0].strip() if s.strip() else ""

def _audit(actor: str, action: str, args: str, decision: str, result: str):
    try:
        db.conn().execute(
            "INSERT INTO audit (actor, action, args_hash, decision, result, at) VALUES (?,?,?,?,?,?)",
            (actor, action, hashlib.sha256(args.encode()).hexdigest()[:16], decision, result[:2000], time.time()),
        )
        db.conn().commit()
    except Exception:
        pass

def _ask_for_commands(request: str) -> str:
    """PROMPT with what is really installed here, so the model picks from it instead of inventing."""
    apps = sorted(policy.GUI_APPS - {"hyprlock"})
    return f"{PROMPT}\n\nInstalled apps: {', '.join(a for a in apps if shutil.which(a)) or 'none'}\n\nRequest: {request}"

async def _run_argv(argv: List[str], timeout: float = 20.0) -> Tuple[int, str]:
    """
    Direct structured process execution using create_subprocess_exec.
    NEVER passes model strings to bash -c.
    Enforces process-group cleanup, bounded timeouts, and output limits.
    """
    if not argv:
        return 1, "Empty command line"

    binary = argv[0]
    # Check binary exists
    resolved = shutil.which(binary)
    if not resolved:
        return 127, f"Executable not found: {binary}"

    env = _clean_env()
    try:
        proc = await asyncio.create_subprocess_exec(
            resolved, *argv[1:],
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            env=env,
            start_new_session=True,  # Isolate in its own process group
        )
    except Exception as e:
        return 1, f"Failed to start process: {e}"

    try:
        out_bytes, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        code = proc.returncode if proc.returncode is not None else 0
        if len(out_bytes) > MAX_OUTPUT_BYTES:
            out_str = out_bytes[:MAX_OUTPUT_BYTES].decode(errors="replace") + "\n...[output truncated]"
        else:
            out_str = out_bytes.decode(errors="replace").strip()
        return code, out_str
    except asyncio.TimeoutError:
        # Terminate entire process group
        try:
            pgid = os.getpgid(proc.pid)
            os.killpg(pgid, signal.SIGTERM)
            await asyncio.sleep(0.3)
            os.killpg(pgid, signal.SIGKILL)
        except Exception:
            pass
        return 0, "(process running in background or timed out)"

def _expand(arg: str) -> str:
    """~ is the only expansion done here; there is no shell to do any other."""
    return os.path.expanduser(arg) if arg == "~" or arg.startswith("~/") else arg

async def _launch(argv: List[str]) -> Tuple[int, str]:
    """Open a desktop app and leave it running.

    Its own systemd unit, so it outlives this request and a backend restart
    (waiting for it here used to end with the timeout killing the app)."""
    resolved = shutil.which(argv[0])
    if not resolved:
        return 127, f"{argv[0]} is not installed"
    cmd, env = [resolved, *map(_expand, argv[1:])], _clean_env()
    if shutil.which("systemd-run") and os.path.exists(f"{env.get('XDG_RUNTIME_DIR')}/systemd/private"):
        keep = [f"--setenv={k}={v}" for k, v in env.items() if k not in ("HOME", "USER")]
        cmd = ["systemd-run", "--user", "--quiet", "--collect", *keep, "--", *cmd]
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
            env=env, start_new_session=True)
    except OSError as e:
        return 1, f"Failed to start {argv[0]}: {e}"
    try:
        code = await asyncio.wait_for(proc.wait(), timeout=2)
    except asyncio.TimeoutError:
        code = 0                                    # started directly, and still open
    return code, f"Opened {argv[0]}" if code == 0 else f"{argv[0]} did not start"

async def _run_pipe(stages: List[List[str]], errs: List[str], timeout: float) -> Tuple[int, str]:
    """a | b | c without a shell: each program is started directly."""
    env, procs, prev = _clean_env(), [], None
    try:
        for i, (argv, err) in enumerate(zip(stages, errs)):
            resolved = shutil.which(argv[0])
            if not resolved:
                return 127, f"Executable not found: {argv[0]}"
            last = i == len(stages) - 1
            r, w = (None, None) if last else os.pipe()
            try:
                procs.append(await asyncio.create_subprocess_exec(
                    resolved, *map(_expand, argv[1:]),
                    stdin=prev if prev is not None else asyncio.subprocess.DEVNULL,
                    stdout=asyncio.subprocess.PIPE if last else w,
                    # an earlier stage's errors would be lost; a pipeline's reader only sees the last
                    stderr=asyncio.subprocess.DEVNULL if err == "null" or not (last or err == "out") else asyncio.subprocess.STDOUT,
                    env=env, start_new_session=True))
            finally:
                if w is not None: os.close(w)
                if prev is not None: os.close(prev)
                prev = r
        out, _ = await asyncio.wait_for(procs[-1].communicate(), timeout=timeout)
        text = out[:MAX_OUTPUT_BYTES].decode(errors="replace").strip()
        return procs[-1].returncode or 0, text + ("\n...[output truncated]" if len(out) > MAX_OUTPUT_BYTES else "")
    except asyncio.TimeoutError:
        return 124, f"(no answer within {timeout:g} s)"
    except OSError as e:
        return 1, f"Failed to start process: {e}"
    finally:
        if prev is not None: os.close(prev)
        for p in procs:                             # head closes early, a hung stage never ends
            if p.returncode is None:
                try: os.killpg(p.pid, signal.SIGKILL)
                except (ProcessLookupError, PermissionError): pass
                await p.wait()

_ERR_REDIRECT = re.compile(r"\s*2>\s*(&1|/dev/null)")

async def _run(cmd: str, timeout: float = 20.0) -> Tuple[int, str]:
    """Run a whole command line — pipes and && || ; included — with no shell.

    The caller has already classified it (or the user approved it). Anything a
    shell would have to interpret ($, backticks, files) is refused, not guessed."""
    if policy.SUBSHELL_CHARS.search(cmd):
        return 2, "Not run: $ and backticks need a shell, which commands from the AI never get."
    segs, ops = policy.split_ops(cmd)
    outs, code, i = [], 0, 0
    while i < len(segs):
        j = i
        while j < len(ops) and ops[j] == "|":
            j += 1
        before = ops[i - 1] if i else ";"
        stages, errs = [], []
        for seg in segs[i:j + 1]:
            m = _ERR_REDIRECT.search(seg)
            plain = _ERR_REDIRECT.sub("", seg)
            argv, err = policy.parse_argv(plain)
            if not argv:
                if len(segs) > 1 and not plain and i == j:      # a trailing ; or newline
                    break
                return 2, f"Not run: {err}"
            if re.search(r"(^|\s)\d?[<>]", re.sub(r"'[^']*'|\"[^\"]*\"", "", plain)):
                return 2, "Not run: writing to or reading from a file with > or < is not supported here."
            stages.append(argv)
            errs.append("" if not m else "null" if "null" in m.group(1) else "out")
        if stages and not ((before == "&&" and code) or (before == "||" and not code)):
            if len(stages) == 1 and stages[0][0].split("/")[-1] in policy.GUI_APPS | {"xdg-open"}:
                code, out = await _launch(stages[0])
            else:
                code, out = await _run_pipe(stages, errs, timeout)
            if out:
                outs.append(out)
        i = j + 1
    return code, "\n".join(outs)

def _sweep():
    now = time.time()
    for k in [k for k, v in _pending.items() if v["expires_at"] < now]:
        _pending.pop(k, None)

def park(cmd: str, request: str, reason: str, jid: str | None = None, window: int = CONFIRM_WINDOW_S) -> str:
    """Keep a command until the user approves it → its one-time token."""
    _sweep()
    token = secrets.token_urlsafe(32)
    _pending[token] = {
        "cmd": cmd, "argv": policy.argv(cmd), "tier": "confirm", "request": request,
        "request_id": jid or secrets.token_hex(8),
        "action_hash": hashlib.sha256((cmd + request).encode()).hexdigest(),
        "created_at": time.time(), "expires_at": time.time() + window,
    }
    _audit("model", cmd, request, "prompt", reason)
    return token

async def propose(request: str, adapter, model: str, classify_fn=None, jid: str | None = None) -> dict:
    from core.gateway.iface import Request as GReq
    classify_fn = classify_fn or policy.classify

    greq = GReq(
        system="You are a precise Linux command generator.",
        messages=[{"role": "user", "content": _ask_for_commands(request)}],
        model=model, max_tokens=120, temperature=0.1,
    )
    parts = []
    from core import activity
    tokens = adapter.run(greq)
    async for tok in (activity.guard(jid, tokens) if jid else tokens):
        parts.append(tok)
    cmd = _repair(_strip_fences("".join(parts)))

    if not cmd or cmd.upper() == "NOOP" or _stand_in(cmd.split("\n")[0], request):
        _audit("model", "propose", request, "noop", "")
        return {"cmd": "", "tier": "noop", "reason": "Nothing to run for that request.",
                "executed": False, "output": "", "token": None}

    tier, reason = classify_fn(cmd)
    tokens, err = policy.parse_argv(cmd)

    if tier == "forbidden" or not tokens:
        _audit("model", cmd, request, "deny", reason)
        return {"cmd": cmd, "tier": "forbidden", "reason": reason, "executed": False,
                "output": "", "token": None}

    if tier == "auto":
        code, out = await _run(cmd)
        _audit("model", cmd, request, "allow", f"rc={code} {out}")
        return {"cmd": cmd, "tier": tier, "reason": reason, "executed": True,
                "output": out, "rc": code, "token": None}

    # Confirm tier: park behind a cryptographically random, one-time token
    token = park(cmd, request, reason, jid)
    return {"cmd": cmd, "tier": tier, "reason": reason, "executed": False,
            "output": "", "token": token}

MAX_STEPS = 5

def _repair(cmd: str) -> str:
    """Small models write "-5%"; wpctl wants the sign last and takes "-5%" for an option."""
    return re.sub(r"^(wpctl set-volume (?:-l \S+ )?\S+) ([+-])(\d+%)$", r"\1 \3\2", cmd)

def _stand_in(cmd: str, request: str) -> bool:
    """A bare terminal nobody asked for: what a small model offers for an app that isn't installed."""
    return cmd.strip() in policy.TERMINALS and not re.search(
        r"terminal|console|shell|command ?line|" + "|".join(policy.TERMINALS), request, re.I)

async def plan(request: str, adapter, model: str, jid: str | None = None):
    """Carry out a request that takes one or more commands. Yields one result per step.

    Each line runs as soon as the model has finished writing it, so the first
    action does not wait for the rest of the plan. The plan stops at the first
    failure or refusal; from the first step that needs approval on, the
    remaining commands are shown together and approved once."""
    from core import activity
    from core.gateway.iface import Request as GReq
    desktop_env()
    greq = GReq(system="You are a precise Linux command generator.",
                messages=[{"role": "user", "content": _ask_for_commands(request)}],
                model=model, max_tokens=220, temperature=0.1)
    tokens = adapter.run(greq)
    buf, n, waiting, done = "", 0, [], False

    async def lines():
        nonlocal buf
        async for tok in (activity.guard(jid, tokens) if jid else tokens):
            buf += tok
            while "\n" in buf:
                line, buf = buf.split("\n", 1)
                yield line
        yield buf

    thinking = False
    async for line in lines():
        cmd = line.strip()
        if "<think>" in cmd: thinking = True
        if thinking:
            if "</think>" not in cmd: continue
            thinking, cmd = False, cmd.split("</think>")[-1].strip()
        cmd = re.sub(r"^\$\s+", "", cmd.strip("`").strip())
        if done or not cmd or cmd.startswith("#") or cmd in ("bash", "sh"):
            continue
        cmd = _repair(cmd)
        if cmd.upper() == "NOOP" or _stand_in(cmd, request) or n + len(waiting) >= MAX_STEPS:
            done = True
            continue
        tier, reason = policy.classify(cmd)
        unsafe = policy.is_unsafe_plan(cmd)
        if unsafe:
            tier, reason = "forbidden", unsafe
        if tier == "forbidden" or not policy.parse_argv(cmd)[0]:
            _audit("model", cmd, request, "deny", reason)
            yield {"cmd": cmd, "tier": "forbidden", "reason": reason, "executed": False, "output": "", "token": None}
            waiting, done = [], True
        elif waiting or tier != "auto":
            waiting.append((cmd, reason))
        else:
            n += 1
            code, out = await _run(cmd)
            _audit("model", cmd, request, "allow", f"rc={code} {out}")
            yield {"cmd": cmd, "tier": "auto", "reason": reason, "executed": True, "output": out, "rc": code, "token": None}
            if code:
                done = True
    if waiting:
        cmd, reason = " && ".join(c for c, _ in waiting), waiting[0][1]
        yield {"cmd": cmd, "tier": "confirm", "reason": reason, "executed": False, "output": "",
               "token": park(cmd, request, reason, jid)}

async def execute(token: str, expected_request_id: Optional[str] = None) -> dict:
    """
    Executes a parked confirm-tier command once by token.
    Consumes token atomically to prevent replay attacks.
    """
    _sweep()
    p = _pending.pop(token, None)
    if not p:
        return {
            "executed": False,
            "output": "Confirmation token is invalid, expired, or has already been used.",
            "cmd": "",
            "rc": 1
        }

    if expected_request_id and p.get("request_id") != expected_request_id:
        return {
            "executed": False,
            "output": "Token binding mismatch: token is not valid for this session/request.",
            "cmd": "",
            "rc": 1
        }

    # Safety re-check: even confirmed commands cannot execute shell interpreters or forbidden binaries
    forbidden, why = policy.is_forbidden(p["cmd"], p.get("argv"))
    if forbidden:
        _audit("user", p["cmd"], p["request"], "deny_confirmed", why)
        return {"executed": False, "output": f"Refused: {why}", "cmd": p["cmd"], "rc": 1}

    code, out = await _run(p["cmd"], timeout=45)
    _audit("user", p["cmd"], p["request"], "confirmed", f"rc={code} {out}")
    return {"executed": True, "output": out, "cmd": p["cmd"], "rc": code}

def cancel(token: str) -> bool:
    p = _pending.pop(token, None)
    if p:
        _audit("user", p["cmd"], p["request"], "cancelled", "")
    return bool(p)
