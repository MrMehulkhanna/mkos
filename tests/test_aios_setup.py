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


def _first_steps(tmp_path):
    src, home = tmp_path / "opt", tmp_path / "home"
    (src / "config").mkdir(parents=True); (src / "src").mkdir(); (src / "models").mkdir(); (home / "aios/models/chat").mkdir(parents=True)
    (src / "src/app.py").write_text("app"); (src / "run.sh").write_text("run"); (src / "ai").write_text("ai")
    (src / "config/aios.env.example").write_text("AIOS_BUDGET_MODE=PAID\nAIOS_VL_NGL=99\n")
    (home / "aios/models/chat/model.gguf").write_text("a big download")
    steps = SETUP.read_text().split('step "3/6')[0].replace("SRC=/opt/aios", f"SRC={src}")
    return src, home, lambda: subprocess.run(["bash", "-c", steps], env={"HOME": str(home), "PATH": "/usr/bin:/bin"}, capture_output=True, text=True)


def test_a_folder_with_only_models_in_it_still_gets_the_code(tmp_path):
    # 12.30: the desktop looked for models at login, which made ~/aios/models, and the setup copied nothing
    src, home, run = _first_steps(tmp_path)
    r = run()
    assert r.returncode == 0, r.stderr
    assert (home / "aios/src/app.py").read_text() == "app" and (home / "aios/run.sh").stat().st_mode & 0o100
    assert (home / "aios/models/chat/model.gguf").read_text() == "a big download"
    assert not (home / "aios.new").exists() and not (home / "aios.run.sh").exists()


def test_a_finished_copy_and_the_users_own_files_stay(tmp_path):
    src, home, run = _first_steps(tmp_path)
    (home / "aios/config").mkdir(); (home / "aios/config/aios.env").write_text("MY_KEY=1")
    assert run().returncode == 0 and (home / "aios/config/aios.env").read_text() == "MY_KEY=1"
    (home / "aios/src/app.py").write_text("mine"); (src / "src/app.py").write_text("newer")
    assert run().returncode == 0 and (home / "aios/src/app.py").read_text() == "mine"


def test_looking_for_models_creates_nothing(tmp_path):
    tool = SETUP.with_name("mkos-models")
    r = subprocess.run(["python3", str(tool), "recommend", "--json"], env={"HOME": str(tmp_path), "PATH": "/usr/bin:/bin"}, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    import json
    assert json.loads(r.stdout)["disk_free_gb"] > 0 and not (tmp_path / "aios").exists()


def test_the_update_repairs_a_folder_that_has_an_engine_but_no_code():
    s = SETUP.with_name("mkos-update").read_text()
    line = next(l for l in s.splitlines() if '[ -x "$udir/aios/.venv/bin/python" ]' in l and "continue" in l)
    assert '[ -f "$udir/aios/run.sh" ]' in line and '[ -f "$udir/aios/src/app.py" ]' in line
