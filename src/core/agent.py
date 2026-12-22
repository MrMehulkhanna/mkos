"""
Terminal agent: answers system questions with evidence.

  question → classify → gather relevant read-only diagnostics (auto-tier
  only) → model answers; may ask for ONE more read-only command per round
  (RUN: …) or propose a fix (FIX: …) that the user must confirm.

Everything is emitted to the activity bus so the user can watch it happen.
"""
import asyncio, glob, json, re, time
from core import activity, router
from core.perms import policy
from core.tools import exec as tools
from core.store import db

MAX_ROUNDS = 3
GATHER_CAP = 7000

DIAG = [
    (r"\b(logs?|journal|errors?|warnings?|wrong|problems?|issues?|healthy?|check (up|over)|diagnos\w*)\b",
     ["journalctl -b -p 3 --no-pager -n 300", "systemctl --failed --no-pager", "systemctl --user --failed --no-pager",
      "coredumpctl list --since -7days --no-pager --no-legend"]),
    (r"\b(gpu|nvidia|cuda|vram|graphics|display driver|rtx)\b",
     ["nvidia-smi", "lspci -k | grep -A3 -iE 'vga|3d'", "lsmod | grep -iE 'nvidia|nouveau|i915|xe'",
      "journalctl -b -p err --no-pager -n 300 | grep -iE 'nvidia|drm|gpu'"]),
    (r"\b(boot|kernel|dmesg|crash|freeze|frozen|hang|panic)\b",
     ["journalctl -b -p 3 --no-pager -n 300", "systemctl --failed --no-pager", "uname -a"]),
    (r"\b(service|systemd|systemctl|daemon|unit)\b",
     ["systemctl --failed --no-pager", "systemctl --user --failed --no-pager"]),
    (r"\b(wifi|wi-fi|network|internet|dns|ethernet|connect|ping|nmcli|ip address)\b",
     ["nmcli d", "nmcli g", "ip -br a", "resolvectl status | head -20"]),
    (r"\b(audio|sound|mic|microphone|speaker|pipewire|volume|headphone)\b",
     ["wpctl status | head -45"]),
    (r"\b(disk|storage|space|nvme|ssd|mount|partition|full)\b",
     ["df -h -x tmpfs -x devtmpfs -x efivarfs", "lsblk -o NAME,SIZE,FSTYPE,MOUNTPOINT"]),
    (r"\b(memory|ram|swap|oom|out of memory)\b",
     ["free -h", "ps -eo pmem,rss,comm --sort=-rss | head -8"]),
    (r"\b(cpu|slow|lag|performance|temp|temperature|fan|thermal|throttl|hot|load)\b",
     ["uptime", "sensors", "cat /sys/firmware/acpi/platform_profile", "ps -eo pid,pcpu,pmem,comm --sort=-pcpu | head -8"]),
    (r"\b(battery|charg|power draw|drain)\b",
     ["upower -b", "powerprofilesctl get",
      "ps -eo pcpu,pmem,comm --sort=-pcpu | head -8", "nvidia-smi --query-gpu=power.draw,utilization.gpu,pstate --format=csv"]),
    (r"\b(bluetooth|bt |pair)\b", ["bluetoothctl show | head -12", "bluetoothctl devices"]),
    (r"\b(hyprland|wayland|window|monitor|screen|workspace|compositor)\b",
     ["hyprctl monitors", "hyprctl version | head -2", "journalctl --user -b -p err --no-pager -n 100"]),
    (r"\b(package|pacman|install|update|upgrade)\b", ["pacman -Q | wc -l", "pacman -Qu | head -15"]),
    (r"\b(python|pip|venv|module)\b", ["python3 --version", "which python3", "pip --version"]),
    (r"\b(aios|llama|model|whisper|voice)\b",
     ["systemctl --user status aios.service --no-pager | head -8", "curl -s -m 2 http://127.0.0.1:8778/api/status", "ls ~/aios/models"]),
]

def _machine() -> tuple[str, str]:
    """(laptop|computer, its GPUs) — the agent must not assume one particular machine's hardware."""
    from core import hardware
    kind = "laptop" if glob.glob("/sys/class/power_supply/BAT*") else "computer"
    return kind, " + ".join(hardware.gpus()) or "an unknown GPU"

_KIND, _GPUS = _machine()
SYSTEM = (
    f"You are the AI assistant built into MKOS, running on the user's own {_KIND} (pacman packages; call the system MKOS) "
    "(Hyprland with a Lua config — options via hyprctl eval 'hl.config{…}', dispatch via hyprctl dispatch 'hl.dsp.…' — "
    f"PipeWire, NetworkManager, {_GPUS}, systemd). "
    "Diagnostic command outputs are provided as evidence. Answer ONLY from them: quote the relevant line, "
    "say in plain words what it means and whether it matters, most important first. '300x' means it was logged "
    "300 times. If something is harmless noise, say so. If the evidence does not show the answer, say that "
    "instead of guessing. At most the 3 things that matter most, one or two sentences each; sum up the rest in "
    "one line. Everyday words, no filler.\n"
    "If you need the output of ONE more read-only command to answer, finish your reply with a "
    "single final line exactly like:  RUN: <command>\n"
    "If the fix requires changing the system, do NOT run it — finish with a single final line:  "
    "FIX: <command>   (the user will be asked to confirm). Never use sudo in FIX lines; "
    "the system handles privileges."
)

def _diagnostics_for(text: str) -> list[str]:
    t = text.lower()
    cmds: list[str] = []
    for pat, cs in DIAG:
        if re.search(pat, t):
            for c in cs:
                if c not in cmds:
                    cmds.append(c)
    if not cmds:
        cmds = ["uname -a", "uptime"]
    return cmds[:8]

_JOURNAL = re.compile(r"^(\w{3} [ \d]\d) (\d\d:\d\d):\d\d \S+ ([^:\[]+)(?:\[\d+\])?: (.*)$")

# names in the log that a small model takes for something else ("nvme" for NVIDIA)
_NAMES = [(r"\bnvme", "nvme is the SSD (storage), not the graphics card"), (r"\biwlwifi|\bath1?\dk|\brtw\d", "iwlwifi/ath/rtw is the Wi-Fi card"),
          (r"\bi915\b|\bxe \d", "i915/xe is the Intel graphics"), (r"\bbtusb|\bhci\d", "btusb/hci is Bluetooth")]

def _glossary(text: str) -> str:
    known = [say for pat, say in _NAMES if re.search(pat, text)]
    return text + (f"\n(names: {'; '.join(known)})" if known else "")

def _digest(out: str, keep: int = 14) -> str:
    """A journal excerpt with repeats folded into one line and a count.

    The same error is often logged hundreds of times; raw, one noisy program
    fills the model's whole window and hides everything else."""
    seen: dict[tuple, list] = {}
    rest = []
    for line in out.splitlines():
        m = _JOURNAL.match(line)
        if not m:
            if line.strip() and not line.startswith((" ", "\t", "--")):
                rest.append(line)
            continue
        day, at, unit, msg = m.groups()
        key = (unit, re.sub(r"0x[0-9a-f]+|\d+", "#", msg)[:90])
        e = seen.setdefault(key, [0, f"{day} {at}", "", msg[:220]])
        e[0] += 1; e[2] = f"{day} {at}"
    if not seen:
        return out
    top = sorted(seen.items(), key=lambda kv: -kv[1][0])
    lines = [f"{n}x {unit}: {msg}  (first {a}, last {b})" if n > 1 else f"1x {unit}: {msg}  ({a})"
             for (unit, _), (n, a, b, msg) in top[:keep]]
    if len(top) > keep:
        lines.append(f"… and {len(top) - keep} other kinds of message")
    return "\n".join(lines + rest[:5])

def _battery(out: str) -> str:
    """upower's report in words. It calls the charge "percentage" and the wear
    "capacity"; a small model mixes them up and calls a charged battery healthy."""
    v = dict(re.findall(r"^\s*([a-z][a-z -]+):\s+(.+?)\s*$", out, re.M))
    if "percentage" not in v:
        return out
    lines = [f"charge now: {v['percentage']} ({v.get('state', 'unknown')})"]
    if m := re.match(r"[\d.]+", v.get("capacity", "")):
        wear = float(m[0])
        word = "good" if wear >= 85 else "worn, normal for its age" if wear >= 65 else "badly worn: not healthy, a new battery is worth it"
        lines.append(f"health: holds {wear:.0f}% of the capacity it had when new ({word})")
    else:
        lines.append("health: this battery does not report it")
    for key, name in (("charge-cycles", "charge cycles"), ("energy-rate", "power use right now"),
                      ("time to empty", "time left"), ("time to full", "time to full")):
        if v.get(key, "N/A") != "N/A":
            lines.append(f"{name}: {v[key]}")
    return "\n".join(lines)

_SESSION = {"Hyprland", "xdg-desktop-portal-hyprland", "hypridle", "hyprlock", "Xwayland", "quickshell"}

def _crashes(out: str) -> str:
    """coredumpctl's table as one line per event, saying which ones were only a
    session ending: at log out these programs go down together, and several of
    them crash on the way out. The model cannot know that and calls it critical."""
    events: list[list] = []
    for line in out.splitlines():
        m = re.search(r"(\d{4}-\d\d-\d\d) (\d\d):(\d\d):(\d\d).*?(SIG\w+)?\s+\S+\s+(/\S+)", line)
        if not m:
            continue
        at = time.mktime(time.strptime(f"{m[1]} {m[2]}:{m[3]}:{m[4]}", "%Y-%m-%d %H:%M:%S"))
        name = m[6].split("/")[-1]
        if events and at - events[-1][0] <= 30:
            events[-1][2].append(name)
        else:
            events.append([at, f"{m[1]} {m[2]}:{m[3]}", [name]])
    if not events:
        return out
    lines, ended = [], 0
    for _, when, names in events:
        if len(names) > 1 and set(names) <= _SESSION:
            ended += 1
        else:
            lines.append(f"{when}: {', '.join(names)} crashed")
    if ended:
        lines.append(f"{ended}x {'/'.join(sorted(_SESSION))} went down together: the session was being closed "
                     "(log out or shut down). Harmless, nothing to fix.")
    return "\n".join(lines[-10:])

async def _evidence(cmd: str, timeout: float) -> tuple[int, str]:
    rc, out = await tools._run(cmd, timeout=timeout)
    return rc, _glossary(_digest(out)) if cmd.startswith("journalctl") else _crashes(out) if cmd.startswith("coredumpctl list") \
        else _battery(out) if cmd == "upower -b" else out

async def _gather(jid: str, cmds: list[str]) -> str:
    parts, total, ready = [], 0, []
    for c in cmds:
        tier, why = policy.classify(c)
        if tier != "auto":
            activity.emit(jid, "skipped", f"not read-only: {c} ({why})")
            continue
        activity.emit(jid, "gather", c)
        ready.append(c)
    # all read-only and independent: together they take as long as the slowest one
    for c, (rc, out) in zip(ready, await asyncio.gather(*(_evidence(c, 8) for c in ready))):
        out = out.strip() or "(no output)"
        if len(out) > 2500:
            out = out[:1200] + "\n…\n" + out[-1200:]
        block = f"$ {c}\n{out}\n"
        if total + len(block) > GATHER_CAP:
            break
        parts.append(block); total += len(block)
    return "\n".join(parts)

def _strip_tail(text: str) -> tuple[str, str | None, str | None]:
    """Returns (answer_without_directive, run_cmd, fix_cmd)."""
    lines = text.rstrip().split("\n")
    run = fix = None
    while lines:
        last = lines[-1].strip()
        m = re.match(r"^(RUN|FIX):\s*`?(.+?)`?\s*$", last)
        if not m:
            break
        if m.group(1) == "RUN" and run is None:
            run = m.group(2)
        elif m.group(1) == "FIX" and fix is None:
            fix = m.group(2)
        lines.pop()
    return "\n".join(lines).rstrip(), run, fix

async def run(question: str, adapter, model: str, mode: str, reason: str, conversation_id: str,
              engine, GReq, think: bool = False, images: list | None = None):
    """Async generator yielding SSE lines."""
    jid = activity.new_job("agent", question, model=model, mode=mode)
    cls = router.classify(question)
    activity.emit(jid, "classified", f"{cls['task']} task", task=cls["task"])
    activity.emit(jid, "routed", f"{model} · {mode} · {reason}", model=model, mode=mode)
    yield f"event: meta\ndata: {json.dumps({'model': model, 'mode': mode, 'task': cls['task'], 'reason': reason, 'job': jid})}\n\n"

    uid = db.add_object("message", question, conversation_id=conversation_id, role="user")
    evidence = ""
    if cls["diagnostic"]:
        cmds = _diagnostics_for(question)
        evidence = await _gather(jid, cmds)
        yield f"event: step\ndata: {json.dumps({'stage': 'gathered', 'msg': f'{len(cmds)} diagnostics collected'})}\n\n"

    pkg = engine.build(question, conversation_id, ctx_window=6144)
    if evidence:
        # fresh readings only: remembered answers hold yesterday's numbers, and
        # the model repeats them as if they were measured now
        pkg["retrieved"] = []
    transcript: list[dict] = pkg["turns"]
    user_block = question if not evidence else f"{question}\n\n<diagnostics>\n{evidence}\n</diagnostics>"
    transcript = transcript + [{"role": "user", "content": user_block}]
    full_answer = []
    t0 = time.time()
    status, err = "ok", None

    for rnd in range(MAX_ROUNDS):
        if activity.stopped(jid):
            status = "cancelled"
            break
        activity.emit(jid, "generate", f"round {rnd + 1} · {model}")
        yield f"event: step\ndata: {json.dumps({'stage': 'generate', 'msg': f'{model} is answering'})}\n\n"
        greq = GReq(system=SYSTEM + ("\n\n" + engine.render_system(pkg, model).split("<retrieved_context>")[-1] if pkg["retrieved"] else ""),
                    messages=transcript, model=model, max_tokens=450, temperature=0.2, think=think,
                    images=(images or []) if rnd == 0 else [])
        buf = []
        try:
            async for tok in activity.guard(jid, adapter.run(greq)):
                buf.append(tok)
                yield f"data: {json.dumps(tok)}\n\n"
        except activity.Cancelled:
            status = "cancelled"
            full_answer.append("".join(buf))
            yield f"data: {json.dumps(chr(10) * 2 + '⏹ stopped')}\n\n"
            break
        except Exception as e:
            status, err = "error", str(e)
            activity.emit(jid, "error", str(e))
            yield f"event: error\ndata: {json.dumps(str(e))}\n\n"
            break
        text = "".join(buf)
        answer, run_cmd, fix_cmd = _strip_tail(text)
        full_answer.append(answer)
        transcript.append({"role": "assistant", "content": text})

        if fix_cmd:
            tier, why = policy.classify(fix_cmd)
            if tier == "forbidden":
                activity.emit(jid, "refused", f"{fix_cmd} — {why}")
                yield f"event: step\ndata: {json.dumps({'stage': 'refused', 'msg': f'proposed fix refused: {why}', 'cmd': fix_cmd})}\n\n"
            else:
                token = tools.park(fix_cmd, question, "agent FIX proposal", window=300)
                activity.emit(jid, "approval", f"awaiting confirmation: {fix_cmd}")
                yield f"event: pending\ndata: {json.dumps({'cmd': fix_cmd, 'token': token, 'reason': 'proposed fix — changes the system', 'tier': 'confirm'})}\n\n"
            break
        if run_cmd and rnd < MAX_ROUNDS - 1:
            tier, why = policy.classify(run_cmd)
            if tier == "auto":
                activity.emit(jid, "execute", run_cmd)
                yield f"event: step\ndata: {json.dumps({'stage': 'execute', 'msg': run_cmd})}\n\n"
                rc, out = await _evidence(run_cmd, 10)
                tools._audit("model", run_cmd, question, "allow", f"rc={rc} {out[:300]}")
                out = (out.strip() or "(no output)")[:2500]
                yield f"data: {json.dumps(chr(10) + chr(10))}\n\n"
                transcript.append({"role": "user", "content": f"$ {run_cmd}\n{out}\n\nContinue your answer."})
                continue
            if tier == "forbidden":
                activity.emit(jid, "refused", f"{run_cmd} — {why}")
                yield f"event: step\ndata: {json.dumps({'stage': 'refused', 'msg': f'not run: {why}', 'cmd': run_cmd})}\n\n"
                break
            activity.emit(jid, "approval", f"needs confirmation: {run_cmd}")
            token = tools.park(run_cmd, question, why, window=300)
            yield f"event: pending\ndata: {json.dumps({'cmd': run_cmd, 'token': token, 'reason': why, 'tier': 'confirm'})}\n\n"
        break

    final = "\n\n".join(a for a in full_answer if a)
    if final:
        aid = db.add_object("message", final, conversation_id=conversation_id, role="assistant")
        db.link(aid, uid, "answers")
    db.log_run(provider="local" if mode == "LOCAL" else model.split("/")[0], model=model, capability="agent",
               conversation_id=conversation_id, context_ids_json=json.dumps(pkg["ids"]),
               in_tok=pkg["tokens"] + db.est_tokens(evidence), out_tok=db.est_tokens(final),
               cost_est=0.0, ms=int((time.time() - t0) * 1000), status=status, error=err)
    activity.end_job(jid, ok=status == "ok")
    yield "event: done\ndata: {}\n\n"
