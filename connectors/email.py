"""
connectors/email.py
Gmail connector for RAWZ Jarvis.

Uses Gmail API via OAuth (same credentials.json flow as Calendar).
Saves a separate token file: gmail_token.json

Requires:
  - GOOGLE_GMAIL_CREDENTIALS in .env (path to OAuth credentials JSON)
  - google-auth, google-auth-oauthlib, google-api-python-client packages

Urgent flag keywords: invoice, urgent, contract, deadline, payment
"""

import os
import base64
import re
from email.mime.text import MIMEText
from pathlib import Path

try:
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build
    _GOOGLE_AVAILABLE = True
except ImportError:
    _GOOGLE_AVAILABLE = False

SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.compose",
]
TOKEN_FILE = "gmail_token.json"

# Words that trigger an urgent flag
URGENT_KEYWORDS = ["invoice", "urgent", "contract", "deadline", "payment"]


class EmailConnector:
    """Wraps Gmail API with graceful degradation when unconfigured."""

    def __init__(self, credentials_path: str = None):
        self.service = None
        self.available = False
        self._startup_flags: list[str] = []

        creds_path = credentials_path or os.getenv("GOOGLE_GMAIL_CREDENTIALS", "credentials.json")

        if not _GOOGLE_AVAILABLE:
            self._startup_flags.append(
                "Email offline — google-api-python-client not installed. Run: pip install google-api-python-client google-auth-oauthlib"
            )
            return

        if not Path(creds_path).exists():
            self._startup_flags.append(
                f"Email offline — credentials file not found at '{creds_path}'. See SETUP.md."
            )
            return

        try:
            self.service = self._authenticate(creds_path)
            self.available = True
        except Exception as e:
            self._startup_flags.append(f"Email offline — auth failed: {e}")

    # ── Authentication ──────────────────────────────────────────────────────

    def _authenticate(self, creds_path: str):
        creds = None
        if Path(TOKEN_FILE).exists():
            creds = Credentials.from_authorized_user_file(TOKEN_FILE, SCOPES)

        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                flow = InstalledAppFlow.from_client_secrets_file(creds_path, SCOPES)
                creds = flow.run_local_server(port=0)
            with open(TOKEN_FILE, "w") as token:
                token.write(creds.to_json())

        return build("gmail", "v1", credentials=creds)

    # ── Public API ──────────────────────────────────────────────────────────

    def get_unread_count(self) -> int:
        """Return the count of unread messages in the inbox."""
        if not self.available:
            return 0

        try:
            result = (
                self.service.users()
                .messages()
                .list(userId="me", labelIds=["UNREAD", "INBOX"], maxResults=1)
                .execute()
            )
            return result.get("resultSizeEstimate", 0)
        except Exception as e:
            self._startup_flags.append(f"Unread count failed: {e}")
            return 0

    def get_unread_summary(self, limit: int = 10) -> list[dict]:
        """Return a list of unread message summaries (sender, subject, snippet)."""
        if not self.available:
            return []

        try:
            result = (
                self.service.users()
                .messages()
                .list(userId="me", labelIds=["UNREAD", "INBOX"], maxResults=limit)
                .execute()
            )
            messages = result.get("messages", [])
            return [self._get_message_summary(m["id"]) for m in messages]
        except Exception as e:
            self._startup_flags.append(f"Unread summary failed: {e}")
            return []

    def get_recent_threads(self, limit: int = 10) -> list[dict]:
        """Return the most recent email threads (read or unread)."""
        if not self.available:
            return []

        try:
            result = (
                self.service.users()
                .threads()
                .list(userId="me", labelIds=["INBOX"], maxResults=limit)
                .execute()
            )
            threads = result.get("threads", [])
            return [self._get_thread_summary(t["id"]) for t in threads]
        except Exception as e:
            self._startup_flags.append(f"Recent threads failed: {e}")
            return []

    def flag_urgent(self) -> list[dict]:
        """Return unread messages whose subject/snippet contains urgent keywords."""
        messages = self.get_unread_summary(limit=50)
        urgent = []
        for msg in messages:
            subject = msg.get("subject", "").lower()
            snippet = msg.get("snippet", "").lower()
            combined = subject + " " + snippet
            matched = [kw for kw in URGENT_KEYWORDS if kw in combined]
            if matched:
                msg["_urgent_reason"] = matched
                urgent.append(msg)
        return urgent

    def draft_email(self, to: str, subject: str, body: str) -> dict:
        """
        Create a Gmail draft (does NOT send).
        Returns the created draft object.
        """
        if not self.available:
            return {"error": "Email not connected.", "draft_body": body}

        try:
            message = MIMEText(body)
            message["to"] = to
            message["subject"] = subject
            raw = base64.urlsafe_b64encode(message.as_bytes()).decode()

            draft = (
                self.service.users()
                .drafts()
                .create(userId="me", body={"message": {"raw": raw}})
                .execute()
            )
            return {
                "draft_id": draft["id"],
                "to": to,
                "subject": subject,
                "body": body,
                "status": "draft_created",
            }
        except Exception as e:
            return {"error": str(e), "draft_body": body}

    # ── Helpers ─────────────────────────────────────────────────────────────

    def _get_message_summary(self, message_id: str) -> dict:
        """Fetch and extract key fields from a single message."""
        try:
            msg = (
                self.service.users()
                .messages()
                .get(userId="me", id=message_id, format="metadata",
                     metadataHeaders=["From", "Subject", "Date"])
                .execute()
            )
            headers = {h["name"]: h["value"] for h in msg.get("payload", {}).get("headers", [])}
            return {
                "id": message_id,
                "from": headers.get("From", ""),
                "subject": headers.get("Subject", ""),
                "date": headers.get("Date", ""),
                "snippet": msg.get("snippet", ""),
                "unread": "UNREAD" in msg.get("labelIds", []),
            }
        except Exception:
            return {"id": message_id, "error": "Could not fetch message."}

    def _get_thread_summary(self, thread_id: str) -> dict:
        """Fetch the latest message in a thread and return a summary."""
        try:
            thread = (
                self.service.users()
                .threads()
                .get(userId="me", id=thread_id, format="metadata",
                     metadataHeaders=["From", "Subject", "Date"])
                .execute()
            )
            messages = thread.get("messages", [])
            if not messages:
                return {"id": thread_id}
            last = messages[-1]
            headers = {h["name"]: h["value"] for h in last.get("payload", {}).get("headers", [])}
            return {
                "thread_id": thread_id,
                "message_count": len(messages),
                "from": headers.get("From", ""),
                "subject": headers.get("Subject", ""),
                "date": headers.get("Date", ""),
                "snippet": last.get("snippet", ""),
                "unread": "UNREAD" in last.get("labelIds", []),
            }
        except Exception:
            return {"id": thread_id, "error": "Could not fetch thread."}
