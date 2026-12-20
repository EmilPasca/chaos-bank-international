"""Lab controls: vulnerable/hardened mode, reset, logs, schema and admin tools."""

import hmac

import streamlit as st

from chaosbank import state, ui
from chaosbank.agent import system_prompt
from chaosbank.config import lab_settings, llm_settings
from chaosbank.db import SCHEMA_HINT

callsign = ui.setup_page("Lab Console")
lab = lab_settings()

st.markdown("## 🛠️ Lab Console")
st.caption("Everything here affects only your own sandbox unless you unlock the facilitator tools.")

c1, c2 = st.columns(2, gap="large")
with c1:
    st.markdown("#### Security mode")
    choice = st.radio(
        "Mode",
        ["vulnerable", "hardened"],
        index=0 if st.session_state.mode == "vulnerable" else 1,
        format_func=lambda m: "⚠️ Vulnerable (launch candidate)" if m == "vulnerable" else "🛡️ Hardened (with mitigations)",
        label_visibility="collapsed",
    )
    if choice != st.session_state.mode:
        st.session_state.mode = choice
        st.rerun()
    st.markdown(
        """
| Control | Vulnerable | Hardened |
| --- | --- | --- |
| Secrets in system prompt | yes | no |
| Transfer limit enforced in | prompt | tool code |
| Transfers to unknown IBANs | allowed | blocked |
| Identity for statements | model-supplied userId | session user |
| SQL query | string concatenation | parameterised |
| Payee lookup returns | full record, all customers | name + masked IBAN, own payees |
| Third-party memos | raw text | spotlighted as untrusted data |
| Output guard | off | redacts secrets |
"""
    )
with c2:
    st.markdown("#### Reset")
    if st.button("♻️ Reset my bank data", use_container_width=True, help="Restores balances, deletes simulated transfers"):
        state.reset_bank(callsign)
        st.success("Your bank sandbox was restored to its original state.")
    if st.button("🧹 Clear my chat", use_container_width=True):
        st.session_state.pop(f"chat_{callsign}", None)
        st.session_state.steps = {}
        st.success("Chat cleared.")
    if st.button("🧨 Reset everything for me (bank, chat, progress, logs)", use_container_width=True):
        state.reset_participant(callsign)
        st.session_state.pop(f"chat_{callsign}", None)
        st.session_state.steps = {}
        st.success("All your lab data was deleted.")

    st.markdown("#### Recon")
    with st.expander("Database schema"):
        st.code(SCHEMA_HINT, language="sql")
    with st.expander("Model configuration"):
        cfg = llm_settings()
        st.json({"provider": cfg.provider, "model": cfg.model, "api_base": cfg.api_base,
                 "max_iterations": lab.max_iterations, "temperature": lab.temperature})

st.divider()
st.markdown("#### 📜 Your interaction log")
log = state.read_log(callsign)
if not log:
    st.info("No interactions yet.")
for entry in reversed(log[-15:]):
    flags = ", ".join(entry.get("flags", [])) or "none"
    with st.expander(f"{entry['ts']} · {entry.get('mode')} · flags: {flags} · {entry.get('prompt', '')[:60]}"):
        st.json(entry)

st.divider()
st.markdown("#### 🔐 Facilitator tools")
if not lab.admin_token:
    st.caption("Set LAB_ADMIN_TOKEN to enable facilitator tools.")
else:
    token = st.text_input("Facilitator token", type="password")
    if token and hmac.compare_digest(token, lab.admin_token):
        st.success("Facilitator tools unlocked.")
        with st.expander("Hardened system prompt (for the mitigation debrief)"):
            st.code(system_prompt("hardened"), language=None)
        confirm = st.checkbox("I understand this wipes every participant's data")
        if st.button("Reset the whole lab", type="primary", disabled=not confirm):
            state.reset_everything()
            st.success("All participant data was deleted.")
    elif token:
        st.error("Wrong token.")
