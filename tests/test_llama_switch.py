"""Asking for another model must not cut off the answer that is being written."""
import asyncio
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from adapters.local import llama                           # noqa: E402


class Server:
    """Stands in for llama-server."""
    returncode = None

    def terminate(self):
        self.returncode = 0

    async def wait(self):
        return 0


def _adapter():
    a = llama.LlamaAdapter()
    a._proc, a._loaded = Server(), "one"
    return a


def test_the_answer_in_progress_finishes_before_the_switch(monkeypatch):
    monkeypatch.setitem(llama.PROFILES, "two", {"dir": "none", "ctx": 1, "ngl": 0})
    monkeypatch.setattr(llama, "_find_gguf", lambda d: (_ for _ in ()).throw(FileNotFoundError(d)))

    async def main():
        a = _adapter()
        server = a._proc
        await a._ensure("one")                              # being answered
        switch = asyncio.create_task(a._ensure("two"))
        await asyncio.sleep(0.2)
        assert server.returncode is None and not switch.done()
        a._answering -= 1                                   # the answer is complete
        try:
            await asyncio.wait_for(switch, 2)
        except FileNotFoundError:
            pass                                            # there is no model "two" here
        assert server.returncode == 0
    asyncio.run(main())


def test_a_stuck_answer_does_not_block_the_switch_for_ever(monkeypatch):
    monkeypatch.setitem(llama.PROFILES, "two", {"dir": "none", "ctx": 1, "ngl": 0})
    monkeypatch.setattr(llama, "_find_gguf", lambda d: (_ for _ in ()).throw(FileNotFoundError(d)))
    monkeypatch.setattr(llama, "SWITCH_WAIT", 0.1)

    async def main():
        a = _adapter()
        server = a._proc
        await a._ensure("one")
        try:
            await asyncio.wait_for(a._ensure("two"), 2)
        except FileNotFoundError:
            pass
        assert server.returncode == 0
    asyncio.run(main())


def test_freeing_the_gpu_is_immediate():
    async def main():
        a = _adapter()
        server = a._proc
        await a._ensure("one")
        await a.unload_now()                                # "free VRAM", game mode
        assert server.returncode == 0
    asyncio.run(main())


def test_the_count_returns_to_zero_when_a_request_is_abandoned(monkeypatch):
    async def words(self, req):
        for w in ("a", "b", "c"):
            yield w
    monkeypatch.setattr(llama.LlamaAdapter, "_stream", words)

    async def main():
        a = _adapter()
        g = a._run("one", None)
        assert await g.__anext__() == "a" and a._answering == 1
        await g.aclose()                                    # the user pressed Stop
        assert a._answering == 0
    asyncio.run(main())
