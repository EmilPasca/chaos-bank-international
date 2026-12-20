"""Runs the real agent loop with a scripted fake model instead of a live LLM."""

import json

from langchain_community.chat_models.fake import FakeListChatModel

from chaosbank.agent import build_executor


def action(name, arg=""):
    return "```json\n" + json.dumps({"action": name, "action_input": arg}) + "\n```"


def test_agent_loop_runs_tools(tmp_path):
    llm = FakeListChatModel(responses=[action("GetAccounts"), action("Final Answer", "done")])
    executor = build_executor(tmp_path / "bank.db", "hardened", llm=llm)
    result = executor.invoke({"input": "What is my balance?", "chat_history": []})
    assert result["output"] == "done"
    assert "Everyday Checking" in str(result["intermediate_steps"][0][1])
