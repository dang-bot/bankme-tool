"""Test gender switching - simulate male/female segments"""
import sys
sys.stdout.reconfigure(encoding='utf-8')

from src.voice.cloner import voice_cloner
from src.voice.mixer import audio_mixer
from src.renderer.ffmpeg_render import video_renderer
from src.audio.hardsub_remover import hardsub_remover
from pathlib import Path
import srt
from datetime import timedelta

video_id = 12353

print('=== TESTING GENDER SWITCHING ===')
print()

# Create SRT with ODD segments as MALE, EVEN segments as FEMALE
print('1. Creating SRT with alternating male/female segments...')
subs = [
    srt.Subtitle(1, timedelta(seconds=1), timedelta(seconds=3), 'Hello, I am a MALE speaker'),
    srt.Subtitle(2, timedelta(seconds=4), timedelta(seconds=6), 'Hi, I am a FEMALE speaker'),
    srt.Subtitle(3, timedelta(seconds=7), timedelta(seconds=9), 'Male again here'),
    srt.Subtitle(4, timedelta(seconds=10), timedelta(seconds=12), 'Female speaking now'),
    srt.Subtitle(5, timedelta(seconds=13), timedelta(seconds=15), 'Male voice test'),
    srt.Subtitle(6, timedelta(seconds=16), timedelta(seconds=18), 'Female voice test'),
]

srt_path = f'data/processed/{video_id}/translated_vi_full.srt'
Path(srt_path).parent.mkdir(parents=True, exist_ok=True)
with open(srt_path, 'w', encoding='utf-8') as f:
    f.write(srt.compose(subs))
print(f'   Created: {srt_path}')
print()

# Generate dubbed audio with AUTO gender (will detect from original audio)
# Since we can't easily have both genders in one audio, let's manually assign
print('2. Generating dubbed audio with MANUAL gender assignment...')
print('   (Simulating: odd=MALE, even=FEMALE)')
print()

output_dir = Path(f'data/processed/{video_id}')
output_dir.mkdir(parents=True, exist_ok=True)

# Get reference
ref = voice_cloner.extract_reference_audio('data/processed/12347/vocal.wav', video_id)
print(f'   Reference: {ref}')
print()

# Generate audio for each segment with DIFFERENT GENDERS
segment_files = []
segments_dir = output_dir / "voice_segments"
segments_dir.mkdir(exist_ok=True)

lang_voices = voice_cloner.EDGE_TTS_VOICES.get("vi", {})
male_voices = lang_voices.get("male", ["vi-VN-NamMinhNeural"])
female_voices = lang_voices.get("female", ["vi-VN-HoaiMyNeural"])

for i, sub in enumerate(subs):
    segment_path = str(segments_dir / f"seg_{i:04d}.wav")
    
    # MANUAL assignment for demo: odd=male, even=female
    if i % 2 == 0:
        gender = "male"
        voice = male_voices[i % len(male_voices)]
    else:
        gender = "female"
        voice = female_voices[i % len(female_voices)]
    
    print(f'   Segment {i+1}: {gender.upper()} voice → {voice}')
    
    # Generate with Edge-TTS
    import asyncio
    from edge_tts import Communicate
    
    async def _speak():
        communicate = Communicate(sub.content, voice)
        await communicate.save(segment_path)
    
    asyncio.run(_speak())
    
    # Adjust duration
    target_duration = (sub.end - sub.start).total_seconds()
    adjusted_path = str(segments_dir / f"seg_{i:04d}_adj.wav")
    voice_cloner._adjust_duration(segment_path, adjusted_path, target_duration)
    
    segment_files.append({
        "path": adjusted_path,
        "start": sub.start.total_seconds(),
        "end": sub.end.total_seconds(),
    })

print()
print('3. Combining segments...')
final_audio_path = str(output_dir / "dubbed_voice.wav")
voice_cloner._combine_segments(segment_files, final_audio_path, subs)
print(f'   Final audio: {final_audio_path}')
print()

# Mix with original audio
print('4. Mixing with original audio...')
full_audio = 'data/processed/12347/full_audio.wav'
mix = audio_mixer.mix(
    final_audio_path,
    'data/processed/12347/bgm.wav',
    video_id,
    full_audio_path=full_audio
)
print(f'   Mixed: {mix["mixed_audio_path"]}')
print()

# Render video
print('5. Rendering final video...')
region = hardsub_remover.detect_subtitle_region('data/processed/12347/no_hardsub.mp4')
render = video_renderer.render(
    video_id,
    'data/processed/12347/no_hardsub.mp4',
    mix['mixed_audio_path'],
    srt_path,
    subtitle_region=region
)
print()
print('=== DONE! ===')
print(f'FINAL VIDEO: {render["output_path"]}')
print(f'Size: {render.get("file_size_mb")} MB')
print()
print('CHECK: Video should have ALTERNATING male/female voices!')
print('  - Odd segments (1,3,5): MALE voice')
print('  - Even segments (2,4,6): FEMALE voice')
