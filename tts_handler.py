"""
TTS Handler - Sarvam AI Text-to-Speech
"""
import requests
import os
from config import SARVAM_API_KEY
import base64


class TTSHandler:
    """Handle Sarvam AI TTS"""
    
    def __init__(self):
        self.api_key = SARVAM_API_KEY
        self.base_url = "https://api.sarvam.ai/text-to-speech"
    
    def _chunk_text(self, text: str, max_chars: int = 500) -> list:
        words = text.split()
        chunks, current = [], []
        current_len = 0
        for word in words:
            if current_len + len(word) + 1 > max_chars:
                chunks.append(' '.join(current))
                current, current_len = [word], len(word)
            else:
                current.append(word)
                current_len += len(word) + 1
        if current:
            chunks.append(' '.join(current))
        return chunks

    def generate_audio(self, text: str, output_path: str) -> bool:
        headers = {
            "api-subscription-key": self.api_key,   # ← correct header (not Bearer)
            "Content-Type": "application/json"
        }

        # Sarvam limit: 500 chars per input. Chunk if needed.
        MAX_CHARS = 500
        # chunks = [text[i:i+MAX_CHARS] for i in range(0, len(text), MAX_CHARS)]
        chunks = self._chunk_text(text, max_chars=500)

        data = {
            "inputs": chunks,
            "target_language_code": "te-IN",
            "speaker": "arya",          # ← valid Telugu speaker
            "pitch": 0,
            "pace": 1.0,
            "loudness": 1.5,
            "speech_sample_rate": 22050,
            "enable_preprocessing": False,
            "model": "bulbul:v2"
        }

        try:
            response = requests.post(self.base_url, headers=headers, json=data)
            # print(f"TTS DEBUG: {response.status_code} - {response.text}")  # ← add this
            response.raise_for_status()

            # Response is JSON with base64-encoded audio chunks
            result = response.json()
            audios = result.get("audios", [])
            if not audios:
                print("TTS Error: no audio in response")
                return False

            # Decode and concatenate all chunks
            with open(output_path, 'wb') as f:
                for audio_b64 in audios:
                    f.write(base64.b64decode(audio_b64))

            return True
        except Exception as e:
            print(f"TTS Error: {e}")
            return False