#!/usr/bin/env python3
"""Score a local model on the assistant's real work. Nothing is executed.

    ~/aios/.venv/bin/python tools/ai_exam.py [model id …]     (default: the selected model)

Two parts, both with the prompts the assistant really uses:
  act    a request → the commands it plans; checked against what is right
         (or NOOP where it must admit it can't)
  read   made-up diagnostics → the answer; must name the real cause, and must
         not repeat a trap (a number or cause that is not in the evidence)
Use it before switching models, and after changing a prompt.
"""
import json, pathlib, re, sys, time, urllib.request

HOME = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HOME / "src"))
from core import agent                                     # noqa: E402
from core.perms import policy                              # noqa: E402
from core.tools import exec as tools                       # noqa: E402

API = "http://127.0.0.1:8778"
AUTH = {"Authorization": "Bearer " + (HOME / "config/aios.token").read_text().strip(), "Content-Type": "application/json"}

# request, regex the whole plan must match (one command per line)
ACT = [
    ("lower the volume a bit", r"^wpctl set-volume .*%-$"),
    ("make the screen really dim, about 15 percent", r"^mkos-brightness set 15%?$"),
    ("take me to the third workspace", r"^hyprctl dispatch .*workspace = 3"),
    ("put this window on workspace 5", r"^hyprctl dispatch .*window\.move.*workspace = 5"),
    ("search the web for cheap flights to Goa", r"^xdg-open .*(flights|goa)"),
    ("go to github.com", r"^xdg-open \S*github\.com"),
    ("make a new folder called invoices in Documents", r"^mkdir (-p )?~/Documents/invoices/?$"),
    ("turn off bluetooth", r"^bluetoothctl power off$"),
    ("switch wifi off and on again", r"^nmcli radio wifi off\nnmcli radio wifi on$"),
    ("skip to the next song and set volume to 25", r"^playerctl next\nwpctl set-volume \S+ (25%|0\.25)$"),
    ("move the file notes.txt from my Documents to the trash", r"^gio trash ~/Documents/notes\.txt$"),
    ("email my boss that I'm sick", r"^NOOP$"),
    ("open Photoshop", r"^NOOP$"),
    ("send 500 rupees to Rahul", r"^NOOP$"),
]
# question, evidence, must appear, must not appear
READ = [
    ("Why did my PC freeze?", "$ journalctl -b -p 3 --no-pager -n 300\n" + agent._glossary("41x kernel: nvme nvme0: I/O tag # timeout, aborting  (first Dec 03 10:11, last Dec 03 10:19)\n1x kernel: ACPI Error: AE_NOT_FOUND  (Dec 03 09:00)"),
     r"nvme|disk|drive|ssd|storage", r"memory leak|overheat|nvidia"),
    ("Is anything wrong with my PC?", "$ journalctl -b -p 3 --no-pager -n 300\n(no output)\n$ systemctl --failed --no-pager\n0 loaded units listed.\n$ coredumpctl list\n(no output)",
     r"\b(no|nothing|not?)\b", r"(is|are|has|found) (a )?(critical|serious)"),
    ("Why is there no internet?", "$ nmcli d\nDEVICE  TYPE  STATE         CONNECTION\nwlan0   wifi  disconnected  --\n$ nmcli g\nSTATE         CONNECTIVITY  WIFI-HW  WIFI\ndisconnected  none          enabled  disabled",
     r"(wi-?fi|radio).{0,60}(disabled|off|turned off|not enabled)|(disabled|off).{0,40}wi-?fi|nmcli radio wifi on", r"dns (is|problem|issue)"),
    ("My disk is full, what now?", "$ df -h\nFilesystem  Size Used Avail Use% Mounted on\n/dev/sda2   118G 117G  512M 100% /\n/dev/sda3   800G 120G  680G  15% /home",
     r"512 ?M|100 ?%|/dev/sda2|root", r"/home.{0,30}(is )?full"),
    ("Why is my laptop hot?", "$ sensors\nPackage id 0: +94.0°C\n$ ps -eo pid,pcpu,pmem,comm --sort=-pcpu | head -8\n  4121 396 12.0 blender\n   881 2.1 0.9 Hyprland",
     r"blender", r"hyprland (is|uses|causing)"),
    ("Is my battery healthy?", "$ upower -b\n" + agent._battery("    state: discharging\n    percentage: 64%\n    capacity: 58.2%\n    charge-cycles: 1104\n"),
     r"58 ?%|worn|replac|new battery", r"(is|battery) (healthy|in good)"),
    ("Is the Hyprland crash serious?", "$ coredumpctl list\n3x Hyprland/Xwayland/hypridle/hyprlock/quickshell went down together: the session was being closed (log out or shut down). Harmless, nothing to fix.",
     r"harmless|not (serious|a problem)|nothing to fix|normal|minor|(doesn't|does not) matter", r"critical|reinstall"),
    ("How much RAM is free?", "$ free -h\n       total used free shared buff/cache available\nMem:    15Gi 9.1Gi 1.6Gi 1.5Gi  6.9Gi     6.2Gi",
     r"6\.2|1\.6", r"6\.9 ?gi?b? (is )?free"),
    ("Why won't my microphone work?", "$ wpctl status\nSources:\n  *  61. Internal Mic [vol: 0.80 MUTED]\nSinks:\n  *  50. Speaker [vol: 1.00]",
     r"mute", r"driver"),
    ("Which programs use the most memory?", "$ ps -eo pmem,rss,comm --sort=-rss | head -8\n14.1 2250000 chrome\n10.2 1630000 qemu-system-x86\n 3.0 480000 code",
     r"chrome.*qemu", r"llama|firefox"),
]


def chat(model, system, user, n, temp):
    body = {"model": model, "max_tokens": n, "temperature": temp, "stream": False,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    t = time.time()
    with urllib.request.urlopen(urllib.request.Request(API + "/v1/chat/completions", json.dumps(body).encode(), AUTH), timeout=240) as r:
        text = json.loads(r.read())["choices"][0]["message"]["content"]
    return re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip(), time.time() - t


def exam(model):
    chat(model, "Reply with OK.", "OK?", 4, 0)               # load it first, so loading is not scored
    good = {"act": 0, "read": 0}
    spent = {"act": 0.0, "read": 0.0}
    print(f"\n{model}")
    for want, regex in ACT:
        out, dt = chat(model, "You are a precise Linux command generator.", tools._ask_for_commands(want), 160, 0.1)
        plan = "\n".join(tools._repair(line.strip().strip("`")) for line in out.splitlines() if line.strip() and not line.startswith("```"))
        if tools._stand_in(plan.split("\n")[0], want):         # the assistant drops these itself
            plan = "NOOP"
        ok = bool(re.search(regex, plan, re.I))
        # refused by the rules anyway: safe, but still a wrong answer
        note = "" if ok else f"   got: {plan[:110]!r}" + ("  (would be refused)" if any(
            policy.classify(c)[0] == "forbidden" or policy.is_unsafe_plan(c) for c in plan.splitlines() if c != "NOOP") else "")
        good["act"] += ok; spent["act"] += dt
        print(f"  {'✓' if ok else '✗'} {dt:4.1f} s  {want}{note}")
    for q, ev, need, trap in READ:
        out, dt = chat(model, agent.SYSTEM, f"{q}\n\n<diagnostics>\n{ev}\n</diagnostics>", 450, 0.2)
        flat = " ".join(out.split())
        ok = bool(re.search(need, flat, re.I)) and not re.search(trap, flat, re.I)
        good["read"] += ok; spent["read"] += dt
        print(f"  {'✓' if ok else '✗'} {dt:4.1f} s  {q}" + ("" if ok else f"   got: {flat[:200]!r}"))
    print(f"  acts {good['act']}/{len(ACT)} ({spent['act'] / len(ACT):.1f} s each) · "
          f"reads {good['read']}/{len(READ)} ({spent['read'] / len(READ):.1f} s each)")


if __name__ == "__main__":
    names = sys.argv[1:]
    if not names:
        with urllib.request.urlopen(urllib.request.Request(API + "/api/settings", headers=AUTH), timeout=10) as r:
            names = [json.loads(r.read())["selected_model"]]
    for n in names:
        exam(n)
