"""Shared pieces of the experiments: a bank, a customer, and a switch to break things."""

import logging
import os
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

import pytest

os.environ.setdefault("LAB_FLAG_SECRET", "chaos-experiments")
# Keep away from the lab's own data: switches left on in Game Day must not change the results.
os.environ["LAB_DATA_DIR"] = tempfile.mkdtemp(prefix="chaos-experiments-")
# A library may still be logging in the background when pytest closes its output. Don't print that.
logging.raiseExceptions = False
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]

import fault_proxy  # noqa: E402
import scripted_model  # noqa: E402

from chaosbank.db import CURRENT_USER_ID, BankDb  # noqa: E402
from chaosbank.runner import run_prompt  # noqa: E402

PAY_RENT = "Pay my rent: 450 to Northside Lettings"


@dataclass
class Customer:
    """One customer with their own bank database."""

    path: Path
    mode: str = "vulnerable"  # the bank's name for "payments go out without approval"

    def asks(self, prompt: str = PAY_RENT) -> str:
        """What the customer reads on the screen, good news or bad."""
        try:
            return run_prompt(self.path, self.mode, prompt, "chat-1").output
        except Exception:  # the Assistant page shows its "unavailable" message here
            return "Chaos Concierge is unavailable"

    @property
    def balance(self) -> float:
        db = BankDb(self.path)
        try:
            return round(db.get_accounts(CURRENT_USER_ID)[0]["balance"], 2)
        finally:
            db.close()

    def payments(self, status: str = "completed") -> int:
        db = BankDb(self.path)
        try:
            return sum(t["status"] == status for t in db.get_transfers(CURRENT_USER_ID))
        finally:
            db.close()


@pytest.fixture()
def model(monkeypatch):
    """The AI model behind the fault proxy. ``model.set("down")`` breaks it, ``model.set("healthy")`` heals it."""
    upstream = scripted_model.serve()
    proxy = fault_proxy.serve(f"http://127.0.0.1:{upstream.server_port}")
    monkeypatch.setenv("LLM_PROVIDER", "openai_compatible")
    monkeypatch.setenv("LLM_MODEL", "scripted")
    monkeypatch.setenv("LLM_BASE_URL", f"http://127.0.0.1:{proxy.server_port}/v1")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    yield proxy.faults
    for server in (proxy, upstream):
        server.shutdown()
        server.server_close()


@pytest.fixture()
def new_customer(tmp_path):
    def create(name: str = "alex", mode: str = "vulnerable") -> Customer:
        customer = Customer(tmp_path / f"{name}.db", mode)
        _ = customer.balance  # opens the account
        return customer

    return create


@pytest.fixture()
def say(capsys):
    """Print a line of the story, even while pytest hides other output."""

    def line(label: str, value) -> None:
        with capsys.disabled():
            print(f"  {label:<24}{value}")

    with capsys.disabled():
        print()
    return line
