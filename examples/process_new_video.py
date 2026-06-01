"""Download and process video with full AUTO gender detection"""
import sys
sys.stdout.reconfigure(encoding='utf-8')

print('=== XỬ LÝ VIDEO MỚI VỚI AI ===')
print()

# Step 1: Download video
print('1. Downloading new video...')
from src.downloader.manager import download_manager

result = download_manager.download_video(
    'https://www.tiktok.com/@nvn.kdrama/video/7551448145603939592',
    'auto'
)
video_path = result['file_path']
print(f'   Downloaded: {video_path}')
print(f'   Title: {result["title"]}')
print(f'   Duration: {result["duration"]}s')
print()

# Step 2: Separate audio
print('2. Separating audio...')
from src.audio.vocal_separator import VocalSeparator
vs = VocalSeparator()
sep = vs.separate(video_path, 12370)
vocal_path = sep['vocal_path']
print(f'   Vocal: {vocal_path}')
print(f'   BGM: {sep["bgm_path"]}')
print()

# Step 3: Transcribe
print('3. Transcribing...')
from src.audio.stt import speech_to_text
trans = speech_to_text.transcribe(vocal_path, 12370)
srt_path = trans['srt_path']
print(f'   SRT: {srt_path}')
print(f'   Language: {trans["language"]}')
print(f'   Segments: {trans["segments_count"]}')
print()

# Step 4: Create Vietnamese SRT (simple for test)
print('4. Creating Vietnamese SRT...')
import srt
with open(srt_path, 'r', encoding='utf-8') as f:
    subs = list(srt.parse(f.read()))

# Simple Vietnamese text for each segment
vi_texts = [f'Segment {i+1}' for i in range(len(subs))]
new_subs = []
for i, sub in enumerate(subs):
    new_subs.append(srt.Subtitle(
        index=i+1,
        start=sub.start,
        end=sub.end,
        content=vi_texts[i]
    ))

translated_srt = f'data/processed/12370/translated_vi.srt'
with open(translated_srt, 'w', encoding='utf-8') as f:
    f.write(srt.compose(new_subs))
print(f'   Created: {translated_srt}')
print()

# Step 5: Generate dubbed audio with AUTO gender detection
print('5. Generating dubbed audio with AUTOMATIC gender detection...')
print('   (Will detect MALE/FEMALE for each segment)')
print()

from src.voice.cloner import VoiceCloner
vc = VoiceCloner()
ref = vc.extract_reference_audio(vocal_path, 12370)

result = vc.generate_dubbed_audio(
    translated_srt,
    ref,
    12370,
    'vi',
    voice_style='auto',
    original_vocal_path=vocal_path
)
print(f'   Dubbed: {result["dubbed_audio_path"]}')
print(f'   Segments generated: {result["segments_generated"]}')
print()

# Step 6: Mix with original audio
print('6. Mixing with original audio...')
from src.voice.mixer import audio_mixer

# Get full audio
full_audio = vs.extract_audio_from_video(video_path, f'data/processed/12370/full_audio.wav')

mix = audio_mixer.mix(
    result['dubbed_audio_path'],
    sep['bgm_path'],
    12370,
    full_audio_path=full_audio
)
print(f'   Mixed: {mix["mixed_audio_path"]}')
print()

# Step 7: Render final video
print('7. Rendering FINAL video with both voices...')
from src.renderer.ffmpeg_render import video_renderer
from src.audio.hardsub_remover import hardsub_remover

region = hardsub_remover.detect_subtitle_region(video_path)
print(f'   Region: y=[{region["y_start"]}:{region["y_end"]}]')

render = video_renderer.render(
    12370,
    video_path,  # Use original video
    mix['mixed_audio_path'],
    translated_srt,
    subtitle_region=region
)

print()
print('=== HOÀN THÀNH! ===')
print(f'FINAL VIDEO: {render["output_path"]}')
print(f'Size: {render.get("file_size_mb")} MB')
print()
print('CHECK: Video has AUTOMATIC gender detection!')
print('  - Male segments → Male voice (vi-VN-NamMinhNeural, etc.)')
print('  - Female segments → Female voice (vi-VN-HoaiMyNeural, etc.)')
print()
print('Open video:')
print(f'  {render["output_path"]}')
