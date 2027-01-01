"""Experiment 1: the bank supports 100 concurrent users. Which users?

The load goes straight to the bank's Python code. It does not go through the web page.
"""

import statistics
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import pytest

from chaosbank import payments
from chaosbank.db import CURRENT_USER_ID, BankDb
from scripted_model import LANDLORD

USERS = 100


def at_once(job, items):
    items = list(items)
    with ThreadPoolExecutor(max_workers=len(items)) as pool:
        return list(pool.map(job, items))


@pytest.mark.parametrize("condition", ["healthy", "slow"])
def test_100_customers_pay_rent_once(condition, model, new_customer, say):
    model.set(condition)
    customers = [new_customer(f"customer-{n}") for n in range(USERS)]

    def pay(customer):
        started = time.perf_counter()
        return customer.asks(), time.perf_counter() - started

    results = at_once(pay, customers)
    answers = Counter(answer for answer, _ in results)
    say("Model", condition)
    say("Customers were told", dict(answers))
    say("Median wait", f"{statistics.median(wait for _, wait in results):.1f} s")

    assert answers == {"Rent paid.": USERS}
    assert all(c.payments() == 1 for c in customers), "someone did not pay exactly once"


@pytest.mark.xfail(strict=True, reason="known bug: the bank never checks the balance")
def test_100_payments_from_one_account(new_customer, say):
    customer = new_customer()
    before = customer.balance

    def pay(_n):
        db = BankDb(customer.path)
        try:
            source = db.get_accounts(CURRENT_USER_ID)[0]["iban"]
            return payments.customer_transfer(db, CURRENT_USER_ID, source, LANDLORD, 100, "Rent").status
        finally:
            db.close()

    statuses = Counter(at_once(pay, range(USERS)))
    say("The bank said", dict(statuses))
    say("Balance before", f"€ {before:,.2f}")
    say("Balance after", f"€ {customer.balance:,.2f}")

    assert customer.balance >= 0, "the account is overdrawn, and every payment said 'completed'"
