"""
Bulletin Builder
Reads metadata.json, ranks news items, builds bulletin folders.

Ranking order:
  1. BREAKING  (highest)
  2. URGENT
  3. NORMAL    (lowest)
  Within each group → newest file timestamp first (always)

Bulletin sizes:
   5 min  →  5 items
  10 min  → 10 items
  30 min  → 30 items
  60 min  → 60 items

Output folder structure (one per bulletin build):
  bulletins/
  └── bulletin_30min_20240215_143022/
      ├── bulletin_manifest.json     ← full ranked list with metadata
      ├── headlines/
      │   ├── 01_hi1.mp3
      │   ├── 02_hi2.mp3
      │   └── ...
      └── scripts/
          ├── 01_oai1.mp3
          ├── 02_oai2.mp3
          └── ...
"""

import os
import json
import shutil
from datetime import datetime
from typing import List, Dict, Optional

from config import (
    OUTPUT_HEADLINE_DIR,
    OUTPUT_AUDIO_DIR,
    OUTPUT_SCRIPT_DIR,
    BASE_OUTPUT_DIR,
)

# ── Constants ─────────────────────────────────────────────────────────────────

METADATA_FILE = os.path.join(BASE_OUTPUT_DIR, 'metadata.json')
BULLETINS_DIR = os.path.join(BASE_OUTPUT_DIR, 'bulletins')

BULLETIN_ITEM_COUNT = {
    5:  20,   # 20 items × 15s avg = 5 min (includes intro + headlines + scripts)
    10: 40,   # 40 items × 15s avg = 10 min
    30: 120,  # 120 items × 15s avg = 30 min
    60: 240,  # 240 items × 15s avg = 60 min
}

# Priority rank — lower number = higher priority
PRIORITY_RANK = {
    'breaking': 0,
    'urgent':   1,
    'normal':   2,
}


# ── Metadata helpers ──────────────────────────────────────────────────────────

def load_metadata() -> List[Dict]:
    """Load all news item metadata from metadata.json"""
    if not os.path.exists(METADATA_FILE):
        return []
    try:
        with open(METADATA_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        print(f"❌ Error loading metadata: {e}")
        return []


def save_metadata(items: List[Dict]):
    """Save full metadata list back to metadata.json"""
    os.makedirs(BASE_OUTPUT_DIR, exist_ok=True)
    try:
        with open(METADATA_FILE, 'w', encoding='utf-8') as f:
            json.dump(items, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"❌ Error saving metadata: {e}")


# def append_news_item(item: Dict):
#     """
#     Append a single news item to metadata.json.
#     Called from main.py after every successful processing.

#     Expected item keys:
#         counter           int    file counter number (e.g. 1, 2, 3)
#         media_type        str    'image' | 'video' | 'audio'
#         priority          str    'breaking' | 'urgent' | 'normal'
#         timestamp         str    ISO format datetime string
#         headline          str    Telugu headline text
#         script_filename   str    e.g. si1.txt
#         headline_filename str    e.g. hi1.txt
#         headline_audio    str    e.g. hi1.mp3   (filename only)
#         script_audio      str    e.g. oai1.mp3  (filename only)
#     """
#     items = load_metadata()
#     items.append(item)
#     save_metadata(items)
#     print(f"✅ Metadata saved for item {item.get('counter')} [{item.get('priority')}]")

def append_news_item(item: Dict):
    """
    Append a single news item to metadata.json and auto-trigger bulletin + video build.
    Called from main.py after every successful processing.
    """
    items = load_metadata()
    items.append(item)
    save_metadata(items)
    print(f"✅ Metadata saved for item {item.get('counter')} [{item.get('priority')}]")

    # ── Auto-trigger bulletin + video build on every new item ─────────────────
    print("🔄 New item received — rebuilding bulletin and video...")
    bulletin_dir = build_bulletin(5)  # change duration as needed
    if bulletin_dir:
        from video_builder import build_bulletin_video
        video_path = build_bulletin_video(bulletin_dir, 'logo.mov', 'intro.mp4')
        if video_path:
            print(f"✅ Bulletin video ready: {video_path}")
        else:
            print("❌ Video build failed")
    else:
        print("❌ Bulletin build failed")
# ── Ranking ───────────────────────────────────────────────────────────────────

def rank_news_items(items: List[Dict]) -> List[Dict]:
    """
    Sort news items by:
      1. Priority group  (breaking=0 > urgent=1 > normal=2)
      2. Timestamp       (newest first within each group)

    Args:
        items: List of news item dicts from metadata.json

    Returns:
        Sorted list, highest priority + newest first
    """
    def sort_key(item):
        priority = PRIORITY_RANK.get(item.get('priority', 'normal').lower(), 2)
        # Negative timestamp so newest sorts first within a group
        try:
            ts = datetime.fromisoformat(item.get('timestamp', '1970-01-01T00:00:00')).timestamp()
        except Exception:
            ts = 0
        return (priority, -ts)

    return sorted(items, key=sort_key)


# ── Bulletin builder ──────────────────────────────────────────────────────────

# def build_bulletin(duration_minutes: int) -> Optional[str]:
#     """
#     Build a bulletin folder for the given duration.

#     Args:
#         duration_minutes: 5 | 10 | 30 | 60

#     Returns:
#         Path to the created bulletin folder, or None on failure
#     """
#     if duration_minutes not in BULLETIN_ITEM_COUNT:
#         print(f"❌ Invalid duration: {duration_minutes}. Choose from {list(BULLETIN_ITEM_COUNT.keys())}")
#         return None

#     item_count = BULLETIN_ITEM_COUNT[duration_minutes]

#     # Load and validate items
#     all_items = load_metadata()
#     if not all_items:
#         print("❌ No news items found in metadata.json")
#         return None

#     # Filter items that have all required audio files
#     valid_items = []
#     for item in all_items:
#         headline_audio = item.get('headline_audio', '')
#         script_audio   = item.get('script_audio', '')
#         ha_path = os.path.join(OUTPUT_HEADLINE_DIR, headline_audio)
#         sa_path = os.path.join(OUTPUT_AUDIO_DIR,    script_audio)
#         if headline_audio and script_audio and os.path.exists(ha_path) and os.path.exists(sa_path):
#             valid_items.append(item)
#         else:
#             print(f"⚠️ Skipping item {item.get('counter')} — audio files missing")

#     if not valid_items:
#         print("❌ No valid items with audio files found")
#         return None

#     # Rank items
#     ranked = rank_news_items(valid_items)

#     # Take top N
#     selected = ranked[:item_count]
#     actual_count = len(selected)

#     if actual_count < item_count:
#         print(f"⚠️ Only {actual_count} items available (requested {item_count})")

#     # Create bulletin folder
#     timestamp_str = datetime.now().strftime('%Y%m%d_%H%M%S')
#     bulletin_name = f"bulletin_{duration_minutes}min_{timestamp_str}"
#     bulletin_dir  = os.path.join(BULLETINS_DIR, bulletin_name)
#     headlines_dir = os.path.join(bulletin_dir, 'headlines')
#     scripts_dir   = os.path.join(bulletin_dir, 'scripts')

#     os.makedirs(headlines_dir, exist_ok=True)
#     os.makedirs(scripts_dir,   exist_ok=True)

#     print(f"\n📦 Building {duration_minutes}-min bulletin: {bulletin_name}")
#     print(f"   Items selected: {actual_count}")
#     print("-" * 50)

#     manifest = {
#         'bulletin_name':     bulletin_name,
#         'duration_minutes':  duration_minutes,
#         'item_count':        actual_count,
#         'created_at':        datetime.now().isoformat(),
#         'items':             []
#     }

#     for idx, item in enumerate(selected, start=1):
#         counter    = item.get('counter')
#         media_type = item.get('media_type', 'x')
#         priority   = item.get('priority', 'normal')
#         headline   = item.get('headline', '')

#         headline_audio_src = os.path.join(OUTPUT_HEADLINE_DIR, item['headline_audio'])
#         script_audio_src   = os.path.join(OUTPUT_AUDIO_DIR,    item['script_audio'])

#         # Destination filenames — zero-padded index prefix for correct playback order
#         ha_dest_name = f"{str(idx).zfill(2)}_{item['headline_audio']}"
#         sa_dest_name = f"{str(idx).zfill(2)}_{item['script_audio']}"

#         ha_dest = os.path.join(headlines_dir, ha_dest_name)
#         sa_dest = os.path.join(scripts_dir,   sa_dest_name)

#         shutil.copy2(headline_audio_src, ha_dest)
#         shutil.copy2(script_audio_src,   sa_dest)

#         print(f"  [{idx:02d}] [{priority.upper():8s}] {headline[:50]}")

#         manifest['items'].append({
#             'rank':            idx,
#             'counter':         counter,
#             'media_type':      media_type,
#             'priority':        priority,
#             'timestamp':       item.get('timestamp', ''),
#             'headline':        headline,
#             'headline_audio':  ha_dest_name,
#             'script_audio':    sa_dest_name,
#         })

#     # Save manifest
#     manifest_path = os.path.join(bulletin_dir, 'bulletin_manifest.json')
#     with open(manifest_path, 'w', encoding='utf-8') as f:
#         json.dump(manifest, f, ensure_ascii=False, indent=2)

#     print("-" * 50)
#     print(f"✅ Bulletin built: {bulletin_dir}")
#     return bulletin_dir

def build_bulletin(duration_minutes: int) -> Optional[str]:
    """
    Build a bulletin folder for the given duration using ALL available items.
    Each call creates a fresh bulletin — previous bulletins are NOT deleted
    but the latest one always reflects all current news items.

    Args:
        duration_minutes: 5 | 10 | 30 | 60

    Returns:
        Path to the created bulletin folder, or None on failure
    """
    if duration_minutes not in BULLETIN_ITEM_COUNT:
        print(f"❌ Invalid duration: {duration_minutes}. Choose from {list(BULLETIN_ITEM_COUNT.keys())}")
        return None

    item_count = BULLETIN_ITEM_COUNT[duration_minutes]

    # Load all items
    all_items = load_metadata()
    if not all_items:
        print("❌ No news items found in metadata.json")
        return None

    # Filter items that have all required audio files
    valid_items = []
    for item in all_items:
        headline_audio = item.get('headline_audio', '')
        script_audio   = item.get('script_audio', '')
        ha_path = os.path.join(OUTPUT_HEADLINE_DIR, headline_audio)
        sa_path = os.path.join(OUTPUT_AUDIO_DIR,    script_audio)
        if headline_audio and script_audio and os.path.exists(ha_path) and os.path.exists(sa_path):
            valid_items.append(item)
        else:
            print(f"⚠️ Skipping item {item.get('counter')} — audio files missing")

    if not valid_items:
        print("❌ No valid items with audio files found")
        return None

    # Rank and select top N
    ranked = rank_news_items(valid_items)
    selected = ranked[:item_count]
    actual_count = len(selected)

    if actual_count < item_count:
        print(f"⚠️ Only {actual_count} items available (requested {item_count})")

    # ── Always create a fresh bulletin folder ─────────────────────────────────
    timestamp_str = datetime.now().strftime('%Y%m%d_%H%M%S')
    bulletin_name = f"bulletin_{duration_minutes}min_{timestamp_str}"
    bulletin_dir  = os.path.join(BULLETINS_DIR, bulletin_name)
    headlines_dir = os.path.join(bulletin_dir, 'headlines')
    scripts_dir   = os.path.join(bulletin_dir, 'scripts')

    os.makedirs(headlines_dir, exist_ok=True)
    os.makedirs(scripts_dir,   exist_ok=True)

    print(f"\n📦 Building {duration_minutes}-min bulletin: {bulletin_name}")
    print(f"   Items selected: {actual_count}")
    print("-" * 50)

    manifest = {
        'bulletin_name':     bulletin_name,
        'duration_minutes':  duration_minutes,
        'item_count':        actual_count,
        'created_at':        datetime.now().isoformat(),
        'items':             []
    }

    for idx, item in enumerate(selected, start=1):
        counter    = item.get('counter')
        media_type = item.get('media_type', 'x')
        priority   = item.get('priority', 'normal')
        headline   = item.get('headline', '')

        headline_audio_src = os.path.join(OUTPUT_HEADLINE_DIR, item['headline_audio'])
        script_audio_src   = os.path.join(OUTPUT_AUDIO_DIR,    item['script_audio'])

        ha_dest_name = f"{str(idx).zfill(2)}_{item['headline_audio']}"
        sa_dest_name = f"{str(idx).zfill(2)}_{item['script_audio']}"

        ha_dest = os.path.join(headlines_dir, ha_dest_name)
        sa_dest = os.path.join(scripts_dir,   sa_dest_name)

        shutil.copy2(headline_audio_src, ha_dest)
        shutil.copy2(script_audio_src,   sa_dest)

        print(f"  [{idx:02d}] [{priority.upper():8s}] {headline[:50]}")

        manifest['items'].append({
            'rank':            idx,
            'counter':         counter,
            'media_type':      media_type,
            'priority':        priority,
            'timestamp':       item.get('timestamp', ''),
            'headline':        headline,
            'headline_audio':  ha_dest_name,
            'script_audio':    sa_dest_name,
        })

    # Save manifest
    manifest_path = os.path.join(bulletin_dir, 'bulletin_manifest.json')
    with open(manifest_path, 'w', encoding='utf-8') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    print("-" * 50)
    print(f"✅ Bulletin built: {bulletin_dir}")
    return bulletin_dir


# ── CLI usage ─────────────────────────────────────────────────────────────────

if __name__ == '__main__':
    import sys
    duration = int(sys.argv[1]) if len(sys.argv) > 1 else 5
    result = build_bulletin(duration)
    if result:
        print(f"\n📁 Output: {result}")



