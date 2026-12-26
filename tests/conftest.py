"""Shared pytest fixtures. Isolates user directories from the real profile."""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Redirect HOME / LOCALAPPDATA so tests never touch the real user profile.
_TEST_HOME = tempfile.mkdtemp(prefix="jarvis_test_home_")
os.environ["HOME"] = _TEST_HOME
os.environ["LOCALAPPDATA"] = _TEST_HOME
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402


@pytest.fixture
def tmp_db(tmp_path):
    from memory.database import MemoryStore
    store = MemoryStore(tmp_path / "test.db")
    yield store
    store.close()
