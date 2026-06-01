"""Test dubbing Korean video with CHARACTER-BASED voice assignment"""
import sys
sys.stdout.reconfigure(encoding='utf-8')

print('=== TESTING KOREAN VIDEO: @choisusu_korean ===')
print()

# Step 1: Use existing video or download
print('1. Getting video...')
from pathlib import Path

video_path = 'data/downloads/7388066877664251137.mp4'
video_id = 12390

if not Path(video_path).exists():
    print('   Downloading...')
    from src.downloader.manager import download_manager
    result = download_manager.download_video(
        'https://www.tiktok.com/@choisusu_korean/video/7388066877664251137',
        'auto'
    )
    video_path = result['file_path']
    print(f'   Downloaded: {video_path}')
    print(f'   Title: {result["title"]}')
    print(f'   Duration: {result["duration"]}s')
else:
    print(f'   Using existing: {video_path}')

print()

# Step 2: Separate audio (use instance directly)
print('2. Separating audio...')
from src.audio.vocal_separator import vocal_separator
sep = vocal_separator.separate(video_path, video_id)
vocal_path = sep['vocal_path']
print(f'   Vocal: {vocal_path}')
print(f'   BGM: {sep["bgm_path"]}')
print()

# Step 3: Transcribe
print('3. Transcribing...')
from src.audio.stt import speech_to_text
trans = speech_to_text.transcribe(vocal_path, video_id)
srt_path = trans['srt_path']
print(f'   SRT: {srt_path}')
print(f'   Language: {trans["language"]}')
print(f'   Segments: {trans["segments_count"]}')
print()

# Step 4: Create Vietnamese SRT
print('4. Creating Vietnamese SRT...')
import srt
with open(srt_path, 'r', encoding='utf-8') as f:
    subs = list(srt.parse(f.read()))

vi_texts = [f'Segment {i+1}' for i in range(len(subs))]
new_subs = []
for i, sub in enumerate(subs):
    new_subs.append(srt.Subtitle(
        index=i+1,
        start=sub.start,
        end=sub.end,
        content=vi_texts[i]
    ))

translated_srt = f'data/processed/{video_id}/translated_vi.srt'
Path(translated_srt).parent.mkdir(parents=True, exist_ok=True)
with open(translated_srt, 'w', encoding='utf-8') as f:
    f.write(srt.compose(new_subs))
print(f'   Created: {translated_srt}')
print()

# Step 5: Generate with SPEAKER MODE (use instance directly)
print('5. Generating dubbed audio with SPEAKER MODE...')
print('   (Will identify characters, assign consistent voice!)')
print()

from src.voice.cloner import voice_cloner
ref = voice_cloner.extract_reference_audio(vocal_path, video_id)

result = voice_cloner.generate_dubbed_audio(
    translated_srt,
    ref,
    video_id,
    'vi',
    voice_style='speaker',  # CHARACTER-BASED!
    original_vocal_path=vocal_path
)

print()
print('=== SPEAKER DETECTION RESULTS ===')
print(f'Dubbed audio: {result["dubbed_audio_path"]}')
print(f'Segments generated: {result["segments_generated"]}')
print()

if 'speakers' in result:
    print(f'Found {len(result["speakers"])} speaker(s) in video:')
    for sid, voice in result['speakers'].items():
        print(f'  {sid}: {voice.upper()}')
    print()
    print('CHECK: Each speaker has ONE consistent voice!')
    print('  - All segments from Speaker A use SAME voice')
    print('  - All segments from Speaker B use SAME voice')
else:
    print('Speaker info not in result')
    print('Check logs above for: "SPEAKER MODE", "Segment X: Using..."')

print()
print('=== NEXT STEPS ===')
print('6. Mixing with original audio...')
from src.voice.mixer import audio_mixer

# Get full audio
full_audio = vocal_separator.extract_audio_from_video(
    video_path, 
    f'data/processed/{video_id}/full_audio.wav'
)

mix = audio_mixer.mix(
    result['dubbed_audio_path'],
    sep['bgm_path'],
    video_id,
    full_audio_path=full_audio
)
print(f'   Mixed: {mix["mixed_audio_path"]}')
print()

print('7. Rendering FINAL video...')
from src.renderer.ffmpeg_render import video_renderer
from src.audio.hardsub_remover import hardsub_remover

region = hardsub_remover.detect_subtitle_region(video_path)
print(f'   Region: y=[{region["y_start"]}:{region["y_end"]}]')

render = video_renderer.render(
    video_id,
    video_path,  # Original video
    mix['mixed_audio_path'],
    translated_srt,
    subtitle_region=region
)

print()
print('=== DONE! ===')
print(f'FINAL VIDEO: {render["output_path"]}')
print(f'Size: {render.get("file_size_mb")} MB')
print()
print('CHECK THIS VIDEO:')
print('  - Has CHARACTER-BASED voice assignment!')
print('  - Speaker A (MALE) uses: Same male voice for ALL segments')
print('  - Speaker B (FEMALE) uses: Same female voice for ALL segments')
print()
print('Open video:')
print(f'  {render["output_path"]}')
