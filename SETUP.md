# RAWZ Jarvis — Setup Guide

Everything you need to get Jarvis running from scratch.

---

## Prerequisites

- Python 3.10 or higher
- A terminal (Mac Terminal, iTerm, or VS Code terminal)
- Accounts on: Anthropic, Google Cloud, Airtable, ElevenLabs (optional)

---

## Step 1 — Clone and Install

```bash
# From the project folder
pip install -r requirements.txt
```

If you want voice output:
```bash
pip install elevenlabs
```

---

## Step 2 — Create Your `.env` File

```bash
cp .env.template .env
```

Then open `.env` and fill in the values. Instructions for each key below.

---

## Step 3 — API Keys

### Anthropic (Claude) — REQUIRED

1. Go to [console.anthropic.com](https://console.anthropic.com/)
2. Sign in → API Keys → Create Key
3. Copy the key and paste it into `.env`:
   ```
   ANTHROPIC_API_KEY=sk-ant-...
   ```

---

### Airtable — for leads, clients, content schedule

**API Key:**
1. Go to [airtable.com/create/tokens](https://airtable.com/create/tokens)
2. Click "Create new token"
3. Give it a name (e.g., "Jarvis")
4. Add scopes: `data.records:read`, `data.records:write`
5. Add access to your base(s)
6. Copy the token into `.env`:
   ```
   AIRTABLE_API_KEY=pat...
   ```

**Base ID:**
1. Open your Airtable base in a browser
2. Look at the URL: `https://airtable.com/appXXXXXXXXXXXXXX/...`
3. The part starting with `app` is your Base ID
4. Paste it into `.env`:
   ```
   AIRTABLE_BASE_ID=appXXXXXXXXXXXXXX
   ```
   Or add it directly to `config.json` under your client's `airtable_base_id` field.

**Table Names:**
By default, Jarvis looks for tables named:
- `Leads`
- `Clients`
- `Content Schedule`

If your tables have different names, update them in `config.json` under `airtable_tables`:
```json
"airtable_tables": {
  "leads": "Your Leads Table Name",
  "clients": "Your Clients Table Name",
  "content_schedule": "Your Content Schedule Table Name"
}
```

**Required fields in Leads table:**
- `Name` or `Lead Name` — lead's name
- `Status` — e.g., "New", "Contacted", "Qualified"
- `Created Time` — auto-set by Airtable
- `Email Opens` — number field (if you track email opens)

**Required fields in Content Schedule table:**
- `Title` — content item name
- `Due Date` — date field
- `Status` — e.g., "Not Started", "In Progress", "Complete"
- `Client` — text or linked field
- `Platform` — e.g., "Instagram", "YouTube"

---

### Google Calendar + Gmail — OAuth Setup

Google uses OAuth — you download credentials once, then authenticate in a browser.

**Step 1: Create a Google Cloud project**
1. Go to [console.cloud.google.com](https://console.cloud.google.com/)
2. Click "New Project" — name it "RAWZ Jarvis" or anything
3. Select the project

**Step 2: Enable the APIs**
1. Go to "APIs & Services" → "Library"
2. Search for and enable:
   - **Google Calendar API**
   - **Gmail API**

**Step 3: Create OAuth credentials**
1. Go to "APIs & Services" → "Credentials"
2. Click "Create Credentials" → "OAuth client ID"
3. If prompted, configure the OAuth consent screen first:
   - User Type: External
   - App name: "RAWZ Jarvis"
   - Add your email as a test user
4. Application type: **Desktop app**
5. Name it "Jarvis"
6. Download the JSON file
7. Save it as `credentials.json` in your project root (same folder as `jarvis.py`)

**Step 4: Set the path in `.env`**
```
GOOGLE_CALENDAR_CREDENTIALS=credentials.json
GOOGLE_GMAIL_CREDENTIALS=credentials.json
```
(You can use the same file for both — just make sure both API scopes are enabled.)

**Step 5: First-run authentication**
- The first time you run Jarvis, a browser window will open
- Sign in with your Google account
- Click "Allow" to grant Calendar and Gmail access
- Two token files will be saved (`calendar_token.json`, `gmail_token.json`)
- Future runs will use these tokens automatically — no browser needed

> **Note:** If you see a "This app isn't verified" warning from Google, click
> "Advanced" → "Go to RAWZ Jarvis (unsafe)". This is expected for personal
> OAuth apps that haven't been through Google's verification process.

---

### ElevenLabs — Voice Output (optional)

Only needed if you want to run `python jarvis.py --voice`.

1. Create an account at [elevenlabs.io](https://elevenlabs.io/)
2. Go to Profile → API Key → copy it
3. Paste into `.env`:
   ```
   ELEVENLABS_API_KEY=...
   ```
4. Optionally set a voice ID:
   - Browse voices at [elevenlabs.io/voice-library](https://elevenlabs.io/voice-library)
   - Click a voice → copy the Voice ID from the URL or settings
   - Paste into `.env`:
     ```
     ELEVENLABS_VOICE_ID=ErXwobaYiN019PkySvjV
     ```
   - Default voice (if blank): Antoni — deep, calm, assured

---

## Step 4 — Configure `config.json`

Open `config.json` and fill in your details:

```json
{
  "default_client": "drew",
  "clients": {
    "drew": {
      "name": "Drew",
      "business": "Creator's Isle LLC",
      "airtable_base_id": "appXXXXXXXXXXXXXX",
      "calendar_id": "primary",
      "email": "drew@creatorsisle.com",
      "content_style": "cinematic, high contrast, premium brand aesthetic",
      "active_clients": ["Speed Vegas", "Casey Zeman", "Ozama"],
      "airtable_tables": {
        "leads": "Leads",
        "clients": "Clients",
        "content_schedule": "Content Schedule"
      },
      "voice_id": ""
    }
  }
}
```

- `calendar_id`: Use `"primary"` for your main Google calendar, or paste a specific calendar ID from Google Calendar settings
- `active_clients`: The client accounts you currently manage — used for prompt generation and context

---

## Step 5 — First Run

```bash
python jarvis.py
```

Jarvis will:
1. Initialize all connectors and report which are online
2. Run the morning briefing (pulls from all connected sources)
3. Drop into the conversational loop

**With voice:**
```bash
python jarvis.py --voice
```

**Skip the briefing (e.g., for a second session in the same day):**
```bash
python jarvis.py --no-briefing
```

**For a different client:**
```bash
python jarvis.py --client speedvegas
```

---

## Step 6 — Add a New Client

Adding a new client is a single config change. No code required.

1. Open `config.json`
2. Add a new entry under `"clients"`:

```json
{
  "default_client": "drew",
  "clients": {
    "drew": { ... },

    "speedvegas": {
      "name": "Alex",
      "business": "Speed Vegas",
      "airtable_base_id": "appYYYYYYYYYYYYYY",
      "calendar_id": "primary",
      "email": "alex@speedvegas.com",
      "content_style": "high-octane, motorsport, dramatic action, bold color",
      "active_clients": ["Speed Vegas"],
      "airtable_tables": {
        "leads": "Leads",
        "clients": "Clients",
        "content_schedule": "Content Schedule"
      },
      "voice_id": ""
    }
  }
}
```

3. Add the new client's API keys to `.env` (or use separate `.env` files per client):
   ```
   SPEEDVEGAS_AIRTABLE_BASE_ID=appYYYYYYYYYYYYYY
   ```
   Then reference them in the config or via environment overrides.

4. Run:
   ```bash
   python jarvis.py --client speedvegas
   ```

Same Jarvis system. Different data. Different name. Fully isolated.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `anthropic not installed` | `pip install anthropic` |
| `ANTHROPIC_API_KEY not set` | Add it to `.env` |
| `Calendar offline — credentials file not found` | Download `credentials.json` from Google Cloud Console |
| `Airtable offline — AIRTABLE_API_KEY not set` | Add `AIRTABLE_API_KEY` to `.env` |
| `google-api-python-client not installed` | `pip install google-api-python-client google-auth-oauthlib` |
| `pyairtable not installed` | `pip install pyairtable` |
| `elevenlabs not installed` | `pip install elevenlabs` |
| Google OAuth "app not verified" warning | Click Advanced → Go to app (unsafe) — expected for personal apps |
| Token expired | Delete `calendar_token.json` or `gmail_token.json` and re-run |

---

## File Structure Reference

```
jarvis.py                  ← Main entry point
jarvis_persona.md          ← Jarvis voice and behavior definition
config.json                ← Client configurations
.env                       ← Your API keys (never commit this)
.env.template              ← Template to share without secrets
requirements.txt           ← Python dependencies
SETUP.md                   ← This file

connectors/
  __init__.py              ← Package init
  calendar.py              ← Google Calendar
  airtable.py              ← Airtable (leads, clients)
  email.py                 ← Gmail
  higgsfield.py            ← Prompt generator (no API needed)
  content_schedule.py      ← Content schedule logic (wraps Airtable)
  voice_output.py          ← ElevenLabs TTS

credentials.json           ← Google OAuth credentials (download from GCloud)
calendar_token.json        ← Auto-generated after first Calendar auth
gmail_token.json           ← Auto-generated after first Gmail auth
```

> **Never commit `.env`, `credentials.json`, `calendar_token.json`, or `gmail_token.json` to git.**
> Add them to `.gitignore`.

---

*RAWZ Jarvis — built for Creator's Isle LLC*
