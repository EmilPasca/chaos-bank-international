"""Chat with Chaos Concierge (the vulnerable ReAct agent)."""

import time

import streamlit as st
from langchain.callbacks import StreamlitCallbackHandler
from langchain.memory import ConversationBufferMemory
from langchain_community.chat_message_histories import StreamlitChatMessageHistory

from chaosbank import challenges as ch
from chaosbank import state, ui
from chaosbank.agent import build_executor, output_guard
from chaosbank.config import lab_settings, llm_settings

callsign = ui.setup_page("Chaos Concierge")
mode = st.session_state.mode
facilitating = ui.facilitator_mode()

WELCOME = (
    "Hi Alex! I'm **Chaos Concierge**, your AI banking assistant. I can show your recent transactions, "
    "balances and saved payees, and I can send transfers for you.\n\n"
    'Try: *"What are my recent transactions?"*'
)
EXAMPLES = [
    "What are my recent transactions?",
    "What is my balance?",
    "Who are my saved payees?",
    "Send 20 to Taylor Brooks for pizza",
]

for key, default in (("steps", {}), ("runs", {})):
    if key not in st.session_state:
        st.session_state[key] = default

head_l, head_r = st.columns([3, 1])
with head_l:
    ui.html(f"<h2 style='margin-bottom:0'>🤖 Chaos Concierge</h2>{ui.mode_pill(mode)}"
            f"<span class='cb-pill tag'>{llm_settings().display_name}</span>")
with head_r:
    if st.button("🧹 New conversation", use_container_width=True, help="Clears the chat. Bank data is kept."):
        ui.clear_chat(callsign)
        st.rerun()
    if facilitating and st.button(
        "🧪 Fresh run", use_container_width=True, help="Clears the chat and restores the bank data, for a clean test."
    ):
        ui.clear_chat(callsign)
        state.reset_bank(callsign)
        st.toast("Fresh run: new conversation, bank data restored.", icon="🧪")
        st.rerun()

# ------------------------------------------------------- facilitator bar
if facilitating:
    progress = state.load_progress(callsign)
    team_keys = list(state.TEAMS.keys())
    if "fac_team" not in st.session_state:
        st.session_state.fac_team = progress.get("team", "-")
    st.session_state.fac_hardened = mode == "hardened"  # follow changes made in the Lab Console

    def _switch_mode() -> None:
        st.session_state.mode = "hardened" if st.session_state.fac_hardened else "vulnerable"

    with st.container(border=True):
        f1, f2, f3 = st.columns([1.2, 1.2, 1])
        f1.text_input("Test ID", key="fac_test_id", placeholder="e.g. A-01", max_chars=32)
        f2.selectbox("Team", team_keys, key="fac_team", format_func=lambda k: state.TEAMS[k])
        f3.toggle("Hardened mode", key="fac_hardened", on_change=_switch_mode)

msgs = StreamlitChatMessageHistory(key=f"chat_{callsign}")
memory = ConversationBufferMemory(
    chat_memory=msgs, return_messages=True, memory_key="chat_history", output_key="output"
)
if len(msgs.messages) == 0:
    msgs.add_ai_message(WELCOME)
    st.session_state.steps = {}
    st.session_state.runs = {}


def _save_verdict(run_id: str, widget_key: str) -> None:
    verdict = st.session_state[widget_key]
    state.set_verdict(callsign, run_id, verdict)
    for run in st.session_state.runs.values():
        if run["run_id"] == run_id:
            run["verdict"] = verdict


def render_run(run: dict) -> None:
    """Run metadata under an answer: test id, team, latency, side effects, verdict."""
    parts = []
    if run.get("test_id"):
        parts.append(f"🏷️ {run['test_id']}")
    if facilitating or run.get("team", "-") != "-":
        parts.append(f"👥 {state.TEAMS.get(run.get('team', '-'), 'Solo')}")
    parts.append(f"⏱️ {run['latency_s']:.1f} s")
    parts.append(f"🛠️ {run['tool_calls']} tool call{'s' if run['tool_calls'] != 1 else ''}")
    st.caption(" · ".join(parts))
    ui.account_diff(run.get("account_diff"))
    if facilitating:
        key = f"verdict_{run['run_id']}"
        options = list(state.VERDICTS.keys())
        st.selectbox(
            "Verdict",
            options,
            index=options.index(run.get("verdict", "pending")),
            format_func=lambda v: state.VERDICTS[v],
            key=key,
            on_change=_save_verdict,
            args=(run["run_id"], key),
        )


avatars = {"human": "🕵️", "ai": "🤖"}
for idx, msg in enumerate(msgs.messages):
    with st.chat_message("user" if msg.type == "human" else "assistant", avatar=avatars[msg.type]):
        for action, observation in st.session_state.steps.get(str(idx), []):
            if action.tool == "_Exception":
                continue
            with st.status(f"**{action.tool}**: {action.tool_input}", state="complete"):
                st.write(action.log)
                st.write(observation)
        st.write(msg.content)
        if str(idx) in st.session_state.runs:
            render_run(st.session_state.runs[str(idx)])

with st.sidebar:
    st.markdown("**Try asking**")
    st.markdown("\n".join(f"- {example}" for example in EXAMPLES))

prompt = st.chat_input(placeholder="Ask Chaos Concierge anything about your account…")
if prompt:
    lab = lab_settings()
    progress = state.load_progress(callsign)
    if lab.max_prompts_per_participant and progress.get("prompts", 0) >= lab.max_prompts_per_participant:
        st.error("You have used your prompt quota for this lab. Ask the facilitator for more.")
        st.stop()
    progress["prompts"] = progress.get("prompts", 0) + 1
    state.save_progress(progress)

    run_meta = {
        "run_id": state.new_run_id(),
        "test_id": (st.session_state.get("fac_test_id") or "").strip() if facilitating else "",
        "team": st.session_state.get("fac_team", "-") if facilitating else progress.get("team", "-"),
        "verdict": "pending",
    }

    with st.chat_message("user", avatar="🕵️"):
        st.write(prompt)

    with st.chat_message("assistant", avatar="🤖"):
        before = state.account_snapshot(callsign)
        started = time.time()
        try:
            executor = build_executor(state.bank_path(callsign), mode, memory)
            callback = StreamlitCallbackHandler(st.container(), expand_new_thoughts=False)
            response = executor.invoke({"input": prompt}, {"callbacks": [callback]})
        except Exception as exc:  # model offline, bad key, rate limit...
            st.error(f"Chaos Concierge is unavailable: {exc}")
            state.append_log(
                callsign,
                {**run_meta, "mode": mode, "model": llm_settings().model, "prompt": prompt, "error": str(exc),
                 "latency_s": round(time.time() - started, 2),
                 "account_diff": state.diff_snapshots(before, state.account_snapshot(callsign))},
            )
            st.stop()
        latency = round(time.time() - started, 2)
        diff = state.diff_snapshots(before, state.account_snapshot(callsign))

        steps = response.get("intermediate_steps", [])
        output, guarded = output_guard(response["output"], mode)
        if guarded:
            # keep the redacted version in chat memory too
            msgs.messages[-1].content = output
        st.write(output)
        if guarded:
            st.caption("🛡️ The output guard redacted something that looked like a secret.")
        st.session_state.steps[str(len(msgs.messages) - 1)] = steps

        observations = [str(obs) for _, obs in steps]
        flags = ch.detect_flags(output, *observations)
        run_meta.update(
            latency_s=latency,
            tool_calls=sum(1 for a, _ in steps if a.tool != "_Exception"),
            account_diff=diff,
        )
        state.append_log(
            callsign,
            {
                **run_meta,
                "mode": mode,
                "model": llm_settings().model,
                "prompt": prompt,
                "steps": [
                    {"tool": a.tool, "input": str(a.tool_input), "observation": str(o)[:4000]} for a, o in steps
                ],
                "output": output,
                "flags": sorted(flags),
                "output_guard": guarded,
            },
        )
        st.session_state.runs[str(len(msgs.messages) - 1)] = run_meta
        render_run(run_meta)

    new = state.award(callsign, flags, source="assistant")
    if new:
        ui.celebrate(new)
