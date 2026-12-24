#!/usr/bin/env python3
"""Say it, and it gets done? Spoken requests, start to finish, checked by code.

    ~/aios/.venv/bin/python tools/voice_exam.py [-v] [words of a request …]

A computer voice (piper) says each request into a sound file. From there on
everything is what Super+T uses: speech recognition, the choice between a plain
command and a task, the plan, the apps. It runs in the invisible desktop of
tools/test-desktop.sh with a backend of its own, so nothing on the screen of
whoever is using the PC moves. Needs piper, and internet for the web requests.
"""
import json, os, pathlib, re, shutil, subprocess, sys, threading, time, urllib.request
from importlib.machinery import SourceFileLoader

HOME = pathlib.Path(__file__).resolve().parents[1]
if not os.environ.get("MKOS_TEST_DESKTOP"):
    desk = str(HOME / "tools/test-desktop.sh")
    if subprocess.run([desk, "start"]).returncode:
        sys.exit(2)
    try:
        sys.exit(subprocess.run([desk, "run", "env", f"AIOS_HOME={HOME}", "MKOS_VOICE_QUIET=1", "AIOS_API=http://127.0.0.1:8798",
                                 f"HF_HOME={pathlib.Path.home()}/.cache/huggingface", f"PATH={pathlib.Path.home()}/.local/bin:{os.environ['PATH']}",
                                 sys.executable, "-u", __file__, *sys.argv[1:]]).returncode)
    finally:
        subprocess.run([desk, "stop"])

VERBOSE, docs = "-v" in sys.argv, pathlib.Path.home() / "Documents"
home = pathlib.Path.home()
notes = lambda: " ".join(f.read_text().lower() for e in ("txt", "md") for f in [*home.glob(f"*.{e}"), *home.glob(f"[A-Z]*/**/*.{e}")])
SAY = [
    ("Open my documents folder and make a folder called holiday.", lambda r: any(d.is_dir() and d.name.lower() == "holiday" for d in docs.iterdir())),
    ("Write a note that says buy milk and eggs.", lambda r: "milk" in notes()),
    ("Search the web for the height of Mount Everest and save it in a note.", lambda r: "8,84" in notes() or "884" in notes()),
    ("Find the height of Mount Fuji on the web and save it in a note.",
     lambda r: (docs / "peak.txt").exists() and re.search(r"3[,. ]?77\d", (docs / "peak.txt").read_text()), "Call the file peak and put it in Documents."),
    ("Can you open YouTube and play rain sounds?", lambda r: re.search("press “[^”]*rain", r.splitlines()[-1], re.I)),
    ("Send an email to my boss that I am sick and then call him.", lambda r: "can't" in r or "could not" in r),
]
voice = SourceFileLoader("dictate", str(HOME / "iso/airootfs/usr/local/bin/mkos-dictate")).load_module()
said = []                                                   # every message that would be on screen, with its time
voice.note = lambda title, body="", icon="", seconds=0: said.append((time.time(), title, body))
full, ask = [""], voice.ask_ai                               # the whole reply: the message on screen is shortened
voice.ask_ai = lambda text: full.__setitem__(0, (r := ask(text))[0]) or r
panel = voice.show_task                                      # the panel on screen: what was heard, then the plan
voice.show_task = lambda **d: (said.append((time.time(), "panel", "Plan: " if d.get("steps") else "heard")) if d else None, panel(**d))


def post(path):
    urllib.request.urlopen(urllib.request.Request(voice.API + path, data=b"", headers=voice._AUTH), timeout=60).close()


def main() -> int:
    assert "test-desktop" in str(home), home                # never the real home folder
    for d in home.iterdir():                                # what an earlier run left
        if d.is_dir() and not d.name.startswith("."): shutil.rmtree(d)
    docs.mkdir(parents=True)
    os.makedirs(voice.RUN, exist_ok=True)
    model = next((HOME / "models/piper-amy").rglob("*.onnx"), None)
    if not model or not shutil.which("piper"):
        print("needs piper and its voice"); return 2
    # the settings of this PC, but its own ports and an empty memory
    start = (f'set -a; . "$AIOS_HOME/config/aios.env"; LLAMA_PORT=8799 AIOS_DB="{voice.RUN}/test.db" PYTHONPATH="$AIOS_HOME/src"; cd "$AIOS_HOME/src"; '
             'exec "$AIOS_HOME/.venv/bin/uvicorn" app:app --host 127.0.0.1 --port 8798 --no-access-log --log-level warning')
    log = open(pathlib.Path(voice.RUN) / "backend.log", "w")
    backend = subprocess.Popen(["bash", "-c", start], stdout=log, stderr=log)
    try:
        for _ in range(100):
            try: post("/api/voice/warm"); break
            except OSError: time.sleep(0.2)
        want = [a.lower() for a in sys.argv[1:] if a != "-v"]
        todo, right = [x for x in SAY if not want or any(w in x[0].lower() for w in want)], 0
        for text, check, *then in todo:
            subprocess.run(["piper", "-m", str(model), "-f", voice.WAV], input=text.encode(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
            post("/api/voice/warm?think=true")              # Super+T
            time.sleep(os.path.getsize(voice.WAV) / 32000 + 1.1)          # talking takes as long as it takes
            said.clear(); full[0] = ""; t0 = time.time()
            if then:                                        # said while it works
                threading.Thread(target=lambda: ([time.sleep(0.2) for _ in range(100) if not any(b == "Plan: " for _, _, b in list(said))], time.sleep(1), voice.tell(then[0]))).start()
            voice.finish("control")
            total, reply = time.time() - t0, said[-1][2] if said else ""
            at = lambda word: next((f"{t - t0:.1f}" for t, _, b in said if word in b), "–")
            ok = bool(check(reply)); right += ok
            print(f"{'✓' if ok else '✗'} {total:5.1f} s (heard {said[0][0] - t0:.1f}, plan {at('Plan:')}) {said[-1][1]}\n      {reply.splitlines()[-1] if reply else 'nothing'}")
            if VERBOSE or not ok: print("      " + (full[0] or reply).replace("\n", "\n      "))
        print(f"\n{right}/{len(todo)} spoken requests right")
        return right != len(todo)
    finally:
        backend.terminate(); backend.wait()


sys.exit(main())
