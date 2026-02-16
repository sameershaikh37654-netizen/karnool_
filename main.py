"""
Main News Bot - Entry Point

Processing logic:
  Text + Video  → extract audio from video → Sarvam STT → combine text+transcript → Groq → script
  Text + Audio  → Sarvam STT → combine text+transcript → Groq → script
  Text + Image  → image is saved/stored only, script generated from TEXT alone via Groq
  Text only     → Groq → script  (after 30s timeout waiting for media)
  Media only    → SKIP (discarded in message queue — no text/caption)
"""

from asyncio.log import logger
from datetime import datetime
from typing import Optional
import os
import tempfile
import subprocess

from message_queue import MessageQueue
from gupshup_handler import GupshupHandler
from file_manager import FileManager
from media_handler import MediaHandler
from groq_handler import GroqHandler
from telugu_processor import TeluguProcessor
from tts_handler import TTSHandler
from bulletin_builder import append_news_item
from config import OUTPUT_AUDIO_DIR


class NewsBot:
    """Main News Bot orchestrator"""

    def __init__(self):
        self.gupshup       = GupshupHandler()
        self.file_manager  = FileManager()
        self.media_handler = MediaHandler()
        self.groq          = GroqHandler()
        self.telugu        = TeluguProcessor()
        self.message_queue = MessageQueue(text_wait_timeout=30)
        self.tts           = TTSHandler()

    # ── Video audio extraction ─────────────────────────────────────────────────

    def _extract_audio_from_video(self, video_path: str) -> Optional[str]:
        """
        Extract audio track from video using ffmpeg.
        Returns path to a temp .mp3 file, or None on failure.
        Install ffmpeg: apt-get install ffmpeg
        """
        try:
            audio_temp = tempfile.NamedTemporaryFile(delete=False, suffix='.mp3')
            audio_temp.close()

            cmd = [
                'ffmpeg', '-y',
                '-i', video_path,
                '-vn',
                '-acodec', 'libmp3lame',
                '-ab', '128k',
                '-ar', '44100',
                audio_temp.name
            ]
            result = subprocess.run(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=120
            )

            if result.returncode != 0:
                print(f"❌ ffmpeg error: {result.stderr.decode()[:300]}")
                os.unlink(audio_temp.name)
                return None

            print(f"✅ Audio extracted from video → {audio_temp.name}")
            return audio_temp.name

        except FileNotFoundError:
            print("❌ ffmpeg not found. Run: apt-get install ffmpeg")
            return None
        except subprocess.TimeoutExpired:
            print("❌ ffmpeg timed out")
            return None
        except Exception as e:
            print(f"❌ Audio extraction error: {e}")
            return None

    # ── Webhook handling ───────────────────────────────────────────────────────

    def _process_matched_message(self, matched: dict) -> dict:
        """Download media (if any) and call process_message()"""
        sender = matched.get('sender') or ''
        if not sender:
            logger.warning("⚠️ No sender in matched message")
            return {'success': False, 'error': 'No sender'}

        text       = matched.get('text')
        media_info = matched.get('media')

        media_path = None
        if media_info:
            ext_map   = {'image': '.jpg', 'video': '.mp4', 'audio': '.mp3'}
            ext       = ext_map.get(media_info.get('type', ''), '.bin')
            media_url = media_info.get('url', '')

            if not media_url or not media_url.startswith('http'):
                print(f"⚠️ Skipping media download: invalid URL '{media_url}'")
            else:
                tmp = tempfile.NamedTemporaryFile(delete=False, suffix=ext)
                tmp.close()
                if self.gupshup.download_media(media_url, tmp.name):
                    media_path = tmp.name
                else:
                    os.unlink(tmp.name)

        result           = self.process_message(text=text, media_path=media_path, sender=sender)
        result['sender'] = sender
        return result

    def process_gupshup_webhook(self, webhook_data: dict) -> dict:
        """Parse Gupshup webhook and route to message queue"""
        message_data = self.gupshup.parse_webhook_message(webhook_data)
        sender       = message_data['sender']
        message_id   = message_data['message_id']
        matched      = None

        if message_data['media_type']:
            matched = self.message_queue.add_message(
                sender=sender,
                message_type=message_data['media_type'],
                data={
                    'url':  message_data['media_url'],
                    'type': message_data['media_type'],
                    'text': message_data['text'],
                },
                message_id=message_id
            )
        elif message_data['text']:
            matched = self.message_queue.add_message(
                sender=sender,
                message_type='text',
                data={'text': message_data['text']},
                message_id=message_id
            )

        if matched:
            if matched.get('duplicate'):
                return {'success': True, 'duplicate': True, 'sender': sender}
            return self._process_matched_message(matched)

        return {'success': True, 'waiting': True, 'sender': sender}

    # ── Main processing pipeline ───────────────────────────────────────────────

    def process_message(self, text: str = None, media_path: str = None,
                        sender: str = None) -> dict:
        """
        Full pipeline:
          1. Save input media
          2. Build content for script (see module docstring for priority)
          3. Convert numbers + clean Telugu text
          4. Generate headline via Groq
          5. TTS audio (script + headline) via Sarvam AI
          6. Save all outputs
          7. Cleanup temp files
        """
        result = {
            'success':    False,
            'script':     None,
            'headline':   None,
            'media_info': None,
            'files':      {},
            'audio_path': None,
            'error':      None
        }

        print("=" * 60)
        print("📱 PROCESSING NEW MESSAGE")
        print("=" * 60)

        # ── Step 1: Save input media ──────────────────────────────────────────
        media_info = None
        if media_path and os.path.exists(media_path):
            print("💾 Saving input media...")
            media_info = self.file_manager.save_input_media(media_path)
            if media_info:
                result['media_info']           = media_info
                self.media_handler.media_path  = media_info['input_path']
                self.media_handler.media_type  = media_info['type']

        media_type = media_info['type'] if media_info else None

        # ── Step 2: Build script content ─────────────────────────────────────
        script               = None
        extracted_audio_path = None

        if media_type == 'video':
            # Video: extract audio → Sarvam STT → combine with text → Groq
            print("🎬 Video received — extracting audio...")
            extracted_audio_path = self._extract_audio_from_video(media_info['input_path'])

            if extracted_audio_path:
                transcript = self.groq.transcribe_audio(extracted_audio_path)
                if transcript:
                    combined = self._combine_text_and_transcript(text, transcript)
                    print("📝 Generating script from text + video transcript (Groq)...")
                    script = self.groq.generate_news_script(combined)
                else:
                    print("⚠️ Transcription failed — falling back to text only")
                    if text and text.strip():
                        script = self.groq.generate_news_script(text)
            else:
                print("⚠️ Audio extraction failed — falling back to text only")
                if text and text.strip():
                    script = self.groq.generate_news_script(text)

        elif media_type == 'audio':
            # Audio: Sarvam STT → combine with text → Groq
            print("🎙️ Audio received — transcribing via Sarvam AI STT...")
            transcript = self.groq.transcribe_audio(media_info['input_path'])

            if transcript:
                combined = self._combine_text_and_transcript(text, transcript)
                print("📝 Generating script from text + audio transcript (Groq)...")
                script = self.groq.generate_news_script(combined)
            else:
                print("⚠️ Transcription failed — falling back to text only")
                if text and text.strip():
                    script = self.groq.generate_news_script(text)

        elif media_type == 'image':
            # Image: saved in Step 1 — script generated from TEXT only (no vision analysis)
            if text and text.strip():
                print("🖼️ Image saved. Generating script from TEXT only (Groq)...")
                script = self.groq.generate_news_script(text)
            else:
                result['error'] = "Image received but no text provided — skipping"
                print("❌ Image with no text — skipping")
                return result

        elif text and text.strip():
            # Text only — reached after 30s queue timeout
            print("📝 Generating script from text only (Groq)...")
            script = self.groq.generate_news_script(text)

        else:
            result['error'] = "No valid content to process"
            print("❌ No valid content")
            return result

        # ── Step 3: Validate script ───────────────────────────────────────────
        if not script:
            result['error'] = "Script generation failed"
            print("❌ Script generation failed")
            return result

        # ── Step 4: Process Telugu text (numbers → words, cleanup) ───────────
        print("🔄 Processing Telugu text...")
        script = self.telugu.convert_numbers_in_text(script)
        script = self.telugu.clean_script(script)

        # ── Step 5: Generate headline via Groq ────────────────────────────────
        print("📰 Generating headline (Groq)...")
        headline = self.groq.generate_headline(script)
        if not headline:
            print("⚠️ Headline generation failed — using default")
            headline = "వార్త"

        # ── Step 6: TTS — script audio via Sarvam AI ─────────────────────────
        audio_temp_path = None
        audio_generated = False

        if media_info:
            print("🎤 Generating script audio (Sarvam TTS)...")
            audio_temp_path = os.path.join(
                tempfile.gettempdir(),
                f"temp_audio_{media_info['counter']}_{datetime.now().timestamp()}.mp3"
            )
            if self.tts.generate_audio(script, audio_temp_path):
                audio_generated = True
                print("✅ Script audio generated")
            else:
                print("❌ Script audio generation failed")

        # ── Step 6b: TTS — headline audio via Sarvam AI ───────────────────────
        headline_audio_temp_path = None

        if media_info and headline:
            print("🎤 Generating headline audio (Sarvam TTS)...")
            headline_audio_temp_path = os.path.join(
                tempfile.gettempdir(),
                f"temp_headline_{media_info['counter']}_{datetime.now().timestamp()}.mp3"
            )
            if not self.tts.generate_audio(headline, headline_audio_temp_path):
                print("❌ Headline audio failed")
                headline_audio_temp_path = None

        # ── Step 7: Save all outputs ──────────────────────────────────────────
        if media_info:
            print("💾 Saving outputs...")
            output_files = self.file_manager.save_outputs(
                script=script,
                headline=headline,
                media_counter=media_info['counter'],
                media_type=media_info['type'],
                audio_data_or_path=audio_temp_path if audio_generated else None,
                headline_audio_data_or_path=headline_audio_temp_path
            )
            result['files'] = output_files
            if audio_generated and output_files.get('audio_path'):
                result['audio_path'] = output_files['audio_path']
                print(f"✅ Script audio saved:   {output_files.get('audio_filename')}")
            if output_files.get('headline_audio_path'):
                print(f"✅ Headline audio saved: {output_files.get('headline_audio_filename')}")

            # ── Write metadata entry for bulletin builder ─────────────────────
            priority = self._detect_priority(text)
            append_news_item({
                'counter':           media_info['counter'],
                'media_type':        media_info['type'],
                'priority':          priority,
                'timestamp':         datetime.now().isoformat(),
                'headline':          headline,
                'script_filename':   output_files.get('script_filename', ''),
                'headline_filename': output_files.get('headline_filename', ''),
                'headline_audio':    output_files.get('headline_audio_filename', ''),
                'script_audio':      output_files.get('audio_filename', ''),
            })
            print(f"📋 Metadata saved [{priority.upper()}]")

        # ── Step 8: Cleanup temp files ────────────────────────────────────────
        for tmp in [audio_temp_path, headline_audio_temp_path, extracted_audio_path]:
            if tmp and os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except Exception:
                    pass
        print("🧹 Temp files cleaned up")

        result.update({'success': True, 'script': script, 'headline': headline})
        print("✅ Processing complete!")
        print("=" * 60)
        return result

    # ── Helpers ───────────────────────────────────────────────────────────────

    @staticmethod
    def _detect_priority(text: Optional[str]) -> str:
        """
        Detect priority tag from reporter's WhatsApp message text.
        Looks for #breaking or #urgent (case-insensitive).
        Returns: 'breaking' | 'urgent' | 'normal'
        """
        if not text:
            return 'normal'
        text_lower = text.lower()
        if '#breaking' in text_lower:
            return 'breaking'
        if '#urgent' in text_lower:
            return 'urgent'
        return 'normal'

    @staticmethod
    def _combine_text_and_transcript(text: Optional[str], transcript: str) -> str:
        """
        Merge user-provided context text with the audio/video transcript.
        Clear labels help Groq understand which part is which.
        """
        if text and text.strip():
            return (
                f"[Reporter Context]: {text.strip()}\n\n"
                f"[Audio Transcript]: {transcript.strip()}"
            )
        return transcript.strip()

    # ── Display ───────────────────────────────────────────────────────────────

    def display_results(self, result: dict):
        print("\n" + "=" * 60)
        print("📰 GENERATED CONTENT")
        print("=" * 60)
        if result.get('headline'):
            print(f"\n🏷️  HEADLINE:\n{result['headline']}\n")
        if result.get('script'):
            print(f"📄 SCRIPT:\n{result['script']}\n")
        if result.get('files'):
            files = result['files']
            print("📁 OUTPUT FILES:")
            if files.get('headline_filename'):
                print(f"   • {files['headline_filename']}")
            if files.get('script_filename'):
                print(f"   • {files['script_filename']}")
        if result.get('media_info'):
            print(f"\n🎬 MEDIA: {result['media_info']['filename']}")
        print("=" * 60 + "\n")


def main():
    bot = NewsBot()
    print("\n🚀 Test: text-only message")
    result = bot.process_message(
        text="Breaking: Indian cricket team won by 50 runs. Rohit Sharma scored 125 in 90 balls."
    )
    if result['success']:
        bot.display_results(result)


if __name__ == "__main__":
    main()