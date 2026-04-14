"""
connectors/airtable.py
Airtable connector for RAWZ Jarvis.

Connects to three tables: Leads, Clients, Content Schedule.

Requires:
  - AIRTABLE_API_KEY in .env
  - AIRTABLE_BASE_ID in .env (or set per-client in config.json)
  - pyairtable package

Hot lead definition:
  - Created/updated within the last 48 hours, OR
  - "Email Opens" field > 3
"""

import os
from datetime import datetime, timedelta, timezone

try:
    from pyairtable import Api
    _AIRTABLE_AVAILABLE = True
except ImportError:
    _AIRTABLE_AVAILABLE = False


class AirtableConnector:
    """Wraps Airtable API with graceful degradation when unconfigured."""

    def __init__(self, api_key: str = None, base_id: str = None, table_names: dict = None):
        self.api_key = api_key or os.getenv("AIRTABLE_API_KEY", "")
        self.base_id = base_id or os.getenv("AIRTABLE_BASE_ID", "")
        self.available = False
        self._startup_flags: list[str] = []

        # Table name mapping — can be overridden per-client in config.json
        self.table_names = table_names or {
            "leads": "Leads",
            "clients": "Clients",
            "content_schedule": "Content Schedule",
        }

        if not _AIRTABLE_AVAILABLE:
            self._startup_flags.append(
                "Airtable offline — pyairtable not installed. Run: pip install pyairtable"
            )
            return

        if not self.api_key:
            self._startup_flags.append(
                "Airtable offline — AIRTABLE_API_KEY not set in .env."
            )
            return

        if not self.base_id:
            self._startup_flags.append(
                "Airtable offline — AIRTABLE_BASE_ID not set in .env or config.json."
            )
            return

        try:
            self._api = Api(self.api_key)
            self._base = self._api.base(self.base_id)
            self.available = True
        except Exception as e:
            self._startup_flags.append(f"Airtable offline — connection failed: {e}")

    # ── Leads ────────────────────────────────────────────────────────────────

    def get_leads(self, status: str = None) -> list[dict]:
        """
        Return all leads, optionally filtered by status field.
        Pass status='New' to get only new leads, etc.
        """
        if not self.available:
            return []

        table = self._base.table(self.table_names["leads"])
        formula = f"{{Status}} = '{status}'" if status else None

        try:
            records = table.all(formula=formula) if formula else table.all()
            return [self._flatten(r) for r in records]
        except Exception as e:
            self._startup_flags.append(f"Leads fetch failed: {e}")
            return []

    def flag_hot_leads(self) -> list[dict]:
        """
        Return leads that qualify as 'hot':
          - Created or modified within the last 48 hours, OR
          - Email opens field > 3
        """
        if not self.available:
            return []

        leads = self.get_leads()
        cutoff = datetime.now(timezone.utc) - timedelta(hours=48)
        hot = []

        for lead in leads:
            created = self._parse_airtable_dt(lead.get("Created Time", ""))
            modified = self._parse_airtable_dt(lead.get("Last Modified Time", ""))
            email_opens = int(lead.get("Email Opens", 0) or 0)

            recently_added = (created and created > cutoff) or (modified and modified > cutoff)
            high_engagement = email_opens > 3

            if recently_added or high_engagement:
                lead["_hot_reason"] = []
                if recently_added:
                    lead["_hot_reason"].append("active in last 48h")
                if high_engagement:
                    lead["_hot_reason"].append(f"{email_opens} email opens")
                hot.append(lead)

        return hot

    def update_lead_status(self, record_id: str, status: str) -> dict:
        """Update the Status field for a given lead record."""
        if not self.available:
            return {"error": "Airtable not connected."}

        table = self._base.table(self.table_names["leads"])
        try:
            result = table.update(record_id, {"Status": status})
            return self._flatten(result)
        except Exception as e:
            return {"error": str(e)}

    # ── Clients ──────────────────────────────────────────────────────────────

    def get_clients(self) -> list[dict]:
        """Return all active client records."""
        if not self.available:
            return []

        table = self._base.table(self.table_names["clients"])
        try:
            records = table.all()
            return [self._flatten(r) for r in records]
        except Exception as e:
            self._startup_flags.append(f"Clients fetch failed: {e}")
            return []

    # ── Content Schedule ─────────────────────────────────────────────────────

    def get_content_schedule(self) -> list[dict]:
        """Return all content schedule records."""
        if not self.available:
            return []

        table = self._base.table(self.table_names["content_schedule"])
        try:
            records = table.all()
            return [self._flatten(r) for r in records]
        except Exception as e:
            self._startup_flags.append(f"Content schedule fetch failed: {e}")
            return []

    # ── Helpers ──────────────────────────────────────────────────────────────

    @staticmethod
    def _flatten(record: dict) -> dict:
        """Flatten Airtable record: merge id and fields into one dict."""
        flat = {"record_id": record["id"]}
        flat.update(record.get("fields", {}))
        return flat

    @staticmethod
    def _parse_airtable_dt(dt_str: str):
        """Parse Airtable ISO datetime string to a timezone-aware datetime."""
        if not dt_str:
            return None
        try:
            return datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
        except ValueError:
            return None
