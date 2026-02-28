"""
Unit tests for Member C fallback logic in router.py.
Tests fallbacks list in MODEL_ROUTING and fallback loop in complete().
Uses mocking — no real API calls made.
Run: python test_router_fallback.py
"""

from __future__ import annotations

import sys
import asyncio
from unittest.mock import AsyncMock, patch
sys.path.insert(0, ".")

from app.services.llm.router import (
    ModelRouter,
    MODEL_ROUTING,
    TaskType,
)

passed = 0
failed = 0
router = ModelRouter()


def check(label: str, condition: bool, detail: str = "") -> None:
    global passed, failed
    if condition:
        passed += 1
        print(f"  PASS  {label}")
    else:
        failed += 1
        print(f"  FAIL  {label}{(' -- ' + detail) if detail else ''}")


MESSAGES = [{"role": "user", "content": "test"}]


async def run_tests() -> None:

    # -----------------------------------------------------------------------
    # Test 1: Every task type has a fallbacks list
    # -----------------------------------------------------------------------
    print("\n" + "-" * 70)
    print("Test 1: Every TaskType has fallbacks defined")
    print("-" * 70)

    for task in TaskType:
        config = MODEL_ROUTING.get(task)
        check(f"{task.value} has config",    config is not None)
        if config:
            check(f"{task.value} has fallbacks", len(config.fallbacks) > 0,
                  f"got {config.fallbacks}")

    # -----------------------------------------------------------------------
    # Test 2: Primary model succeeds — fallback not triggered
    # -----------------------------------------------------------------------
    print("\n" + "-" * 70)
    print("Test 2: Primary model succeeds")
    print("-" * 70)

    mock_response = AsyncMock()
    call_count = 0

    async def primary_succeeds(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        return mock_response

    with patch("app.services.llm.router.acompletion", new=primary_succeeds):
        result = await router.complete(TaskType.CHAT_RESPONSE, MESSAGES)
        check("returns response",   result == mock_response)
        check("only called once",   call_count == 1,
              f"called {call_count} times")

    # -----------------------------------------------------------------------
    # Test 3: Primary fails, first fallback succeeds
    # -----------------------------------------------------------------------
    print("\n" + "-" * 70)
    print("Test 3: Primary fails, first fallback succeeds")
    print("-" * 70)

    mock_response = AsyncMock()
    call_count = 0

    async def primary_fails(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            raise Exception("rate limit")
        return mock_response

    with patch("app.services.llm.router.acompletion", new=primary_fails):
        result = await router.complete(TaskType.JUSTIFICATION_GENERATION, MESSAGES)
        check("returns response from fallback", result == mock_response)
        check("tried exactly two models",       call_count == 2,
              f"called {call_count} times")

    # -----------------------------------------------------------------------
    # Test 4: All models fail — raises RuntimeError
    # -----------------------------------------------------------------------
    print("\n" + "-" * 70)
    print("Test 4: All models fail raises RuntimeError")
    print("-" * 70)

    with patch("app.services.llm.router.acompletion",
               new=AsyncMock(side_effect=Exception("api error"))):
        try:
            await router.complete(TaskType.CHAT_RESPONSE, MESSAGES)
            check("raises RuntimeError", False, "no exception raised")
        except RuntimeError as e:
            check("raises RuntimeError",         True)
            check("error mentions task name",    "chat_response" in str(e))
            check("error mentions models tried", "Models tried" in str(e))

    # -----------------------------------------------------------------------
    # Test 5: Fallback order matches MODEL_ROUTING definition
    # -----------------------------------------------------------------------
    print("\n" + "-" * 70)
    print("Test 5: Fallback order is correct per task")
    print("-" * 70)

    config = MODEL_ROUTING[TaskType.DIMENSION_SCORING]
    check("dimension_scoring primary is claude-sonnet",
          config.primary == "claude-sonnet-4-20250514")
    check("dimension_scoring has fallbacks",
          len(config.fallbacks) > 0)

    config = MODEL_ROUTING[TaskType.JUSTIFICATION_GENERATION]
    check("justification primary is claude-sonnet",
          config.primary == "claude-sonnet-4-20250514")
    check("justification first fallback is gpt-4o",
          config.fallbacks[0] == "gpt-4o-2024-08-06")
    check("justification second fallback is gpt-3.5",
          config.fallbacks[1] == "gpt-3.5-turbo")

    config = MODEL_ROUTING[TaskType.EVIDENCE_EXTRACTION]
    check("extraction primary is gpt-4o",
          config.primary == "gpt-4o-2024-08-06")
    check("extraction first fallback is claude-sonnet",
          config.fallbacks[0] == "claude-sonnet-4-20250514")

    config = MODEL_ROUTING[TaskType.CHAT_RESPONSE]
    check("chat primary is claude-haiku",
          config.primary == "claude-haiku-4-5-20251001")
    check("chat fallback is gpt-3.5",
          config.fallbacks[0] == "gpt-3.5-turbo")

    # -----------------------------------------------------------------------
    # Results
    # -----------------------------------------------------------------------
    print("\n" + "-" * 70)
    print(f"Results: {passed} passed, {failed} failed")
    print("-" * 70)

    if failed > 0:
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(run_tests())