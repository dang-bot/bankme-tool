import subprocess
from pathlib import Path

ffmpeg = r"C:\Users\huy81\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg.Essentials_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-8.1.1-essentials_build\bin\ffmpeg.exe"
vid = "data/processed/19304/no_hardsub.mp4"
aud = "data/processed/19304/mixed_audio.wav"
srt = "data/processed/19304/translated_vi.srt"

print(f"video exists: {Path(vid).exists()}")
print(f"audio exists: {Path(aud).exists()}")
print(f"srt exists: {Path(srt).exists()}")

srt_escaped = srt.replace("\\", "/").replace(":", "\\:")
style = "FontName=Arial,FontSize=20"
vf = f"subtitles='{srt_escaped}':force_style='{style}'"
print(f"vf: {vf}")

cmd = [ffmpeg, "-y", "-i", vid, "-i", aud, "-vf", vf, "-c:v", "h264_nvenc", "-t", "5", "-f", "null", "-"]
result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
print(f"RC: {result.returncode}")
if result.returncode != 0:
    print(f"ERR: {result.stderr[-1500:]}")
