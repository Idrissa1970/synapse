"""Gmail integration — send and read emails via Gmail API or SMTP fallback."""
from __future__ import annotations

import base64
import json
import logging
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

logger = logging.getLogger(__name__)

try:
    from google.oauth2 import service_account
    from googleapiclient.discovery import build
    _GOOGLE_AVAILABLE = True
except ImportError:
    _GOOGLE_AVAILABLE = False


class GmailClient:
    """
    Gmail client with two modes:
    1. Gmail API (service account) — full send + read  [preferred]
    2. SMTP fallback (app password)                     [send only]
    3. DEMO mode                                        [no credentials]
    """

    def __init__(
        self,
        service_account_file: str = "",
        smtp_user: str = "",
        smtp_password: str = "",
        sender_email: str = "",
        scopes: list[str] | None = None,
    ) -> None:
        self.sender_email = sender_email
        self._service = None
        self._smtp_user = smtp_user
        self._smtp_password = smtp_password
        self._demo = True

        # Attempt Gmail API setup
        if service_account_file and _GOOGLE_AVAILABLE:
            _scopes = scopes or [
                "https://www.googleapis.com/auth/gmail.send",
                "https://www.googleapis.com/auth/gmail.readonly",
            ]
            try:
                creds = service_account.Credentials.from_service_account_file(
                    service_account_file, scopes=_scopes
                )
                if sender_email:
                    creds = creds.with_subject(sender_email)
                self._service = build("gmail", "v1", credentials=creds, cache_discovery=False)
                self._demo = False
                logger.info("Gmail: API mode (service account)")
            except Exception as exc:
                logger.warning("Gmail API init failed: %s — trying SMTP", exc)

        # SMTP fallback
        if self._demo and smtp_user and smtp_password:
            self._demo = False
            logger.info("Gmail: SMTP mode")

        if self._demo:
            logger.warning("Gmail: running in DEMO mode (no real emails sent)")

    # ── Send ───────────────────────────────────────────────────────────────

    def send_email(self, to: str, subject: str, body: str) -> str:
        if self._demo:
            msg = {
                "demo": True,
                "to": to,
                "subject": subject,
                "body_preview": body[:200],
                "status": "simulated (demo mode)",
            }
            logger.info("[DEMO] Email to %s: %s", to, subject)
            return json.dumps(msg)

        if self._service:
            return self._send_via_api(to=to, subject=subject, body=body)
        return self._send_via_smtp(to=to, subject=subject, body=body)

    def _send_via_api(self, to: str, subject: str, body: str) -> str:
        try:
            message = MIMEMultipart("alternative")
            message["to"] = to
            message["from"] = self.sender_email
            message["subject"] = subject
            message.attach(MIMEText(body, "plain"))
            raw = base64.urlsafe_b64encode(message.as_bytes()).decode()
            result = (
                self._service.users()
                .messages()
                .send(userId="me", body={"raw": raw})
                .execute()
            )
            logger.info("Gmail API: sent message %s to %s", result.get("id"), to)
            return json.dumps({"message_id": result.get("id"), "to": to, "status": "sent"})
        except Exception as exc:
            return f"Gmail API error: {exc}"

    def _send_via_smtp(self, to: str, subject: str, body: str) -> str:
        try:
            msg = MIMEMultipart()
            msg["From"] = self._smtp_user
            msg["To"] = to
            msg["Subject"] = subject
            msg.attach(MIMEText(body, "plain"))
            with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
                server.login(self._smtp_user, self._smtp_password)
                server.sendmail(self._smtp_user, to, msg.as_string())
            logger.info("SMTP: sent email to %s", to)
            return json.dumps({"to": to, "status": "sent via SMTP"})
        except Exception as exc:
            return f"SMTP error: {exc}"

    # ── Read ───────────────────────────────────────────────────────────────

    def list_inbox(self, max_results: int = 10) -> str:
        if self._demo:
            return json.dumps(
                {
                    "demo": True,
                    "emails": [
                        {
                            "id": "msg1",
                            "from": "client@example.com",
                            "subject": "Project inquiry",
                            "snippet": "Hi, I would like to discuss...",
                        },
                        {
                            "id": "msg2",
                            "from": "partner@acme.com",
                            "subject": "Partnership proposal",
                            "snippet": "We would like to explore a collaboration...",
                        },
                    ],
                }
            )

        if not self._service:
            return "Gmail API not available. Cannot read inbox via SMTP."

        try:
            results = (
                self._service.users()
                .messages()
                .list(userId="me", maxResults=max_results, labelIds=["INBOX"])
                .execute()
            )
            messages = results.get("messages", [])
            summaries = []
            for m in messages[:max_results]:
                msg = (
                    self._service.users()
                    .messages()
                    .get(userId="me", id=m["id"], format="metadata",
                         metadataHeaders=["From", "Subject"])
                    .execute()
                )
                headers = {h["name"]: h["value"] for h in msg.get("payload", {}).get("headers", [])}
                summaries.append(
                    {
                        "id": m["id"],
                        "from": headers.get("From", ""),
                        "subject": headers.get("Subject", ""),
                        "snippet": msg.get("snippet", ""),
                    }
                )
            return json.dumps(summaries)
        except Exception as exc:
            return f"Gmail API error: {exc}"

    def get_email(self, message_id: str) -> str:
        if self._demo:
            return json.dumps(
                {
                    "demo": True,
                    "id": message_id,
                    "from": "client@example.com",
                    "subject": "Demo email",
                    "body": "This is a demo email body.",
                }
            )
        if not self._service:
            return "Gmail API not available."
        try:
            msg = (
                self._service.users()
                .messages()
                .get(userId="me", id=message_id, format="full")
                .execute()
            )
            headers = {
                h["name"]: h["value"]
                for h in msg.get("payload", {}).get("headers", [])
            }
            # Best-effort body extraction
            body = ""
            parts = msg.get("payload", {}).get("parts", [])
            for part in parts:
                if part.get("mimeType") == "text/plain":
                    data = part.get("body", {}).get("data", "")
                    body = base64.urlsafe_b64decode(data + "==").decode("utf-8", errors="replace")
                    break
            return json.dumps(
                {
                    "id": message_id,
                    "from": headers.get("From", ""),
                    "subject": headers.get("Subject", ""),
                    "body": body[:2000],
                }
            )
        except Exception as exc:
            return f"Gmail API error: {exc}"
