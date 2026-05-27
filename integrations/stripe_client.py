"""Stripe integration — payments, invoices, customers."""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone

logger = logging.getLogger(__name__)

try:
    import stripe as _stripe
    _STRIPE_AVAILABLE = True
except ImportError:
    _STRIPE_AVAILABLE = False


class StripeClient:
    """
    Thin wrapper around the Stripe Python SDK.

    If STRIPE_SECRET_KEY is not set or stripe is not installed,
    all methods return a [DEMO] stub so the rest of the system still works.
    """

    def __init__(self, secret_key: str = "") -> None:
        self._demo = not secret_key or not _STRIPE_AVAILABLE
        if not self._demo:
            _stripe.api_key = secret_key
            logger.info("Stripe: live mode")
        else:
            logger.warning("Stripe: running in DEMO mode (no real charges)")

    # ── Customers ──────────────────────────────────────────────────────────

    def create_customer(self, email: str, name: str = "") -> str:
        if self._demo:
            return json.dumps({"demo": True, "id": "cus_DEMO123", "email": email, "name": name})
        try:
            params: dict = {"email": email}
            if name:
                params["name"] = name
            customer = _stripe.Customer.create(**params)
            logger.info("Stripe: created customer %s", customer.id)
            return json.dumps({"id": customer.id, "email": customer.email})
        except Exception as exc:
            return f"Stripe error: {exc}"

    def get_or_create_customer(self, email: str, name: str = "") -> str:
        if self._demo:
            return "cus_DEMO123"
        try:
            customers = _stripe.Customer.list(email=email, limit=1)
            if customers.data:
                return customers.data[0].id
            customer = _stripe.Customer.create(email=email, name=name)
            return customer.id
        except Exception as exc:
            logger.error("Stripe get_or_create_customer: %s", exc)
            return ""

    # ── Invoices ───────────────────────────────────────────────────────────

    def create_invoice(
        self,
        customer_email: str,
        amount_cents: int,
        description: str,
        currency: str = "usd",
    ) -> str:
        if self._demo:
            return json.dumps(
                {
                    "demo": True,
                    "invoice_id": "in_DEMO123",
                    "customer": customer_email,
                    "amount": f"{amount_cents/100:.2f} {currency.upper()}",
                    "description": description,
                    "status": "draft (demo)",
                }
            )
        try:
            customer_id = self.get_or_create_customer(customer_email)
            if not customer_id:
                return "Error: could not resolve customer"

            _stripe.InvoiceItem.create(
                customer=customer_id,
                amount=amount_cents,
                currency=currency,
                description=description,
            )
            invoice = _stripe.Invoice.create(
                customer=customer_id,
                auto_advance=True,
                collection_method="send_invoice",
                days_until_due=30,
            )
            invoice.send_invoice()
            logger.info("Stripe: invoice %s created for %s", invoice.id, customer_email)
            return json.dumps(
                {
                    "invoice_id": invoice.id,
                    "status": invoice.status,
                    "amount_due": invoice.amount_due,
                    "currency": invoice.currency,
                    "hosted_invoice_url": invoice.hosted_invoice_url,
                }
            )
        except Exception as exc:
            return f"Stripe error: {exc}"

    # ── Charges ────────────────────────────────────────────────────────────

    def charge_customer(
        self,
        customer_email: str,
        amount_cents: int,
        description: str,
        currency: str = "usd",
    ) -> str:
        if self._demo:
            return json.dumps(
                {
                    "demo": True,
                    "charge_id": "ch_DEMO123",
                    "amount": f"{amount_cents/100:.2f} {currency.upper()}",
                    "customer": customer_email,
                    "status": "succeeded (demo)",
                }
            )
        try:
            customer_id = self.get_or_create_customer(customer_email)
            charge = _stripe.Charge.create(
                amount=amount_cents,
                currency=currency,
                customer=customer_id,
                description=description,
            )
            logger.info("Stripe: charge %s for %s", charge.id, customer_email)
            return json.dumps(
                {
                    "charge_id": charge.id,
                    "status": charge.status,
                    "amount": charge.amount,
                    "receipt_url": charge.receipt_url,
                }
            )
        except Exception as exc:
            return f"Stripe error: {exc}"

    # ── History / Analytics ────────────────────────────────────────────────

    def get_payment_history(self, customer_email: str = "", limit: int = 10) -> str:
        if self._demo:
            return json.dumps(
                {
                    "demo": True,
                    "payments": [
                        {
                            "id": "ch_DEMO1",
                            "amount": "$150.00",
                            "status": "succeeded",
                            "date": "2026-05-01",
                        },
                        {
                            "id": "ch_DEMO2",
                            "amount": "$250.00",
                            "status": "succeeded",
                            "date": "2026-05-10",
                        },
                    ],
                }
            )
        try:
            params: dict = {"limit": limit}
            if customer_email:
                customer_id = self.get_or_create_customer(customer_email)
                params["customer"] = customer_id
            charges = _stripe.Charge.list(**params)
            results = [
                {
                    "id": c.id,
                    "amount": f"{c.amount/100:.2f} {c.currency.upper()}",
                    "status": c.status,
                    "date": datetime.fromtimestamp(c.created).date().isoformat(),
                    "description": c.description,
                }
                for c in charges.data
            ]
            return json.dumps(results)
        except Exception as exc:
            return f"Stripe error: {exc}"

    def get_revenue_summary(self, days: int = 30) -> str:
        if self._demo:
            return json.dumps(
                {
                    "demo": True,
                    "period_days": days,
                    "total_revenue": "$1,250.00",
                    "transaction_count": 5,
                    "average_transaction": "$250.00",
                }
            )
        try:
            since = int((datetime.now(tz=timezone.utc) - timedelta(days=days)).timestamp())
            charges = _stripe.Charge.list(created={"gte": since}, limit=100)
            succeeded = [c for c in charges.data if c.status == "succeeded"]
            total = sum(c.amount for c in succeeded)
            avg = total // len(succeeded) if succeeded else 0
            return json.dumps(
                {
                    "period_days": days,
                    "total_revenue": f"{total/100:.2f}",
                    "transaction_count": len(succeeded),
                    "average_transaction": f"{avg/100:.2f}",
                    "currency": "USD",
                }
            )
        except Exception as exc:
            return f"Stripe error: {exc}"
