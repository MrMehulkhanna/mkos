"""
Words on the page while you are still speaking.

    microphone → every second the newest part goes through Whisper → text

One microphone, one listener at a time. It begins only when a page asks for it
(a click), and ends on the next click, when the page closes, or after a long
silence. The sound stays in memory and is dropped; only the words are kept, by
the page that asked.
"""
import array, asyncio, os, shlex, shutil, signal, subprocess, time

from core.voice import transcribe as stt

RATE, WIDTH = 16000, 2
QUIET_END, NOTHING_END, LONGEST = 8.0, 15.0, 300.0      # seconds: after speech, without any, at all
KEEP = 12.0                                             # what is older than this and finished is not listened to again
# what Whisper writes for silence and noise
NOISE = {"", "you", "thank you", "thanks for watching", "bye", "blank_audio", "silence", "music"}
MIC = "@DEFAULT_AUDIO_SOURCE@"
_now: dict = {}


def command() -> list[str]:
    if own := os.environ.get("AIOS_LISTEN_CMD"):        # tests play a file instead
        return shlex.split(own)
    return ["pw-record", "--raw", "--channels=1", f"--rate={RATE}", "--format=s16", "-"] if shutil.which("pw-record") else []


def loudness(data: bytes) -> float:
    a = array.array("h", data[:len(data) // 2 * 2])
    return (sum(x * x for x in a[::4]) / max(1, len(a[::4]))) ** 0.5


def _segments(data: bytes) -> list[tuple[float, float, str]]:
    import numpy as np
    m = stt._model or stt._load()
    segs, _ = m.transcribe(np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768, vad_filter=True, beam_size=1, condition_on_previous_text=False)
    out = [(s.start, s.end, s.text.strip()) for s in segs if s.no_speech_prob < .7]
    stt._last = time.time()
    return [s for s in out if s[2].lower().strip(" .!?[]()") not in NOISE]


def settle(segs: list, length: float) -> tuple[str, float]:
    """→ (words that will not change any more, the second up to which the sound can go)"""
    if length < KEEP or len(segs) < 2: return "", 0.0
    old = [s for s in segs[:-1] if s[1] < length - 3]
    return (" ".join(s[2] for s in old), old[-1][1]) if old else ("", 0.0)


def stop() -> bool:
    if _now: _now["stop"].set()
    return bool(_now)


async def listen():
    """Yields ("level", 0..1), ("note", what it waits for), ("text", all the words so far), at last ("done", text) or ("error", why)."""
    cmd = command()
    if not cmd:
        yield "error", "The microphone needs PipeWire (pw-record)."; return
    if _now:                                            # a second page: the first one ends
        _now["stop"].set()
        for _ in range(40):
            if not _now: break
            await asyncio.sleep(0.1)
    me = {"stop": asyncio.Event()}
    _now.update(me)
    proc = job = None; muted = False
    try:
        if shutil.which("wpctl") and not os.environ.get("AIOS_LISTEN_CMD"):
            was = await asyncio.create_subprocess_exec("wpctl", "get-volume", MIC, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
            muted = b"MUTED" in (await was.communicate())[0]
            if muted: await (await asyncio.create_subprocess_exec("wpctl", "set-mute", MIC, "0", stderr=asyncio.subprocess.DEVNULL)).wait()
        proc = await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        warm = asyncio.create_task(stt.warm())
        began = time.time()
        sound, fixed, shown, seen = bytearray(), "", "", 0
        t0 = last_word = time.time(); floor, spoke, ended, told = None, False, False, False
        async def hear(data: bytes):
            async with stt._lock: return await asyncio.to_thread(_segments, data)
        while True:
            if not ended:
                try: data = await asyncio.wait_for(proc.stdout.read(RATE), 0.25)
                except asyncio.TimeoutError: data = None
                if data == b"": ended = True
                elif data:
                    sound += data
                    lv = loudness(data)
                    floor = lv if floor is None else min(lv, floor * 1.02 + 1)
                    if lv > max(200, floor * 2.5): spoke, last_word = True, time.time()
                    elif lv > 1200: spoke = True         # talking from the first moment on
                    yield "level", round(min(1.0, lv / 4000), 2)
            t = time.time()
            if warm.done() and warm.exception(): raise RuntimeError(f"speech recognition is not ready ({warm.exception()})")
            if not warm.done():
                last_word = max(last_word, t - 2); t0 = max(t0, t - 5)       # nobody is cut off by the loading
                if t - began > 4 and not told: told = True; yield "note", "Getting speech recognition ready, the first time needs internet…"
            elif told: told = False; yield "note", ""
            over = ended or me["stop"].is_set() or t - t0 > LONGEST or (spoke and t - last_word > QUIET_END) or (not spoke and t - t0 > NOTHING_END)
            if job and job[0].done():
                segs, size = job[0].result(), job[1]; job = None
                words, cut = settle(segs, size / RATE / WIDTH)
                text = " ".join(x for x in (fixed, *(s[2] for s in segs)) if x)
                if words:
                    fixed = f"{fixed} {words}".strip()
                    gone = int(cut * RATE) * WIDTH
                    del sound[:gone]; seen = max(0, size - gone)
                if text != shown: shown, last_word = text, time.time(); yield "text", text
            if over: break
            if not job and spoke and warm.done() and len(sound) - seen > RATE * WIDTH * 0.7:
                seen = len(sound)
                job = (asyncio.create_task(hear(bytes(sound))), seen)
        if proc.returncode is None: proc.send_signal(signal.SIGINT)
        if job: await job[0]; job = None
        if spoke and sound:                             # once more over the end, now that it is complete
            await warm
            segs = await hear(bytes(sound))
            shown = " ".join(x for x in (fixed, *(s[2] for s in segs)) if x) or shown
        yield "done", shown
    except Exception as e:
        yield "error", f"Listening did not work: {e}"
    finally:
        if proc and proc.returncode is None:
            try: proc.kill()
            except ProcessLookupError: pass
        if job: job[0].cancel()
        if muted: subprocess.Popen(["wpctl", "set-mute", MIC, "1"], stderr=subprocess.DEVNULL)      # as it was; no await here: the page may be gone
        if _now.get("stop") is me["stop"]: _now.clear()
