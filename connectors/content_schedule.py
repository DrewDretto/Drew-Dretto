"""
connectors/content_schedule.py
Content schedule connector for RAWZ Jarvis.

Reads from the Airtable "Content Schedule" table.
Expects the following fields (column names configurable via config.json):
  - Title / Name
  - Due Date       (date field)
  - Status         (e.g., "Not Started", "In Progress", "Complete")
  - Client         (linked field or plain text)
  - Platform       (e.g., "Instagram", "YouTube", "TikTok")

On load, auto-flags anything overdue or due within 24 hours.
"""

from datetime import datetime, timedelta, timezone


class ContentScheduleConnector:
    """
    Thin wrapper over AirtableConnector focused on content schedule logic.
    Accepts an already-initialized AirtableConnector instance.
    """

    # Field name mapping — update here if your Airtable columns differ
    FIELD_TITLE = "Title"
    FIELD_DUE_DATE = "Due Date"
    FIELD_STATUS = "Status"
    FIELD_CLIENT = "Client"
    FIELD_PLATFORM = "Platform"
    FIELD_NOTES = "Notes"

    STATUS_COMPLETE = "Complete"

    def __init__(self, airtable_connector):
        """
        Args:
            airtable_connector: An initialized AirtableConnector instance.
        """
        self._airtable = airtable_connector
        self.available = airtable_connector.available
        self._startup_flags: list[str] = []

        if self.available:
            flags = self._auto_flag_on_load()
            if flags:
                self._startup_flags.extend(flags)

    # ── Public API ──────────────────────────────────────────────────────────

    def get_due_today(self) -> list[dict]:
        """Return all content items due today (not yet complete)."""
        all_items = self._get_all_incomplete()
        today = datetime.now(timezone.utc).date()
        return [
            item for item in all_items
            if self._parse_due_date(item.get(self.FIELD_DUE_DATE)) == today
        ]

    def get_due_this_week(self) -> list[dict]:
        """Return all content items due within the next 7 days (not yet complete)."""
        all_items = self._get_all_incomplete()
        today = datetime.now(timezone.utc).date()
        week_out = today + timedelta(days=7)
        return [
            item for item in all_items
            if today <= (self._parse_due_date(item.get(self.FIELD_DUE_DATE)) or today) <= week_out
        ]

    def get_overdue(self) -> list[dict]:
        """Return all content items past their due date (not yet complete)."""
        all_items = self._get_all_incomplete()
        today = datetime.now(timezone.utc).date()
        return [
            item for item in all_items
            if (self._parse_due_date(item.get(self.FIELD_DUE_DATE)) or today) < today
        ]

    def mark_complete(self, record_id: str) -> dict:
        """Mark a content schedule item as complete in Airtable."""
        if not self.available:
            return {"error": "Airtable not connected."}

        table = self._airtable._base.table(self._airtable.table_names["content_schedule"])
        try:
            result = table.update(record_id, {self.FIELD_STATUS: self.STATUS_COMPLETE})
            return self._airtable._flatten(result)
        except Exception as e:
            return {"error": str(e)}

    def get_all(self) -> list[dict]:
        """Return all content schedule records (complete and incomplete)."""
        return self._airtable.get_content_schedule()

    def format_item(self, item: dict) -> str:
        """Return a clean one-line display string for a content item."""
        title = item.get(self.FIELD_TITLE, "Untitled")
        client = item.get(self.FIELD_CLIENT, "")
        platform = item.get(self.FIELD_PLATFORM, "")
        due = item.get(self.FIELD_DUE_DATE, "")
        status = item.get(self.FIELD_STATUS, "")

        parts = [title]
        if client:
            parts.append(f"[{client}]")
        if platform:
            parts.append(f"• {platform}")
        if due:
            parts.append(f"• Due {due}")
        if status:
            parts.append(f"• {status}")

        return " ".join(parts)

    # ── Startup Flags ────────────────────────────────────────────────────────

    def _auto_flag_on_load(self) -> list[str]:
        """Check for overdue or due-today items and return flag strings."""
        flags = []
        try:
            overdue = self.get_overdue()
            due_today = self.get_due_today()

            if overdue:
                titles = ", ".join(
                    item.get(self.FIELD_TITLE, "Untitled") for item in overdue[:3]
                )
                suffix = f" (+{len(overdue) - 3} more)" if len(overdue) > 3 else ""
                flags.append(f"Content overdue: {titles}{suffix}")

            if due_today:
                titles = ", ".join(
                    item.get(self.FIELD_TITLE, "Untitled") for item in due_today[:3]
                )
                flags.append(f"Content due today: {titles}")

        except Exception as e:
            flags.append(f"Content schedule check failed: {e}")

        return flags

    # ── Helpers ─────────────────────────────────────────────────────────────

    def _get_all_incomplete(self) -> list[dict]:
        """Return all schedule items that are not marked complete."""
        all_items = self.get_all()
        return [
            item for item in all_items
            if item.get(self.FIELD_STATUS, "").strip().lower() != self.STATUS_COMPLETE.lower()
        ]

    @staticmethod
    def _parse_due_date(date_str: str):
        """Parse Airtable date string (YYYY-MM-DD) to a date object."""
        if not date_str:
            return None
        try:
            return datetime.strptime(date_str[:10], "%Y-%m-%d").date()
        except ValueError:
            return None
