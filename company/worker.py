"""Worker Agents — execute specific tasks (email, payments, content)."""
from __future__ import annotations

import logging

import anthropic

from .base_agent import BaseAgent
from .tasks import Task

logger = logging.getLogger(__name__)

# ── Email Worker ───────────────────────────────────────────────────────────────

EMAIL_WORKER_SYSTEM = """You are an Email Worker. Your sole job is to compose and send professional emails.
Given a task description, you will:
1. Craft a professional, clear email
2. Send it using the send_email tool
3. Return a confirmation

Always be professional, concise, and on-brand. Sign emails with the company name.
"""

EMAIL_WORKER_TOOLS = [
    {
        "name": "send_email",
        "description": "Send an email to a recipient",
        "input_schema": {
            "type": "object",
            "properties": {
                "to": {"type": "string", "description": "Recipient email address"},
                "subject": {"type": "string"},
                "body": {"type": "string", "description": "Email body (plain text or HTML)"},
            },
            "required": ["to", "subject", "body"],
        },
    },
    {
        "name": "list_inbox",
        "description": "List recent emails from the inbox for context",
        "input_schema": {
            "type": "object",
            "properties": {
                "max_results": {
                    "type": "integer",
                    "default": 10,
                    "description": "Number of recent emails to retrieve",
                }
            },
            "required": [],
        },
    },
]


class EmailWorker(BaseAgent):
    def __init__(self, client: anthropic.Anthropic, gmail_client) -> None:
        super().__init__(
            name="EmailWorker",
            role="Email Specialist",
            system_prompt=EMAIL_WORKER_SYSTEM,
            tools=EMAIL_WORKER_TOOLS,
            client=client,
        )
        self.gmail = gmail_client
        self.register_tool("send_email", self._send_email)
        self.register_tool("list_inbox", self._list_inbox)

    def execute(self, task: Task) -> Task:
        return self.process_task(task)

    def _send_email(self, to: str, subject: str, body: str) -> str:
        return self.gmail.send_email(to=to, subject=subject, body=body)

    def _list_inbox(self, max_results: int = 10) -> str:
        return self.gmail.list_inbox(max_results=max_results)


# ── Payment Worker ─────────────────────────────────────────────────────────────

PAYMENT_WORKER_SYSTEM = """You are a Payment Worker. Your job is to handle all payment operations.
You can:
1. Create customers in Stripe
2. Create and send invoices
3. Process charges
4. Issue refunds
5. Look up payment history

Always confirm amounts carefully and use the correct currency. Report success or failure clearly.
"""

PAYMENT_WORKER_TOOLS = [
    {
        "name": "create_customer",
        "description": "Create a new Stripe customer",
        "input_schema": {
            "type": "object",
            "properties": {
                "email": {"type": "string"},
                "name": {"type": "string"},
            },
            "required": ["email"],
        },
    },
    {
        "name": "create_invoice",
        "description": "Create and send a Stripe invoice to a customer",
        "input_schema": {
            "type": "object",
            "properties": {
                "customer_email": {"type": "string"},
                "amount_cents": {"type": "integer", "description": "Amount in cents"},
                "description": {"type": "string"},
                "currency": {"type": "string", "default": "usd"},
            },
            "required": ["customer_email", "amount_cents", "description"],
        },
    },
    {
        "name": "charge_customer",
        "description": "Charge a customer's saved payment method",
        "input_schema": {
            "type": "object",
            "properties": {
                "customer_email": {"type": "string"},
                "amount_cents": {"type": "integer"},
                "description": {"type": "string"},
                "currency": {"type": "string", "default": "usd"},
            },
            "required": ["customer_email", "amount_cents", "description"],
        },
    },
    {
        "name": "get_payment_history",
        "description": "Get recent payment history for a customer or overall",
        "input_schema": {
            "type": "object",
            "properties": {
                "customer_email": {
                    "type": "string",
                    "description": "Filter by customer email (optional)",
                },
                "limit": {"type": "integer", "default": 10},
            },
            "required": [],
        },
    },
]


class PaymentWorker(BaseAgent):
    def __init__(self, client: anthropic.Anthropic, stripe_client) -> None:
        super().__init__(
            name="PaymentWorker",
            role="Payment Specialist",
            system_prompt=PAYMENT_WORKER_SYSTEM,
            tools=PAYMENT_WORKER_TOOLS,
            client=client,
        )
        self.stripe = stripe_client
        self.register_tool("create_customer", self._create_customer)
        self.register_tool("create_invoice", self._create_invoice)
        self.register_tool("charge_customer", self._charge_customer)
        self.register_tool("get_payment_history", self._get_payment_history)

    def execute(self, task: Task) -> Task:
        return self.process_task(task)

    def _create_customer(self, email: str, name: str = "") -> str:
        return self.stripe.create_customer(email=email, name=name)

    def _create_invoice(
        self, customer_email: str, amount_cents: int, description: str, currency: str = "usd"
    ) -> str:
        return self.stripe.create_invoice(
            customer_email=customer_email,
            amount_cents=amount_cents,
            description=description,
            currency=currency,
        )

    def _charge_customer(
        self, customer_email: str, amount_cents: int, description: str, currency: str = "usd"
    ) -> str:
        return self.stripe.charge_customer(
            customer_email=customer_email,
            amount_cents=amount_cents,
            description=description,
            currency=currency,
        )

    def _get_payment_history(self, customer_email: str = "", limit: int = 10) -> str:
        return self.stripe.get_payment_history(customer_email=customer_email, limit=limit)


# ── Content Worker ─────────────────────────────────────────────────────────────

CONTENT_WORKER_SYSTEM = """You are a Content Worker. Your job is to write, summarize, and analyze content.
You can:
1. Write reports, proposals, marketing copy
2. Summarize documents or data
3. Analyze information and provide insights
4. Draft business documents

Be professional, clear, and thorough. Return polished, ready-to-use content.
"""

CONTENT_WORKER_TOOLS = [
    {
        "name": "write_document",
        "description": "Write a document (report, proposal, email draft, etc.) and save it",
        "input_schema": {
            "type": "object",
            "properties": {
                "document_type": {
                    "type": "string",
                    "description": "Type of document (report, proposal, analysis, etc.)",
                },
                "title": {"type": "string"},
                "content": {"type": "string", "description": "Full document content"},
                "filename": {
                    "type": "string",
                    "description": "Filename to save as (e.g. report.txt)",
                },
            },
            "required": ["document_type", "title", "content"],
        },
    },
]


class ContentWorker(BaseAgent):
    def __init__(self, client: anthropic.Anthropic, output_dir: str = "data/documents") -> None:
        super().__init__(
            name="ContentWorker",
            role="Content Specialist",
            system_prompt=CONTENT_WORKER_SYSTEM,
            tools=CONTENT_WORKER_TOOLS,
            client=client,
        )
        import os
        os.makedirs(output_dir, exist_ok=True)
        self.output_dir = output_dir
        self.register_tool("write_document", self._write_document)

    def execute(self, task: Task) -> Task:
        return self.process_task(task)

    def _write_document(
        self,
        document_type: str,
        title: str,
        content: str,
        filename: str = "",
    ) -> str:
        import os
        from datetime import datetime

        if not filename:
            safe = title.lower().replace(" ", "_")[:30]
            ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
            filename = f"{safe}_{ts}.txt"

        path = os.path.join(self.output_dir, filename)
        header = f"=== {document_type.upper()}: {title} ===\n\n"
        with open(path, "w", encoding="utf-8") as f:
            f.write(header + content)

        logger.info("[ContentWorker] Saved document: %s", path)
        return f"Document saved to {path}"


# ── Factory ────────────────────────────────────────────────────────────────────

class Worker:
    """Namespace / factory — not instantiated directly. Use specific worker types."""


def create_workers(
    client: anthropic.Anthropic,
    gmail_client,
    stripe_client,
    output_dir: str = "data/documents",
) -> dict[str, BaseAgent]:
    return {
        "email_worker": EmailWorker(client=client, gmail_client=gmail_client),
        "payment_worker": PaymentWorker(client=client, stripe_client=stripe_client),
        "content_worker": ContentWorker(client=client, output_dir=output_dir),
    }
