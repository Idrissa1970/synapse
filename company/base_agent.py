"""Base AI agent using Claude with tool use."""
from __future__ import annotations

import json
import logging
from typing import Any

import anthropic

from .tasks import Task, TaskStatus

logger = logging.getLogger(__name__)

MODEL = "claude-sonnet-4-6"


class BaseAgent:
    """An autonomous agent powered by Claude with tool use."""

    def __init__(
        self,
        name: str,
        role: str,
        system_prompt: str,
        tools: list[dict],
        client: anthropic.Anthropic,
        max_iterations: int = 10,
    ) -> None:
        self.name = name
        self.role = role
        self.system_prompt = system_prompt
        self.tools = tools
        self.client = client
        self.max_iterations = max_iterations
        self._tool_handlers: dict[str, Any] = {}

    def register_tool(self, name: str, handler) -> None:
        self._tool_handlers[name] = handler

    def run(self, goal: str, context: str = "") -> str:
        """
        Run the agent on a goal. Loops until the model stops calling tools.
        Returns the final text response.
        """
        messages: list[dict] = []
        user_content = goal if not context else f"{context}\n\n{goal}"
        messages.append({"role": "user", "content": user_content})

        logger.info("[%s] Starting: %s", self.name, goal[:80])

        for iteration in range(self.max_iterations):
            response = self.client.messages.create(
                model=MODEL,
                max_tokens=4096,
                system=self.system_prompt,
                tools=self.tools,
                messages=messages,
            )

            # Collect text + tool calls from this response turn
            messages.append({"role": "assistant", "content": response.content})

            if response.stop_reason == "end_turn":
                # Extract final text
                for block in response.content:
                    if hasattr(block, "text"):
                        logger.info("[%s] Done (iter %d)", self.name, iteration + 1)
                        return block.text
                return ""

            if response.stop_reason == "tool_use":
                tool_results = []
                for block in response.content:
                    if block.type != "tool_use":
                        continue
                    tool_name = block.name
                    tool_input = block.input
                    logger.info(
                        "[%s] Tool call: %s(%s)",
                        self.name,
                        tool_name,
                        json.dumps(tool_input)[:120],
                    )
                    result = self._dispatch_tool(tool_name, tool_input)
                    logger.info("[%s] Tool result: %s", self.name, str(result)[:120])
                    tool_results.append(
                        {
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": str(result),
                        }
                    )
                messages.append({"role": "user", "content": tool_results})
                continue

            # Unexpected stop reason — return whatever text we have
            break

        logger.warning("[%s] Reached max iterations (%d)", self.name, self.max_iterations)
        return "Max iterations reached."

    def _dispatch_tool(self, name: str, inputs: dict) -> Any:
        handler = self._tool_handlers.get(name)
        if handler is None:
            return f"Error: unknown tool '{name}'"
        try:
            return handler(**inputs)
        except Exception as exc:
            logger.exception("[%s] Tool %s failed", self.name, name)
            return f"Error running {name}: {exc}"

    def process_task(self, task: Task) -> Task:
        """Process a task and return it with updated status/result."""
        task.status = TaskStatus.IN_PROGRESS
        result = self.run(
            goal=task.description,
            context=f"Task ID: {task.id}\nTitle: {task.title}\nPriority: {task.priority.value}",
        )
        task.complete(result)
        return task
