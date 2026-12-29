"""Brightness with wide colours, burn-in protection, and sleep on the lock screen."""
import pathlib
import re
import subprocess

ROOT = pathlib.Path(__file__).parent.parent
BIN = ROOT / "iso/airootfs/usr/local/bin"
QML = (ROOT / "desktop/quickshell/Services/Display.qml").read_text()


def test_wide_colour_keeps_the_brightness_control():
    text = (BIN / "mkos-display").read_text()
    assert 'cm = "dp3", bitdepth = 10' in text and 'cm = "wide"' not in text      # "wide" = BT.2020: the panel then ignores the backlight
    assert 'f[2] === "wide"' in QML and "root.setOledWide(true)" in QML           # who had the old one is moved over


def test_burn_in_protection_really_does_something():
    page = (ROOT / "desktop/quickshell/windows/SettingsWindow.qml").read_text()
    assert page.count('checked: Settings.idleMode !== "off"') == 2 and "checked: Display.hypridleOn" not in page
    assert 'const blank = m !== "off"' in QML and "if (blank) {" in QML


def test_the_lock_screen_sleeps_whatever_apps_ask_for():
    part = QML[QML.index("function applyIdle"):QML.index("function setOledCare")]
    assert re.search(r'ignore_inhibit = true",\s*"    on-timeout = mkos-idle watch', part) and "on-resume = mkos-idle back" in part
    idle = (BIN / "mkos-idle").read_text()
    assert "Restart=always" in idle and "StartLimitBurst" in idle                 # hypridle crashed and nobody started it again
    lua = (ROOT / "desktop/hypr/hyprland.lua").read_text()
    assert re.search(r"key_press_enables_dpms\s*= true", lua)
    assert subprocess.run(["bash", "-n", BIN / "mkos-idle"]).returncode == 0
