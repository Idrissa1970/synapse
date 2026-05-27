"""CEO Agent — sets strategy and delegates to managers."""
from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING

import anthropic

from .base_agent import BaseAgent
from .tasks import Task, TaskPriority, TaskStatus

if TYPE_CHECKING:
    from .manager import Manager

logger = logging.getLogger(__name__)

CEO_SYSTEM = """You are the CEO of an AI-powered company. Your job is to:
1. Understand the high-level business goal provided to you.
2. Break it into clear, actionable objectives.
3. Delegate each objective to the right manager or worker using the available tools.
4. Ensure every important communication gets sent via email when relevant.
5. Track payments and financials using Stripe when needed.
6. Always respond with a clear summary of what was decided and delegated.

Be decisive, strategic, and concise. You manage the big picture.
Do NOT do detailed work yourself — delegate it.
"""

CEO_TOOLS = [
    {
        "name": "delegate_task",
        "description": (
            "Delegate a task to a manager. The manager will break it down "
            "and assign it to the appropriate workers."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Short task title"},
                "description": {
                    "type": "string",
                    "description": "Detailed description of what needs to be done",
                },
                "priority": {
                    "type": "string",
                    "enum": ["low", "medium", "high", "urgent"],
                    "description": "Task priority",
                },
            },
            "required": ["title", "description", "priority"],
        },
    },
    {
        "name": "send_executive_email",
        "description": "Send an email from the CEO to a recipient (client, partner, etc.)",
        "input_schema": {
            "type": "object",
            "properties": {
                "to": {"type": "string", "description": "Recipient email address"},
                "subject": {"type": "string"},
                "body": {"type": "string", "description": "Full email body"},
            },
            "required": ["to", "subject", "body"],
        },
    },
    {
        "name": "create_invoice",
        "description": "Create and send a Stripe invoice to a customer",
        "input_schema": {
            "type": "object",
            "properties": {
                "customer_email": {"type": "string"},
                "amount_cents": {
                    "type": "integer",
                    "description": "Amount in cents (e.g. 5000 = $50.00)",
                },
                "description": {"type": "string", "description": "Invoice line item description"},
                "currency": {
                    "type": "string",
                    "default": "usd",
                    "description": "ISO currency code",
                },
            },
            "required": ["customer_email", "amount_cents", "description"],
        },
    },
    {
        "name": "check_financials",
        "description": "Get a summary of recent Stripe payments and revenue",
        "input_schema": {
            "type": "object",
            "properties": {
                "days": {
                    "type": "integer",
                    "default": 30,
                    "description": "Number of days to look back",
                }
            },
            "required": [],
        },
    },
    {
        "name": "get_task_status",
        "description": "Check the current status of all delegated tasks",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
]


class CEO(BaseAgent):
    def __init__(
        self,
        client: anthropic.Anthropic,
        manager: "Manager",
        gmail_client,
        stripe_client,
    ) -> None:
        super().__init__(
            name="CEO",
            role="Chief Executive Officer",
            system_prompt=CEO_SYSTEM,
            tools=CEO_TOOLS,
            client=client,
        )
        self.manager = manager
        self.gmail = gmail_client
        self.stripe = stripe_client
        self.delegated_tasks: list[Task] = []

        self.register_tool("delegate_task", self._delegate_task)
        self.register_tool("send_executive_email", self._send_executive_email)
        self.register_tool("create_invoice", self._create_invoice)
        self.register_tool("check_financials", self._check_financials)
        self.register_tool("get_task_status", self._get_task_status)

    # ── Tool handlers ──────────────────────────────────────────────────────

    def _delegate_task(self, title: str, description: str, priority: str) -> str:
        task = Task(
            title=title,
            description=description,
            priority=TaskPriority(priority),
            created_by="CEO",
            assigned_to="Manager",
        )
        self.delegated_tasks.append(task)
        logger.info("[CEO] Delegating task to Manager: %s", title)
        completed = self.manager.handle_task(task)
        return json.dumps(completed.to_dict(), indent=2)

    def _send_executive_email(self, to: str, subject: str, body: str) -> str:
        return self.gmail.send_email(
            to=to,
            subject=f"[CEO] {subject}",
            body=body,
        )

    def _create_invoice(
        self,
        customer_email: str,
        amount_cents: int,
        description: str,
        currency: str = "usd",
    ) -> str:
        return self.stripe.create_invoice(
            customer_email=customer_email,
            amount_cents=amount_cents,
            description=description,
            currency=currency,
        )

    def _check_financials(self, days: int = 30) -> str:
        return self.stripe.get_revenue_summary(days=days)

    def _get_task_status(self) -> str:
        if not self.delegated_tasks:
            return "No tasks delegated yet."
        rows = [t.summary() for t in self.delegated_tasks]
        return "\n".join(rows)
