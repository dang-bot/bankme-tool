"""Test automatic gender detection and voice assignment"""
import sys
sys.stdout.reconfigure(encoding='utf-8')

from src.voice.cloner import voice_cloner
from src.voice.mixer import audio_mixer
from src.renderer.ffmpeg_render import video_renderer
from src.audio.hardsub_remover import hardsub_remover

video_id = 12352

print('=== TESTING AUTOMATIC GENDER DETECTION ===')
print()

# Step 1: Detect gender
print('1. Detecting gender from original audio...')
gender = voice_cloner.detect_gender_from_audio('data/processed/12347/vocal.wav')
print(f'   Result: {gender.upper()}')
print(f'   (Pitch ~116Hz = Male range 85-180Hz)')
print()

# Step 2: Generate dubbed audio with AUTO gender
print('2. Generating dubbed audio with AUTO gender detection...')
ref = voice_cloner.extract_reference_audio('data/processed/12347/vocal.wav', video_id)
result = voice_cloner.generate_dubbed_audio(
    'data/processed/12347/translated_vi_full.srt',
    ref,
    video_id,
    'vi',
    voice_style='auto',
    original_vocal_path='data/processed/12347/vocal.wav'
)
print(f'   Dubbed audio: {result["dubbed_audio_path"]}')
print(f'   Segments generated: {result["segments_generated"]}')
print()

# Step 3: Mix with original audio
print('3. Mixing with original audio...')
full_audio = 'data/processed/12347/full_audio.wav'
mix = audio_mixer.mix(
    result['dubbed_audio_path'],
    'data/processed/12347/bgm.wav',
    video_id,
    full_audio_path=full_audio
)
print(f'   Mixed audio: {mix["mixed_audio_path"]}')
print()

# Step 4: Render final video
print('4. Rendering final video...')
region = hardsub_remover.detect_subtitle_region('data/processed/12347/no_hardsub.mp4')
render = video_renderer.render(
    video_id,
    'data/processed/12347/no_hardsub.mp4',
    mix['mixed_audio_path'],
    'data/processed/12347/translated_vi_full.srt',
    subtitle_region=region
)
print(f'   FINAL VIDEO: {render["output_path"]}')
print(f'   Size: {render.get("file_size_mb")} MB')
print()

print('=== DONE! Video uses AUTOMATIC gender detection ===')
print(f'Video path: {render["output_path"]}')
