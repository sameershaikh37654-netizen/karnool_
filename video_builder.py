


"""
Video Builder - Assembles the final bulletin MP4 using ffmpeg

Final video structure:
  [1] Intro video         (intro.mp4, 15.4s, original audio kept)
  [2] Headlines reel      (N cards: black bg + Telugu text + headline audio)
  [3] News items          (N segments: media 1920x1080 + script audio + logo top-right)

All segments are 1920x1080, 25fps, AAC audio before concatenation.

Usage:
  from video_builder import build_bulletin_video
  build_bulletin_video(bulletin_dir, logo_path, intro_path)

Or CLI:
  python video_builder.py <bulletin_dir> <logo.png> <intro.mp4>
"""

import os
import json
import subprocess
import tempfile
import shutil
from pathlib import Path
from typing import List, Optional

# ── Constants ──────────────────────────────────────────────────────────────────
WIDTH       = 1920
HEIGHT      = 1080
FPS         = 25
VIDEO_CODEC = 'libx264'
AUDIO_CODEC = 'aac'
PRESET      = 'fast'
CRF         = 23

# Telugu-compatible font — fallback chain
# Place a Telugu .ttf (e.g. NotoSansTelugu-Regular.ttf) in the project root
# or set TELUGU_FONT env var to its full path.
TELUGU_FONT = os.environ.get(
    'TELUGU_FONT',
    os.path.join(os.path.dirname(__file__), 'dhurjati-italic.otf')
)

# Windows Telugu font fallback chain
if not os.path.exists(TELUGU_FONT):
    print(f"⚠️ Telugu font not found: {TELUGU_FONT}")
    windows_telugu_fonts = [
        r'C:\Windows\Fonts\gautami.ttf',      # Telugu (Gautami)
        r'C:\Windows\Fonts\gautamib.ttf',     # Telugu Bold
        r'C:\Windows\Fonts\NirmalaB.ttf',     # Nirmala UI Bold (supports Telugu)
        r'C:\Windows\Fonts\Nirmala.ttf',      # Nirmala UI
    ]
    for font in windows_telugu_fonts:
        if os.path.exists(font):
            TELUGU_FONT = font
            print(f"✓ Using Windows Telugu font: {os.path.basename(font)}")
            break
    else:
        print("❌ ERROR: No Telugu font found!")
        print("   Download NotoSansTelugu-Regular.ttf and place in project root")
        print("   Or install Windows Telugu language pack")
        TELUGU_FONT = 'Arial'  # Will render Telugu as boxes

INTRO_PATH = r"C:\Users\Admin\Desktop\local\files\ingestion\intro.mp4"   # ← change this
LOGO_PATH  = r"C:\Users\Admin\Desktop\local\files\ingestion\logo.mov"
# ── ffmpeg helpers ─────────────────────────────────────────────────────────────

def _run(cmd: List[str], desc: str = '') -> bool:
    """Run an ffmpeg command, print output on failure."""
    print(f"  🔧 {desc or ' '.join(cmd[:4])}")
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode != 0:
        print(f"  ❌ ffmpeg error:\n{result.stderr.decode()[-600:]}")
        return False
    return True


def _audio_duration(audio_path: str) -> float:
    """Return duration of an audio file in seconds using ffprobe."""
    cmd = [
        'ffprobe', '-v', 'error',
        '-show_entries', 'format=duration',
        '-of', 'default=noprint_wrappers=1:nokey=1',
        audio_path
    ]
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        return float(result.stdout.decode().strip())
    except Exception:
        return 5.0   # fallback


# ── Segment builders ──────────────────────────────────────────────────────────

def build_intro_segment(intro_path: str, out_path: str) -> bool:
    """
    Normalize intro video to 1920x1080 25fps, keep original audio.
    """
    return _run([
        'ffmpeg', '-y', '-i', intro_path,
        '-vf',    f'scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease,'
                  f'pad={WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2:black',
        '-r',     str(FPS),
        '-c:v',   VIDEO_CODEC, '-preset', PRESET, '-crf', str(CRF),
        '-c:a',   AUDIO_CODEC, '-ar', '44100', '-ac', '2',
        out_path
    ], 'Normalizing intro video')


def build_headline_card(headline_text: str, audio_path: str, out_path: str) -> bool:
    duration = _audio_duration(audio_path)

    safe_text = (headline_text
                 .replace('\\', '\\\\')
                 .replace("'",  "\u2019")
                 .replace(':',  '\\:')
                 .replace('%',  '\\%'))

    font_path = TELUGU_FONT.replace('\\', '/').replace(':', '\\:')

    font_size  = 80                            # increase as neede
    border     = max(3, font_size // 30)       # bold effect scales with font
    line_gap   = max(20, font_size // 6)       # spacing scales with font

    drawtext = (
        f"drawtext=fontfile='{font_path}':"
        f"text='{safe_text}':"
        f"fontcolor=white:"
        f"fontsize={font_size}:"
        f"x=(w-text_w)/2:"
        f"y=(h-text_h)/2:"
        f"line_spacing={line_gap}:"
        f"borderw={border}:"
        # f"bordercolor=white"          # white border = bold appearance
    )

    return _run([
        'ffmpeg', '-y',
        # Black video background of exact audio duration
        '-f', 'lavfi', '-i', f'color=c=black:s={WIDTH}x{HEIGHT}:r={FPS}:d={duration}',
        # Headline audio
        '-i', audio_path,
        '-vf',  drawtext,
        '-c:v', VIDEO_CODEC, '-preset', PRESET, '-crf', str(CRF),
        '-c:a', AUDIO_CODEC, '-ar', '44100', '-ac', '2',
        '-t',   str(duration),
        '-shortest',
        out_path
    ], f'Building headline card: {headline_text[:40]}')


def build_news_segment(media_path: str, script_audio_path: str,
                       logo_path: str, out_path: str) -> bool:
    """
    Build one news item segment:
      - Media (image or video) scaled/cropped to 1920x1080
      - Script audio overlaid (replaces original video audio)
      - Logo (.mov, .mp4, .png, .jpg) looped and overlaid top-right
      - Duration = script audio duration
    """
    duration = _audio_duration(script_audio_path)
    ext      = Path(media_path).suffix.lower()
    is_image = ext in ['.jpg', '.jpeg', '.png', '.gif', '.webp']

    logo_ext      = Path(logo_path).suffix.lower() if logo_path else ''
    logo_is_video = logo_ext in ['.mov', '.mp4', '.webm', '.avi']
    has_logo      = bool(logo_path and os.path.exists(logo_path))

    scale_filter = (
        f'scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase,'
        f'crop={WIDTH}:{HEIGHT}'
    )

    # Build input args
    inputs = []

    if is_image:
        inputs += ['-loop', '1', '-t', str(duration), '-i', media_path]
    else:
        inputs += ['-stream_loop', '-1', '-t', str(duration), '-i', media_path]

    if has_logo:
        if logo_is_video:
            # Loop .mov logo for full segment duration, preserves alpha
            inputs += ['-stream_loop', '-1', '-t', str(duration), '-i', logo_path]
        else:
            inputs += ['-i', logo_path]

    # Audio is always the last input
    inputs += ['-i', script_audio_path]
    audio_index = 2 if has_logo else 1

    # Build filter_complex
    if has_logo:
        filter_complex = (
            f'[0:v]{scale_filter}[scaled];'
            f'[1:v]scale=350:-1[logo];'
            f'[scaled][logo]overlay=x=W-overlay_w-20:y=20[outv]'
        )
    else:
        filter_complex = f'[0:v]{scale_filter}[outv]'

    cmd = [
        'ffmpeg', '-y',
        *inputs,
        '-filter_complex', filter_complex,
        '-map',  '[outv]',
        '-map',  f'{audio_index}:a',
        '-c:v',  VIDEO_CODEC, '-preset', PRESET, '-crf', str(CRF),
        '-c:a',  AUDIO_CODEC, '-ar', '44100', '-ac', '2',
        '-t',    str(duration),
        '-shortest',
        out_path
    ]

    return _run(cmd, f'Building news segment: {Path(media_path).name}')


def _logo_filter(logo_path: str, base_filter: str) -> str:
    """Build a logo overlay filter string."""
    if logo_path and os.path.exists(logo_path):
        return (
            f"{base_filter}[scaled];"
            f"[scaled][logo]overlay=x=W-overlay_w-20:y=20[outv]"
        )
    return f"{base_filter}[outv]"


def concatenate_segments(segment_paths: List[str], out_path: str) -> bool:
    """
    Concatenate all segment MP4s into the final bulletin video.
    Uses ffmpeg concat demuxer (lossless, no re-encode).
    """
    # Write concat list file
    list_fd, list_path = tempfile.mkstemp(suffix='.txt')
    try:
        with os.fdopen(list_fd, 'w') as f:
            for seg in segment_paths:
                # Verify segment exists before adding to concat list
                if not os.path.exists(seg):
                    print(f"  ⚠️ Segment file missing: {seg}")
                    continue
                
                # Use absolute path without modifying slashes (Windows compatibility)
                # DO NOT replace backslashes with forward slashes - this breaks Windows absolute paths
                abs_path = os.path.abspath(seg)
                f.write(f"file '{abs_path}'\n")

        return _run([
            'ffmpeg', '-y',
            '-f',     'concat',
            '-safe',  '0',
            '-i',     list_path,
            '-c',     'copy',
            out_path
        ], 'Concatenating all segments into final bulletin')
    finally:
        if os.path.exists(list_path):
            os.unlink(list_path)


# ── Main builder ──────────────────────────────────────────────────────────────

def build_bulletin_video(bulletin_dir: str, logo_path: str,
                         intro_path: str) -> Optional[str]:
    """
    Build the final bulletin MP4 from a bulletin folder.

    Args:
        bulletin_dir: Path to bulletin folder (output of bulletin_builder.py)
                      Must contain bulletin_manifest.json
        logo_path:    Path to logo .mov/.png/.jpg (top-right watermark)
        intro_path:   Path to intro.mp4 (15.4s)

    Returns:
        Path to the final bulletin.mp4, or None on failure
    """
    print("\n" + "=" * 60)
    print("🎬 BUILDING BULLETIN VIDEO")
    print("=" * 60)

    # ── Load manifest ─────────────────────────────────────────────────────────
    manifest_path = os.path.join(bulletin_dir, 'bulletin_manifest.json')
    if not os.path.exists(manifest_path):
        print(f"❌ manifest not found: {manifest_path}")
        return None

    with open(manifest_path, 'r', encoding='utf-8') as f:
        manifest = json.load(f)

    items         = manifest.get('items', [])
    duration_min  = manifest.get('duration_minutes', 0)
    bulletin_name = manifest.get('bulletin_name', 'bulletin')

    if not items:
        print("❌ No items in manifest")
        return None

    print(f"📋 Bulletin: {bulletin_name}")
    print(f"⏱️  Duration: {duration_min} min | Items: {len(items)}")

    # ── Paths ─────────────────────────────────────────────────────────────────
    headlines_dir  = os.path.join(bulletin_dir, 'headlines')
    scripts_dir    = os.path.join(bulletin_dir, 'scripts')
    segments_dir   = os.path.join(bulletin_dir, 'segments')
    os.makedirs(segments_dir, exist_ok=True)

    # Original input media lives in inputs/
    from config import INPUT_IMAGE_DIR, INPUT_VIDEO_DIR, INPUT_AUDIO_DIR, BASE_OUTPUT_DIR
    from config import PREFIX_IMAGE, PREFIX_VIDEO

    def find_input_media(counter: int, media_type: str) -> Optional[str]:
        """Find the saved input media file by counter and type."""
        type_map = {
            'image': (INPUT_IMAGE_DIR, PREFIX_IMAGE, ['.jpg','.jpeg','.png','.webp','.gif']),
            'video': (INPUT_VIDEO_DIR, PREFIX_VIDEO, ['.mp4','.mov','.avi','.mkv','.webm']),
        }
        if media_type not in type_map:
            return None
        directory, prefix, exts = type_map[media_type]
        for ext in exts:
            candidate = os.path.join(directory, f"{prefix}{counter}{ext}")
            if os.path.exists(candidate):
                return candidate
        return None

    all_segments: List[str] = []
    seg_idx = 0

    # ── Segment 1: Intro ──────────────────────────────────────────────────────
    print("\n[1/3] Building intro segment...")
    # Use constants if relative path not found
    if not os.path.exists(intro_path):
        intro_path = INTRO_PATH
    if not os.path.exists(intro_path):
        print(f"❌ Intro video not found: {intro_path}")
        return None

    if not os.path.exists(logo_path):
        logo_path = LOGO_PATH

    intro_seg = os.path.join(segments_dir, f'{str(seg_idx).zfill(3)}_intro.mp4')
    seg_idx  += 1
    if not build_intro_segment(intro_path, intro_seg):
        return None
    all_segments.append(intro_seg)

    # ── Segment 2: Headlines reel ─────────────────────────────────────────────
    print(f"\n[2/3] Building headlines reel ({len(items)} headlines)...")
    for item in items:
        rank             = item['rank']
        headline_text    = item.get('headline', '')
        headline_audio   = item.get('headline_audio', '')
        headline_audio_p = os.path.join(headlines_dir, headline_audio)

        if not os.path.exists(headline_audio_p):
            print(f"  ⚠️ Headline audio missing for item {rank}: {headline_audio}")
            continue

        card_path = os.path.join(segments_dir, f'{str(seg_idx).zfill(3)}_headline_{rank:02d}.mp4')
        seg_idx  += 1

        if build_headline_card(headline_text, headline_audio_p, card_path):
            all_segments.append(card_path)
        else:
            print(f"  ⚠️ Skipping headline card {rank}")

    # ── Segment 3: News items ─────────────────────────────────────────────────
    print(f"\n[3/3] Building {len(items)} news item segments...")
    for item in items:
        rank           = item['rank']
        counter        = item.get('counter')
        media_type     = item.get('media_type', 'image')
        script_audio   = item.get('script_audio', '')
        script_audio_p = os.path.join(scripts_dir, script_audio)

        if not os.path.exists(script_audio_p):
            print(f"  ⚠️ Script audio missing for item {rank}: {script_audio}")
            continue

        # Find original input media
        media_file = find_input_media(counter, media_type)
        if not media_file:
            print(f"  ⚠️ Input media not found for item {rank} (counter={counter}, type={media_type})")
            # Fallback: black background with script audio
            media_file = None

        news_seg  = os.path.join(segments_dir, f'{str(seg_idx).zfill(3)}_news_{rank:02d}.mp4')
        seg_idx  += 1

        if media_file:
            success = build_news_segment(media_file, script_audio_p, logo_path, news_seg)
        else:
            # Black fallback segment
            duration = _audio_duration(script_audio_p)
            success  = _run([
                'ffmpeg', '-y',
                '-f', 'lavfi', '-i', f'color=c=black:s={WIDTH}x{HEIGHT}:r={FPS}:d={duration}',
                '-i', script_audio_p,
                '-c:v', VIDEO_CODEC, '-preset', PRESET, '-crf', str(CRF),
                '-c:a', AUDIO_CODEC, '-ar', '44100', '-ac', '2',
                '-t', str(duration), '-shortest',
                news_seg
            ], f'Building black fallback segment for item {rank}')

        if success:
            all_segments.append(news_seg)
        else:
            print(f"  ⚠️ Skipping news segment {rank}")

    if not all_segments:
        print("❌ No segments built")
        return None

    # ── Final concatenation ───────────────────────────────────────────────────
    print(f"\n🔗 Concatenating {len(all_segments)} segments...")
    final_path = os.path.join(bulletin_dir, f'{bulletin_name}.mp4')

    if not concatenate_segments(all_segments, final_path):
        return None

    size_mb = os.path.getsize(final_path) / (1024 * 1024)
    print(f"\n✅ Bulletin video ready!")
    print(f"   📁 {final_path}")
    print(f"   📦 {size_mb:.1f} MB")
    print("=" * 60)

    # Update manifest with final video path
    manifest['final_video'] = final_path
    with open(manifest_path, 'w', encoding='utf-8') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    return final_path


# -- CLI -------------------------------------------------------------------

def _latest_bulletin_dir():
    from config import BASE_OUTPUT_DIR
    bulletins_root = os.path.join(BASE_OUTPUT_DIR, 'bulletins')
    if not os.path.exists(bulletins_root):
        return None
    folders = [
        os.path.join(bulletins_root, d)
        for d in os.listdir(bulletins_root)
        if os.path.isdir(os.path.join(bulletins_root, d))
        and os.path.exists(os.path.join(bulletins_root, d, 'bulletin_manifest.json'))
    ]
    if not folders:
        return None
    return max(folders, key=os.path.getctime)


if __name__ == '__main__':
    import sys

    # Resolve bulletin_dir - auto-detect latest if not given
    if len(sys.argv) >= 2:
        bulletin_dir = sys.argv[1]
    else:
        bulletin_dir = _latest_bulletin_dir()
        if not bulletin_dir:
            from bulletin_builder import build_bulletin
            print("No bulletin folder found - building 5-min bulletin first...")
            bulletin_dir = build_bulletin(5)
        if not bulletin_dir:
            print("Could not find or create a bulletin.")
            sys.exit(1)
        print(f"Using bulletin: {bulletin_dir}")

    # logo.png and intro.mp4 from project root by default
    logo  = sys.argv[2] if len(sys.argv) >= 3 else 'logo.mov'
    intro = sys.argv[3] if len(sys.argv) >= 4 else 'intro.mp4'

    result = build_bulletin_video(bulletin_dir, logo, intro)
    if result:
        print(f"Done: {result}")
    else:
        print("Video build failed")
        sys.exit(1)