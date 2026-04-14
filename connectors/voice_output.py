"""
connectors/voice_output.py
ElevenLabs voice output connector for RAWZ Jarvis.

Converts Jarvis text responses to audio and plays them via the system's
default audio device.

Requires:
  - ELEVENLABS_API_KEY in .env
  - ELEVENLABS_VOICE_ID in .env (optional — falls back to config.json then default)
  - elevenlabs package  (pip install elevenlabs)
  - A working audio playback system (uses pygame or mpg123 as fallback)

Usage:
  python jarvis.py --voice
"""

import os
import tempfile
import subprocess
from pathlib import Path

try:
    from elevenlabs.client import ElevenLabs
    from elevenlabs import play, stream
    _ELEVENLABS_AVAILABLE = True
except ImportError:
    _ELEVENLABS_AVAILABLE = False

# Default Jarvis voice — deep, calm, assured
# Antoni (premade): "ErXwobaYiN019PkySvjV"
# Adam (premade):   "pNInz6obpgDQGcFmaJgB"
# Josh (premade):   "TxGEqnHWrfWFTfGW9XjX"
DEFAULT_VOICE_ID = "ErXwobaYiN019PkySvjV"


class VoiceConnector:
    """Sends text to ElevenLabs and plays the resulting audio."""

    def __init__(self, api_key: str = None, voice_id: str = None):
        self.api_key = api_key or os.getenv("ELEVENLABS_API_KEY", "")
        self.voice_id = (
            voice_id
            or os.getenv("ELEVENLABS_VOICE_ID", "")
            or DEFAULT_VOICE_ID
        )
        self.available = False
        self._startup_flags: list[str] = []

        if not _ELEVENLABS_AVAILABLE:
            self._startup_flags.append(
                "Voice offline — elevenlabs not installed. Run: pip install elevenlabs"
            )
            return

        if not self.api_key:
            self._startup_flags.append(
                "Voice offline — ELEVENLABS_API_KEY not set in .env."
            )
            return

        try:
            self._client = ElevenLabs(api_key=self.api_key)
            self.available = True
        except Exception as e:
            self._startup_flags.append(f"Voice offline — ElevenLabs init failed: {e}")

    # ── Public API ──────────────────────────────────────────────────────────

    def speak(self, text: str, model: str = "eleven_monolingual_v1") -> bool:
        """
        Convert text to speech and play it aloud.

        Args:
            text:  The text to speak.
            model: ElevenLabs model ID. Default is the standard monolingual model.
                   Use "eleven_multilingual_v2" for non-English content.

        Returns:
            True if audio played successfully, False otherwise.
        """
        if not self.available:
            return False

        # Strip markdown formatting before speaking
        clean_text = self._strip_markdown(text)
        if not clean_text.strip():
            return False

        try:
            audio = self._client.generate(
                text=clean_text,
                voice=self.voice_id,
                model=model,
            )
            play(audio)
            return True
        except Exception as e:
            # Voice failure should never crash Jarvis — just print and continue
            print(f"[Voice] Playback failed: {e}")
            return False

    def speak_streaming(self, text: str, model: str = "eleven_monolingual_v1") -> bool:
        """
        Stream audio as it's generated — lower latency for long responses.
        Uses the ElevenLabs streaming API.
        """
        if not self.available:
            return False

        clean_text = self._strip_markdown(text)
        if not clean_text.strip():
            return False

        try:
            audio_stream = self._client.generate(
                text=clean_text,
                voice=self.voice_id,
                model=model,
                stream=True,
            )
            stream(audio_stream)
            return True
        except Exception as e:
            print(f"[Voice] Stream failed: {e}")
            return False

    def list_available_voices(self) -> list[dict]:
        """Return all voices available on the account."""
        if not self.available:
            return []

        try:
            response = self._client.voices.get_all()
            return [
                {"id": v.voice_id, "name": v.name, "category": v.category}
                for v in response.voices
            ]
        except Exception as e:
            print(f"[Voice] Could not fetch voices: {e}")
            return []

    # ── Helpers ─────────────────────────────────────────────────────────────

    @staticmethod
    def _strip_markdown(text: str) -> str:
        """
        Remove markdown formatting that sounds bad when spoken aloud.
        Strips: headers (#), bold/italic (*_), code blocks (```), bullets (-)
        """
        import re
        # Remove code blocks
        text = re.sub(r"```[\s\S]*?```", "", text)
        text = re.sub(r"`[^`]+`", "", text)
        # Remove headers
        text = re.sub(r"^#{1,6}\s+", "", text, flags=re.MULTILINE)
        # Remove bold/italic markers
        text = re.sub(r"\*{1,3}([^*]+)\*{1,3}", r"\1", text)
        text = re.sub(r"_{1,3}([^_]+)_{1,3}", r"\1", text)
        # Remove bullet/list markers
        text = re.sub(r"^\s*[-*•]\s+", "", text, flags=re.MULTILINE)
        text = re.sub(r"^\s*\d+\.\s+", "", text, flags=re.MULTILINE)
        # Collapse extra whitespace
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip()
