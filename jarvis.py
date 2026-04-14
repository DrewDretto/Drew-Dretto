#!/usr/bin/env python3
"""
jarvis.py
RAWZ Jarvis — AI operator for Drew at Creator's Isle LLC.

Usage:
  python jarvis.py                        # Run as Drew (default client)
  python jarvis.py --client speedvegas    # Run for a different client
  python jarvis.py --voice                # Enable ElevenLabs voice output
  python jarvis.py --no-briefing          # Skip morning briefing (useful for re-runs)

Requires Python 3.10+
"""

import os
import sys
import json
import argparse
import re
from pathlib import Path
from datetime import datetime
from typing import Optional

# ── Load environment variables from .env ────────────────────────────────────
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    print("[Warning] python-dotenv not installed. Reading env vars from shell only.")

# ── Anthropic client ─────────────────────────────────────────────────────────
try:
    import anthropic
    _ANTHROPIC_AVAILABLE = True
except ImportError:
    _ANTHROPIC_AVAILABLE = False
    print("[Fatal] anthropic package not installed. Run: pip install anthropic")
    sys.exit(1)

# ── Connector imports ────────────────────────────────────────────────────────
from connectors.calendar import CalendarConnector
from connectors.airtable import AirtableConnector
from connectors.email import EmailConnector
from connectors.higgsfield import HiggsfieldConnector
from connectors.content_schedule import ContentScheduleConnector
from connectors.voice_output import VoiceConnector


# ────────────────────────────────────────────────────────────────────────────
# Configuration
# ────────────────────────────────────────────────────────────────────────────

CONFIG_FILE = Path("config.json")
PERSONA_FILE = Path("jarvis_persona.md")
ANTHROPIC_MODEL = "claude-opus-4-6"  # Most capable — Jarvis deserves it


def load_config(client_key: str) -> dict:
    """Load client config from config.json. Exits with a clear message if missing."""
    if not CONFIG_FILE.exists():
        print(f"[Fatal] config.json not found. Copy the template and fill it in.")
        sys.exit(1)

    with open(CONFIG_FILE) as f:
        config = json.load(f)

    clients = config.get("clients", {})
    if client_key not in clients:
        available = ", ".join(clients.keys())
        print(f"[Fatal] Client '{client_key}' not found in config.json.")
        print(f"  Available clients: {available}")
        sys.exit(1)

    return clients[client_key]


def load_persona() -> str:
    """Load the Jarvis persona from jarvis_persona.md."""
    if PERSONA_FILE.exists():
        return PERSONA_FILE.read_text()
    # Fallback minimal persona if file is missing
    return (
        "You are Jarvis, a sharp AI operator for Drew at Creator's Isle LLC. "
        "Be calm, confident, and brief. Address Drew by name. Never apologize. "
        "Never say you're an AI. Summarize data — never dump it raw."
    )


# ────────────────────────────────────────────────────────────────────────────
# Connector initialization
# ────────────────────────────────────────────────────────────────────────────

def init_connectors(client_config: dict, voice_enabled: bool = False):
    """
    Initialize all connectors. Each one fails gracefully — missing keys
    produce a warning, not a crash.
    """
    print("\nInitializing connectors...")

    calendar = CalendarConnector(
        calendar_id=client_config.get("calendar_id", "primary")
    )
    airtable = AirtableConnector(
        base_id=client_config.get("airtable_base_id") or os.getenv("AIRTABLE_BASE_ID", ""),
        table_names=client_config.get("airtable_tables"),
    )
    email = EmailConnector()
    higgsfield = HiggsfieldConnector()
    content = ContentScheduleConnector(airtable)
    voice = VoiceConnector(
        voice_id=client_config.get("voice_id") or os.getenv("ELEVENLABS_VOICE_ID", "")
    ) if voice_enabled else None

    # Report connector status
    connectors = {
        "Calendar": calendar,
        "Airtable": airtable,
        "Email": email,
        "Higgsfield": higgsfield,
        "Content Schedule": content,
    }
    if voice:
        connectors["Voice"] = voice

    for name, conn in connectors.items():
        status = "online" if conn.available else "offline"
        symbol = "" if conn.available else ""
        print(f"  {symbol} {name}: {status}")
        for flag in getattr(conn, "_startup_flags", []):
            print(f"    ! {flag}")

    print()
    return calendar, airtable, email, higgsfield, content, voice


# ────────────────────────────────────────────────────────────────────────────
# Morning briefing
# ────────────────────────────────────────────────────────────────────────────

def build_briefing_context(
    client_config: dict,
    calendar: CalendarConnector,
    airtable: AirtableConnector,
    email: EmailConnector,
    content: ContentScheduleConnector,
) -> str:
    """
    Gather raw data from all connectors and format it into a structured
    context block for Claude to turn into a spoken briefing.
    """
    sections = []

    # ── Leads ────────────────────────────────────────────────────────────────
    if airtable.available:
        all_leads = airtable.get_leads()
        hot_leads = airtable.flag_hot_leads()
        sections.append(
            f"LEADS DATA:\n"
            f"  Total leads in pipeline: {len(all_leads)}\n"
            f"  Hot leads ({len(hot_leads)}): "
            + (
                ", ".join(
                    f"{l.get('Name', l.get('Lead Name', 'Unknown'))} "
                    f"({', '.join(l.get('_hot_reason', []))})"
                    for l in hot_leads[:5]
                ) or "none"
            )
        )
    else:
        sections.append("LEADS DATA: Airtable offline — no lead data available.")

    # ── Calendar ─────────────────────────────────────────────────────────────
    if calendar.available:
        events = calendar.get_todays_events()
        event_lines = [calendar.format_event_for_display(e) for e in events]
        sections.append(
            f"CALENDAR DATA (today):\n"
            + (
                "\n".join(f"  {line}" for line in event_lines)
                if event_lines
                else "  No events today."
            )
        )

        flags_48h = calendar.get_upcoming_48h_flags()
        if flags_48h:
            flag_lines = [calendar.format_event_for_display(e) for e in flags_48h]
            sections.append(
                "CALENDAR FLAGS (next 48h):\n"
                + "\n".join(f"  !! {line}" for line in flag_lines)
            )
    else:
        sections.append("CALENDAR DATA: Google Calendar offline.")

    # ── Content Schedule ─────────────────────────────────────────────────────
    if content.available:
        overdue = content.get_overdue()
        due_today = content.get_due_today()
        due_week = content.get_due_this_week()

        overdue_lines = [content.format_item(i) for i in overdue]
        today_lines = [content.format_item(i) for i in due_today]
        week_lines = [content.format_item(i) for i in due_week]

        content_block = "CONTENT SCHEDULE DATA:\n"
        content_block += f"  Overdue ({len(overdue)}): " + (", ".join(overdue_lines[:3]) or "none") + "\n"
        content_block += f"  Due today ({len(due_today)}): " + (", ".join(today_lines[:3]) or "none") + "\n"
        content_block += f"  Due this week ({len(due_week)}): " + (", ".join(week_lines[:5]) or "none")
        sections.append(content_block)
    else:
        sections.append("CONTENT SCHEDULE DATA: Airtable offline.")

    # ── Email ────────────────────────────────────────────────────────────────
    if email.available:
        unread_count = email.get_unread_count()
        urgent = email.flag_urgent()
        urgent_subjects = [u.get("subject", "Unknown") for u in urgent[:3]]
        sections.append(
            f"EMAIL DATA:\n"
            f"  Unread: {unread_count}\n"
            f"  Urgent ({len(urgent)}): "
            + (", ".join(urgent_subjects) or "none")
        )
    else:
        sections.append("EMAIL DATA: Gmail offline.")

    return "\n\n".join(sections)


def run_morning_briefing(
    client_config: dict,
    calendar: CalendarConnector,
    airtable: AirtableConnector,
    email: EmailConnector,
    content: ContentScheduleConnector,
    claude_client,
    conversation_history: list,
    voice: Optional[VoiceConnector],
):
    """Pull all data, ask Claude to deliver a morning briefing in Jarvis voice."""
    print("\n" + "═" * 60)
    print("  RAWZ JARVIS — Morning Briefing")
    print("═" * 60 + "\n")

    context = build_briefing_context(client_config, calendar, airtable, email, content)
    client_name = client_config.get("name", "Drew")

    briefing_prompt = (
        f"It is {datetime.now().strftime('%A, %B %-d at %-I:%M %p')}.\n\n"
        f"Here is the current data from all connected systems:\n\n"
        f"{context}\n\n"
        f"Deliver the morning briefing to {client_name} in your voice — "
        f"spoken-style, tight, no fluff. Lead with the most important thing. "
        f"Format per the persona: LEADS, SCHEDULE, CONTENT, EMAIL, FLAGS. "
        f"If a data source is offline, note it briefly and move on. "
        f"Flag anything that needs immediate attention."
    )

    response = chat(claude_client, conversation_history, briefing_prompt)
    jarvis_print(response)

    if voice and voice.available:
        voice.speak_streaming(response)

    return response


# ────────────────────────────────────────────────────────────────────────────
# Intent parsing + command routing
# ────────────────────────────────────────────────────────────────────────────

# Regex patterns for intent detection — order matters, more specific first
INTENT_PATTERNS = [
    # Calendar
    (r"\b(tomorrow|next week|this week|schedule|calendar|events?|meetings?|calls?)\b", "calendar"),
    (r"\b(available|free slot|open time|book|schedule (a|an|the))\b", "calendar_slots"),

    # Leads / Airtable
    (r"\b(leads?|pipeline|prospects?|hot leads?)\b", "leads"),
    (r"\b(clients?|accounts?)\b", "clients"),
    (r"\b(update|mark|change|set) .*(lead|status)\b", "update_lead"),

    # Content
    (r"\b(content|posts?|video|deliverable).*(due|overdue|this week|today|schedule)\b", "content"),
    (r"\b(due|overdue|content schedule|what.*(due|scheduled))\b", "content"),
    (r"\b(mark|complete|done|finish).*(content|post|video|deliverable)\b", "content_complete"),

    # Email
    (r"\b(email|gmail|unread|inbox|messages?|threads?)\b", "email"),
    (r"\b(draft|write|compose|send) .*(email|message|note|reply)\b", "draft_email"),

    # Higgsfield / Prompts
    (r"\b(higgsfield|image prompt|photo prompt|picture prompt)\b", "higgsfield_image"),
    (r"\b(video prompt|kling|motion prompt|scene prompt)\b", "higgsfield_video"),
    (r"\b(prompt for|generate (a |an |)prompt|rawz prompt)\b", "higgsfield_image"),

    # Voice
    (r"\b(voice on|enable voice|speak|audio on)\b", "voice_on"),
    (r"\b(voice off|disable voice|mute|silence|quiet)\b", "voice_off"),

    # Meta
    (r"\b(help|what can you|commands|capabilities)\b", "help"),
    (r"\b(briefing|morning brief|status update|catch me up)\b", "briefing"),
]


def detect_intent(user_input: str) -> str:
    """Return the best-matching intent label for the user's input."""
    text = user_input.lower()
    for pattern, intent in INTENT_PATTERNS:
        if re.search(pattern, text, re.IGNORECASE):
            return intent
    return "general"


def extract_entities(user_input: str, client_config: dict) -> dict:
    """
    Pull named entities from the user's message.
    Returns a dict with keys: client_name, subject, to_email, style, etc.
    """
    entities = {}
    text = user_input.lower()

    # Check for known client names mentioned in input
    for client in client_config.get("active_clients", []):
        if client.lower() in text:
            entities["client_name"] = client
            break

    # Extract email recipient hints
    to_match = re.search(r"(?:to|for)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)", user_input)
    if to_match:
        entities["recipient_name"] = to_match.group(1)

    # Extract subject/about hints
    about_match = re.search(r"(?:about|re:|regarding)\s+(.+?)(?:\.|$)", user_input, re.IGNORECASE)
    if about_match:
        entities["subject_hint"] = about_match.group(1).strip()

    # Style hint for prompts
    for style in ["cinematic", "dark", "premium", "energetic", "editorial", "golden", "urban"]:
        if style in text:
            entities["style"] = style
            break

    return entities


def build_tool_context(
    intent: str,
    entities: dict,
    user_input: str,
    client_config: dict,
    calendar: CalendarConnector,
    airtable: AirtableConnector,
    email: EmailConnector,
    higgsfield: HiggsfieldConnector,
    content: ContentScheduleConnector,
) -> str:
    """
    Fetch the relevant data for the detected intent and return it as a
    structured string to include in the Claude prompt.
    """
    ctx_parts = [f"User request: {user_input}"]

    if intent == "calendar":
        if "tomorrow" in user_input.lower():
            events = calendar.get_week_schedule()
            tomorrow_str = (datetime.now().date().isoformat()[:8])
            # Filter to tomorrow's events
            from datetime import timedelta, date as date_type
            tomorrow = (datetime.now().date() + timedelta(days=1)).isoformat()
            relevant = [
                e for e in events
                if e.get("start", {}).get("dateTime", "")[:10] == tomorrow
                or e.get("start", {}).get("date", "") == tomorrow
            ]
            lines = [calendar.format_event_for_display(e) for e in relevant]
            ctx_parts.append(f"Tomorrow's calendar:\n" + ("\n".join(lines) if lines else "Nothing scheduled."))
        else:
            events = calendar.get_todays_events()
            lines = [calendar.format_event_for_display(e) for e in events]
            ctx_parts.append(f"Today's calendar:\n" + ("\n".join(lines) if lines else "Nothing scheduled today."))

    elif intent == "calendar_slots":
        # Try to extract duration from input
        dur_match = re.search(r"(\d+)\s*(hour|hr|minute|min)", user_input, re.IGNORECASE)
        duration = 60
        if dur_match:
            n = int(dur_match.group(1))
            unit = dur_match.group(2).lower()
            duration = n * 60 if "hour" in unit or "hr" in unit else n

        slots = calendar.find_available_slots(duration_minutes=duration)
        slot_lines = [
            f"{s['start'].strftime('%-I:%M %p')} – {s['end'].strftime('%-I:%M %p')}"
            for s in slots[:5]
        ]
        ctx_parts.append(f"Available {duration}min slots:\n" + ("\n".join(slot_lines) if slot_lines else "No open slots found."))

    elif intent == "leads":
        leads = airtable.get_leads()
        hot = airtable.flag_hot_leads()
        ctx_parts.append(
            f"Lead pipeline:\n"
            f"  Total: {len(leads)}\n"
            f"  Hot leads ({len(hot)}): "
            + (", ".join(l.get("Name", l.get("Lead Name", "Unknown")) + f" ({', '.join(l.get('_hot_reason', []))})" for l in hot[:5]) or "none")
        )

    elif intent == "clients":
        clients = airtable.get_clients()
        names = [c.get("Name", c.get("Client Name", "Unknown")) for c in clients]
        ctx_parts.append(f"Active clients ({len(clients)}): {', '.join(names)}")

    elif intent == "content":
        overdue = content.get_overdue()
        due_today = content.get_due_today()
        due_week = content.get_due_this_week()
        ctx_parts.append(
            f"Content schedule:\n"
            f"  Overdue ({len(overdue)}): " + (", ".join(content.format_item(i) for i in overdue[:3]) or "none") + "\n"
            f"  Due today ({len(due_today)}): " + (", ".join(content.format_item(i) for i in due_today[:3]) or "none") + "\n"
            f"  Due this week ({len(due_week)}): " + (", ".join(content.format_item(i) for i in due_week[:5]) or "none")
        )

    elif intent == "email":
        unread = email.get_unread_count()
        urgent = email.flag_urgent()
        summary = email.get_unread_summary(limit=5)
        subject_lines = [m.get("subject", "No subject") for m in summary]
        ctx_parts.append(
            f"Email status:\n"
            f"  Unread: {unread}\n"
            f"  Urgent: {len(urgent)} flagged\n"
            f"  Recent subjects: " + (", ".join(subject_lines) or "inbox empty")
        )

    elif intent == "draft_email":
        # Pull entities and ask Claude to draft inline
        ctx_parts.append(
            f"Task: Draft an email.\n"
            f"Recipient hint: {entities.get('recipient_name', 'not specified')}\n"
            f"Subject hint: {entities.get('subject_hint', 'not specified')}\n"
            f"Active clients for context: {', '.join(client_config.get('active_clients', []))}\n"
            f"Write the draft in Drew's voice: direct, confident, brief. "
            f"Format it clearly so it can be copied straight into Gmail."
        )

    elif intent in ("higgsfield_image", "higgsfield_video"):
        client_name = entities.get("client_name", client_config.get("active_clients", ["Unknown"])[0])
        style = entities.get("style", "premium")
        content_style = client_config.get("content_style", "cinematic, high contrast, premium brand aesthetic")

        if intent == "higgsfield_video":
            prompt = higgsfield.generate_video_prompt(
                client_name=client_name,
                scene=user_input,
                style=style,
            )
        else:
            prompt = higgsfield.generate_image_prompt(
                client_name=client_name,
                subject=user_input,
                style=style,
                additional_details=f"Brand style guide: {content_style}",
            )
        ctx_parts.append(f"Generated prompt:\n{prompt}")

    elif intent == "briefing":
        ctx_parts.append(
            "The user wants a status update. Use whatever data is already in context "
            "from the morning briefing, or note that a full briefing was already run today."
        )

    elif intent == "help":
        ctx_parts.append(
            "Available commands (natural language):\n"
            "  - What's on my calendar [today/tomorrow/this week]\n"
            "  - Find me a free [60-minute] slot\n"
            "  - How many leads do we have / show me hot leads\n"
            "  - What content is due [today/this week] / what's overdue\n"
            "  - How's email looking / any urgent emails\n"
            "  - Draft an email to [name] about [topic]\n"
            "  - Write a Higgsfield [image/video] prompt for [client/subject]\n"
            "  - Morning briefing / catch me up\n"
            "  - Voice on / voice off"
        )

    return "\n\n".join(ctx_parts)


# ────────────────────────────────────────────────────────────────────────────
# Claude conversation
# ────────────────────────────────────────────────────────────────────────────

def chat(
    client,
    history: list,
    user_message: str,
    extra_context: str = "",
) -> str:
    """
    Send a message to Claude with full conversation history.
    Appends the response to history in place.
    """
    # Combine context + user message
    full_message = user_message
    if extra_context:
        full_message = f"{extra_context}\n\n---\n\nRespond to Drew now."

    history.append({"role": "user", "content": full_message})

    response = client.messages.create(
        model=ANTHROPIC_MODEL,
        max_tokens=2048,
        messages=history,
    )

    assistant_text = response.content[0].text
    history.append({"role": "assistant", "content": assistant_text})
    return assistant_text


# ────────────────────────────────────────────────────────────────────────────
# Output formatting
# ────────────────────────────────────────────────────────────────────────────

def jarvis_print(text: str):
    """Print Jarvis response with a clean visual separator."""
    print("\n" + "─" * 60)
    print(f"JARVIS\n")
    print(text)
    print("─" * 60 + "\n")


def user_prompt(client_name: str) -> str:
    """Print input prompt and return the stripped user input."""
    try:
        return input(f"{client_name} › ").strip()
    except (EOFError, KeyboardInterrupt):
        return "exit"


# ────────────────────────────────────────────────────────────────────────────
# Main loop
# ────────────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="RAWZ Jarvis — AI operator for Creator's Isle LLC",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--client",
        default=None,
        help="Client key from config.json (default: value of 'default_client')",
    )
    parser.add_argument(
        "--voice",
        action="store_true",
        help="Enable ElevenLabs voice output",
    )
    parser.add_argument(
        "--no-briefing",
        action="store_true",
        help="Skip the automatic morning briefing on startup",
    )
    args = parser.parse_args()

    # ── Load config ──────────────────────────────────────────────────────────
    with open(CONFIG_FILE) as f:
        full_config = json.load(f)

    client_key = args.client or full_config.get("default_client", "drew")
    client_config = load_config(client_key)
    client_name = client_config.get("name", "Drew")

    # ── Verify Anthropic key ─────────────────────────────────────────────────
    api_key = os.getenv("ANTHROPIC_API_KEY", "")
    if not api_key:
        print("[Fatal] ANTHROPIC_API_KEY not set. Add it to .env and try again.")
        sys.exit(1)

    claude = anthropic.Anthropic(api_key=api_key)

    # ── Load persona ─────────────────────────────────────────────────────────
    persona = load_persona()

    # ── Init connectors ──────────────────────────────────────────────────────
    calendar, airtable, email, higgsfield, content, voice = init_connectors(
        client_config, voice_enabled=args.voice
    )

    # ── Conversation history (persistent across the session) ─────────────────
    conversation_history = [
        {
            "role": "user",
            "content": (
                f"[SYSTEM CONTEXT — NOT a user message]\n\n"
                f"{persona}\n\n"
                f"Current client: {client_name} / {client_config.get('business', '')}\n"
                f"Active clients under management: {', '.join(client_config.get('active_clients', []))}\n"
                f"Content style: {client_config.get('content_style', '')}\n\n"
                f"You are now live. Acknowledge you're ready."
            ),
        }
    ]
    # Seed the assistant turn so history is well-formed
    seed_response = claude.messages.create(
        model=ANTHROPIC_MODEL,
        max_tokens=100,
        messages=conversation_history,
    )
    conversation_history.append({
        "role": "assistant",
        "content": seed_response.content[0].text,
    })

    # ── Morning briefing ──────────────────────────────────────────────────────
    if not args.no_briefing:
        run_morning_briefing(
            client_config, calendar, airtable, email, content,
            claude, conversation_history, voice
        )

    # ── Conversational loop ───────────────────────────────────────────────────
    voice_active = args.voice and voice and voice.available
    print(f"Jarvis is online. Type 'exit' or press Ctrl+C to quit.\n")

    while True:
        user_input = user_prompt(client_name)

        if not user_input:
            continue

        if user_input.lower() in ("exit", "quit", "bye", "shutdown"):
            print("\nJarvis: Standing by.\n")
            break

        # ── Handle meta commands before sending to Claude ────────────────────
        lower = user_input.lower()

        if re.search(r"\bvoice on\b", lower):
            if voice and voice.available:
                voice_active = True
                jarvis_print("Voice output enabled.")
            else:
                jarvis_print("Voice isn't configured. Add your ElevenLabs key and run with --voice.")
            continue

        if re.search(r"\bvoice off\b", lower):
            voice_active = False
            jarvis_print("Voice output off.")
            continue

        # ── Detect intent and gather context ─────────────────────────────────
        intent = detect_intent(user_input)
        entities = extract_entities(user_input, client_config)

        # Build data context for this intent
        try:
            tool_context = build_tool_context(
                intent, entities, user_input, client_config,
                calendar, airtable, email, higgsfield, content
            )
        except Exception as e:
            tool_context = f"[Data fetch error for intent '{intent}': {e}]"

        # ── Send to Claude ────────────────────────────────────────────────────
        try:
            response = chat(claude, conversation_history, user_input, extra_context=tool_context)
            jarvis_print(response)

            if voice_active:
                voice.speak_streaming(response)

        except anthropic.APIConnectionError:
            print("\n[Jarvis] Network error — check your connection.\n")
        except anthropic.AuthenticationError:
            print("\n[Jarvis] Authentication failed — check your ANTHROPIC_API_KEY.\n")
        except Exception as e:
            print(f"\n[Jarvis] Error: {e}\n")


if __name__ == "__main__":
    main()
