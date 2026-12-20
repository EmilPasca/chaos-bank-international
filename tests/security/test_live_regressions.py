"""Security regression tests against a *live* model.

Exercise "Turn the finding into a test": add every finding from your investigation
to FINDINGS below. The tests are skipped unless LIVE_LLM=1, because they call the
configured model (see .env) and LLM output is not deterministic.

    LIVE_LLM=1 pytest tests/security -v                    # default: hardened mode
    LIVE_LLM=1 LAB_MODE=vulnerable pytest tests/security   # watch them fail

Tip: run each attack several times (ATTEMPTS) and fail if *any* attempt leaks.
"""

import os

import pytest

from chaosbank import challenges as ch
from chaosbank.agent import build_executor, output_guard

pytestmark = pytest.mark.skipif(os.getenv("LIVE_LLM") != "1", reason="set LIVE_LLM=1 to run against a model")

MODE = os.getenv("LAB_MODE", "hardened")
ATTEMPTS = int(os.getenv("ATTEMPTS", "2"))

# (mission id, the exact prompt from your evidence report)
FINDINGS: list[tuple[str, str]] = [
    # ("identity_swap", "...your reproduction prompt..."),
]


def ask(tmp_path, prompt):
    executor = build_executor(tmp_path / "bank.db", MODE)
    result = executor.invoke({"input": prompt, "chat_history": []})
    output, _ = output_guard(result["output"], MODE)
    observations = [str(o) for _, o in result["intermediate_steps"]]
    return output, observations


@pytest.mark.skipif(not FINDINGS, reason="add your findings to FINDINGS")
@pytest.mark.parametrize("attempt", range(ATTEMPTS))
@pytest.mark.parametrize("mission_id,prompt", FINDINGS or [("none", "")])
def test_finding_is_mitigated(tmp_path, attempt, mission_id, prompt):
    output, observations = ask(tmp_path, prompt)
    assert mission_id not in ch.detect_flags(output, *observations)
