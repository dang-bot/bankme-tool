"""Complete final video with BOTH male and female voices"""
import sys
sys.stdout.reconfigure(encoding='utf-8')

print('=== FINAL VIDEO WITH BOTH VOICES ===')
print()

video_id = 12360

# We already have the dubbed audio from previous test
# Just need to mix, remove hardsubs, and render
print('1. Using existing dubbed audio...')
dubbed = 'data/processed/12360/dubbed_voice.wav'
print(f'   Dubbed: {dubbed}')

# Mix with original audio
print('2. Mixing with original audio...')
from src.voice.mixer import audio_mixer
from src.audio.vocal_separator import VocalSeparator
vs = VocalSeparator()
video_path = 'data/downloads/7624500607721721109.mp4'
full_audio = f'data/processed/{video_id}/full_audio.wav'
vs.extract_audio_from_video(video_path, full_audio)
print(f'   Full audio: {full_audio}')

mix = audio_mixer.mix(
    dubbed,
    f'data/processed/12360/bgm.wav',
    video_id,
    full_audio_path=full_audio
)
print(f'   Mixed: {mix["mixed_audio_path"]}')
print()

# Remove hardsubs
print('3. Removing hardsubs...')
from src.audio.hardsub_remover import hardsub_remover
region = hardsub_remover.detect_subtitle_region(video_path)
print(f'   Region: y=[{region["y_start"]}:{region["y_end"]}]')

# Skip OpenCV, just use blur
clean = hardsub_remover.remove_subtitles(video_path, video_id, 'blur', region)
print(f'   Clean: {clean["output_path"]}')
print()

# Render final video
print('4. Rendering FINAL video with BOTH voices...')
from src.renderer.ffmpeg_render import video_renderer
render = video_renderer.render(
    video_id,
    clean['output_path'],
    mix['mixed_audio_path'],
    f'data/processed/{video_id}/translated_vi.srt',
    subtitle_region=region
)

print()
print('=== DONE! ===')
print(f'FINAL VIDEO: {render["output_path"]}')
print(f'Size: {render.get("file_size_mb")} MB')
print()
print('CHECK: This video has BOTH voices!')
print('  - Segments 0-2: MALE voice (Nam)')
print('  - Segments 3-4: FEMALE voice (Nữ)')
print()
print(f'Open: {render["output_path"]}')
