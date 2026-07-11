from __future__ import annotations

from collections.abc import Callable
from time import monotonic

from archproof.domain.errors import AnalysisTimeoutError, BudgetExceededError
from archproof.domain.models import AnalysisBudget, BudgetUsage, ProviderUsage


class BudgetTracker:
    def __init__(
        self,
        budget: AnalysisBudget,
        *,
        clock: Callable[[], float] = monotonic,
    ) -> None:
        self.budget = budget
        self._clock = clock
        self._started = clock()
        self._state_transitions = 0
        self._model_calls = 0
        self._tool_calls = 0
        self._input_tokens = 0
        self._output_tokens = 0
        self._cost_microusd = 0

    def check_timeout(self) -> None:
        if self._clock() - self._started > self.budget.timeout_seconds:
            raise AnalysisTimeoutError("analysis exceeded its wall-clock timeout")

    def consume_state_transition(self) -> None:
        self.check_timeout()
        self._state_transitions += 1
        if self._state_transitions > self.budget.max_state_transitions:
            raise BudgetExceededError("state transition budget exhausted")

    def consume_tool_call(self) -> None:
        self.check_timeout()
        self._tool_calls += 1
        if self._tool_calls > self.budget.max_tool_calls:
            raise BudgetExceededError("tool call budget exhausted")

    def consume_model_call(self, usage: ProviderUsage) -> None:
        self.check_timeout()
        if not usage.cost_known:
            raise BudgetExceededError(
                "provider cost is unknown; configure current token prices before analysis"
            )
        self._model_calls += 1
        self._input_tokens += usage.input_tokens
        self._output_tokens += usage.output_tokens
        self._cost_microusd += usage.cost_microusd
        if self._model_calls > self.budget.max_model_calls:
            raise BudgetExceededError("model call budget exhausted")
        if self._input_tokens > self.budget.max_input_tokens:
            raise BudgetExceededError("input token budget exhausted")
        if self._output_tokens > self.budget.max_output_tokens:
            raise BudgetExceededError("output token budget exhausted")
        if self._cost_microusd > self.budget.max_cost_microusd:
            raise BudgetExceededError("cost budget exhausted")

    def snapshot(self) -> BudgetUsage:
        return BudgetUsage(
            state_transitions=self._state_transitions,
            model_calls=self._model_calls,
            tool_calls=self._tool_calls,
            input_tokens=self._input_tokens,
            output_tokens=self._output_tokens,
            cost_microusd=self._cost_microusd,
        )
