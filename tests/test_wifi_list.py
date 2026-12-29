"""The Wi-Fi list in Settings holds still: it rebuilt itself with every change of signal, and a half-typed password went with it."""
import pathlib
import re

QS = pathlib.Path(__file__).resolve().parents[1] / "desktop/quickshell"
NET = (QS / "Services/Net.qml").read_text()
PAGE = (QS / "windows/SettingsWindow.qml").read_text()
WIFI = PAGE[PAGE.index("        id: network\n"):PAGE.index("BLUETOOTH ═")]


def test_nothing_scans_on_a_timer():
    wifi = NET[:NET.index("── bluetooth")]
    assert "Timer" not in wifi and "scannerEnabled" not in wifi and "rescan\"]" not in wifi
    assert WIFI.count("Net.scan(") == 3                                  # page opens, Wi-Fi was switched on, the Scan button


def test_the_list_is_a_snapshot_that_waits_while_a_password_is_typed():
    assert "Net.wifiNetworks" not in WIFI and 'objectProp: "ssid"' in WIFI
    hold = re.search(r'property: "holdWifi"; value: (.+) }', WIFI)[1]
    assert 'win.wifiPskFor !== ""' in hold and "Net.joining" in hold
    assert "if (holdWifi) _newList = list" in NET and "if (!holdWifi && _newList)" in NET


def test_a_wrong_password_keeps_the_field_open():
    assert "root.joinFailed = name" in NET and "win.wifiPskFor = Net.joinFailed" in WIFI
    assert 'readOnly: Net.joining !== ""' in WIFI


def test_names_with_colons_and_several_senders_are_read():
    import json, shutil, subprocess
    if not shutil.which("node"): return
    body = NET[NET.index("    function _read(text) {"):NET.index("    Process {\n        id: scanProc")]
    js = "var root={ssid:'Home',strength:.5},wifiNetworks=[],holdWifi=false,wifiList=[],_newList=null;" + body + \
         r"_read(' :40:WPA2:Lib\nx\n :80:WPA2:Lib\n :30::Cafe\n :20:WPA2 WPA3:Room\\: 2\n :90:WPA2:\n');console.log(JSON.stringify(wifiList))"
    out = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
    assert out == [{"ssid": "Home", "signal": 50, "open": False}, {"ssid": "Lib", "signal": 80, "open": False},
                   {"ssid": "Cafe", "signal": 30, "open": True}, {"ssid": "Room: 2", "signal": 20, "open": False}]
