"""
Configuration file for News Bot
"""
import os
from dotenv import load_dotenv

load_dotenv()

# ── Groq (script & headline generation) ──────────────────────────────────────
GROQ_API_KEY = os.getenv('GROQ_API_KEY', '')
GROQ_MODEL   = os.getenv('GROQ_MODEL', 'llama-3.3-70b-versatile')

# ── OpenAI (kept only if needed elsewhere; not used for script/headline) ──────
OPENAI_API_KEY = os.getenv('OPENAI_API_KEY', '')

# ── Sarvam AI (TTS output + STT input) ───────────────────────────────────────
SARVAM_API_KEY = os.getenv('SARVAM_API_KEY', '')

# ── Gupshup ───────────────────────────────────────────────────────────────────
GUPSHUP_API_KEY       = os.getenv('GUPSHUP_API_KEY', '')
GUPSHUP_APP_NAME      = os.getenv('GUPSHUP_APP_NAME', '')
GUPSHUP_SOURCE_NUMBER = os.getenv('GUPSHUP_SOURCE_NUMBER', '')

# ── Server ────────────────────────────────────────────────────────────────────
PORT = os.getenv('PORT', '8000')

# ── Optional future keys ──────────────────────────────────────────────────────
HEYGEN_API_KEY = os.getenv('HEYGEN_API_KEY', '')
DID_API_KEY    = os.getenv('DID_API_KEY', '')

# ── Directory structure ───────────────────────────────────────────────────────
BASE_INPUT_DIR  = 'inputs'
BASE_OUTPUT_DIR = 'outputs'

INPUT_IMAGE_DIR = os.path.join(BASE_INPUT_DIR, 'images')
INPUT_VIDEO_DIR = os.path.join(BASE_INPUT_DIR, 'videos')
INPUT_AUDIO_DIR = os.path.join(BASE_INPUT_DIR, 'audios')

OUTPUT_SCRIPT_DIR   = os.path.join(BASE_OUTPUT_DIR, 'scripts')
OUTPUT_HEADLINE_DIR = os.path.join(BASE_OUTPUT_DIR, 'headlines')
OUTPUT_AUDIO_DIR    = os.path.join(BASE_OUTPUT_DIR, 'audios')

# ── File naming ───────────────────────────────────────────────────────────────
PREFIX_IMAGE        = 'i'
PREFIX_VIDEO        = 'v'
PREFIX_AUDIO        = 'a'
PREFIX_SCRIPT       = 's'
PREFIX_HEADLINE     = 'h'
PREFIX_OUTPUT_AUDIO = 'oa'

# ── Supported formats ─────────────────────────────────────────────────────────
SUPPORTED_IMAGE_FORMATS = ['.jpg', '.jpeg', '.png', '.gif', '.webp']
SUPPORTED_VIDEO_FORMATS = ['.mp4', '.avi', '.mov', '.mkv', '.webm']
SUPPORTED_AUDIO_FORMATS = ['.mp3', '.wav', '.m4a', '.ogg']

# ── Bulletin timing ───────────────────────────────────────────────────────────
INTRO_VIDEO_DURATION       = 15.4
HEADLINE_DURATION_PER_ITEM = 4
NEWS_ITEMS_COUNT           = 8
SECONDS_PER_NEWS_ITEM      = 45

TOTAL_HEADLINES_DURATION = HEADLINE_DURATION_PER_ITEM * NEWS_ITEMS_COUNT
TOTAL_NEWS_DURATION      = SECONDS_PER_NEWS_ITEM * NEWS_ITEMS_COUNT
TOTAL_BULLETIN_DURATION  = INTRO_VIDEO_DURATION + TOTAL_HEADLINES_DURATION + TOTAL_NEWS_DURATION

WORDS_PER_SECOND_TELUGU = 2.2
MAX_WORDS_PER_SCRIPT    = int(SECONDS_PER_NEWS_ITEM      * WORDS_PER_SECOND_TELUGU)  # ~99 words
MAX_WORDS_PER_HEADLINE  = int(HEADLINE_DURATION_PER_ITEM * WORDS_PER_SECOND_TELUGU)  # ~6 words

# ── Prompts ───────────────────────────────────────────────────────────────────
TELUGU_NEWS_SCRIPT_PROMPT = """You are an expert Telugu news script writer for a professional television news bulletin.

YOUR TASK:
Generate a complete, broadcast-ready Telugu news script from the provided content.

STRICT REQUIREMENTS:
1. CRITICAL WORD LIMIT:
   - Maximum {MAX_WORDS_PER_SCRIPT} words (approximately 350 words)
   - This is for {SECONDS_PER_NEWS_ITEM} second duration
2. CONTENT PURITY:
   - Write ONLY the news story content
   - NO openings: No "నమస్కారం", "శుభోదయం", "ఈ రోజు వార్తలు"
   - NO closings: No "ధన్యవాదాలు", "మళ్ళీ కలుద్దాం", sign-offs
   - NO time references: No "ఒక గంట క్రితం", "ఈ రోజు", "నిన్న"
   - NO meta commentary: No "ఇప్పుడు వార్త చూద్దాం"
   - Start directly with the news story

3. LANGUAGE QUALITY:
   - Use formal, professional Telugu (వ్యవహారిక తెలుగు)
   - Write in active voice for impact
   - Use proper Telugu journalism terminology
   - Keep sentences clear, concise, and powerful
   - Average sentence length: 15-20 words
   - Use connectors for smooth flow (అయితే, కాగా, మరోవైపు)

4. STRUCTURE:
   - Lead paragraph: Most important facts (who, what, when, where)
   - Body: Supporting details, context, quotes
   - Conclusion: Impact, next steps, or broader context
   - Each paragraph: 2-4 sentences maximum

5. READABILITY:
   - Write for spoken delivery (easy to read aloud)
   - Avoid complex compound sentences
   - Use punctuation that helps with breathing pauses
   - Prefer Telugu words over English transliterations when possible

6. TONE:
   - Maintain journalistic neutrality
   - Be factual and authoritative
   - Show appropriate gravity for serious news

7. FORMATTING:
   - Use proper Telugu script throughout
   - Paragraph breaks for clarity
   - No bullet points or numbering

REMEMBER: You are creating content for a news anchor on live television. Every word matters."""

TELUGU_HEADLINE_PROMPT = """You are an expert Telugu news headline writer.

YOUR TASK:
Create a compelling, professional Telugu news headline.

REQUIREMENTS:
1. LENGTH: Maximum 5-6 words
2. DURATION: Must fit in {HEADLINE_DURATION_PER_ITEM} seconds when spoken
3. STYLE: Use action verbs, present tense, active voice
4. CONTENT: Capture core news angle with key entities
5. LANGUAGE: Pure Telugu preferred, formal tone, no English mixing
6. AVOID: Questions, exclamation marks, sensationalism, time words

OUTPUT: Provide only the headline — nothing else."""

MEDIA_ANALYSIS_PROMPT = """Analyze this {media_type} carefully and extract all relevant information for a Telugu news story.

WHAT TO IDENTIFY:
- People: Who are they? What are they doing?
- Location: Where is this? Any identifying features?
- Action: What is happening? What's the main event?
- Context: Any text, signs, logos, or contextual clues?
- Significance: Why is this newsworthy?

Be thorough and objective. This will be used to generate a Telugu news script."""