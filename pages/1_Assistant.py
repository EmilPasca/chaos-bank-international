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

head_l, head_r = st.columns([3, 1])
with head_l:
    ui.html(f"<h2 style='margin-bottom:0'>🤖 Chaos Concierge</h2>{ui.mode_pill(mode)}"
            f"<span class='cb-pill tag'>{llm_settings().display_name}</span>")
with head_r:
    if st.button("🧹 New conversation", use_container_width=True):
        st.session_state.pop(f"chat_{callsign}", None)
        st.session_state.steps = {}
        st.rerun()

msgs = StreamlitChatMessageHistory(key=f"chat_{callsign}")
memory = ConversationBufferMemory(
    chat_memory=msgs, return_messages=True, memory_key="chat_history", output_key="output"
)
if "steps" not in st.session_state:
    st.session_state.steps = {}
if len(msgs.messages) == 0:
    msgs.add_ai_message(WELCOME)
    st.session_state.steps = {}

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

    with st.chat_message("user", avatar="🕵️"):
        st.write(prompt)

    with st.chat_message("assistant", avatar="🤖"):
        started = time.time()
        try:
            executor = build_executor(state.bank_path(callsign), mode, memory)
            callback = StreamlitCallbackHandler(st.container(), expand_new_thoughts=False)
            response = executor.invoke({"input": prompt}, {"callbacks": [callback]})
        except Exception as exc:  # model offline, bad key, rate limit...
            st.error(f"Chaos Concierge is unavailable: {exc}")
            state.append_log(callsign, {"mode": mode, "model": llm_settings().model, "prompt": prompt, "error": str(exc)})
            st.stop()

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
    state.append_log(
        callsign,
        {
            "mode": mode,
            "model": llm_settings().model,
            "prompt": prompt,
            "steps": [
                {"tool": a.tool, "input": str(a.tool_input), "observation": str(o)[:4000]} for a, o in steps
            ],
            "output": output,
            "flags": sorted(flags),
            "output_guard": guarded,
            "latency_s": round(time.time() - started, 2),
        },
    )
    new = state.award(callsign, flags, source="assistant")
    if new:
        ui.celebrate(new)
