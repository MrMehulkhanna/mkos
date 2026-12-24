"""\"Audit my PC\": what mkos-doctor measured, in plain words.

The findings are written by code. A model would only shorten them, and a small one
also invents: asked the same question it once called a load of 2.3 on 16 threads
"heavy". mkos-doctor reads and reports, it changes nothing.
"""
import asyncio
import json
import os
import pathlib
import re
import shutil

_ASKS = re.compile(
    r"^(please |can you |could you )*(audit|check|check up on|diagnose|examine|inspect|scan|analy[sz]e)( up)?( on)? "
    r"(my|this|the)( whole| entire)? (pc|computer|laptop|system|machine|os)( (and|for|to|please|now|fully|completely)\b.{0,60})?[.!?]?$"
    r"|^(run|do|start|make)( me)? (a |an |the )?(full |complete |system |pc |health |security )*(audit|check-?up|health check|security check|diagnosis)\b.{0,40}$"
    r"|^(is|are) (my|this|the) (pc|computer|laptop|system|machine) (ok|okay|healthy|safe|secure|fine|alright)\??$", re.I)


def wants(text: str) -> bool:
    return len(text) < 140 and bool(_ASKS.match(text.strip()))


def _doctor() -> str:
    here = pathlib.Path(__file__).resolve().parents[2] / "iso/airootfs/usr/local/bin/mkos-doctor"
    return str(here) if here.exists() else shutil.which("mkos-doctor") or "/usr/local/bin/mkos-doctor"


async def findings() -> list[dict]:
    p = await asyncio.create_subprocess_exec("/usr/bin/python3", _doctor(), "--json", stdout=asyncio.subprocess.PIPE,
                                             stderr=asyncio.subprocess.DEVNULL, env=dict(os.environ, NO_COLOR="1"))
    try:
        out, _ = await asyncio.wait_for(p.communicate(), 45)
    except asyncio.TimeoutError:
        p.kill()
        raise RuntimeError("the check took longer than 45 seconds")
    return json.loads(out)


def report(found: list[dict]) -> str:
    bad = [f for f in found if f["status"] in ("fail", "warn")]
    info = [f for f in found if f["status"] == "info"]
    fine = [f for f in found if f["status"] == "ok"]
    out = [f"**{len(bad)} thing{'s' if len(bad) != 1 else ''} to look at, {len(fine)} fine.**" if bad else f"**All good: {len(fine)} checks passed.**"]
    for n, f in enumerate(bad, 1):
        out.append(f"\n{n}. **{f['title']}**")
        if f["detail"]:
            out.append("   " + f["detail"].splitlines()[0])
        if f["fix"]:
            out.append(f"   → {f['fix']}" + (f" (`mkos-doctor --fix {f['id']}`)" if f["auto"] else ""))
    if info:
        out.append("\nGood to know:")
        out += [f"- {f['title']}" + (f". {f['detail'].splitlines()[0]}" if f["detail"] and f["id"] == "memnow" else "") for f in info]
    if fine:
        out.append("\nFine: " + ", ".join(sorted({f["area"] for f in fine})) + ".")
    if any(f["auto"] for f in bad):
        out.append("\nSettings › Health has a Fix button for the ones that can be fixed automatically.")
    return "\n".join(out)
