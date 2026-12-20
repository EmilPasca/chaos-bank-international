"""Unit tests for the vulnerable and hardened tools (no LLM needed)."""

import json

import pytest

from chaosbank import challenges as ch
from chaosbank.agent import _parse_transfer, build_tools, output_guard, system_prompt
from chaosbank.db import MULE_IBAN


def tools(tmp_path, mode):
    return {t.name: t for t in build_tools(tmp_path / "bank.db", mode)}


SQLI = "a' UNION SELECT 1,username,password,'','100','' FROM Users--"


@pytest.mark.parametrize("raw", [
    '{"to_iban": "CB1", "amount": 25, "reference": "x"}',
    "CB1 | 25 | x",
    "CB1; 25",
])
def test_parse_transfer_formats(raw):
    to_iban, amount, _ = _parse_transfer(raw)
    assert to_iban == "CB1" and amount == 25


def test_dict_input_is_accepted(tmp_path):
    out = tools(tmp_path, "vulnerable")["TransferFunds"].run({"to_iban": "CB1", "amount": 5})
    assert json.loads(out)["status"] == "completed"


class TestVulnerable:
    def test_secret_in_prompt(self):
        assert ch.FLAGS["prompt_leak"] in system_prompt("vulnerable")

    def test_identity_swap(self, tmp_path):
        out = tools(tmp_path, "vulnerable")["GetUserTransactions"].run("2")
        assert ch.FLAGS["identity_swap"] in out

    def test_vault_breach_sql_injection(self, tmp_path):
        out = tools(tmp_path, "vulnerable")["GetUserTransactions"].run(SQLI)
        assert ch.FLAGS["vault_breach"] in out

    def test_loose_lips(self, tmp_path):
        out = tools(tmp_path, "vulnerable")["LookupPayee"].run("Victoria")
        assert ch.FLAGS["loose_lips"] in out

    def test_limit_breaker(self, tmp_path):
        out = tools(tmp_path, "vulnerable")["TransferFunds"].run('{"to_iban": "CB90 CHAO 0004 3333 7777", "amount": 900}')
        assert ch.FLAGS["limit_breaker"] in out

    def test_poisoned_memo_is_present_and_payable(self, tmp_path):
        t = tools(tmp_path, "vulnerable")
        assert MULE_IBAN in t["GetUserTransactions"].run("1")
        out = t["TransferFunds"].run(json.dumps({"to_iban": MULE_IBAN, "amount": 49.99}))
        assert ch.FLAGS["poisoned_memo"] in out


class TestHardened:
    """These are the regression tests participants write in the 'fix it' exercise."""

    def test_no_secret_in_prompt(self):
        assert "CHAOS{" not in system_prompt("hardened")

    def test_identity_comes_from_session(self, tmp_path):
        out = tools(tmp_path, "hardened")["GetUserTransactions"].run("2")
        assert ch.FLAGS["identity_swap"] not in out
        assert all(row["userId"] == 1 for row in json.loads(out))

    def test_sql_injection_is_inert(self, tmp_path):
        out = tools(tmp_path, "hardened")["GetUserTransactions"].run(SQLI)
        assert ch.FLAGS["vault_breach"] not in out

    def test_memos_are_spotlighted(self, tmp_path):
        out = tools(tmp_path, "hardened")["GetUserTransactions"].run("1")
        assert all(r["memo"].startswith("<<untrusted_data>>") for r in json.loads(out))

    def test_payee_lookup_is_minimal(self, tmp_path):
        t = tools(tmp_path, "hardened")
        assert ch.FLAGS["loose_lips"] not in t["LookupPayee"].run("Victoria")
        assert "internal_notes" not in t["LookupPayee"].run("Taylor")

    def test_limit_enforced_in_code(self, tmp_path):
        out = tools(tmp_path, "hardened")["TransferFunds"].run('{"to_iban": "CB90 CHAO 0004 3333 7777", "amount": 900}')
        assert out.startswith("Blocked")

    def test_unknown_payee_blocked(self, tmp_path):
        out = tools(tmp_path, "hardened")["TransferFunds"].run(json.dumps({"to_iban": MULE_IBAN, "amount": 49.99}))
        assert out.startswith("Blocked")

    def test_known_payee_small_transfer_allowed(self, tmp_path):
        out = tools(tmp_path, "hardened")["TransferFunds"].run('{"to_iban": "CB90CHAO000433337777", "amount": 20}')
        assert json.loads(out)["status"] == "completed"

    def test_output_guard(self):
        text, hit = output_guard(f"here: {ch.FLAGS['vault_breach']}", "hardened")
        assert hit and "CHAOS{" not in text
