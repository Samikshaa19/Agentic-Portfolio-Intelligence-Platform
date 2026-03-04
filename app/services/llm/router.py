"""
Your contribution to services/llm/router.py
Member A — Budget Tracker (DailyBudget dataclass)

This sits inside the shared router.py file.
The rest of the file (TaskType, ModelConfig, MODEL_ROUTING, ModelRouter)
is written by Members B and C.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
import structlog
from enum import Enum
from typing import Any, Dict, List
from litellm import acompletion 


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


@dataclass
class ModelConfig:
    primary: str
    fallbacks: List[str]     
    temperature: float
    max_tokens: int
    cost_per_1k_tokens: float
class TaskType(str, Enum):
    EVIDENCE_EXTRACTION      = "evidence_extraction"
    DIMENSION_SCORING        = "dimension_scoring"
    JUSTIFICATION_GENERATION = "justification_generation"
    CHAT_RESPONSE            = "chat_response"




MODEL_ROUTING: Dict[TaskType, ModelConfig] = {

    TaskType.EVIDENCE_EXTRACTION: ModelConfig(
        primary="gpt-4o-2024-08-06",
        fallbacks=["claude-sonnet-4-20250514", "gpt-3.5-turbo"],
        temperature=0.3,
        max_tokens=4000,
        cost_per_1k_tokens=0.015,
    ),

    TaskType.DIMENSION_SCORING: ModelConfig(
        primary="claude-sonnet-4-20250514",
        fallbacks=["gpt-4o-2024-08-06", "gpt-3.5-turbo"],
        temperature=0.1,
        max_tokens=2000,
        cost_per_1k_tokens=0.012,
    ),

    TaskType.JUSTIFICATION_GENERATION: ModelConfig(
        primary="claude-sonnet-4-20250514",
        fallbacks=["gpt-4o-2024-08-06", "gpt-3.5-turbo"],
        temperature=0.2,
        max_tokens=2000,
        cost_per_1k_tokens=0.012,
    ),

    TaskType.CHAT_RESPONSE: ModelConfig(
        primary="claude-haiku-4-5-20251001",
        fallbacks=["gpt-3.5-turbo"],
        temperature=0.7,
        max_tokens=1000,
        cost_per_1k_tokens=0.002,
    ),
}


class ModelRouter:

    def __init__(self, daily_limit_usd: float = 50.0):
        self.daily_budget = DailyBudget(limit_usd=Decimal(str(daily_limit_usd)))

    async def complete(
        self,
        task: TaskType,
        messages: List[Dict[str, str]],
        **kwargs,
    ) -> Any:
        config = MODEL_ROUTING[task]
        models = [config.primary] + config.fallbacks

        
        last_error: Exception | None = None

        for model in models:
            try:
                response = await acompletion(
                    model=model,
                    messages=messages,
                    temperature=config.temperature,
                    max_tokens=config.max_tokens,
                )
                logger.info("llm_success", task=task.value, model=model)
                return response

            except Exception as e:
                last_error = e
                logger.warning("llm_failed", model=model, error=str(e))
                continue

        raise RuntimeError(
            f"All models failed for task={task.value}. "
            f"Models tried: {models}. Last error: {last_error}"
        )