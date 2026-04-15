#!/usr/bin/env python3
"""
web_app.py
RAWZ Jarvis — Web interface (Flask).

Run:  python web_app.py
Open: http://localhost:5000
"""

import os
import json
import re
from pathlib import Path
from datetime import datetime, timedelta

from flask import Flask, render_template, request, jsonify
from dotenv import load_dotenv
import anthropic

from connectors.calendar import CalendarConnector
from connectors.airtable import AirtableConnector
from connectors.email import EmailConnector
from connectors.higgsfield import HiggsfieldConnector
from connectors.content_schedule import ContentScheduleConnector

load_dotenv()

app = Flask(__name__)

CONFIG_FILE = Path("config.json")
PERSONA_FILE = Path("jarvis_persona.md")
MODEL = "claude-opus-4-6"

# ── Global state (single-user local app) ─────────────────────────────────────
_history  = []
_cal = _at = _em = _hf = _cs = None
_cfg      = {}
_claude   = None
_ready    = False

# ── Intent patterns ───────────────────────────────────────────────────────────
INTENTS = [
    (r"\b(tomorrow|next week|this week|schedule|calendar|events?|meetings?|calls?)\b", "calendar"),
    (r"\b(available|free slot|open time|book|schedule (a|an|the))\b",                 "calendar_slots"),
    (r"\b(leads?|pipeline|prospects?|hot leads?)\b",                                  "leads"),
    (r"\b(clients?|accounts?)\b",                                                     "clients"),
    (r"\b(content|posts?|video|deliverable).*(due|overdue|this week|today|schedule)\b","content"),
    (r"\b(due|overdue|content schedule|what.*(due|scheduled))\b",                     "content"),
    (r"\b(email|gmail|unread|inbox|messages?|threads?)\b",                            "email"),
    (r"\b(draft|write|compose|send) .*(email|message|note|reply)\b",                  "draft_email"),
    (r"\b(higgsfield|image prompt|photo prompt|picture prompt)\b",                    "higgsfield_image"),
    (r"\b(video prompt|kling|motion prompt|scene prompt)\b",                          "higgsfield_video"),
    (r"\b(prompt for|generate (a |an |)prompt|rawz prompt)\b",                        "higgsfield_image"),
    (r"\b(help|what can you|commands|capabilities)\b",                                "help"),
    (r"\b(briefing|morning brief|status update|catch me up)\b",                       "briefing"),
]


# ── Boot ──────────────────────────────────────────────────────────────────────

def _boot():
    """Initialize connectors and seed conversation — runs once."""
    global _history, _cal, _at, _em, _hf, _cs, _cfg, _claude, _ready
    if _ready:
        return

    with open(CONFIG_FILE) as f:
        full = json.load(f)
    key  = full.get("default_client", "drew")
    _cfg = full["clients"][key]

    _claude = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY", ""))

    _cal = CalendarConnector(calendar_id=_cfg.get("calendar_id", "primary"))
    _at  = AirtableConnector(
        base_id=_cfg.get("airtable_base_id") or os.getenv("AIRTABLE_BASE_ID", ""),
        table_names=_cfg.get("airtable_tables"),
    )
    _em  = EmailConnector()
    _hf  = HiggsfieldConnector()
    _cs  = ContentScheduleConnector(_at)

    persona = PERSONA_FILE.read_text() if PERSONA_FILE.exists() else (
        "You are Jarvis, a calm and sharp AI operator for Drew at Creator's Isle LLC."
    )

    _history = [{
        "role": "user",
        "content": (
            f"[SYSTEM CONTEXT — not a user message]\n\n{persona}\n\n"
            f"Client: {_cfg.get('name','Drew')} / {_cfg.get('business','')}\n"
            f"Active clients: {', '.join(_cfg.get('active_clients',[]))}\n"
            f"Content style: {_cfg.get('content_style','')}\n\n"
            "You are live on the web interface. Acknowledge in one short sentence."
        ),
    }]
    seed = _claude.messages.create(model=MODEL, max_tokens=80, messages=_history)
    _history.append({"role": "assistant", "content": seed.content[0].text})
    _ready = True


# ── Intent + context helpers ──────────────────────────────────────────────────

def _detect_intent(text):
    for pattern, intent in INTENTS:
        if re.search(pattern, text, re.IGNORECASE):
            return intent
    return "general"


def _extract_entities(text):
    ents = {}
    for c in _cfg.get("active_clients", []):
        if c.lower() in text.lower():
            ents["client_name"] = c
            break
    m = re.search(r"(?:to|for)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)", text)
    if m:
        ents["recipient_name"] = m.group(1)
    m = re.search(r"(?:about|re:|regarding)\s+(.+?)(?:\.|$)", text, re.IGNORECASE)
    if m:
        ents["subject_hint"] = m.group(1).strip()
    for s in ["cinematic","dark","premium","energetic","editorial","golden","urban"]:
        if s in text.lower():
            ents["style"] = s
            break
    return ents


def _build_context(intent, ents, user_input):
    parts = [f"User request: {user_input}"]

    if intent == "calendar":
        if not _cal.available:
            parts.append("Calendar: offline.")
        elif "tomorrow" in user_input.lower():
            tomorrow = (datetime.now().date() + timedelta(days=1)).isoformat()
            evts = [e for e in _cal.get_week_schedule()
                    if e.get("start",{}).get("dateTime","")[:10] == tomorrow
                    or e.get("start",{}).get("date","") == tomorrow]
            lines = [_cal.format_event_for_display(e) for e in evts]
            parts.append("Tomorrow:\n" + ("\n".join(lines) if lines else "Nothing scheduled."))
        else:
            evts  = _cal.get_todays_events()
            lines = [_cal.format_event_for_display(e) for e in evts]
            parts.append("Today:\n" + ("\n".join(lines) if lines else "Nothing today."))

    elif intent == "calendar_slots":
        m   = re.search(r"(\d+)\s*(hour|hr|minute|min)", user_input, re.IGNORECASE)
        dur = 60
        if m:
            n = int(m.group(1))
            dur = n * 60 if "hour" in m.group(2).lower() or "hr" in m.group(2).lower() else n
        slots = _cal.find_available_slots(dur) if _cal.available else []
        lines = [f"{s['start'].strftime('%-I:%M %p')} – {s['end'].strftime('%-I:%M %p')}" for s in slots[:5]]
        parts.append(f"Available {dur}min slots:\n" + ("\n".join(lines) if lines else "None found."))

    elif intent == "leads":
        leads = _at.get_leads()      if _at.available else []
        hot   = _at.flag_hot_leads() if _at.available else []
        hot_names = ", ".join(
            l.get("Name", l.get("Lead Name","?")) + f" ({', '.join(l.get('_hot_reason',[]))})"
            for l in hot[:5]
        ) or "none"
        parts.append(f"Leads: {len(leads)} total, {len(hot)} hot.\nHot: {hot_names}")

    elif intent == "clients":
        clients = _at.get_clients() if _at.available else []
        names   = [c.get("Name", c.get("Client Name","?")) for c in clients]
        parts.append(f"Clients ({len(clients)}): {', '.join(names) or 'none'}")

    elif intent == "content":
        if not _cs.available:
            parts.append("Content schedule: Airtable offline.")
        else:
            ov = _cs.get_overdue()
            td = _cs.get_due_today()
            wk = _cs.get_due_this_week()
            parts.append(
                f"Overdue ({len(ov)}): "   + (", ".join(_cs.format_item(i) for i in ov[:3]) or "none") + "\n" +
                f"Due today ({len(td)}): " + (", ".join(_cs.format_item(i) for i in td[:3]) or "none") + "\n" +
                f"This week ({len(wk)}): " + (", ".join(_cs.format_item(i) for i in wk[:5]) or "none")
            )

    elif intent == "email":
        if not _em.available:
            parts.append("Email: Gmail offline.")
        else:
            subjects = [u.get("subject","?") for u in _em.flag_urgent()[:3]]
            parts.append(
                f"Email: {_em.get_unread_count()} unread, "
                f"{len(_em.flag_urgent())} urgent.\n"
                f"Urgent subjects: {', '.join(subjects) or 'none'}"
            )

    elif intent == "draft_email":
        parts.append(
            f"Draft an email.\nTo: {ents.get('recipient_name','?')}\n"
            f"About: {ents.get('subject_hint','?')}\n"
            f"Client context: {', '.join(_cfg.get('active_clients',[]))}\n"
            "Voice: direct, confident, brief. Format ready to paste into Gmail."
        )

    elif intent in ("higgsfield_image", "higgsfield_video"):
        client = ents.get("client_name", (_cfg.get("active_clients") or ["Unknown"])[0])
        style  = ents.get("style", "premium")
        if intent == "higgsfield_video":
            prompt = _hf.generate_video_prompt(client_name=client, scene=user_input, style=style)
        else:
            prompt = _hf.generate_image_prompt(
                client_name=client, subject=user_input, style=style,
                additional_details=f"Brand style: {_cfg.get('content_style','')}"
            )
        parts.append(f"Generated prompt:\n{prompt}")

    elif intent == "help":
        parts.append(
            "Available: calendar, leads, content schedule, email, "
            "draft email, higgsfield/kling prompt, morning briefing."
        )

    return "\n\n".join(parts)


def _briefing_context():
    rows = []
    if _at.available:
        leads = _at.get_leads()
        hot   = _at.flag_hot_leads()
        rows.append(
            f"LEADS: {len(leads)} total, {len(hot)} hot. " +
            (", ".join(l.get("Name", l.get("Lead Name","?")) + f" ({', '.join(l.get('_hot_reason',[]))})"
                       for l in hot[:5]) or "none hot")
        )
    else:
        rows.append("LEADS: Airtable offline.")

    if _cal.available:
        evts  = _cal.get_todays_events()
        lines = [_cal.format_event_for_display(e) for e in evts]
        rows.append("SCHEDULE:\n" + ("\n".join(lines) if lines else "No events today."))
    else:
        rows.append("SCHEDULE: Calendar offline.")

    if _cs.available:
        rows.append(
            f"CONTENT: {len(_cs.get_overdue())} overdue, "
            f"{len(_cs.get_due_today())} due today, "
            f"{len(_cs.get_due_this_week())} this week."
        )
    else:
        rows.append("CONTENT: Airtable offline.")

    if _em.available:
        rows.append(f"EMAIL: {_em.get_unread_count()} unread, {len(_em.flag_urgent())} urgent.")
    else:
        rows.append("EMAIL: Gmail offline.")

    return "\n".join(rows)


def _ask_claude(user_msg, context=""):
    """Send a message to Claude and return the response text."""
    global _history
    full = f"{context}\n\n---\n\nRespond to Drew now." if context else user_msg
    _history.append({"role": "user", "content": full})
    r    = _claude.messages.create(model=MODEL, max_tokens=2048, messages=_history)
    text = r.content[0].text
    _history.append({"role": "assistant", "content": text})
    return text


# ── Routes ────────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    _boot()
    return render_template("index.html")


@app.route("/api/status")
def api_status():
    _boot()
    return jsonify({
        "calendar":   _cal.available,
        "airtable":   _at.available,
        "email":      _em.available,
        "higgsfield": _hf.available,
    })


@app.route("/api/briefing", methods=["POST"])
def api_briefing():
    _boot()
    ctx    = _briefing_context()
    prompt = (
        f"It is {datetime.now().strftime('%A, %B %-d at %-I:%M %p')}.\n\n"
        f"Data from connected systems:\n{ctx}\n\n"
        "Deliver the morning briefing — spoken-style, tight, no fluff. "
        "Lead with the most important thing. "
        "Use the format: LEADS, SCHEDULE, CONTENT, EMAIL, FLAGS."
    )
    return jsonify({"response": _ask_claude(prompt)})


@app.route("/api/chat", methods=["POST"])
def api_chat():
    _boot()
    user_input = request.json.get("message", "").strip()
    if not user_input:
        return jsonify({"error": "Empty message"}), 400

    intent = _detect_intent(user_input)
    ents   = _extract_entities(user_input)
    try:
        ctx = _build_context(intent, ents, user_input)
    except Exception as e:
        ctx = f"[Context error: {e}]"

    return jsonify({"response": _ask_claude(user_input, context=ctx)})


if __name__ == "__main__":
    print("\n  RAWZ Jarvis — Web Interface")
    print("  Open: http://localhost:5000\n")
    app.run(debug=False, host="0.0.0.0", port=5000)
