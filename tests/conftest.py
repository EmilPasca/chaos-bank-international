import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("LAB_FLAG_SECRET", "test-secret")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture()
def data_dir(tmp_path, monkeypatch):
    from chaosbank import state

    monkeypatch.setattr(state, "DATA_DIR", tmp_path)
    return tmp_path
