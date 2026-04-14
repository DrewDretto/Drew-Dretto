# connectors/__init__.py
# Each connector is imported lazily — missing API keys produce warnings, not crashes.

from .calendar import CalendarConnector
from .airtable import AirtableConnector
from .email import EmailConnector
from .higgsfield import HiggsfieldConnector
from .content_schedule import ContentScheduleConnector
from .voice_output import VoiceConnector

__all__ = [
    "CalendarConnector",
    "AirtableConnector",
    "EmailConnector",
    "HiggsfieldConnector",
    "ContentScheduleConnector",
    "VoiceConnector",
]
