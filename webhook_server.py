"""
Flask Webhook Server for Gupshup Integration
"""
from flask import Flask, json, request, jsonify
from main import NewsBot
from bulletin_builder import build_bulletin
from video_builder import build_bulletin_video
import logging
import threading
from time import sleep
import tempfile
import os

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)
bot = NewsBot()


def process_expired_queue():
    """
    Background worker — runs every 5 seconds.
    1. Expired media WITH caption → process
    2. Expired media WITHOUT caption → already discarded inside get_expired_media()
    3. Expired text (no media arrived) → process as text-only
    """
    while True:
        try:
            sleep(5)

            # ── Handle expired media (with caption) ──────────────────────────
            for item in bot.message_queue.get_expired_media():
                sender = item['sender']
                media_data = item['media']
                logger.info(f"⏰ Processing expired media+caption for {sender}")

                ext_map = {'image': '.jpg', 'video': '.mp4', 'audio': '.mp3'}
                ext = ext_map.get(media_data['type'], '.bin')
                temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=ext)
                temp_file.close()

                if bot.gupshup.download_media(media_data['url'], temp_file.name):
                    result = bot.process_message(
                        text=media_data.get('text'),    # inline caption
                        media_path=temp_file.name,
                        sender=sender
                    )
                    if result['success'] and result.get('headline'):
                        bot.gupshup.send_message(
                            sender,
                            f"✅ వార్త ప్రాసెస్ అయింది!\n\n📰 {result['headline']}"
                        )
                os.unlink(temp_file.name)

            # ── Handle expired text (no media arrived) ───────────────────────
            for item in bot.message_queue.get_expired_text():
                sender = item['sender']
                text_data = item['text_data']
                logger.info(f"⏰ Processing expired text-only for {sender}")

                result = bot.process_message(
                    text=text_data.get('text'),
                    media_path=None,
                    sender=sender
                )
                if result['success'] and result.get('headline'):
                    bot.gupshup.send_message(
                        sender,
                        f"✅ వార్త ప్రాసెస్ అయింది!\n\n📰 {result['headline']}"
                    )

        except Exception as e:
            logger.error(f"Background worker error: {e}")
            sleep(5)


# Start background worker
threading.Thread(target=process_expired_queue, daemon=True).start()
logger.info("🚀 Background worker started")


@app.route('/', methods=['GET', 'POST'])
@app.route('/webhook', methods=['GET', 'POST'])
@app.route('/gupshup/webhook', methods=['GET', 'POST'])
def webhook():
    try:
        if 'application/json' in request.content_type:
            webhook_data = request.json
        else:
            webhook_data = request.get_json(force=True)

        # Sandbox handshake
        if webhook_data.get('type') == 'user-event':
            payload = webhook_data.get('payload', {})
            if payload.get('type') == 'sandbox-start':
                logger.info("✅ Sandbox webhook acknowledged")
                return jsonify({'status': 'success'}), 200

        if webhook_data.get('type') not in ['message-event', 'user-event', 'message']:
            return jsonify({'status': 'acknowledged'}), 200

        result = bot.process_gupshup_webhook(webhook_data)

        if result.get('waiting'):
            logger.info("⏳ Waiting for matching message...")
            return jsonify({'status': 'waiting'}), 200

        if result.get('duplicate'):
            logger.info("⭕ Duplicate, skipping")
            return jsonify({'status': 'duplicate'}), 200

        if result.get('success'):
            sender = result.get('sender')
            if sender and result.get('headline'):
                bot.gupshup.send_message(
                    sender,
                    f"✅ వార్త ప్రాసెస్ అయింది!\n\n📰 {result['headline']}"
                )
            logger.info("✅ Success")
            return jsonify({'status': 'success', 'headline': result.get('headline')}), 200

        if webhook_data.get('type') == 'user-event':
            return jsonify({'status': 'success'}), 200

        logger.error(f"❌ Failed: {result.get('error')}")
        return jsonify({'status': 'error', 'error': result.get('error')}), 400

    except Exception as e:
        logger.error(f"❌ Error: {e}")
        logger.exception("Full traceback:")
        return jsonify({'status': 'error', 'error': str(e)}), 500


@app.route('/health', methods=['GET'])
def health():
    return jsonify({'status': 'healthy'}), 200


@app.route('/build-bulletin', methods=['GET', 'POST'])
def build_bulletin_endpoint():
    """
    Build a bulletin for a given duration.

    GET  /build-bulletin?duration=30
    POST /build-bulletin  {"duration": 30}

    Valid durations: 5, 10, 30, 60
    """
    try:
        # Accept duration from query param or JSON body
        if request.method == 'POST':
            body     = request.get_json(force=True) or {}
            duration = int(body.get('duration', 5))
        else:
            duration = int(request.args.get('duration', 5))

        if duration not in [5, 10, 30, 60]:
            return jsonify({'status': 'error', 'error': 'Invalid duration. Use 5, 10, 30 or 60'}), 400

        logger.info(f"📦 Building {duration}-min bulletin...")
        bulletin_dir = build_bulletin(duration)

        if bulletin_dir:
            logger.info(f"✅ Bulletin ready: {bulletin_dir}")
            return jsonify({
                'status':       'success',
                'duration_min': duration,
                'output_dir':   bulletin_dir,
            }), 200
        else:
            return jsonify({'status': 'error', 'error': 'Bulletin build failed — check logs'}), 500

    except Exception as e:
        logger.error(f"❌ Bulletin build error: {e}")
        logger.exception("Full traceback:")
        return jsonify({'status': 'error', 'error': str(e)}), 500


@app.route('/build-video', methods=['GET', 'POST'])
def build_video_endpoint():
    """
    Build the final bulletin MP4 video.

    GET  /build-video?duration=30
    POST /build-video  {"duration": 30, "logo": "path/to/logo.png", "intro": "path/to/intro.mp4"}

    logo and intro default to project-root logo.png and intro.mp4 if not provided.
    """
    try:
        if request.method == 'POST':
            body     = request.get_json(force=True) or {}
            duration = int(body.get('duration', 5))
            logo     = body.get('logo',  'logo.mov')
            intro    = body.get('intro', 'intro.mp4')
        else:
            duration = int(request.args.get('duration', 5))
            logo     = request.args.get('logo',  'logo.mov')
            intro    = request.args.get('intro', 'intro.mp4')

        if duration not in [5, 10, 30, 60]:
            return jsonify({'status': 'error', 'error': 'Invalid duration. Use 5, 10, 30 or 60'}), 400

        # Step 1: Build bulletin folder (ranking + audio copy)
        logger.info(f"📦 Building {duration}-min bulletin...")
        bulletin_dir = build_bulletin(duration)
        if not bulletin_dir:
            return jsonify({'status': 'error', 'error': 'Bulletin build failed'}), 500

        # Step 2: Build video from bulletin folder
        logger.info(f"🎬 Building video...")
        video_path = build_bulletin_video(bulletin_dir, logo, intro)
        if not video_path:
            return jsonify({'status': 'error', 'error': 'Video build failed'}), 500

        logger.info(f"✅ Video ready: {video_path}")
        return jsonify({
            'status':        'success',
            'duration_min':  duration,
            'bulletin_dir':  bulletin_dir,
            'video_path':    video_path,
        }), 200

    except Exception as e:
        logger.error(f"❌ Video build error: {e}")
        logger.exception("Full traceback:")
        return jsonify({'status': 'error', 'error': str(e)}), 500


if __name__ == '__main__':
    from config import PORT
    app.run(host='0.0.0.0', port=PORT, debug=False)