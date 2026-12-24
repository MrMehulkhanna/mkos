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


def _lock_part(tmp_path, arg, wait):
    text = UPDATER.read_text()
    part = text[text.index('if [ "$EUID" -eq 0 ]; then\n    MKOS_UPDATE_LOCK='):text.index("RESTART_BEFORE=")]
    script = 'info() { echo "$*"; }; warn() { echo "$*"; }\n' + part + "echo went on"
    env = {"XDG_RUNTIME_DIR": str(tmp_path), "PATH": "/usr/bin:/bin", "MKOS_UPDATE_WAIT": str(wait)}
    return subprocess.run(["bash", "-c", script, "mkos-update", *arg], env=env, capture_output=True, text=True)


def test_an_update_check_does_not_block_an_update(tmp_path):
    lock = tmp_path / "mkos-update.lock"
    # an older version's check holds the lock for a moment: the update waits, then goes on
    holder = subprocess.Popen(["flock", str(lock), "sleep", "1"])
    try:
        while not lock.exists() or subprocess.run(["flock", "-n", str(lock), "true"]).returncode == 0:
            pass
        assert "went on" in _lock_part(tmp_path, ["--check-json"], 0).stdout      # a check never waits
        r = _lock_part(tmp_path, [], 5)
        assert r.returncode == 0 and "Waiting for another update" in r.stdout and "went on" in r.stdout
    finally:
        holder.wait()


def test_a_second_update_is_refused_with_a_reason(tmp_path):
    lock = tmp_path / "mkos-update.lock"
    holder = subprocess.Popen(["flock", str(lock), "sleep", "2"])
    try:
        while not lock.exists() or subprocess.run(["flock", "-n", str(lock), "true"]).returncode == 0:
            pass
        r = _lock_part(tmp_path, [], 0.3)
        assert r.returncode == 7 and "already running" in r.stdout and "went on" not in r.stdout
    finally:
        holder.wait()


def test_updating_the_backend_keeps_what_belongs_to_the_user(tmp_path):
    import getpass, shutil
    if not shutil.which("rsync"):
        import pytest
        pytest.skip("rsync is not installed")
    new, old = tmp_path / "new", tmp_path / "old"
    files = {"ai": "new", "run.sh": "new", "requirements.txt": "new", "src/app.py": "new", "voice/security.py": "new", "tools/x": "new",
             "config/systemd/aios.service": "new", "config/providers.json": "new", "config/aios.env.example": "new"}
    mine = {"config/aios.env": "my key", "config/aios.token": "token", "config/providers.json": "my list", "models/m.gguf": "weights",
            "aios.db": "chats", "src/app.py": "old"}
    for base, tree in ((new, files), (old, mine)):
        for name, body in tree.items():
            (base / name).parent.mkdir(parents=True, exist_ok=True)
            (base / name).write_text(body)
    text = UPDATER.read_text()
    fn = text[text.index("refresh_backend() {"):text.index("BACKENDS=()")]
    r = subprocess.run(["bash", "-uc", f'as_root() {{ "$@"; }}; SRC_REPO={new}\n{fn}\nrefresh_backend {old} {getpass.getuser()}'],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    got = {n: (old / n).read_text() for n in files | mine}
    assert got == files | {k: v for k, v in mine.items() if k != "src/app.py"}
    assert (old / ".previous/src/app.py").read_text() == "old"
    assert (old / "run.sh").stat().st_mode & 0o111


def test_the_lock_of_an_older_updater_is_let_go(tmp_path):
    # the old button: the old updater takes the lock, then exec's the new one, which
    # starts a service and waits for it while (once) still holding that lock itself
    text = UPDATER.read_text()
    head = text[text.index("# An older updater that fetched"):text.index("SELF=$(readlink")]
    lock, new = tmp_path / "lock", tmp_path / "new"
    new.write_text(head + f'flock -n {lock} echo "the service got the lock"\n')
    r = subprocess.run(["bash", "-c", f"exec 9>{lock}; flock -n 9; exec bash {new}"], capture_output=True, text=True)
    assert "the service got the lock" in r.stdout
