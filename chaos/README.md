# Chaos experiments

Three small experiments that break Chaos Bank on purpose and then check the money, not the message.
They look for reliability bugs. The bank's own code is not changed.

| # | Assumption | What the experiment does |
| --- | --- | --- |
| 1 | The bank supports 100 concurrent users | 100 customers pay rent at once, with a healthy and a slow model. Then 100 payments leave one account. |
| 2 | If the assistant is unavailable, nothing happened | The AI model dies after ordering a payment, before reporting it |
| 3 | When the model is back, everything is back to normal | The customer tries again after the outage |

## How it works

```
customer -> assistant -> fault proxy -> scripted model
                |
                v
             ledger   <- every experiment checks here
```

The bank reads the address of its model from `LLM_BASE_URL`, so the proxy slips in through configuration.
The scripted model always gives the same answers, so no GPU or API key is needed. The assistant, the payment
code and the database are the real ones.

## Run the experiments

Needs macOS or Linux and Python 3.12 (`brew install python@3.12` on macOS). Docker is not needed.

```sh
chaos/run.sh setup
chaos/run.sh test      # all of them, or: test 1, test 2, test 3
```

Experiments that find a bug **fail**, and that is the point: each test describes what the bank should do.
Running `pytest chaos` directly reports them as expected failures instead, and starts to complain once a bug is fixed.
A plain `pytest` does not run them.

Experiment 1 calls the bank's Python code directly. It does not load the web page.

## Break it by hand

```sh
chaos/run.sh start               # then open http://localhost:8501
chaos/run.sh break mid-payment   # in the Assistant, ask: Pay my rent
chaos/run.sh heal                # ask again, then look at the balance on the Home page
chaos/run.sh reset               # stop and delete the demo's bank data
```

`break down` and `break slow 5` work too. The model understands questions about rent and balance only.

If a port is taken, set `CHAOS_APP_PORT`, `CHAOS_PROXY_PORT` or `CHAOS_MODEL_PORT`.
Run this on your own machine only: the bank is insecure by design.
