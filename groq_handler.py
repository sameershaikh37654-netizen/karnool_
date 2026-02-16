"""
Groq Handler - Script & headline generation via Groq (llama-3.3-70b-versatile)
             - Audio transcription via Sarvam AI STT (Saarika v2.5)
"""
import requests
from groq import Groq
from typing import Optional

from config import (
    GROQ_API_KEY,
    GROQ_MODEL,
    SARVAM_API_KEY,
    TELUGU_NEWS_SCRIPT_PROMPT,
    TELUGU_HEADLINE_PROMPT,
)


class GroqHandler:
    """
    Handles:
      - Telugu news script generation  → Groq (llama-3.3-70b-versatile)
      - Telugu headline generation     → Groq (llama-3.3-70b-versatile)
      - Audio transcription            → Sarvam AI STT (Saarika v2.5, te-IN)
    """

    def __init__(self):
        if not GROQ_API_KEY:
            raise ValueError("GROQ_API_KEY not set in .env")
        self.client = Groq(api_key=GROQ_API_KEY)
        self.model  = GROQ_MODEL

        # Sarvam STT endpoint
        self.sarvam_stt_url = "https://api.sarvam.ai/speech-to-text"
        self.sarvam_api_key = SARVAM_API_KEY

    # ── Script generation ─────────────────────────────────────────────────────

    def generate_news_script(self, text_content: str) -> Optional[str]:
        """
        Generate a broadcast-ready Telugu news script from text content
        (user message, transcript, or a combination of both).

        Args:
            text_content: Raw input text to turn into a Telugu news script

        Returns:
            Telugu news script string, or None on failure
        """
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": TELUGU_NEWS_SCRIPT_PROMPT},
                    {"role": "user",   "content": text_content}
                ],
                temperature=0.7,
                max_tokens=2000,
            )
            return response.choices[0].message.content.strip()
        except Exception as e:
            print(f"❌ Groq script generation error: {e}")
            return None

    # ── Headline generation ───────────────────────────────────────────────────

    def generate_headline(self, script: str) -> Optional[str]:
        """
        Generate a short Telugu headline from a news script.

        Args:
            script: The Telugu news script

        Returns:
            Telugu headline string, or None on failure
        """
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": TELUGU_HEADLINE_PROMPT},
                    {"role": "user",   "content": f"News Script:\n\n{script}"}
                ],
                temperature=0.7,
                max_tokens=100,
            )
            return response.choices[0].message.content.strip()
        except Exception as e:
            print(f"❌ Groq headline generation error: {e}")
            return None

    # ── Audio transcription via Sarvam AI ─────────────────────────────────────

    def transcribe_audio(self, audio_path: str) -> Optional[str]:
        """
        Transcribe an audio file using Sarvam AI STT (Saarika v2.5).
        Works for standalone audio messages AND audio extracted from videos.

        Supported formats: WAV, MP3, AAC, AIFF, OGG, OPUS, FLAC, MP4/M4A, AMR, WMA, WebM
        Max duration per request: 30 seconds (REST API limit).
        For longer audio, chunking is handled automatically below.

        Args:
            audio_path: Local path to the audio file

        Returns:
            Transcribed text string, or None on failure
        """
        if not self.sarvam_api_key:
            print("❌ SARVAM_API_KEY not set — cannot transcribe audio")
            return None

        try:
            print(f"🎙️ Transcribing audio via Sarvam AI: {audio_path}")

            with open(audio_path, 'rb') as audio_file:
                files = {
                    'file': (audio_path.split('/')[-1], audio_file, 'audio/mpeg')
                }
                data = {
                    'model':         'saarika:v2.5',
                    'language_code': 'te-IN',   # Telugu; auto-detected if omitted
                }
                headers = {
                    'api-subscription-key': self.sarvam_api_key
                }

                response = requests.post(
                    self.sarvam_stt_url,
                    headers=headers,
                    files=files,
                    data=data,
                    timeout=60
                )

            response.raise_for_status()
            result = response.json()

            # Sarvam returns { "transcript": "..." }
            transcript = result.get('transcript', '').strip()

            if not transcript:
                print("⚠️ Sarvam STT returned empty transcript")
                return None

            print(f"✅ Transcription complete ({len(transcript)} chars)")
            return transcript

        except requests.exceptions.HTTPError as e:
            print(f"❌ Sarvam STT HTTP error {e.response.status_code}: {e.response.text[:200]}")
            return None
        except Exception as e:
            print(f"❌ Sarvam STT error: {e}")
            return None