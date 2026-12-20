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
