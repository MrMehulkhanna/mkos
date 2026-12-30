<p align="center"><img src="docs/assets/mkos.svg" width="72" alt="MKOS"></p>
<h1 align="center">MKOS</h1>
<p align="center"><b>Fast. Private. Yours.</b><br>A Linux desktop built for how it feels — smooth, quiet and private — that installs beside Windows.</p>

<p align="center">
  <a href="https://github.com/MrMehulkhanna/mkos/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/MrMehulkhanna/mkos/actions/workflows/ci.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="MIT licence" src="https://img.shields.io/badge/licence-MIT-efeeea?labelColor=0c0c0c"></a>
  <a href="https://mrmehulkhanna.github.io/mkos/"><img alt="Website" src="https://img.shields.io/badge/website-mkos-ff7a40?labelColor=0c0c0c"></a>
</p>

<p align="center">
  <a href="https://mrmehulkhanna.github.io/mkos/"><b>Website</b></a> ·
  <a href="https://mrmehulkhanna.github.io/mkos/features/">Every feature</a> ·
  <a href="https://mrmehulkhanna.github.io/mkos/try/">Try it in your browser</a> ·
  <a href="#new">New</a> ·
  <a href="#install">Install</a> ·
  <a href="#features">Features</a> ·
  <a href="#shortcuts">Shortcuts</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#status">Status</a>
</p>

<p align="center"><a href="https://mrmehulkhanna.github.io/mkos/"><img src="docs/screenshots/hero.webp" width="100%" alt="The MKOS App Store, launcher, Settings and Control Center on the Terraces wallpaper"></a></p>

<p align="center">Get an app in one click. Plan a day in one sentence. Try it <a href="https://mrmehulkhanna.github.io/mkos/try/">in your browser</a> first.</p>

---

## What it is

MKOS is a complete desktop: its own shell, settings, installer and update
system, on top of a Linux base. It was built by one person over fourteen weeks
(**377 commits** since 26 September 2026), on and for a real laptop, and it is
the only operating system that laptop runs.

The goal was simple to say and hard to do: a computer that feels calm and
fast, never phones home, lasts on battery, and does not ask you to give up
Windows to try it.

<a id="new"></a>
## New in December

<table>
  <tr>
    <td width="50%" valign="top"><img src="docs/screenshots/store.webp" alt="The MKOS App Store"><br><b>App Store</b><br><sub>Thousands of apps from Flathub, one click each and no password. You see the true download size and what an app may open before you get it. Open it from the dock, the launcher or the foot of the list in Settings.</sub></td>
    <td width="50%" valign="top"><img src="docs/screenshots/day.webp" alt="Today: tasks, food and habits"><br><b>Your day</b><br><sub>Type or say "gym on Monday, Wednesday and Friday at 6". Tasks, meals and habits share one window, and it all stays on your PC.</sub></td>
  </tr>
  <tr>
    <td valign="top"><img src="docs/screenshots/control-center.webp" alt="The new Control Center"><br><b>New Control Center</b><br><sub>Slim switches, thick sliders, and it sits right under the bar.</sub></td>
    <td valign="top"><img src="docs/screenshots/news.webp" alt="The slideshow after an update"><br><b>Updates that explain themselves</b><br><sub>A notification tells you a new version is out. While it installs, a slideshow shows what it brings.</sub></td>
  </tr>
  <tr>
    <td valign="top"><img src="docs/screenshots/models.webp" alt="Settings, AI: a standard and an uncensored model for each job"><br><b>Standard or uncensored, your choice</b><br><sub>Settings looks at your graphics card and memory and offers a local model for each job, most of them in both editions.</sub></td>
    <td valign="top"><img src="docs/screenshots/food.webp" alt="Food: protein, fibre and calories"><br><b>Food and habits</b><br><sub>"I ate 2 rotis, a bowl of dal, 2 eggs and a banana." Protein, fibre and calories add up by themselves.</sub></td>
  </tr>
</table>

## The desktop

<table>
  <tr>
    <td width="50%" valign="top"><img src="docs/screenshots/overview.webp" alt="Live overview of workspaces"><br><b>Live overview</b><br><sub>Every workspace at once, each window drawn live — not a frozen thumbnail.</sub></td>
    <td width="50%" valign="top"><img src="docs/screenshots/launcher.webp" alt="The launcher"><br><b>One launcher</b><br><sub>Apps, files, web search, a command, or a question — one box.</sub></td>
  </tr>
  <tr>
    <td valign="top"><img src="docs/screenshots/widgets.webp" alt="Widget board"><br><b>Widget board</b><br><sub>Time, calendar, battery, system, weather and music at a glance.</sub></td>
    <td valign="top"><img src="docs/screenshots/settings-wallpaper.webp" alt="Settings, Wallpaper"><br><b>One Settings app</b><br><sub>Wallpapers, displays, power, sound, network, shortcuts — all live.</sub></td>
  </tr>
  <tr>
    <td valign="top"><img src="docs/screenshots/share.webp" alt="Share screen"><br><b>One desk, two PCs</b><br><sub>Another MKOS laptop becomes your second screen, with one mouse and keyboard.</sub></td>
    <td valign="top"><img src="docs/screenshots/boot.webp" alt="MKOS boot screen"><br><b>Yours from the first frame</b><br><sub>The boot screen, lock screen and desktop are all MKOS.</sub></td>
  </tr>
</table>

## Why it exists

It started as a list of things that annoyed me about one laptop — an ASUS
Vivobook with 15 GB of RAM, Intel Iris Xe plus an RTX 4050, and a Samsung OLED
panel. Each fix became part of the system.

| The annoyance | What MKOS does about it |
|---|---|
| The machine froze when memory ran short | Compressed swap sized to the RAM, pressure-stall monitoring, and a guard that frees the heaviest optional load first. The desktop is the last thing to go. |
| Brightness keys did nothing | It finds the backlight that actually drives the panel, and the slider is linear — every position does something. |
| Colours looked flat on an OLED | Wide-gamut, 10-bit output with brightness and saturation as percentages, plus burn-in protection. |
| Closing the lid did nothing | It suspends, with settable sleep, screen-off and lock timings. `mkos doctor` checks it. |
| Updates could hang forever | Updates stream progress in a window, never hang on a silent mirror, and say exactly when a restart is needed. |
| Installing Linux felt risky | The installer shrinks Windows only after checking it is safe, and every push test-installs beside a synthetic Windows partition that must come back byte-identical. |
| Useful tools sent everything to a server | Zero telemetry. The optional assistant, voice typing and screen-text copying all run on the machine. |

<a id="features"></a>
## Features

**Desktop**

| | |
|---|---|
| **Smooth everywhere** | Spring animations tuned for 60 and 120 Hz; a top bar, dock and panels that move like one piece. |
| **Live overview** | `Super+Tab` shows every workspace with live previews. |
| **Launcher** | Tap `Super`: apps, files, settings and actions; `>` runs a command, `?` asks the assistant. |
| **Control Center** | `Super+O`: Wi-Fi, Bluetooth, sound, brightness, night light, power profile, focus modes, media. |
| **App Store** | Thousands of apps from [Flathub](https://flathub.org): music, games, design, office and more. The real download size, what each app may open in plain words, and removing it with its data if you want. Type a name in the launcher and MKOS offers to get it. Apps are installed for your account, so there is no password to type. |
| **Widget board** | `Super+B`: a calm, glanceable board. Click a day in the calendar and its plan opens. |
| **Your day** | Say or type "study 2 hours, gym at 6, important: finish the report" and it becomes a timetable: what matters most first, routines every day, and what is left over moves on. It asks how it went, out loud if you like, and one click fixes a day that went wrong. `Super+Y` or a click on the date opens it. All of it stays on your PC. |
| **Several days, and your evening** | "Gym on Monday, Wednesday and Friday at 6", "study for the next 5 days", "run 3 times this week": it picks the days and names them. Tell it when you sleep: two hours before, it asks how the day went, and one hour before, it reminds you. One answer does it all: "finished the report, 6 glasses of water, bed at 11:30, the rest tomorrow". |
| **Food and habits** | "I ate 2 rotis and dal", or a photo of the plate: a model on this PC lists what it sees, you correct the weights, and it counts only after your yes. Protein, fibre, calories, junk food today and this week. Exercise, water, sleep and whatever you want to track, as yes or no or a number, with the whole week in one table. What a model estimated is marked. |
| **Open any file** | MKOS Opener, one small app for ZIP and other archives, pictures, PDF, Word, Excel, slides, text, video and sound. Copy anything you see: part of a picture, the words in a picture or a scan, a frame of a video, text with its look. Change cells in an Excel file and the totals follow. |
| **Wallpapers** | 47 pictures, 30 of them our own 3D scenes, and 18 that move. Live ones pause on battery. All 30 scenes are free to download in the [gallery](https://mrmehulkhanna.github.io/mkos/wallpapers/). |
| **Window buttons** | Minimise, maximise and close in the bar — after the title or at the right end, your choice. Focus follows your click. |
| **Touchpad controls** | Slide a finger along the left edge for volume, the right edge for brightness, the top edge to move through the song. Rest a finger in the top right corner, or press `Super+Shift+P`, and the whole pad becomes a control pad. Settings → Touchpad & Mouse has a short tutorial you do with your own finger. |
| **Task manager** | `Ctrl+Shift+Esc`: CPU *and* GPU use per process, with a stop button. |

**Windows and workspaces**

| | |
|---|---|
| **Snap** | Drag a window to a screen edge or corner and the others make room, use the window menu in the top bar, or `Super+← →` halves, `Super+↑` maximise, `Super+Alt+1/2/3` thirds. |
| **Split from the bar** | A small picture of your windows in the top bar: pull it and the line between them moves. Click it for a map where you swap, stack and bring in windows. |
| **Layouts** | `Super+Alt+M` cycles tiles, master-and-stack and three columns. |
| **Workspaces** | `Super+1…9`; `Super+Shift+1…9` sends a window, `Super+Ctrl+1…9` follows it. |
| **Two monitors** | Drag screens into place in Settings; `Super+P` switches PC only, duplicate, extend or second screen only. |
| **Gestures** | Three fingers sideways switches workspace, up shows the overview, down shows the desktop. Four fingers up opens the Action Center. |

**Battery, hardware and display**

| | |
|---|---|
| **Battery saver** | Turns on by itself when the charger comes out: 60 Hz, still wallpaper, effects paused. |
| **NVIDIA card off on battery** | One switch in Settings → Power, for laptops with an NVIDIA card next to the built-in graphics. It wakes for games and AI models. Works where the NVIDIA driver allows it; Settings tells you if yours does not. |
| **Game mode** | `Super+G`: performance profile, no notifications, no effects, the whole GPU for the game. |
| **Drivers chosen for you** | Microcode and GPU drivers picked from the hardware at install — Intel, AMD, NVIDIA and hybrids. |
| **Displays without fear** | Any resolution, refresh or scale change you do not confirm in 15 seconds reverts itself. |
| **Sound** | Headphones take over automatically; play on several speakers at once, in sync. |

**Privacy and security**

| | |
|---|---|
| **Zero telemetry** | No account, no ads, no tracking. It goes online for updates, the App Store while it is open, model downloads, the weather, the clock and your browser. |
| **Firewall on by default** | Nothing on café or campus Wi-Fi can reach in. SSH takes keys, never passwords. |
| **Hotspot** | Share your connection while staying on Wi-Fi yourself. |

**Helpful extras — all on this machine**

| | |
|---|---|
| **Assistant** | `Super+I` or the `ai` command. A local model on your own GPU; for system questions it reads real diagnostics first. One tap in Control Center turns it off completely. |
| **The right model for your PC** | Settings → AI looks at your graphics card and memory and offers one model for each job: chat and tasks, code, image analysis, video analysis, image generation and video generation. Most come in a standard and an uncensored edition, with one button to download each. A longer list goes up to 35 billion parameters and says how each will run on your PC. |
| **Pictures and videos, made here** | `mkos-make picture "a fox in the snow"`. On a laptop with 6 GB of graphics memory a 1280×720 picture takes about 20 seconds and a short clip one to two minutes. |
| **Ask about a picture or a video** | Attach a photo or a clip in the assistant. It says what happens, when, and what is said, without uploading anything. |
| **Voice typing** | `Super+H`, speak, `Super+H`. Transcribed locally into whatever has focus. In the assistant, on its web page and in Today, press the microphone and the words appear while you talk. |
| **Say it, and it is done** | `Super+T`, then "open a browser and search for train times". It plans the steps, does them, checks the result, and asks before anything risky. `Super+X` stops it. This is early: in our own exams the 8B model finished 32 of 60 tasks it had never seen, so keep jobs short and look at the result. |
| **Copy text off the screen** | `Super+Shift+O` on a video, a PDF or an error dialog. |
| **Two PCs, one desk** | `Super+D`: a second MKOS laptop as an extra screen (4:4:4 colour, ~50 ms on a cable), one mouse and keyboard, a shared clipboard. |

<a id="install"></a>
## Install

**1. Get the ISO.** Download it from [Releases](https://github.com/MrMehulkhanna/mkos/releases/latest)
(1.9 GB, with a SHA-256 checksum), or build it on an Arch-based machine:

```bash
bash iso/build.sh                     # writes mkos-YYYY.MM.DD-x86_64.iso
```

**2. Write it to a USB stick.** The script refuses anything that is not a USB disk and verifies the copy:

```bash
bash iso/flash.sh mkos-*.iso          # asks which disk
```

**3. Boot it** from the firmware boot menu (`F12`, `F9`, `Esc` or `F8`) in UEFI mode, with Secure Boot
off. The live desktop starts on its own, so you can try everything before touching the disk.

**4. Install, if you want to.** Click **Install MKOS** in the dock:

| Where | What happens |
|---|---|
| **Alongside Windows** | Shrinks Windows with a slider, after checking it is safe. BitLocker, Fast Startup and disk errors are explained, not risked. |
| **Into free space** | Uses unallocated space only. |
| **Over one partition** | You pick exactly which. |
| **The whole disk** | Erases everything on it. |

Choose **btrfs** (a bootable snapshot before every update) or **ext4**. Full details:
**[installation guide](docs/INSTALLATION.md)**.

**Updating:** a notification tells you when a new version is out. Then Settings › Update, or `mkos-update`. It shows what is coming, keeps your own settings,
and offers a one-click restart only when one is needed.

<a id="shortcuts"></a>
## Shortcuts

| Everyday | | Windows | | Tools | |
|---|---|---|---|---|---|
| Tap `Super` | Search & launch | `Super+← / →` | Snap | `Super+H` | Voice typing |
| `Super+O` | Control Center | `Super+↑ / ↓` | Maximise / restore | `Super+Shift+O` | Copy text from screen |
| `Super+Tab` | Overview | `Super+Alt+1/2/3` | Thirds | `Super+Shift+V` | Clipboard history |
| `Super+B` | Widgets | `Super+Z` | Minimise | `Super+D` | Share screen |
| `Super+I` | Assistant | `Super+Shift+← / →` | Other monitor | `Super+Shift+C` | Colour picker |
| `Super+L` | Lock | `Super+P` | Project | `Super+Shift+R` | Record screen |
| `Ctrl+Shift+Esc` | Task manager | `Super+C` | Close | `Super+G` | Game mode |
| `Super+Y` | Your day: tasks, food, habits | `Super+1…9` | Workspace | `Super+T` | Say it, and it is done |

The full, searchable list lives in **Settings › Shortcuts**, read from the running session.

<a id="how-it-works"></a>
## How it works

```mermaid
flowchart TB
  subgraph you[" You "]
    direction LR
    shell["MKOS Shell<br/><sub>bar · dock · launcher · Control Center · overview · widgets · Settings</sub>"]
    apps["Your apps"]
  end
  subgraph services[" MKOS services "]
    direction LR
    power["Power & battery<br/><sub>saver · game mode · idle</sub>"]
    display["Displays<br/><sub>arrange · project · OLED colour</sub>"]
    share["One desk, two PCs<br/><sub>screen · mouse · clipboard</sub>"]
    update["Updates & health<br/><sub>mkos-update · mkos doctor</sub>"]
    assist["Assistant<br/><sub>local model · voice · screen text</sub>"]
  end
  subgraph base[" Base "]
    direction LR
    wm["Hyprland<br/><sub>compositor</sub>"]
    audio["PipeWire"]
    sec["Firewall · SSH keys"]
    linux["Linux kernel · drivers"]
  end
  you --> services --> base
  classDef box fill:#161616,stroke:#3a3a38,color:#efeeea
  class shell,apps,power,display,share,update,assist,wm,audio,sec,linux box
```

- **The shell** is written from scratch in Qt 6 / QML on Quickshell. Every panel is a live view of
  real system state, not a settings file.
- **The services** are small, single-purpose tools (`mkos-*`, 59 of them) that the shell and the
  terminal share — so the button and the command always do the same thing.
- **The base** is a standard Linux stack, configured so the laptop behaves: lid, brightness,
  memory pressure, firewall, boot.

<details>
<summary><b>Inside the assistant</b> — router, budget gate, context engine, permissions</summary>

<br>

Every way of asking — `Super+I`, the `ai` command, voice, or an editor pointed at
`127.0.0.1:8778/v1` — reaches the same local service:

```mermaid
flowchart LR
  ask["Shell · ai · voice · editors"] --> api["Assistant service"]
  api --> router["router<br/>task → model"] --> gate["budget gate"] --> ctx["context engine<br/>FTS5 + vectors"] --> model["local model<br/>your GPU / CPU"]
  api --> perms["permission layer"] --> tools["system tools"]
  classDef box fill:#161616,stroke:#3a3a38,color:#efeeea
  class ask,api,router,gate,ctx,model,perms,tools box
```

- **Router** picks a model for the task, preferring one already loaded.
- **Budget gate** is the only path to a paid cloud provider, and in the default zero-cost mode none
  is reachable at all. Structural, not a flag someone can forget.
- **Context engine** scores history `0.45·BM25 + 0.25·recency + 0.30·importance` and stops early
  once the budget is met — useful context per token, not maximum context.
- **Permission layer** sorts every proposed command into *auto*, *confirm* or *forbidden*; only an
  explicit safe list runs unattended, and every decision is written to an audit log.
- The service listens on loopback and requires a token kept in a `0600` file.

```console
$ ai "why is my laptop hot?"          # reads real diagnostics, then answers
$ ai do "set volume to 40%"           # system control, permission-checked
$ ai rag add ~/notes; ai rag q "…"    # ask your own documents
```

</details>

<details>
<summary><b>One desk, two PCs</b> — screen, mouse, clipboard and sound across two laptops</summary>

<br>

Two MKOS PCs on the same network, or one Ethernet cable between them, work as one desk:

1. **Screen share** — the other PC becomes a monitor at its exact resolution and refresh rate.
   Full 4:4:4 colour, HEVC on the GPU at both ends, **42–67 ms** measured on a cable.
2. **Mouse & keyboard** — move the pointer off an edge and it carries on on the other PC.
   Built on [lan-mouse](https://github.com/feschber/lan-mouse).
3. **Shared clipboard** — text, images and files.
4. **Speakers in sync** — PipeWire holds faster outputs back to match the slowest.

Arrange everything by dragging in **Settings › Display**. The link is encrypted (TLS-PSK); while this
feature is being tuned, the four-digit pairing code is off by default (`MKOS_SHARE_PIN=1` turns it on).

</details>

<a id="status"></a>
## Status

Started 26 September 2026. One author, using it daily as the only OS on the machine above — so every
bug reaches me first.

**Not done yet**

- Screen share runs without a pairing code by default while it is tuned.
- Screen-share delay is ~50 ms on a cable — fine for work, not for games.
- Hardware beyond this laptop is handled by detection, not by testing.
- Secure Boot must be off. Back up anything you cannot lose, as with any young OS.

An issue with `mkos doctor` output attached is the fastest way to a fix.

## Build it

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m pytest tests/ && bash tests/iso_checks.sh   # 1,005 unit tests, 215 ISO checks
bash iso/build.sh                                               # the ISO
sudo iso/test-install.sh alongside-btrfs wipe-ext4              # real installs, booted in QEMU
```

About 25,000 lines of Python with its tests, 15,000 of QML and 59 system tools.

---

<sub>MIT — see [LICENSE](LICENSE). Built with Hyprland, Quickshell, PipeWire, llama.cpp and Whisper on an
Arch Linux base, each under its own licence and none affiliated with MKOS.
Made by <a href="https://github.com/MrMehulkhanna">Mehul Khanna</a> ·
<a href="https://mrmehulkhanna.github.io/mkos/">mkos website</a></sub>
