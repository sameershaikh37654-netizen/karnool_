# """
# Runner - Launches webhook_server and video_builder watch loop simultaneously.

# Flow:
#   1. webhook_server (Flask) runs in main thread — receives WhatsApp messages,
#      processes them, saves inputs/outputs, appends new items to metadata.json.
#   2. video_builder watch loop runs in a background thread — polls metadata.json
#      for new items and triggers build_bulletin_video() automatically.

# Usage:
#   python runner.py
#   python runner.py --duration 5 --port 8000
#   python runner.py --duration 30 --intro intro.mp4 --logo logo.mov
# """

# import argparse
# import os
# import sys
# import time
# import threading
# import logging

# logging.basicConfig(
#     level=logging.INFO,
#     format='%(asctime)s [%(levelname)s] %(message)s',
#     datefmt='%H:%M:%S'
# )
# logger = logging.getLogger(__name__)


# # ── Video builder watch loop ───────────────────────────────────────────────────

# def video_builder_watch(
#     duration_minutes: int,
#     logo_path: str,
#     intro_path: str,
#     poll_interval: int = 10
# ):
#     """
#     Background thread: watches metadata.json for new items.
#     When item count increases, triggers a fresh bulletin + video build.

#     Args:
#         duration_minutes: Bulletin duration (5 | 10 | 30 | 60)
#         logo_path:        Path to logo file (.mov / .png)
#         intro_path:       Path to intro video (.mp4)
#         poll_interval:    Seconds between metadata checks (default: 10)
#     """
#     from bulletin_builder import load_metadata, build_bulletin, METADATA_FILE
#     from video_builder import build_bulletin_video

#     logger.info(f"🎬 Video builder watch loop started (polling every {poll_interval}s)")
#     last_item_count = 0

#     while True:
#         try:
#             time.sleep(poll_interval)

#             # Wait until metadata.json exists
#             if not os.path.exists(METADATA_FILE):
#                 continue

#             items = load_metadata()
#             current_count = len(items)

#             if current_count > last_item_count:
#                 new_items = current_count - last_item_count
#                 logger.info(
#                     f"📥 {new_items} new item(s) detected "
#                     f"(total: {current_count}) — starting bulletin build..."
#                 )
#                 last_item_count = current_count

#                 # Step 1: Build bulletin folder (ranking + audio copy)
#                 bulletin_dir = build_bulletin(duration_minutes)
#                 if not bulletin_dir:
#                     logger.error("❌ Bulletin build failed — skipping video build")
#                     continue

#                 # Step 2: Build final bulletin video
#                 logger.info("🎬 Building bulletin video...")
#                 video_path = build_bulletin_video(bulletin_dir, logo_path, intro_path)
#                 if video_path:
#                     logger.info(f"✅ Bulletin video ready: {video_path}")
#                 else:
#                     logger.error("❌ Video build failed")

#         except Exception as e:
#             logger.error(f"❌ Video builder watch error: {e}", exc_info=True)


# # ── Argument parser ────────────────────────────────────────────────────────────

# def parse_args():
#     parser = argparse.ArgumentParser(description="Run webhook server + video builder together")
#     parser.add_argument('--duration', type=int, default=5,           help='Bulletin duration in minutes (5/10/30/60)')
#     parser.add_argument('--port',     type=int, default=8000,        help='Flask server port (default: 8000)')
#     parser.add_argument('--intro',    type=str, default='intro.mp4', help='Path to intro video')
#     parser.add_argument('--logo',     type=str, default='logo.mov',  help='Path to logo file')
#     parser.add_argument('--poll',     type=int, default=10,          help='Seconds between metadata polls (default: 10)')
#     return parser.parse_args()


# # ── Entry point ────────────────────────────────────────────────────────────────

# def main():
#     args = parse_args()

#     if args.duration not in [5, 10, 30, 60]:
#         logger.error("❌ Invalid duration. Choose from: 5, 10, 30, 60")
#         sys.exit(1)

#     logger.info("=" * 60)
#     logger.info("🚀 Starting News Bot Runner")
#     logger.info(f"   Webhook server  → port {args.port}")
#     logger.info(f"   Bulletin        → {args.duration} min")
#     logger.info(f"   Intro video     → {args.intro}")
#     logger.info(f"   Logo            → {args.logo}")
#     logger.info(f"   Poll interval   → {args.poll}s")
#     logger.info("=" * 60)

#     # ── Start video builder watch loop in background thread ───────────────────
#     watch_thread = threading.Thread(
#         target=video_builder_watch,
#         args=(args.duration, args.logo, args.intro, args.poll),
#         daemon=True,
#         name="VideoBuilderWatcher"
#     )
#     watch_thread.start()
#     logger.info("✅ Video builder watch thread started")

#     # ── Start Flask webhook server in main thread ──────────────────────────────
#     # use_reloader=False is required — reloader would spawn a second watch thread
#     logger.info(f"✅ Starting webhook server on port {args.port}...")
#     from webhook_server import app
#     app.run(host='0.0.0.0', port=args.port, debug=False, use_reloader=False)


# if __name__ == '__main__':
#     main()


"""
Runner - Entry point. Starts the webhook server.
Bulletin + video build is triggered automatically inside append_news_item()
every time a new news item is processed.

Usage:
  python runner.py
  python runner.py --port 8000
"""

import argparse
from webhook_server import app

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=8000, help='Flask server port')
    args = parser.parse_args()

    print(f"🚀 Starting webhook server on port {args.port}...")
    app.run(host='0.0.0.0', port=args.port, debug=False, use_reloader=False)

if __name__ == '__main__':
    main()

# from webhook_server import app
# from config import PORT

# if __name__ == '__main__':
#     print(f"🚀 Starting News Bot on port {PORT}...")
#     app.run(host='0.0.0.0', port=int(PORT), debug=False, use_reloader=False)
