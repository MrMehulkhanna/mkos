"""aios-setup copies the backend from /opt as the desktop user. The settings file
there is readable by root only, and that used to end the whole setup."""
import pathlib
import subprocess

SETUP = pathlib.Path(__file__).resolve().parents[1] / "iso/airootfs/usr/local/bin/aios-setup"


def test_an_unreadable_system_settings_file_does_not_stop_the_copy(tmp_path):
    src, home = tmp_path / "opt", tmp_path / "home"
    (src / "config").mkdir(parents=True); (src / "src").mkdir(); home.mkdir()
    (src / "src/app.py").write_text("app")
    (src / "config/aios.env.example").write_text("AIOS_BUDGET_MODE=PAID\nAIOS_VL_NGL=99\n")
    (src / ".venv/bin").mkdir(parents=True); (src / ".venv/bin/pip").write_text("#!/opt/aios/.venv/bin/python\n")
    secret = src / "config/aios.env"
    secret.write_text("root only"); secret.chmod(0)
    first_steps = SETUP.read_text().split('step "3/6')[0].replace("SRC=/opt/aios", f"SRC={src}")
    r = subprocess.run(["bash", "-c", first_steps], env={"HOME": str(home), "PATH": "/usr/bin:/bin"}, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert (home / "aios/src/app.py").read_text() == "app"
    env = home / "aios/config/aios.env"
    assert env.read_text() == "AIOS_BUDGET_MODE=ZERO_COST\nAIOS_VL_NGL=0\n" and env.stat().st_mode & 0o777 == 0o600
    assert not (home / "aios.new").exists() and not (home / "aios/.venv").exists()
