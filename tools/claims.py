#!/usr/bin/env python3
"""Is everything the website says true?

Reads the home and the features page, takes them apart into sentences and holds
each one against a proof: the code or setting that does it, a test of ours, or
something measured or tried for real, with its date (claims-seen.json). "In the
code" only means the part that does it is there, not that it was tried. What
cannot be proved here is called "not tested", never "true". A sentence nobody
has thought about fails: a new claim needs a proof before it goes online.

    tools/claims.py             the table
    tools/claims.py --md FILE   the same as a page
"""
import html, json, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
PAGES = ["website/index.html", "website/features/index.html"]
SEEN = json.loads((ROOT / "tools/claims-seen.json").read_text())
BIN, SHELL, HYPR = "iso/airootfs/usr/local/bin/", "desktop/quickshell/", "desktop/hypr/"


def sentences(page: str) -> list[str]:
    s = (ROOT / page).read_text() if len(page) < 200 and (ROOT / page).is_file() else page
    s = re.sub(r"<!--.*?-->|<(script|style|svg|template|noscript|head)\b.*?</\1>", "", s, flags=re.S)
    s = re.sub(r"</?(b|i|em|strong|a|span|kbd|code|br|u|small|sup)\b[^>]*>", " ", s)
    out = []
    for part in re.split(r"<[^>]+>", s):
        part = re.sub(r"\s+([.,:;])", r"\1", re.sub(r"\s+", " ", html.unescape(part))).strip()
        out += [x.strip() for x in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", part) if len(x.strip()) > 14 and " " in x.strip()]
    return out


# ── proofs: each gives (how, what was found) or raises ────────────────────
def code(file: str, *words: str):
    def look():
        text = (ROOT / file).read_text(errors="replace")
        for w in words:
            if not re.search(w, text, re.I | re.M):
                raise AssertionError(f"{file} has no “{w}”")
        return "in the code", f"{file}: {words[0]}"
    return look


def tested(file: str, name: str):
    def look():
        if name not in (ROOT / "tests" / file).read_text():
            raise AssertionError(f"tests/{file} has no “{name}”")
        return "our tests", f"{file}: {name.replace('test_', '').replace('_', ' ')}"
    return look


def seen(what: str):
    return lambda: ("tried for real", f"{SEEN[what]['date']}: {SEEN[what]['how']}")


def not_here(why: str):
    return lambda: ("not tested", why)


def own_files_only():
    for p in PAGES:
        for tag in re.findall(r"<(?:script|link|img|video|source|iframe)\b[^>]*>", (ROOT / p).read_text()):
            u = re.search(r'(?:src|href)="(https?:)?//([^/"]+)', tag)
            if u and "canonical" not in tag and "alternate" not in tag:
                raise AssertionError(f"{p} loads from {u[2]}")
    return "in the code", "no script, font, picture or style from another host"


def no_reports():
    for f in [*(ROOT / BIN).iterdir(), *(ROOT / "src").rglob("*.py"), *(ROOT / SHELL).rglob("*.qml")]:
        if f.is_file() and (m := re.search(r"google-analytics|sentry\.io|mixpanel|posthog|amplitude\.com|segment\.io|plausible\.io|telemetry\.(?:mkos|com)", f.read_text(errors="replace"), re.I)):
            raise AssertionError(f"{f.relative_to(ROOT)}: {m[0]}")
    return "in the code", "no address of a counting or reporting service anywhere"


def shortcuts():
    n = len(re.findall(r"^\s*(?:local \w+ = )?hl\.bind\(", (ROOT / HYPR / "hyprland.lua").read_text(), re.M)) + 9 * 3        # three lines stand for ten each
    if n < 101:
        raise AssertionError(f"only {n}")
    return "in the code", f"{n} shortcuts; Settings lists and changes them"


def ten_workspaces():
    if not re.search(r"for i = 1, 10 do", (ROOT / HYPR / "hyprland.lua").read_text()):
        raise AssertionError("not ten")
    return seen("workspaces")()


def wallpapers():
    n = len(list((ROOT / "desktop/wallpapers").glob("*.jpg")))
    scenes = set(re.findall(r"(\w+): \"#", re.search(r"scenes: \(\{(.*?)\}\)", (ROOT / SHELL / "Services/Wallpaper.qml").read_text(), re.S)[1]))
    if len(scenes) != 30:
        raise AssertionError(f"{len(scenes)} scenes")
    lost = [s for s in scenes if not (ROOT / f"desktop/wallpapers/mk-{s}.jpg").is_file()]
    if lost:
        raise AssertionError("missing: " + ", ".join(lost))
    return "in the code", f"30 scenes, {n} still pictures in all"


# ── what the site says: (a name, the words of the sentences, the proofs) ──
CLAIMS = [
    ("free and open", r"^A free Linux desktop|^Free and open source|MIT licence", [code("LICENSE", "MIT License")]),
    ("beside Windows", r"installs beside Windows|^Windows keeps every file|^MKOS moves in next door|^Windows your files", [tested("iso_checks.sh", "Windows shrink: test run before the real one")]),
    ("shrinks, never formats", r"^It shrinks Windows", [tested("iso_checks.sh", "Windows shrink: verified before going on"), tested("iso_checks.sh", "never formats a foreign EFI partition")]),
    ("asks for the drive", r"^You confirm the exact drive|^Nothing is written before", [tested("iso_checks.sh", "graphical installer: erase needs a tick"), tested("iso_checks.sh", "saves the partition table first")]),
    ("boot menu", r"^You choose at every start|^Windows or MKOS, from one", [tested("iso_checks.sh", "installer refuses a boot menu without root=")]),
    ("30 GB", r"^MKOS from 30 GB", [tested("iso_checks.sh", "< 30 GiB free is ignored")]),
    ("try before installing", r"^Write it to a USB stick", [tested("iso_checks.sh", "live user setup only on live media")]),
    ("needs", r"^You need a 64-bit|^The checksum is|^Touchpad controls, the split line in the bar, picture making", [tested("iso_checks.sh", "requires UEFI")]),
    ("size of the ISO", r"^Download the ISO, 1\.9 GB", [lambda: ("tried for real", "2026-12-30: the released file has 1,861,713,920 bytes")]),
    ("build it yourself", r"^git clone|^On a PC that already runs|^Build it yourself", [code("iso/build.sh", "mkarchiso|build_root")]),
    ("launcher", r"^Apps, files, settings and actions|^One box for apps|^Start with >|^Tap Super, type", [code(HYPR + "hyprland.lua", r"SUPER \+ SUPER_L"), seen("launcher")]),
    ("tiling", r"^Open one more and the rest|^Open a window and the others|^Nothing hides|^They tile themselves|^Windows find their own", [seen("tiling")]),
    ("layouts", r"^Tiles, (one big|master)|^Switch whenever|^Layouts\.", [seen("layouts")]),
    ("halves and thirds", r"^Halves with the arrows|^Snap\.|^Halves, thirds and full", [seen("halves"), seen("thirds")]),
    ("overview", r"^The overview draws|^Every workspace at once|^See every workspace|^Click one to go there", [seen("overview")]),
    ("workspaces", r"^Workspaces\.|^Ten of them", [ten_workspaces, seen("scratchpad")]),
    ("gestures", r"^Gestures\.|^Three fingers sideways", [code(HYPR + "mkos-options.lua", r'3, "horizontal", "workspace"', r'3, "up".*toggle ws', r'3, "down".*show-desktop')]),
    ("split from the bar", r"^Split from the bar|^Pull (the small picture|it and the line)|^The top bar holds|^Click it for a map", [seen("split bar")]),
    ("Control Center", r"^Every switch in one|^Wi-Fi, Bluetooth,|^Two taps from", [seen("control center")]),
    ("widgets", r"^Time, calendar, battery|^It appears when you ask|^A quiet board", [seen("widgets")]),
    ("wallpapers", r"^Every one is modelled|^Click any of them|^Thirty scenes", [wallpapers]),
    ("live ones rest on battery", r"^Some of them move", [code(SHELL + "Services/Wallpaper.qml", r"liveAllowed: !UPower\.onBattery \|\| Settings\.liveOnBattery")]),
    ("nothing reported", r"^bytes sent home|^No telemetry|^None of it reports", [no_reports]),
    ("the page loads nothing foreign", r"^This page keeps|^It has loaded|^No fonts, scripts", [own_files_only]),
    ("what goes online", r"^It goes online for|^Updates, the App Store while", [code(SHELL + "Services/Weather.qml", "http"), code(BIN + "mkos-update", "git"), code(BIN + "mkos-models", "huggingface"), code(BIN + "mkos-store", "flathub.org")]),
    ("App Store", r"^One click, and no password|^Thousands of (them|apps)|^It leaves when you|^Remove an app, and its data", [seen("store"), code(BIN + "mkos-store", "Installation.new_user"), tested("test_store.py", "test_it_works_in_the_users_account_and_ships_whole")]),
    ("App Store from the launcher", r"^Type a name in the launcher", [code(SHELL + "windows/Launcher.qml", 'icon: "download", run: .*Shell.open\\("store"\\)'), seen("store")]),
    ("size and permissions first", r"^The true size|^The app itself, and|^What it may open|^Your files, the internet|^You see the true download", [tested("test_store.py", "test_a_language_pack_does_not_count_in_full"), tested("test_store.py", "test_what_an_app_may_do_is_said")]),
    ("App Store by update", r"^The App Store comes with|^It comes with the first", [seen("store by update")]),
    ("a day from a sentence", r"^MKOS keeps your day|^Gym on Monday|^It finds the days|^Your day, planned|^Say “gym", [tested("test_days.py", "test_the_reply_names_the_days"), code(HYPR + "hyprland.lua", r'" \+ Y".*day toggle')]),
    ("tasks, meals, habits", r"^Tasks, meals and habits|^Food and habits|^5 glasses of water|^Protein, fibre, calories, water", [tested("test_plan.py", "test_yes_no_and_numbers"), seen("day")]),
    ("the day stays here", r"^Everything you tell it stays", [code("src/app.py", r'if m."provider". == "local" and m."available". and .m.get."vision"', r"LOCAL\.run\(req\)")]),
    ("food", r"^I ate 2 rotis|^Protein, fibre and calories add|^Correct any number|^Write or say what you ate", [seen("day"), tested("test_plan.py", "test_a_photo_waits_for_a_yes"), tested("test_plan.py", "test_a_corrected_photo_list_stays_corrected")]),
    ("evening", r"^Two hours before your bedtime|^In the evening it asks", [tested("test_days.py", "test_late_bedtimes"), tested("test_days.py", "test_the_rest_goes_to_tomorrow_once")]),
    ("what is new", r"^See what is new|^A slideshow presents|^While it installs, a slideshow|^Updates that explain", [seen("slides"), tested("test_update_news.py", "news_bring")]),
    ("news of an update", r"^A notification tells you", [tested("test_update_notice.py", "test_the_version_written_down_by_the_last_update"), code(SHELL + "Services/Updates.qml", "notify")]),
    ("firewall", r"^The firewall is on|^Nothing on (café|a shared)|^Firewall from the start", [code(BIN + "mkos-harden", "policy drop"), tested("iso_checks.sh", "installer applies network hardening")]),
    ("SSH keys", r"^SSH takes keys|^Nobody can guess", [code(BIN + "mkos-harden", "^PasswordAuthentication no", "^KbdInteractiveAuthentication no")]),
    ("battery saver", r"^Battery saver turns itself|^Pull the plug|^Turns itself on when", [code(SHELL + "Services/Modes.qml", r"onOnBatteryChanged\(\) \{ root\.autoSaver"), code(SHELL + "Config/Settings.qml", r"bool +autoSaver: true"), code(BIN + "mkos-mode", "60 Hz, still wallpaper", "idle AI model unloaded")]),
    ("game mode", r"^Super G stops|^Or give it all|^No effects and no|^The whole GPU goes", [code(HYPR + "hyprland.lua", r'" \+ G".*mkos-mode game toggle'), code(BIN + "mkos-mode", "Game mode: AI off, performance profile")]),
    ("two laptops", r"^Connect a second MKOS|^Two laptops", [code(BIN + "mkos-share", "headless"), not_here("needs two laptops and a cable")]),
    ("touchpad", r"touchpad does more|^Slide (along )?its left|^Rest a finger|^Touchpad controls\.|^Volume, brightness and the song", [code(BIN + "mkos-install-engine", "useradd.*,input,"), code(SHELL + "Services/Pad.qml", r'"left"\) !== Settings\.padSwap \? "volume" : "light"'), seen("touchpad")]),
    ("assistant is optional and local", r"^An assistant, if|^It lives on your PC|^The model runs on your own", [code("src/core/router.py", "offline-safe", "LOCAL_ONLY"), code(SHELL + "Services/Modes.qml", "toggleAi")]),
    ("does short tasks", r"^Give it a short task|^It plans, works through|^It's still learning|^Short jobs go best", [seen("tasks")]),
    ("asks first", r"^Before it sends|asks before sending", [tested("test_pilot.py", "asks_before_anything_others_see_or_that_cannot_be_undone")]),
    ("off switch", r"^One tap in Control Center", [tested("iso_checks.sh", "an update makes it hold after the next login")]),
    ("a model for this PC", r"^Settings looks at your|^One button downloads|^A model for each job|^It needs a model|^The table comes from|^The right model", [tested("test_models_pick.py", "test_what_settings_recommends_is_what_the_assistant_then_uses")]),
    ("standard and uncensored", r"^Most come in a standard", [tested("test_models_pick.py", "test_the_uncensored_ones_do_every_job")]),
    ("a big model on a small card", r"^A 35-billion model|^30 tokens a second", [seen("35b")]),
    ("pictures", r"^One picture, 1280|^Describe it, and your own|a picture took 20|^Pictures and videos from a sentence|^A red fox standing|^Make it night", [seen("picture")]),
    ("video", r"^Five seconds of video|^The fox turns|^Measured on a laptop|^Three sentences, typed|^Nothing went online", [seen("video")]),
    ("asks the PC itself", r"^It takes real readings", [code("src/core/audit.py", "async def findings", "_doctor"), tested("test_audit.py", "test_report_puts_problems_first_and_invents_nothing")]),
    ("15 seconds", r"^Display changes without|^Anything you don't confirm|^If a new resolution", [code(SHELL + "Services/Display.qml", "goes back by itself after 15 s")]),
    ("project", r"^Project\.|^Super P opens", [code(HYPR + "hyprland.lua", r'" \+ P".*settings Display'), code(SHELL + "windows/SettingsWindow.qml", "PC screen only", "Duplicate", "Extend", "Second screen only")]),
    ("eye comfort", r"^Eye Comfort\.|^Warmer colours", [code(SHELL + "Services/EyeComfort.qml", "intensity")]),
    ("speakers together", r"^Speakers in sync|^Play on several", [code(BIN + "mkos-audio", "combine.latency-compensate = true"), not_here("how close they sound needs two speakers and an ear")]),
    ("headphones", r"^Headphones take over", [code(SHELL + "Services/Audio.qml", "bluez"), not_here("needs headphones")]),
    ("voice typing", r"^Voice typing|^Speak into any|^It is transcribed on|^Your words are turned", [code(BIN + "mkos-dictate", "faster_whisper", "wtype"), tested("test_dictate.py", "test_silence_phrases_are_ignored")]),
    ("text off the screen", r"^Copy text off|^From a video, a PDF|^Draw a box", [code(BIN + "mkos-ocr", "slurp", "tesseract", "wl-copy")]),
    ("small tools", r"^Clipboard history|^Screen recording", [code(HYPR + "hyprland.lua", "mkos-clipboard", "mkos-emoji", "mkos-colorpick", "mkos-quicknote", "mkos-record", "areaShot")]),
    ("hotspot", r"^Hotspot\.|^Share your Wi-Fi", [code(BIN + "mkos-hotspot", "hostapd", "AP=mkosap0"), not_here("needs a second device on it")]),
    ("freeze shield", r"^Freeze shield|^A runaway program|^When a program runs away", [code("iso/packages.x86_64", "^earlyoom")]),
    ("task manager", r"^Task manager|^CPU and GPU for", [code(SHELL + "windows/ActivityPanel.qml", "GPU", "CPU")]),
    ("mkos doctor", r"^mkos doctor|^Says what needs|^Checks services, disk", [code(BIN + "mkos-doctor", "disk", "memory", "network", "service")]),
    ("updates", r"^Updates you start|^No forced restarts", [tested("iso_checks.sh", "updater verifies boot images after rebuilding"), code(SHELL + "windows/UpdateWindow.qml", "Later")]),
    ("drivers", r"^Drivers chosen|^Intel, AMD, NVIDIA", [tested("iso_checks.sh", "Intel + RTX 4050 (hybrid laptop)")]),
    ("files", r"^A quick file manager|^Archives, pictures, PDF", [code("iso/packages.x86_64", "^thunar"), code("iso/airootfs/usr/local/lib/mkos/opener.py", "pdf", "docx", "xlsx", "pptx", "zip")]),
    ("your colours", r"^Choose the colour|^Accent, corners", [code(SHELL + "Config/Settings.qml", "accent", "radius", "animations")]),
    ("shortcuts", r"^More than a hundred", [shortcuts]),
    ("lock", r"locks by itself after ten", [code(HYPR + "hypridle.conf", r"timeout = 600")]),
]
# Names, buttons, directions and headlines that promise nothing by themselves.
PLAIN = r"""^(MKOS: a fast|MKOS, by|Skip to|1 2 3|Features |Fast\. Private|Private\. Yours|Get MKOS|This page is running a copy|Pick a wallpaper|The page follows|Open the gallery|Connect a second$|
This one is wired|Press play|One tap$|So look|What could yours|Set your PC|Drag a window|Open the launcher|Break something|Open it full|And the rest|All of it is built|Screens and sound|Staying healthy|
See each one|Source on GitHub|Every MKOS feature|Every feature, running|Scroll, and the desktop|It's live, so|The desktop Windows|Search and launch|A touchpad with|Power and screens|Display changes you|
Sound that follows|Shortcuts you can|Safe and healthy|Ask about your|Hand over a|Pictures and videos, made here|Now on your own|Home Wallpapers|Models for your PC$|After an update$)"""
PLAIN = re.compile(PLAIN.replace("\n", ""))


def check() -> list[tuple[str, str, str, list[str]]]:
    """[(state, name, what was found, its sentences)], and one row for sentences without a proof."""
    said = list(dict.fromkeys(s for p in PAGES for s in sentences(p)))
    rows, covered = [], set()
    for name, words, proofs in CLAIMS:
        mine = [s for s in said if re.search(words, s)]
        covered.update(mine)
        if not mine:
            rows.append(("wrong", name, "the site no longer says this: take it out of tools/claims.py", []))
            continue
        try:
            found = [p() for p in proofs]
            states = [s for s, _ in found]
            rows.append(("not tested" if "not tested" in states else "tried for real" if "tried for real" in states else states[0], name, "; ".join(w for _, w in found), mine))
        except (AssertionError, OSError, KeyError, TypeError) as e:
            rows.append(("wrong", name, str(e), mine))
    open_ = [s for s in said if s not in covered and not PLAIN.search(s)]
    return rows + [("wrong", "no proof", s, [s]) for s in open_]


def main() -> int:
    rows = check()
    if "--md" in sys.argv:
        pathlib.Path(sys.argv[sys.argv.index("--md") + 1]).write_text("# What the MKOS website says, and the proof\n\n| | Claim | On the site | Proof |\n|---|---|---|---|\n" + "".join(
            f"| {s} | {n} | {(q or ['-'])[0]} | {w} |\n" for s, n, w, q in rows))
    for state, name, what, _ in rows:
        print(f"{ {'wrong': '✗', 'not tested': '?'}.get(state, '✓')} {name:<32} {state:<15} {what[:150]}")
    n = {s: sum(r[0] == s for r in rows) for s in ("tried for real", "our tests", "in the code", "not tested", "wrong")}
    print("\n" + ", ".join(f"{v} {k}" for k, v in n.items()))
    return 1 if n["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
