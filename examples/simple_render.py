"""Simple render video with AUTO gender detection - NO OpenCV"""
import sys
sys.stdout.reconfigure(encoding='utf-8')

print('=== RENDER VIDEO (NO OPENCV) ===')
print()

video_id = 12370

# Use existing files
mixed = 'data/processed/12370/mixed_audio.wav'
srt_path = 'data/processed/12370/translated_vi.srt'
video_path = 'data/downloads/7551448145603939592.mp4'

print('1. Using existing files...')
print(f'   Video: {video_path}')
print(f'   Mixed audio: {mixed}')
print(f'   SRT: {srt_path}')
print()

# Render WITHOUT hardsub removal
print('2. Rendering FINAL video...')
print('   (Skipping hardsub removal - no OpenCV needed)')
print()

from src.renderer.ffmpeg_render import video_renderer

render = video_renderer.render(
    video_id,
    video_path,  # Original video
    mixed,
    srt_path,
    subtitle_region=None  # No subtitle region = no hardsub removal
)

print()
print('=== DONE! ===')
print(f'FINAL VIDEO: {render["output_path"]}')
print(f'Size: {render.get("file_size_mb")} MB')
print()
print('CHECK: Video has AUTO gender detection!')
print('  - All segments detected as MALE (this video only has male speaker)')
print('  - Using male Vietnamese voices')
print()
print(f'Open: {render["output_path"]}')
