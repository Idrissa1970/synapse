"""
AI Company Orchestrator — wires CEO, Manager, Workers, and integrations together.
"""
from __future__ import annotations

import logging
import os

import anthropic

from company.ceo import CEO
from company.manager import Manager
from company.worker import create_workers
from integrations.gmail_client import GmailClient
from integrations.stripe_client import StripeClient

logger = logging.getLogger(__name__)


def build_company(config: dict) -> CEO:
    """
    Assemble the full AI company hierarchy from a config dict.
    Returns the CEO, which is the entry point for all goals.
    """
    # ── Anthropic client ───────────────────────────────────────────────────
    api_key = config.get("anthropic_api_key") or os.environ.get("ANTHROPIC_API_KEY", "")
    client = anthropic.Anthropic(api_key=api_key)

    # ── Integrations ───────────────────────────────────────────────────────
    stripe = StripeClient(
        secret_key=config.get("stripe_secret_key") or os.environ.get("STRIPE_SECRET_KEY", ""),
    )

    gmail = GmailClient(
        service_account_file=config.get("gmail_service_account_file", ""),
        smtp_user=config.get("gmail_smtp_user") or os.environ.get("GMAIL_SMTP_USER", ""),
        smtp_password=config.get("gmail_smtp_password") or os.environ.get("GMAIL_SMTP_PASSWORD", ""),
        sender_email=config.get("sender_email") or os.environ.get("SENDER_EMAIL", ""),
    )

    # ── Workers ────────────────────────────────────────────────────────────
    output_dir = config.get("documents_dir", "data/documents")
    workers = create_workers(
        client=client,
        gmail_client=gmail,
        stripe_client=stripe,
        output_dir=output_dir,
    )

    # ── Manager ───────────────────────────────────────────────────────────
    manager = Manager(client=client, workers=workers)

    # ── CEO ───────────────────────────────────────────────────────────────
    ceo = CEO(
        client=client,
        manager=manager,
        gmail_client=gmail,
        stripe_client=stripe,
    )

    logger.info(
        "AI Company assembled: CEO → Manager → [%s]",
        ", ".join(workers.keys()),
    )
    return ceo


def run_goal(ceo: CEO, goal: str) -> str:
    """Send a business goal to the CEO and return the outcome."""
    logger.info("=" * 60)
    logger.info("COMPANY GOAL: %s", goal)
    logger.info("=" * 60)
    result = ceo.run(goal=goal)
    logger.info("=" * 60)
    logger.info("OUTCOME:\n%s", result)
    logger.info("=" * 60)
    return result
