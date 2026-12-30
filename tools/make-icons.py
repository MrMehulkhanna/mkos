#!/usr/bin/env python3
"""Draws one icon per MKOS app, all in the same style, and lists the shell's own parts as apps.   python3 tools/make-icons.py"""
import math
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "iso/airootfs/usr/share/icons/hicolor/scalable/apps"
gear = " ".join(("M" if i == 0 else "L") + f"{64 + r * math.cos(a):.1f} {64 + r * math.sin(a):.1f}" for i, (a, r) in enumerate(
    (math.radians(k * 45 + d), r) for k in range(8) for d, r in ((-14, 27), (-9, 36), (9, 36), (14, 27)))) + "Z"
star = lambda x, y, r: f"M{x} {y - r}Q{x + r * .16} {y - r * .16} {x + r} {y}Q{x + r * .16} {y + r * .16} {x} {y + r}Q{x - r * .16} {y + r * .16} {x - r} {y}Q{x - r * .16} {y - r * .16} {x} {y - r}Z"
W, line = 'fill="#fff"', 'fill="none" stroke="#fff" stroke-linecap="round" stroke-linejoin="round"'
ICONS = {
    "settings": ("#94a3b8", "#1e293b", f'<path d="{gear}" {W} stroke="#fff" stroke-width="5" stroke-linejoin="round"/><circle cx="64" cy="64" r="13" fill="#334155"/>'),
    "assistant": ("#a78bfa", "#4338ca", f'<path d="{star(57, 69, 32)}" {W}/><path d="{star(90, 39, 14)}" {W} fill-opacity=".85"/>'),
    "tasks": ("#34d399", "#065f46", f'<rect x="26" y="32" width="76" height="64" rx="12" fill="#04261c" fill-opacity=".85"/><path d="M34 66h13l8-19 13 35 9-22 4 6h13" {line} stroke-width="6"/>'),
    "share": ("#38bdf8", "#1d4ed8", f'<rect x="24" y="34" width="52" height="38" rx="8" {W} fill-opacity=".5"/><rect x="44" y="48" width="60" height="42" rx="8" {W}/><path d="M66 100h16" {line} stroke-width="6"/><path d="M62 69h22m-9-9 9 9-9 9" fill="none" stroke="#1d4ed8" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>'),
    "update": ("#fb923c", "#be123c", f'<path d="M92 50A32 32 0 1 0 96 66" {line} stroke-width="9"/><path d="M96 32v20H76" {line} stroke-width="9"/>'),
    "store": ("#4ade80", "#0f766e", f'<path d="M34 48h60l-5 45a9 9 0 0 1-9 8H48a9 9 0 0 1-9-8Z" {W}/><path d="M49 57V44a15 15 0 0 1 30 0v13" {line} stroke-width="7"/><path d="M49 57v0M79 57v0" fill="none" stroke="#0f766e" stroke-width="7" stroke-linecap="round"/><path d="M64 66v20M55 78l9 9 9-9" fill="none" stroke="#0f766e" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>'),
    "iso": ("#f472b6", "#6d28d9", f'<circle cx="56" cy="62" r="33" {W}/><circle cx="56" cy="62" r="19" fill="none" stroke="#a21caf" stroke-opacity=".28" stroke-width="4"/><circle cx="56" cy="62" r="9" fill="#9d2fb0"/><rect x="78" y="66" width="24" height="36" rx="6" fill="#2e1065"/><rect x="83" y="55" width="14" height="13" rx="2" {W}/><circle cx="90" cy="86" r="4" {W}/>'),
    "repair": ("#f87171", "#881337", f'<path d="M88 33a21 21 0 0 0-26 27L35 87a8.500 8.500 0 0 0 12 12l27-27a21 21 0 0 0 27-26L88 59 75 46Z" {W} stroke="#fff" stroke-width="3" stroke-linejoin="round"/><circle cx="42" cy="92" r="3.500" fill="#b4233f"/>'),
    "widgets": ("#22d3ee", "#155e75", f'<rect x="28" y="28" width="33" height="33" rx="9" {W}/><rect x="67" y="28" width="33" height="33" rx="9" {W} fill-opacity=".55"/><rect x="28" y="67" width="33" height="33" rx="9" {W} fill-opacity=".55"/><rect x="67" y="67" width="33" height="33" rx="9" {W}/><path d="M44.500 36.500v9l6 4" fill="none" stroke="#0e7490" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>'),
    "today": ("#f59e0b", "#b91c1c", f'<rect x="28" y="32" width="72" height="68" rx="13" {W}/><path d="M28 45a13 13 0 0 1 13-13h46a13 13 0 0 1 13 13v7H28Z" fill="#7f1d1d" fill-opacity=".55"/><path d="M46 26v12M82 26v12" {line} stroke-width="6"/><path d="M48 77l11 11 21-22" fill="none" stroke="#b91c1c" stroke-width="8" stroke-linecap="round" stroke-linejoin="round"/>'),
    "wallpapers": ("#fb7185", "#4f46e5", f'<rect x="24" y="32" width="80" height="64" rx="12" {W}/><path d="M31 84l20-25 14 16 9-10 23 24v0a6 6 0 0 1-5 2H36a6 6 0 0 1-5-7Z" fill="#4f46e5"/><circle cx="81" cy="51" r="8" fill="#fb7185"/>'),
}
for name, (a, b, art) in ICONS.items():
    (OUT / f"mkos-{name}.svg").write_text(f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{a}"/><stop offset="1" stop-color="{b}"/></linearGradient>
    <linearGradient id="shine" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity="0.30"/><stop offset="0.55" stop-color="#fff" stop-opacity="0"/></linearGradient>
  </defs>
  <rect x="8" y="8" width="112" height="112" rx="28" fill="url(#bg)"/>
  <rect x="8" y="8" width="112" height="112" rx="28" fill="url(#shine)"/>
  {art}
</svg>
""")

# The parts that live in the shell. It opens them itself (Services/Shell.qml, ownApps); Exec is for everyone else.
APPS = {
    "settings": ("Settings", "Screen, sound, network, looks and more", "settings General", "Settings;", "preferences;options;control;"),
    "wallpapers": ("Wallpapers", "Live and still backgrounds", "settings Wallpaper", "Settings;", "background;picture;live;wallpaper;"),
    "assistant": ("Assistant", "Ask a question or have a task done, on this PC", "open ai", "Utility;", "ai;chat;help;"),
    "tasks": ("Task Manager", "What is running and what it uses", "open activity", "System;", "activity;cpu;memory;process;monitor;"),
    "share": ("Screen Share", "Use another laptop as a second screen", "open share", "Utility;", "second;extend;display;cast;"),
    "update": ("MKOS Update", "Get the newest version of MKOS", "open update", "System;", "upgrade;version;"),
    "store": ("App Store", "Get apps, and keep them up to date", "open store", "System;", "install;download;software;flathub;apps;"),
    "today": ("Today", "Your day: tasks, timetable, protein and fibre", "day:open today", "Office;Calendar;", "planner;calendar;tasks;todo;timetable;routine;food;"),
    "widgets": ("Widgets", "Clock, calendar, weather and music", "open widgets", "Utility;", "weather;calendar;music;clock;"),
}
for name, (title, comment, call, group, words) in APPS.items():
    (OUT.parents[3] / f"applications/mkos-{name}.desktop").write_text(
        f"[Desktop Entry]\nType=Application\nName={title}\nComment={comment}\nExec=quickshell ipc call {call.replace(':', ' ') if ':' in call else 'shell ' + call}\nIcon=mkos-{name}\nTerminal=false\nCategories={group}\nKeywords={words}\n")
