"""
Integration test for ModelRouter fallback with REAL API calls.
Requires API keys in environment.

Run with:
    export OPENAI_API_KEY=sk-...
    export ANTHROPIC_API_KEY=sk-ant-...
    poetry run pytest test_router_fallback_integration.py -v -s
"""

import pytest
import os
from app.services.llm.router import ModelRouter, TaskType, MODEL_ROUTING


# Skip all tests if API keys not present
pytestmark = pytest.mark.skipif(
    not os.getenv("OPENAI_API_KEY") or not os.getenv("ANTHROPIC_API_KEY"),
    reason="API keys not set - this is an integration test"
)


class TestModelRouterRealFallback:
    """Test actual fallback behavior with real API calls."""

    @pytest.mark.asyncio
    @pytest.mark.integration  # Mark as integration test
    async def test_fallback_with_invalid_primary_model(self):
        """
        Force fallback by using an invalid primary model name.
        The router should fail on primary and succeed on fallback.
        """
        router = ModelRouter(daily_limit_usd=10.0)
        
        # Temporarily replace primary with invalid model
        original_config = MODEL_ROUTING[TaskType.CHAT_RESPONSE]
        
        # Create invalid config that will force fallback
        from app.services.llm.router import ModelConfig
        MODEL_ROUTING[TaskType.CHAT_RESPONSE] = ModelConfig(
            primary="invalid-model-that-does-not-exist",
            fallbacks=["gpt-3.5-turbo"],  # Valid fallback
            temperature=0.7,
            max_tokens=100,
            cost_per_1k_tokens=0.002,
        )
        
        try:
            result = await router.complete(
                task=TaskType.CHAT_RESPONSE,
                messages=[{"role": "user", "content": "Say 'hello'"}]
            )
            
            # Should succeed via fallback
            assert result is not None
            assert "choices" in result
            print(f"✅ Fallback succeeded: {result['choices'][0]['message']['content']}")
            
        finally:
            # Restore original config
            MODEL_ROUTING[TaskType.CHAT_RESPONSE] = original_config

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_actual_api_call_with_real_models(self):
        """
        Test with real models to ensure the router works end-to-end.
        This verifies your API keys are working.
        """
        router = ModelRouter(daily_limit_usd=10.0)
        
        result = await router.complete(
            task=TaskType.CHAT_RESPONSE,
            messages=[{"role": "user", "content": "Say 'test successful' and nothing else"}]
        )
        
        assert result is not None
        content = result["choices"][0]["message"]["content"]
        print(f"✅ Real API response: {content}")
        assert len(content) > 0

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_budget_enforcement_with_real_calls(self):
        """
        Test that budget actually prevents calls.
        Uses real API but should stop before making expensive calls.
        """
        router = ModelRouter(daily_limit_usd=0.001)  # Extremely low budget
        router.daily_budget.spent_usd = router.daily_budget.limit_usd  # Max out budget
        
        # This should fail due to budget, not make any API calls
        with pytest.raises(Exception):
            await router.complete(
                task=TaskType.CHAT_RESPONSE,
                messages=[{"role": "user", "content": "test"}]
            )
        
        print("✅ Budget enforcement working - no API calls made")

    @pytest.mark.asyncio
    @pytest.mark.integration
    @pytest.mark.slow  # Mark as slow test
    async def test_all_task_types_work(self):
        """
        Smoke test: verify each task type can make a real call.
        This is expensive so only run when specifically testing.
        """
        router = ModelRouter(daily_limit_usd=50.0)
        
        test_cases = {
            TaskType.CHAT_RESPONSE: "Say hello",
            TaskType.EVIDENCE_EXTRACTION: "Extract key points from: AI is transforming industries",
            TaskType.DIMENSION_SCORING: "Rate this company's AI readiness: They use ML models",
        }
        
        for task_type, prompt in test_cases.items():
            result = await router.complete(
                task=task_type,
                messages=[{"role": "user", "content": prompt}]
            )
            
            assert result is not None
            print(f"✅ {task_type.value} succeeded")


# ============================================================================
# Manual test script - run this directly to test fallback interactively
# ============================================================================

async def manual_fallback_test():
    """
    Run this manually to see fallback in action with print statements.
    
    Usage:
        python test_router_fallback_integration.py
    """
    print("=" * 60)
    print("MANUAL FALLBACK TEST")
    print("=" * 60)
    
    from app.services.llm.router import ModelConfig
    
    router = ModelRouter(daily_limit_usd=10.0)
    
    # Force fallback scenario
    print("\n1. Testing with INVALID primary (should fallback)...")
    MODEL_ROUTING[TaskType.CHAT_RESPONSE] = ModelConfig(
        primary="gpt-99-nonexistent",  # Invalid
        fallbacks=["gpt-3.5-turbo", "claude-haiku-4-5-20251001"],
        temperature=0.7,
        max_tokens=50,
        cost_per_1k_tokens=0.002,
    )
    
    try:
        result = await router.complete(
            task=TaskType.CHAT_RESPONSE,
            messages=[{"role": "user", "content": "Say 'fallback worked'"}]
        )
        print(f"✅ SUCCESS via fallback!")
        print(f"Response: {result['choices'][0]['message']['content']}")
    except Exception as e:
        print(f"❌ FAILED: {e}")
    
    print("\n2. Testing with VALID primary (should NOT fallback)...")
    MODEL_ROUTING[TaskType.CHAT_RESPONSE] = ModelConfig(
        primary="gpt-3.5-turbo",  # Valid
        fallbacks=["claude-haiku-4-5-20251001"],
        temperature=0.7,
        max_tokens=50,
        cost_per_1k_tokens=0.002,
    )
    
    try:
        result = await router.complete(
            task=TaskType.CHAT_RESPONSE,
            messages=[{"role": "user", "content": "Say 'primary worked'"}]
        )
        print(f"✅ SUCCESS via primary!")
        print(f"Response: {result['choices'][0]['message']['content']}")
    except Exception as e:
        print(f"❌ FAILED: {e}")
    
    print("\n" + "=" * 60)
    print(f"Budget spent: ${router.daily_budget.spent_usd}")
    print("=" * 60)


if __name__ == "__main__":
    import asyncio
    asyncio.run(manual_fallback_test())