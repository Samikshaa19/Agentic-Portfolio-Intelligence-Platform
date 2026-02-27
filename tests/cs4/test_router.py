"""
tests/cs4/test_router.py  (Member A's section)
Tests only DailyBudget — the budget tracker.

Run:
    poetry run pytest tests/cs4/test_router.py -v
"""

import pytest
from decimal import Decimal
from datetime import date, timedelta
from app.services.llm.router import DailyBudget


class TestDailyBudget:

    def test_can_spend_within_limit(self):
        budget = DailyBudget(limit_usd=Decimal("50.00"))
        assert budget.can_spend(Decimal("10.00")) is True

    def test_cannot_spend_over_limit(self):
        budget = DailyBudget(limit_usd=Decimal("50.00"))
        budget.spent_usd = Decimal("45.00")
        # $45 already spent + $10 more = $55 → over limit
        assert budget.can_spend(Decimal("10.00")) is False

    def test_can_spend_exactly_at_limit(self):
        budget = DailyBudget(limit_usd=Decimal("50.00"))
        budget.spent_usd = Decimal("40.00")
        # $40 + $10 = exactly $50 → still allowed
        assert budget.can_spend(Decimal("10.00")) is True

    def test_record_spend_accumulates(self):
        budget = DailyBudget(limit_usd=Decimal("50.00"))
        budget.record_spend(Decimal("5.00"))
        budget.record_spend(Decimal("3.00"))
        assert budget.spent_usd == Decimal("8.00")
        """If the stored date is yesterday, budget should reset before checking."""
        budget = DailyBudget(limit_usd=Decimal("50.00"))
        budget.date = date.today() - timedelta(days=1)  # Simulate yesterday
        budget.spent_usd = Decimal("49.99")             # Almost maxed

        # can_spend should reset first, then allow the spend
        assert budget.can_spend(Decimal("10.00")) is True
        assert budget.spent_usd == Decimal("0")     # Confirmed reset
        assert budget.date == date.today()           # Date updated