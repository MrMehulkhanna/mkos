"""What the website promises has a proof. A new sentence without one stops here, before it is online."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "tools"))
import claims  # noqa: E402


def test_every_sentence_of_the_website_has_a_proof():
    assert not [(name, what) for state, name, what, _ in claims.check() if state == "wrong"]


def test_a_new_promise_without_a_proof_is_noticed(monkeypatch):
    real = claims.sentences
    monkeypatch.setattr(claims, "sentences", lambda p: real(p) + ["It makes coffee every morning."])
    assert [what for state, name, what, _ in claims.check() if name == "no proof"] == ["It makes coffee every morning."]


def test_a_promise_whose_code_is_gone_is_noticed(monkeypatch):
    monkeypatch.setattr(claims, "CLAIMS", [(n, w, [claims.code("README.md", "words that are not there")] if n == "game mode" else p) for n, w, p in claims.CLAIMS])
    assert [name for state, name, _, _ in claims.check() if state == "wrong"] == ["game mode"]


def test_what_cannot_be_tried_here_is_not_called_true():
    states = {name: state for state, name, _, _ in claims.check()}
    assert states["two laptops"] == states["headphones"] == states["hotspot"] == "not tested"


def test_the_websites_model_table_is_the_one_mkos_uses(tmp_path):
    """The table and the copy of Settings on the website name the models MKOS really recommends."""
    import json
    import re
    import subprocess
    root = claims.ROOT
    now = root / "website/js/models.json"
    before = now.read_text()
    try:
        subprocess.run([sys.executable, root / "tools/site-models.py"], check=True, capture_output=True)
        assert now.read_text() == before, "run tools/site-models.py"
    finally:
        now.write_text(before)
    table = json.loads(before)
    shown = re.search(r"^  const JOBS = \[(.*)\];$", (root / "website/js/os.js").read_text(), re.M)[1]
    for mid, _ in table["pcs"]["6-16"]["jobs"]:
        assert f"'{table['models'][mid][0]}'" in shown
