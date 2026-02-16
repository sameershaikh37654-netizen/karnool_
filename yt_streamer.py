#!/usr/bin/env python3
"""
YouTube Live Streamer - Streams bulletins with IST clock overlay
"""

import os
import time
import subprocess
from pathlib import Path
from datetime import datetime
import pytz
from dotenv import load_dotenv

load_dotenv()

RTMPS_URL = "rtmps://a.rtmps.youtube.com/live2"
BULLETINS_DIR = "./outputs/bulletins"

def get_stream_key():
    key = os.getenv("YT_STREAM_KEY")
    if not key:
        raise RuntimeError("YT_STREAM_KEY not found in .env")
    return key

def create_ist_clock_segment(out_path: str, duration: int = 2):
    """Create 2s black screen with live IST time"""
    ist = pytz.timezone("Asia/Kolkata")
    ist_time = datetime.now(ist).strftime("%I:%M:%S %p IST").lstrip("0")
    
    # Escape colons for ffmpeg
    safe_time = ist_time.replace(':', '\\:')
    
    subprocess.run([
        'ffmpeg', '-y',
        '-f', 'lavfi', '-i', f'color=c=black:s=1920x1080:r=25:d={duration}',
        '-f', 'lavfi', '-i', 'anullsrc=r=44100:cl=stereo',
        '-vf', f"drawtext=fontsize=80:fontcolor=white:x=(w-text_w)/2:y=(h-text_h)/2:"
               f"text='{safe_time}':fontfile='C\\:/Windows/Fonts/arial.ttf'",
        '-c:v', 'libx264', '-preset', 'fast', '-crf', '23',
        '-c:a', 'aac', '-ar', '44100', '-ac', '2',
        '-t', str(duration), '-shortest',
        out_path
    ], check=True)

# def latest_bulletin():
#     """Find latest bulletin video"""
#     bulletins = Path(BULLETINS_DIR)
#     if not bulletins.exists():
#         return None
    
#     videos = list(bulletins.glob("*/bulletin_*.mp4"))
#     if not videos:
#         return None
    
#     return max(videos, key=lambda f: f.stat().st_mtime)

def wait_until_ready(video: Path, timeout=60):
    """Wait until file is stable"""
    last_size = -1
    stable = 0
    start = time.time()
    
    while time.time() - start < timeout:
        if not video.exists():
            time.sleep(1)
            continue
        
        size = video.stat().st_size
        if size == last_size and size > 0:
            stable += 1
            if stable >= 3:
                return True
        else:
            stable = 0
        
        last_size = size
        time.sleep(1)
    
    return False

def stream_with_clock(bulletin_video: Path, stream_key: str):
    """Stream bulletin with IST clock prepended"""
    # Create fresh IST clock
    clock_file = Path('./tmp/ist_clock.mp4')
    clock_file.parent.mkdir(exist_ok=True)
    
    create_ist_clock_segment(str(clock_file))
    
    # Create concat list
    concat_list = Path('./tmp/stream_playlist.txt')
    with open(concat_list, 'w') as f:
        f.write(f"file '{clock_file.resolve()}'\n")
        f.write(f"file '{bulletin_video.resolve()}'\n")
    
    # Stream to YouTube
    cmd = [
        'ffmpeg', '-stream_loop', '-1','-re',
        '-f', 'concat', '-safe', '0', '-i', str(concat_list),
        '-c:v', 'libx264', '-preset', 'veryfast',
        '-maxrate', '4500k', '-bufsize', '9000k',
        '-pix_fmt', 'yuv420p', '-g', '60',
        '-c:a', 'aac', '-b:a', '128k', '-ar', '44100',
        '-f', 'flv', f'{RTMPS_URL}/{stream_key}'
    ]
    
    print(f"🔴 STREAMING: {bulletin_video.name}")
    return subprocess.Popen(cmd)

# def main():
#     stream_key = get_stream_key()
#     print(f"📡 YouTube Live Streamer Started")
#     print(f"📁 Watching: {Path(BULLETINS_DIR).resolve()}\n")
    
#     current_video = None
#     process = None
    
#     while True:
#         latest = latest_bulletin()
        
#         if not latest:
#             print("⏳ No bulletins yet...")
#             time.sleep(5)
#             continue
        
#         # New bulletin detected
#         if latest != current_video:
#             if process:
#                 print("\n🆕 New bulletin detected, switching...")
#                 process.terminate()
#                 process.wait()
            
#             if wait_until_ready(latest):
#                 current_video = latest
#                 process = stream_with_clock(latest, stream_key)
#             else:
#                 print("❌ Bulletin not ready, waiting...")
        
#         time.sleep(5)


def get_all_bulletins_sorted():
    """Return all bulletin videos sorted oldest → newest"""
    bulletins = Path(BULLETINS_DIR)
    if not bulletins.exists():
        return []
    videos = list(bulletins.glob("*/bulletin_*.mp4"))
    return sorted(videos, key=lambda f: f.stat().st_mtime)


def main():
    stream_key = get_stream_key()
    print(f"📡 YouTube Live Streamer Started")
    print(f"📁 Watching: {Path(BULLETINS_DIR).resolve()}\n")

    streamed = set()   # track already-streamed bulletin paths
    process  = None

    while True:
        all_bulletins = get_all_bulletins_sorted()

        # Find next unstreamed bulletin
        next_bulletin = None
        for video in all_bulletins:
            if str(video) not in streamed:
                next_bulletin = video
                break

        if not next_bulletin:
            # All caught up — wait for new one
            if process and process.poll() is None:
                # Current stream still running, let it finish
                time.sleep(5)
                continue
            print("⏳ Waiting for new bulletin...")
            time.sleep(5)
            continue

        # Wait for file to be fully written
        if not wait_until_ready(next_bulletin):
            print(f"❌ Bulletin not ready: {next_bulletin.name}")
            time.sleep(5)
            continue

        # Stop current stream if running
        if process and process.poll() is None:
            print(f"\n🆕 Queuing next bulletin: {next_bulletin.name}")
            process.terminate()
            process.wait()

        # Stream it
        streamed.add(str(next_bulletin))
        process = stream_with_clock(next_bulletin, stream_key)
        print(f"🔴 Now streaming: {next_bulletin.name}")

        # Wait for this stream to finish before moving to next
        process.wait()

if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print("\n🛑 Stream stopped")
