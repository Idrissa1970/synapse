"""
AI Company — entry point.

Usage:
    python company_main.py                         # interactive mode
    python company_main.py --goal "Onboard a new client, send welcome email, create $500 invoice"
    python company_main.py --demo                  # run built-in demo goals
"""
from __future__ import annotations

import argparse
import logging
import os
import sys

from rich.console import Console
from rich.logging import RichHandler
from rich.panel import Panel
from rich.prompt import Prompt

from company_orchestrator import build_company, run_goal

logging.basicConfig(
    level=logging.INFO,
    format="%(message)s",
    handlers=[RichHandler(rich_tracebacks=True, show_path=False)],
)
logger = logging.getLogger(__name__)
console = Console()

DEMO_GOALS = [
    (
        "Client onboarding",
        "Onboard a new client named Alice at alice@example.com. "
        "Send her a professional welcome email, create a $500 onboarding invoice, "
        "and write a brief onboarding summary report.",
    ),
    (
        "Monthly newsletter",
        "Write and send a monthly company update newsletter to "
        "newsletter@example.com. The newsletter should highlight our "
        "AI automation services, include a special offer for 20% off, "
        "and have a professional, engaging tone.",
    ),
    (
        "Revenue report",
        "Check our recent payment history and write a brief revenue "
        "summary report for the last 30 days. Save it as a document.",
    ),
]


def load_config() -> dict:
    config: dict = {}
    # Read from environment variables (preferred)
    config["anthropic_api_key"] = os.environ.get("ANTHROPIC_API_KEY", "")
    config["stripe_secret_key"] = os.environ.get("STRIPE_SECRET_KEY", "")
    config["gmail_smtp_user"] = os.environ.get("GMAIL_SMTP_USER", "")
    config["gmail_smtp_password"] = os.environ.get("GMAIL_SMTP_PASSWORD", "")
    config["sender_email"] = os.environ.get("SENDER_EMAIL", "")
    config["gmail_service_account_file"] = os.environ.get("GMAIL_SERVICE_ACCOUNT_FILE", "")
    config["documents_dir"] = os.environ.get("DOCUMENTS_DIR", "data/documents")
    return config


def run_demo(ceo) -> None:
    console.print(Panel("[bold cyan]AI Company — Demo Mode[/bold cyan]", expand=False))
    for name, goal in DEMO_GOALS:
        console.print(f"\n[bold yellow]Demo Goal:[/bold yellow] {name}")
        console.print(f"[dim]{goal}[/dim]\n")
        result = run_goal(ceo, goal)
        console.print(Panel(result, title=f"[green]Result: {name}[/green]", expand=False))


def run_interactive(ceo) -> None:
    console.print(
        Panel(
            "[bold cyan]AI Company — Interactive Mode[/bold cyan]\n"
            "Type a business goal and the CEO + team will handle it automatically.\n"
            "Type [bold]exit[/bold] or press Ctrl+C to quit.",
            expand=False,
        )
    )
    while True:
        try:
            goal = Prompt.ask("\n[bold green]Enter a business goal[/bold green]").strip()
        except (KeyboardInterrupt, EOFError):
            console.print("\n[yellow]Goodbye.[/yellow]")
            break

        if goal.lower() in ("exit", "quit", "q"):
            console.print("[yellow]Goodbye.[/yellow]")
            break

        if not goal:
            continue

        result = run_goal(ceo, goal)
        console.print(Panel(result, title="[green]Outcome[/green]", expand=False))


def main() -> None:
    parser = argparse.ArgumentParser(description="AI Company Orchestrator")
    parser.add_argument("--goal", type=str, help="Single business goal to execute and exit")
    parser.add_argument("--demo", action="store_true", help="Run built-in demo goals")
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING"],
        help="Logging verbosity",
    )
    args = parser.parse_args()

    logging.getLogger().setLevel(args.log_level)

    config = load_config()

    if not config.get("anthropic_api_key"):
        console.print(
            "[bold red]Error:[/bold red] ANTHROPIC_API_KEY environment variable is not set.\n"
            "Set it with: export ANTHROPIC_API_KEY=sk-ant-..."
        )
        sys.exit(1)

    ceo = build_company(config)

    if args.goal:
        result = run_goal(ceo, args.goal)
        console.print(Panel(result, title="[green]Outcome[/green]", expand=False))
    elif args.demo:
        run_demo(ceo)
    else:
        run_interactive(ceo)


if __name__ == "__main__":
    main()
