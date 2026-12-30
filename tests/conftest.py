"""Shared fixtures.

Every test runs against a throwaway AIOS_HOME, so the suite can never touch a
real ~/aios/aios.db. AIOS_HOME must be set before core.store.db is imported,
because db.py resolves DB_PATH at import time.
"""
import os
import pathlib
import sys
import tempfile
import threading

_TMP_HOME = tempfile.mkdtemp(prefix="aios-test-")
os.environ["AIOS_HOME"] = _TMP_HOME
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

import pytest  # noqa: E402

from core.store import db  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_db():
    """Give each test an empty database file."""
    old = getattr(db._local, "db", None)
    if old is not None:
        old.close()
    # a new one, not only this thread's: a server thread from the test before may live on, with the deleted file still open
    db._local = threading.local(); db._local.db = None
    for suffix in ("", "-wal", "-shm"):
        p = pathlib.Path(str(db.DB_PATH) + suffix)
        if p.exists():
            p.unlink()
    yield db
    conn = getattr(db._local, "db", None)
    if conn is not None:
        conn.close()
    db._local.db = None


@pytest.fixture(autouse=True)
def nothing_opens(monkeypatch):
    """No test opens a program on the desktop of whoever runs it. One that needs to says what happens instead."""
    from core.tools import exec as tools

    async def no(argv):
        raise AssertionError(f"a test tried to open {argv}")
    monkeypatch.setattr(tools, "_launch", no)
