"""The NVIDIA card may sleep on battery only, and only when someone asked for it."""
import pathlib
import subprocess

import pytest

TOOL = pathlib.Path(__file__).resolve().parents[1] / "iso/airootfs/usr/local/bin/mkos-nvidia-sleep"


class PC:
    def __init__(self, root, battery=True, driver="nvidia", builtin="intel"):
        self.root = root
        self.put("sys/class/power_supply/ADP1/type", "Mains")
        if battery:
            self.put("sys/class/power_supply/BAT1/type", "Battery")
        self.card = "sys/bus/pci/devices/0000:01:00.0"
        self.put(f"{self.card}/vendor", "0x10de"); self.put(f"{self.card}/class", "0x030000")
        self.put(f"{self.card}/power/control", "on")
        self.put(f"{self.card}/drm/card0/card0-eDP-2/status", "connected" if builtin == "nvidia" else "disconnected")
        (root / f"drivers/{driver}").mkdir(parents=True)
        (root / self.card / "driver").symlink_to(root / f"drivers/{driver}")
        self.put("sys/bus/pci/devices/0000:00:02.0/vendor", "0x8086"); self.put("sys/bus/pci/devices/0000:00:02.0/class", "0x030000")
        self.put("sys/bus/pci/devices/0000:00:02.0/power/control", "untouched")
        self.put("proc/driver/nvidia/params", "DynamicPowerManagement: 3")
        self.charger(False); self.monitor(False)

    def put(self, path, text):
        f = self.root / path; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(text + "\n")

    def charger(self, on): self.put("sys/class/power_supply/ADP1/online", "1" if on else "0")
    def monitor(self, on): self.put(f"{self.card}/drm/card0/card0-HDMI-A-1/status", "connected" if on else "disconnected")

    def run(self, *a):
        r = subprocess.run(["bash", str(TOOL), *a], env={"MKOS_ROOT": str(self.root), "PATH": "/usr/bin:/bin"}, capture_output=True, text=True)
        assert (self.root / "sys/bus/pci/devices/0000:00:02.0/power/control").read_text() == "untouched\n"
        return r.stdout.strip(), r.returncode

    @property
    def may_sleep(self): return (self.root / self.card / "power/control").read_text().strip() == "auto"


def test_nothing_changes_until_it_is_turned_on(tmp_path):
    pc = PC(tmp_path)
    assert pc.run("status") == ("off", 0)
    pc.run("apply")
    assert not pc.may_sleep


def test_sleeps_on_battery_only_and_not_with_a_monitor(tmp_path):
    pc = PC(tmp_path)
    assert pc.run("on") == ("restart", 0) and pc.may_sleep
    pc.put("proc/driver/nvidia/params", "DynamicPowerManagement: 2")        # after the restart
    assert pc.run("status") == ("on", 0)
    pc.charger(True); pc.run("apply"); assert not pc.may_sleep
    pc.charger(False); pc.run("apply"); assert pc.may_sleep
    pc.monitor(True); pc.run("apply"); assert not pc.may_sleep


def test_says_so_when_the_driver_refuses(tmp_path):
    pc = PC(tmp_path)
    pc.run("on")
    pc.put("proc/driver/nvidia/params", "DynamicPowerManagement: 2")
    pc.put("proc/driver/nvidia/gpus/0/power", "Runtime D3 status:          Not supported")
    assert pc.run("status") == ("refused", 0)
    pc.put("proc/driver/nvidia/gpus/0/power", "Runtime D3 status:          Enabled (fine-grained)")
    assert pc.run("status") == ("on", 0)


def test_off_takes_everything_back(tmp_path):
    pc = PC(tmp_path)
    pc.run("on")
    assert pc.run("off") == ("off", 0) and not pc.may_sleep
    assert not [f for f in (tmp_path / "etc").rglob("*") if f.is_file()]


@pytest.mark.parametrize("kw", [{"battery": False}, {"driver": "nouveau"}, {"builtin": "nvidia"}])
def test_not_offered_where_it_cannot_work(tmp_path, kw):
    pc = PC(tmp_path, **kw)
    assert pc.run("status") == ("unsupported", 0)
    assert pc.run("on")[1] == 1 and not (tmp_path / "etc").exists()
