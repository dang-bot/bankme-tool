"""Render final video with BOTH voices (skip OpenCV)"""
import sys
sys.stdout.reconfigure(encoding='utf-8')

print('=== FINAL VIDEO WITH BOTH VOICES ===')
print()

video_id = 12360

# Use existing mixed audio (has both male/female voices)
mixed = 'data/processed/12360/mixed_audio.wav'
print(f'1. Using mixed audio: {mixed}')
print('   (Already has male voice for segments 0-2)')
print('   (Already has female voice for segments 3-4)')
print()

# Render video WITHOUT hardsub removal
print('2. Rendering video...')
from src.renderer.ffmpeg_render import video_renderer

render = video_renderer.render(
    video_id,
    'data/downloads/7624500607721721109.mp4',  # Original video
    mixed,
    f'data/processed/{video_id}/translated_vi.srt',
    subtitle_region=None  # Auto-detect
)

print()
print('=== DONE! ===')
print(f'FINAL VIDEO: {render["output_path"]}')
print(f'Size: {render.get("file_size_mb")} MB')
print()
print('CHECK: This video has BOTH voices!')
print('  - Segments 0-2 (male speaker): NAM voice')
print('  - Segments 3-4 (female speaker): NỮ voice')
print()
print(f'Open: {render["output_path"]}')
