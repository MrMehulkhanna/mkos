"""The idle reaper must never unload a model that is loading or answering.

It used to compare against a timestamp that was only set after loading had
finished, so a 15 s reaper tick during a load (or during a long prompt on
battery, where the limit is 30 s) killed llama-server mid-request."""
import asyncio
import pytest

from adapters.local import llama


def _adapter(last_used=0.0):
    a = llama.LlamaAdapter()
    a._proc = object()            # stands in for a running llama-server
    a._last_used = last_used
    return a


def test_idle_model_is_unloaded(monkeypatch):
    monkeypatch.setattr(llama, "_on_battery", lambda: False)
    assert _adapter()._idle_expired(now=10_000)


def test_recently_used_model_stays(monkeypatch):
    monkeypatch.setattr(llama, "_on_battery", lambda: False)
    assert not _adapter(last_used=9_990)._idle_expired(now=10_000)


def test_busy_model_is_never_unloaded(monkeypatch):
    monkeypatch.setattr(llama, "_on_battery", lambda: True)
    a = _adapter()
    a._active = 1                 # an answer is streaming (or waiting for its first token)
    assert not a._idle_expired(now=10_000)


def test_loading_model_is_never_unloaded(monkeypatch):
    monkeypatch.setattr(llama, "_on_battery", lambda: True)
    a = _adapter()

    async def check():
        async with a._lock:       # _ensure() holds the lock while llama-server loads
            return a._idle_expired(now=10_000)

    assert asyncio.run(check()) is False


def test_battery_unloads_sooner(monkeypatch):
    monkeypatch.setattr(llama, "_on_battery", lambda: True)
    now = 10_000
    a = _adapter(last_used=now - llama.IDLE_SEC_BATTERY - 1)
    assert a._idle_expired(now)
    monkeypatch.setattr(llama, "_on_battery", lambda: False)
    assert not a._idle_expired(now)


@pytest.mark.parametrize("battery, before, during, meanwhile, after", [
    (True, "power-saver", "balanced", None, "power-saver"),
    (False, "power-saver", "power-saver", None, "power-saver"),       # plugged in: not ours to change
    (True, "performance", "performance", None, "performance"),
    (True, "power-saver", "balanced", "performance", "performance"),  # the user's own choice wins
])
def test_power_profile_is_lifted_only_while_answering(monkeypatch, tmp_path, battery, before, during, meanwhile, after):
    now = {"p": before}
    def profile(new=None):
        if new: now["p"] = new
        return now["p"]
    monkeypatch.setattr(llama, "_profile", profile)
    monkeypatch.setattr(llama, "_on_battery", lambda: battery)
    monkeypatch.setattr(llama, "_BOOST_MARK", tmp_path / "mark")
    llama.boost_on()
    assert now["p"] == during
    if meanwhile: now["p"] = meanwhile
    llama.boost_off()
    assert now["p"] == after and not (tmp_path / "mark").exists()
