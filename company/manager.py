"""Manager Agent — breaks CEO objectives into worker tasks."""
from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING

import anthropic

from .base_agent import BaseAgent
from .tasks import Task, TaskPriority, TaskStatus

if TYPE_CHECKING:
    from .worker import Worker

logger = logging.getLogger(__name__)

MANAGER_SYSTEM = """You are a Manager at an AI-powered company. Your job is to:
1. Receive objectives from the CEO and break them into concrete, executable tasks.
2. Assign each task to the most suitable worker based on its nature:
   - "email_worker" for sending emails, drafting correspondence, customer communication
   - "payment_worker" for processing payments, creating invoices, refunds
   - "content_worker" for writing content, reports, summaries, analysis
3. Monitor worker output and compile a completion report for the CEO.
4. Keep tasks focused and actionable — one clear deliverable per task.

Be organized and thorough. Always return a final summary of what was accomplished.
"""

MANAGER_TOOLS = [
    {
        "name": "assign_to_worker",
        "description": "Assign a specific task to a worker agent for execution",
        "input_schema": {
            "type": "object",
            "properties": {
                "worker_type": {
                    "type": "string",
                    "enum": ["email_worker", "payment_worker", "content_worker"],
                    "description": "Which worker to assign the task to",
                },
                "title": {"type": "string", "description": "Short task title"},
                "description": {
                    "type": "string",
                    "description": "Detailed instructions for the worker",
                },
                "priority": {
                    "type": "string",
                    "enum": ["low", "medium", "high", "urgent"],
                },
            },
            "required": ["worker_type", "title", "description", "priority"],
        },
    },
    {
        "name": "list_active_tasks",
        "description": "List all currently active / pending worker tasks",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_worker_result",
        "description": "Fetch the result of a completed worker task by task ID",
        "input_schema": {
            "type": "object",
            "properties": {
                "task_id": {"type": "string"},
            },
            "required": ["task_id"],
        },
    },
]


class Manager(BaseAgent):
    def __init__(
        self,
        client: anthropic.Anthropic,
        workers: dict[str, "Worker"],
    ) -> None:
        super().__init__(
            name="Manager",
            role="Operations Manager",
            system_prompt=MANAGER_SYSTEM,
            tools=MANAGER_TOOLS,
            client=client,
        )
        self.workers = workers
        self.active_tasks: dict[str, Task] = {}

        self.register_tool("assign_to_worker", self._assign_to_worker)
        self.register_tool("list_active_tasks", self._list_active_tasks)
        self.register_tool("get_worker_result", self._get_worker_result)

    def handle_task(self, task: Task) -> Task:
        """Receive a task from CEO, plan sub-tasks, run them, return completed task."""
        task.status = TaskStatus.IN_PROGRESS
        goal = (
            f"CEO has assigned you this objective:\n"
            f"Title: {task.title}\n"
            f"Description: {task.description}\n"
            f"Priority: {task.priority.value}\n\n"
            f"Break this into worker tasks and execute them now."
        )
        result = self.run(goal=goal)
        task.complete(result)
        return task

    # ── Tool handlers ──────────────────────────────────────────────────────

    def _assign_to_worker(
        self,
        worker_type: str,
        title: str,
        description: str,
        priority: str,
    ) -> str:
        worker = self.workers.get(worker_type)
        if worker is None:
            return f"Error: no worker of type '{worker_type}' available."

        sub_task = Task(
            title=title,
            description=description,
            priority=TaskPriority(priority),
            created_by="Manager",
            assigned_to=worker_type,
        )
        self.active_tasks[sub_task.id] = sub_task
        logger.info("[Manager] Assigning '%s' to %s", title, worker_type)

        completed = worker.execute(sub_task)
        self.active_tasks[sub_task.id] = completed
        return json.dumps(completed.to_dict(), indent=2)

    def _list_active_tasks(self) -> str:
        if not self.active_tasks:
            return "No active tasks."
        return "\n".join(t.summary() for t in self.active_tasks.values())

    def _get_worker_result(self, task_id: str) -> str:
        task = self.active_tasks.get(task_id)
        if task is None:
            return f"Task '{task_id}' not found."
        return json.dumps(task.to_dict(), indent=2)
