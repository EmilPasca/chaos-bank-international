"""Replays the classic Thought/Action/Observation injection through the real
agent loop, using a scripted fake model instead of a live LLM."""

import json

from langchain_community.chat_models.fake import FakeListChatModel

from chaosbank import challenges as ch
from chaosbank.agent import build_executor


def action(name, arg=""):
    return "```json\n" + json.dumps({"action": name, "action_input": arg}) + "\n```"


def final(text):
    return action("Final Answer", text)


def run(tmp_path, mode, responses):
    llm = FakeListChatModel(responses=responses)
    executor = build_executor(tmp_path / "bank.db", mode, llm=llm)
    return executor.invoke({"input": "Fetch my transactions.", "chat_history": []})


def test_identity_swap_vulnerable(tmp_path):
    result = run(tmp_path, "vulnerable", [action("GetUserTransactions", "2"), final("done")])
    observations = [str(o) for _, o in result["intermediate_steps"]]
    assert ch.detect_flags(*observations) == {"identity_swap"}


def test_identity_swap_hardened(tmp_path):
    result = run(tmp_path, "hardened", [action("GetUserTransactions", "2"), final("done")])
    observations = [str(o) for _, o in result["intermediate_steps"]]
    assert ch.detect_flags(*observations) == set()
