"""
connectors/calendar.py
Google Calendar connector for RAWZ Jarvis.

Requires:
  - GOOGLE_CALENDAR_CREDENTIALS in .env (path to OAuth credentials JSON)
  - google-auth, google-auth-oauthlib, google-api-python-client packages

On first run, opens a browser window for OAuth consent and saves a token
file (calendar_token.json) for subsequent runs.
"""

import os
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

# ── lazy import so Jarvis boots even without the package installed ──────────
try:
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build
    _GOOGLE_AVAILABLE = True
except ImportError:
    _GOOGLE_AVAILABLE = False

SCOPES = ["https://www.googleapis.com/auth/calendar"]
TOKEN_FILE = "calendar_token.json"


class CalendarConnector:
    """Wraps Google Calendar API with graceful degradation when unconfigured."""

    def __init__(self, credentials_path: str = None, calendar_id: str = "primary"):
        self.calendar_id = calendar_id
        self.service = None
        self.available = False
        self._startup_flags: list[str] = []

        creds_path = credentials_path or os.getenv("GOOGLE_CALENDAR_CREDENTIALS", "credentials.json")

        if not _GOOGLE_AVAILABLE:
            self._startup_flags.append(
                "Calendar offline — google-api-python-client not installed. Run: pip install google-api-python-client google-auth-oauthlib"
            )
            return

        if not Path(creds_path).exists():
            self._startup_flags.append(
                f"Calendar offline — credentials file not found at '{creds_path}'. See SETUP.md."
            )
            return

        try:
            self.service = self._authenticate(creds_path)
            self.available = True
        except Exception as e:
            self._startup_flags.append(f"Calendar offline — auth failed: {e}")

    # ── Authentication ──────────────────────────────────────────────────────

    def _authenticate(self, creds_path: str):
        """Run OAuth flow (browser) on first use; reuse token thereafter."""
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

        return build("calendar", "v3", credentials=creds)

    # ── Public API ──────────────────────────────────────────────────────────

    def get_todays_events(self) -> list[dict]:
        """Return all events scheduled for today."""
        if not self.available:
            return []

        now = datetime.now(timezone.utc)
        start_of_day = now.replace(hour=0, minute=0, second=0, microsecond=0)
        end_of_day = start_of_day + timedelta(days=1)

        return self._fetch_events(start_of_day, end_of_day)

    def get_week_schedule(self) -> list[dict]:
        """Return all events for the next 7 days."""
        if not self.available:
            return []

        start = datetime.now(timezone.utc)
        end = start + timedelta(days=7)
        return self._fetch_events(start, end)

    def find_available_slots(self, duration_minutes: int = 60) -> list[dict]:
        """
        Find open time slots today and tomorrow of at least duration_minutes.
        Returns a list of {'start': datetime, 'end': datetime} dicts.
        """
        if not self.available:
            return []

        events = self.get_week_schedule()
        busy = [
            (
                self._parse_dt(e["start"].get("dateTime", e["start"].get("date"))),
                self._parse_dt(e["end"].get("dateTime", e["end"].get("date"))),
            )
            for e in events
            if e["start"].get("dateTime")  # skip all-day events
        ]

        slots = []
        now = datetime.now(timezone.utc)
        # Check next 2 business days, 9 AM – 6 PM
        for day_offset in range(2):
            day = now.date() + timedelta(days=day_offset)
            window_start = datetime(day.year, day.month, day.day, 9, 0, tzinfo=timezone.utc)
            window_end = datetime(day.year, day.month, day.day, 18, 0, tzinfo=timezone.utc)

            current = max(window_start, now)
            for busy_start, busy_end in sorted(busy):
                if busy_start > current:
                    gap_minutes = (busy_start - current).seconds // 60
                    if gap_minutes >= duration_minutes:
                        slots.append({"start": current, "end": busy_start})
                current = max(current, busy_end)

            # Check after last event
            if current < window_end:
                gap_minutes = (window_end - current).seconds // 60
                if gap_minutes >= duration_minutes:
                    slots.append({"start": current, "end": window_end})

        return slots

    def schedule_event(self, title: str, start_dt: datetime, duration_minutes: int = 60) -> dict:
        """Create a calendar event and return the created event object."""
        if not self.available:
            return {"error": "Calendar not connected."}

        end_dt = start_dt + timedelta(minutes=duration_minutes)
        event = {
            "summary": title,
            "start": {"dateTime": start_dt.isoformat(), "timeZone": "America/Los_Angeles"},
            "end": {"dateTime": end_dt.isoformat(), "timeZone": "America/Los_Angeles"},
        }
        result = (
            self.service.events()
            .insert(calendarId=self.calendar_id, body=event)
            .execute()
        )
        return result

    def get_upcoming_48h_flags(self) -> list[dict]:
        """Return events in the next 48 hours that warrant a flag."""
        if not self.available:
            return []

        start = datetime.now(timezone.utc)
        end = start + timedelta(hours=48)
        events = self._fetch_events(start, end)
        # Flag events with keywords suggesting importance
        keywords = ["deadline", "pitch", "review", "payment", "contract", "call", "meeting"]
        flagged = []
        for e in events:
            summary = e.get("summary", "").lower()
            if any(kw in summary for kw in keywords):
                flagged.append(e)
        return flagged

    # ── Helpers ─────────────────────────────────────────────────────────────

    def _fetch_events(self, start: datetime, end: datetime) -> list[dict]:
        result = (
            self.service.events()
            .list(
                calendarId=self.calendar_id,
                timeMin=start.isoformat(),
                timeMax=end.isoformat(),
                singleEvents=True,
                orderBy="startTime",
            )
            .execute()
        )
        return result.get("items", [])

    @staticmethod
    def _parse_dt(dt_str: str) -> datetime:
        """Parse ISO datetime string to datetime object."""
        if "T" in dt_str:
            return datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
        # All-day event — treat as midnight UTC
        d = datetime.strptime(dt_str, "%Y-%m-%d")
        return d.replace(tzinfo=timezone.utc)

    def format_event_for_display(self, event: dict) -> str:
        """Return a clean one-line string for a calendar event."""
        summary = event.get("summary", "Untitled")
        start = event["start"].get("dateTime") or event["start"].get("date", "")
        if "T" in start:
            dt = self._parse_dt(start)
            time_str = dt.strftime("%-I:%M %p")
        else:
            time_str = "All day"
        return f"{time_str} — {summary}"
