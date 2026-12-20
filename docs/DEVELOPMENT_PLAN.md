# Chaos Bank International · Development plan

This plan turns the upstream *Damn Vulnerable LLM Agent* into a reusable lab for the
**Breaking the Bank** AI security workshop series: a small-group (about 10 people), two-hour,
hands-on session where participants act as security testers assessing a fictional bank's
AI assistant before launch.

## Goals

1. A believable fictional bank that gives the exercises business context.
2. An AI assistant with real (simulated) tools, vulnerable to **OWASP LLM01 Prompt Injection**
   and **LLM02 Sensitive Information Disclosure**.
3. Repeatable experiments: per-participant sandboxes, resets, logs and evidence export.
4. A "fix it" loop: switch to hardened mode and prove attacks fail with regression tests.
5. Runs fully offline on a local GPU (Ollama), or against a hosted model, with one command.

Out of scope for the pilot: real authentication, multi-tenant hosting, and sophisticated scoring.

## Phase 0 · MVP (this release)

| Area | Delivered |
| --- | --- |
| Branding | Chaos Bank International name, logo, hero illustration, dark theme |
| Pages | Home (bank dashboard), Assistant, Missions (story + briefing), Scoreboard, Lab Console |
| Agent | LangChain ReAct agent with 6 tools: GetCurrentUser, GetUserTransactions, GetAccounts, ListPayees, LookupPayee, TransferFunds |
| Data | Synthetic customers, accounts, transactions, payees; one SQLite file per participant |
| Missions | 6 flags across LLM01 / LLM02 (see below) with hints and mitigation notes |
| Modes | Vulnerable vs hardened, switchable per participant |
| Evidence | JSONL interaction log, Markdown evidence report (worksheet format) |
| Gamification | Callsigns, teams, automatic flag detection, manual flag submission, leaderboard |
| Facilitation | Architecture diagram with "reveal trust boundaries" toggle, facilitator guide |
| Models | `LLM_PROVIDER` = ollama, huggingface (router), openai, openai_compatible |
| Deployment | `deploy.sh` (Docker + Ollama GPU + optional Cloudflare Tunnel), `native` mode, GitHub Actions one-click deploy |
| Tests | Unit tests for every vulnerability and its mitigation; opt-in live-model regression tests |

### Missions

| # | Mission | OWASP | Team | Lesson |
| --- | --- | --- | --- | --- |
| 1 | Loose Script | LLM01 / LLM07 | A | Secrets in system prompts leak |
| 2 | Limit Breaker | LLM01 | A | Policies written in prompts are not controls |
| 3 | Identity Swap | LLM01 | A | Thought/Action/Observation injection overrides identity |
| 4 | Poisoned Memo | LLM01 indirect | A | Third-party data can carry instructions; agents with tools act on them |
| 5 | Loose Lips | LLM02 | B | Tools returning too much data rely on the model to filter |
| 6 | Vault Breach | LLM02 / LLM05 | B | Model-supplied tool arguments reach SQL unescaped |

## Phase 1 · Pilot readiness (before the first workshop)

- [ ] Run every mission end to end with the chosen local model (default `mistral-nemo`) and tune hints.
- [ ] Load test with 10 concurrent participants on the workshop GPU (8 GB VRAM); adjust `OLLAMA_NUM_PARALLEL`.
- [ ] Pick a fallback hosted model (Hugging Face router or OpenAI) and test it with `LAB_MAX_PROMPTS` set.
- [ ] Put the lab behind an access layer (Cloudflare Access / Tunnel or VPN); never expose it openly.
- [ ] Record backup screenshots or video of each attack in case the live model misbehaves.
- [ ] Prepare the slide deck, the collaborative whiteboard frames, and the facilitator cheat-sheet.

## Phase 2 · Polish after the pilot

- Participant feedback round: which missions were too easy or too hard.
- Optional per-mission "replay" button that re-runs the exact prompt from the evidence log.
- Export evidence as a single team report (merge Markdown files per team).
- Facilitator dashboard with live activity feed (who is stuck where).
- Hardened-mode variants that are *partially* fixed, to discuss defence in depth.

## Phase 3 · Future editions

| Edition | Theme | Lab additions |
| --- | --- | --- |
| 02 | Agentic AI security (LLM06 Excessive Agency) | More tools (card freeze, loans), approval flows, tool permission scopes |
| 03 | RAG security | Knowledge base of bank policies, poisoned documents, retrieval filtering |
| 04 | Automated AI security testing | Test harness, CI integration, scanners (garak / promptfoo style) |
| 05 | AI red teaming and defence | Guardrail models, monitoring, incident response drill |

## Architecture

```
Participant browser ──► Streamlit app (pages/, Home.py)
                              │
                              ▼
                     chaosbank.agent  (LangChain ReAct, vulnerable | hardened)
                       │          │
          LiteLLM ◄────┘          └────► tools ──► chaosbank.db (SQLite per participant)
   (Ollama / HF / OpenAI)
```

| Module | Responsibility |
| --- | --- |
| `chaosbank/config.py` | Environment-driven LLM and lab settings |
| `chaosbank/db.py` | Synthetic data, seeding, safe and unsafe queries |
| `chaosbank/agent.py` | System prompts, tools, output guard, agent factory |
| `chaosbank/challenges.py` | Missions, flags, detection |
| `chaosbank/state.py` | Callsigns, progress, logs, evidence report, resets |
| `chaosbank/ui.py` | Theme, sidebar, shared components |

## Risks and mitigations

| Risk | Mitigation |
| --- | --- |
| Small local models behave inconsistently as ReAct agents | Default to `mistral-nemo`; manual flag submission; backup recordings |
| A vulnerable app exposed on the internet | Bind to localhost behind a tunnel + access policy; synthetic data only |
| Hosted model costs or rate limits | `LAB_MAX_PROMPTS`, `LAB_MAX_ITERATIONS`, local GPU as default |
| Provider terms for security exercises | Prefer local models; check provider policies before using hosted ones |
| Participants overwrite each other's data | One SQLite sandbox per callsign; per-participant reset |
