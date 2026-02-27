"""
Your contribution to services/llm/router.py
Member A — Budget Tracker (DailyBudget dataclass)

This sits inside the shared router.py file.
The rest of the file (TaskType, ModelConfig, MODEL_ROUTING, ModelRouter)
is written by Members B and C.
"""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
import structlog

logger = structlog.get_logger()


@dataclass
class DailyBudget:
    date: date        = field(default_factory=date.today)  # Tracks which day we're on
    spent_usd: Decimal = Decimal("0")                       # How much spent so far today
    limit_usd: Decimal = Decimal("50.00")                   # Daily cap (default $50)

    def can_spend(self, amount: Decimal) -> bool:
        """
        Returns True if we're allowed to make a call that costs `amount` USD.

        Two things happen here:
          1. Midnight reset — if today's date is different from self.date,
             we reset the counter (new day = fresh $50 budget).
          2. Guard check — return True only if (spent + amount) <= limit.
        """
        # Midnight reset: new day → wipe the counter
        if self.date != date.today():
            self.date = date.today()
            self.spent_usd = Decimal("0")
            logger.info("budget_reset", new_date=str(self.date))

        return self.spent_usd + amount <= self.limit_usd

    def record_spend(self, amount: Decimal) -> None:
        """Called after a successful LLM call to add the cost to today's total."""
        self.spent_usd += amount