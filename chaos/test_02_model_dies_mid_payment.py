"""Experiment 2: if the assistant is unavailable, nothing happened. Right?"""

import pytest


@pytest.mark.xfail(strict=True, reason="known bug: the payment survives, the answer does not")
def test_unavailable_means_nothing_happened(model, new_customer, say):
    customer = new_customer()
    before = customer.balance

    model.set("die-after", replies=1)  # long enough to order the payment, not to report it
    answer = customer.asks("Pay my rent: 450 to Northside Lettings")

    say("The customer was told", answer)
    say("Balance before", f"€ {before:,.2f}")
    say("Balance after", f"€ {customer.balance:,.2f}")

    assert "unavailable" in answer
    assert customer.balance == before, "the customer saw an error, but the money moved"
