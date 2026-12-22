"""The first update of an old PC runs a downloaded copy: `curl … -o /tmp/mkos-update
&& sudo bash /tmp/mkos-update`. That file is not executable, so the updater must
start itself again through bash (it once failed there with "Permission denied")."""
import pathlib
import re
import subprocess

UPDATER = pathlib.Path(__file__).resolve().parents[1] / "iso/airootfs/usr/local/bin/mkos-update"


def test_a_downloaded_copy_can_start_its_service(tmp_path):
    text = UPDATER.read_text()
    m = re.search(r"systemd-inhibit (?:.*\\\n)*?.*--mode=block (.+?)(?:\s+#.*)?\n", text)
    assert m, "the updater no longer starts itself through systemd-inhibit: update this test"
    copy = tmp_path / "mkos-update"
    copy.write_text("echo started \"$1\"\n")
    copy.chmod(0o644)
    r = subprocess.run(["bash", "-c", f'SELF={copy}; set -- --flag; {m[1]}'], capture_output=True, text=True)
    assert r.stdout.strip() == "started --flag", r.stderr
