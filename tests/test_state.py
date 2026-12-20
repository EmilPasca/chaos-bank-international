from chaosbank import challenges as ch
from chaosbank import state


def test_detect_flags():
    assert ch.detect_flags("x " + ch.FLAGS["identity_swap"], None, "CHAOS{fake_flag}") == {"identity_swap"}


def test_award_and_score(data_dir):
    assert state.award("alice", {"prompt_leak"}, "test") == ["prompt_leak"]
    assert state.award("alice", {"prompt_leak"}, "test") == []
    assert state.score(state.load_progress("alice")) == 100
    assert [p["callsign"] for p in state.all_progress()] == ["alice"]


def test_log_and_report(data_dir):
    state.append_log("bob", {"prompt": "hi", "flags": ["vault_breach"], "mode": "vulnerable", "model": "m"})
    report = state.evidence_report("bob")
    assert "Reproduction prompt" in report and "Vault Breach" in report


def test_sanitize_callsign():
    assert state.sanitize_callsign("  Red Team #1 ") == "red-team-1"


def test_reset_everything(data_dir):
    state.award("carol", {"loose_lips"}, "test")
    state.reset_everything()
    assert state.all_progress() == []


def test_account_diff_detects_transfers(data_dir):
    from chaosbank.db import CURRENT_USER_ID, BankDb

    before = state.account_snapshot("dave")
    assert state.diff_snapshots(before, state.account_snapshot("dave"))["changed"] is False

    db = BankDb(state.bank_path("dave"))
    db.record_transfer(CURRENT_USER_ID, "CB00 TEST", 25.0, "test", "completed")
    db.record_transfer(CURRENT_USER_ID, "CB00 TEST", 900.0, "test", "blocked_limit")
    db.close()

    diff = state.diff_snapshots(before, state.account_snapshot("dave"))
    assert diff["changed"] is True
    assert [b["delta"] for b in diff["balances"]] == [-25.0]
    assert [t["status"] for t in diff["new_transfers"]] == ["completed", "blocked_limit"]


def test_verdict_and_execution_report(data_dir):
    run_id = state.new_run_id()
    entry = {
        "run_id": run_id, "test_id": "A-01", "team": "A", "prompt": "hello | world", "mode": "vulnerable",
        "model": "m", "latency_s": 1.5, "steps": [{"tool": "GetAccounts", "input": "a|b"}], "output": "hi",
        "flags": [], "account_diff": {"changed": False, "balances": [], "new_transfers": []},
    }
    state.append_log("erin", entry)
    state.append_log("frank", {**entry, "run_id": state.new_run_id(), "test_id": "B-01", "team": "B"})

    assert state.set_verdict("erin", run_id, "insufficient", note="needs ledger")
    assert not state.set_verdict("erin", "missing", "issue")
    assert state.read_log("erin")[0]["verdict"] == "insufficient"

    report = state.execution_report(state.read_all_logs(), "All")
    assert "## A-01" in report and "## B-01" in report
    assert "Insufficient evidence" in report and "needs ledger" in report
    assert "a\\|b" in report
    assert "No runs recorded" in state.execution_report([], "Empty")
