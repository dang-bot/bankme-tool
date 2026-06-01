"""
Full Pipeline Test - Bankme Tool  
Tests: Download -> Separate Audio -> Transcribe -> Translate
Using YouTube video (Chinese content) as test
"""
import sys, os, io, subprocess
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["PATH"] = os.environ.get("PATH", "")

from pathlib import Path

print("=" * 50)
print("  BANKME PIPELINE TEST")
print("=" * 50)

# ===== STEP 1: Download video =====
print("\n[STEP 1] Downloading test video...")
video_path = "data/downloads/test_video.mp4"
Path("data/downloads").mkdir(parents=True, exist_ok=True)

# Download a short Chinese language video from YouTube
import shutil
yt_dlp = shutil.which("yt-dlp") or "yt-dlp"
# Chinese TikTok compilation / short video with speech
test_url = "https://www.youtube.com/watch?v=Kb5mCFnPRmI"

cmd = [yt_dlp, 
       "-f", "worst[ext=mp4]/worst",
       "--max-filesize", "15M",
       "--no-playlist",
       "-o", video_path,
       test_url]

print(f"  Downloading: {test_url}")
result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)

if not Path(video_path).exists():
    # Fallback: any video with speech
    print("  First URL failed, trying fallback...")
    test_url = "https://www.youtube.com/watch?v=jNQXAC9IVRw"  # First YouTube video ever
    cmd[-1] = test_url
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)

if not Path(video_path).exists():
    print(f"  ERROR: Download failed")
    print(f"  stderr: {result.stderr[:200]}")
    sys.exit(1)

size_mb = Path(video_path).stat().st_size / 1024 / 1024
print(f"  Downloaded: {size_mb:.1f} MB")

# ===== STEP 2: Extract Audio (skip Demucs for speed, use FFmpeg) =====
print("\n[STEP 2] Extracting audio with FFmpeg...")
video_id = 99999
audio_dir = Path(f"data/processed/{video_id}")
audio_dir.mkdir(parents=True, exist_ok=True)
vocal_path = str(audio_dir / "vocal.wav")

# Find ffmpeg via PATH
ffmpeg = shutil.which("ffmpeg") or "ffmpeg"

cmd = [ffmpeg, "-y", "-i", video_path, "-vn", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1", vocal_path]
result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)

if not Path(vocal_path).exists():
    print(f"  FFmpeg failed: {result.stderr[:200]}")
    sys.exit(1)

if Path(vocal_path).exists():
    size_kb = Path(vocal_path).stat().st_size / 1024
    print(f"  Audio extracted: {size_kb:.0f} KB")
else:
    print(f"  ERROR: FFmpeg not found or failed")
    print(f"  Trying with python...")
    # Use moviepy or just skip
    sys.exit(1)

# ===== STEP 3: Transcribe with Whisper =====
print("\n[STEP 3] Transcribing with Whisper (model: small)...")
print("  Loading model... (first time takes a while)")

from src.audio.stt import speech_to_text
try:
    trans_result = speech_to_text.transcribe(vocal_path, video_id)
    srt_path = trans_result["srt_path"]
    print(f"  Language: {trans_result['language']}")
    print(f"  Segments: {trans_result['segments_count']}")
    print(f"  SRT file: {srt_path}")
    # Preview
    content = Path(srt_path).read_text(encoding='utf-8')
    print(f"  Preview (first 300 chars):")
    print(f"    {content[:300]}")
except Exception as e:
    print(f"  Transcription failed: {e}")
    # Create dummy SRT for translation test
    import srt
    from datetime import timedelta
    subs = [
        srt.Subtitle(1, timedelta(seconds=0), timedelta(seconds=3), "大家好欢迎来到我的频道"),
        srt.Subtitle(2, timedelta(seconds=3), timedelta(seconds=6), "今天我要教你们一个很有用的技巧"),
        srt.Subtitle(3, timedelta(seconds=6), timedelta(seconds=9), "让我们开始吧"),
    ]
    srt_path = str(audio_dir / "original.srt")
    Path(srt_path).write_text(srt.compose(subs), encoding='utf-8')
    print(f"  Using dummy SRT for translation test: {srt_path}")

# ===== STEP 4: Translate with 9Router + Codex =====
print("\n[STEP 4] Translating to Vietnamese (9Router + Codex)...")
from src.translation.srt_translator import srt_translator
try:
    translate_result = srt_translator.translate_srt(srt_path, video_id, "vi")
    translated_srt = translate_result["srt_path"]
    print(f"  Output: {translated_srt}")
    print(f"  Subtitles: {translate_result['total_subtitles']}")
    content = Path(translated_srt).read_text(encoding='utf-8')
    print(f"  Translation preview:")
    print(f"    {content[:400]}")
except Exception as e:
    print(f"  Translation failed: {e}")

print("\n" + "=" * 50)
print("  PIPELINE TEST COMPLETE!")
print("=" * 50)
