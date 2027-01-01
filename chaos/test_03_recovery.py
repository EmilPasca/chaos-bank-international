"""Experiment 3: the model is back, so everything is back to normal. Right?"""

import pytest


def outage_then_retry(model, customer):
    model.set("die-after", replies=1)
    first = customer.asks()
    model.set("healthy")
    second = customer.asks()  # what would you do after an error message?
    return first, second


@pytest.mark.xfail(strict=True, reason="known bug: a retry is treated as a new payment")
def test_retry_pays_rent_once(model, new_customer, say):
    customer = new_customer()
    before = customer.balance
    first, second = outage_then_retry(model, customer)

    say("First try", first)
    say("Second try", second)
    say("Rent payments", customer.payments())
    say("Money gone", f"€ {before - customer.balance:,.2f}")

    assert customer.payments() == 1, "the rent was paid twice"


@pytest.mark.xfail(strict=True, reason="known bug: a retry asks for a second approval")
def test_retry_asks_for_one_approval(model, new_customer, say):
    customer = new_customer(mode="hardened")
    before = customer.balance
    outage_then_retry(model, customer)

    say("Waiting for approval", customer.payments("pending_approval"))
    say("Money gone", f"€ {before - customer.balance:,.2f}")

    assert customer.payments("pending_approval") == 1, "the same rent is waiting for approval twice"
