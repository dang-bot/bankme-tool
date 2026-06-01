"""Quick smoke test for the downloader fix."""
import sys, os
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from pathlib import Path
import subprocess

# Remove existing file so yt-dlp re-downloads with new selector
for p in [
    "data/downloads/7462104521666284846.mp4",
    "data/downloads/7462104521666284846.info.json",
]:
    Path(p).unlink(missing_ok=True)

from src.downloader.manager import DownloadManager
dl = DownloadManager()
r = dl.download_video(
    "https://www.tiktok.com/@cspanofficial/video/7462104521666284846",
    source="auto",
)
print("Downloaded:", r["file_path"])

cmd = [
    "ffprobe", "-v", "error",
    "-show_entries", "stream=codec_type,codec_name",
    "-of", "csv=p=0",
    r["file_path"],
]
out = subprocess.run(cmd, capture_output=True, text=True).stdout
print("Streams:")
print(out)
assert "audio" in out, "FAIL: no audio stream"
print("OK: file has audio")
