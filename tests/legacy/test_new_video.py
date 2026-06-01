"""Download and test new video with both genders"""
import sys
sys.stdout.reconfigure(encoding='utf-8')

print('=== TESTING NEW VIDEO WITH BOTH GENDERS ===')
print()

# Step 1: Download video
print('1. Downloading video with both male and female speakers...')
from src.downloader.manager import download_manager

result = download_manager.download_video(
    'https://www.tiktok.com/@kn_cew_hmh/video/7624500607721721109',
    'auto'
)
video_path = result['file_path']
print(f'   Downloaded: {video_path}')
print(f'   Title: {result["title"]}')
print(f'   Duration: {result["duration"]}s')
print()

# Step 2: Process with AUTO gender detection
print('2. Processing with AUTOMATIC gender detection...')
print('   (System will detect male/female for each segment)')
print()

from src.audio.vocal_separator import vocal_separator
from src.voice.cloner import voice_cloner
from src.voice.mixer import audio_mixer
from src.renderer.ffmpeg_render import video_renderer
from src.audio.hardsub_remover import hardsub_remover

video_id = 12360

# Separate audio
print('3. Separating audio...')
sep = vocal_separator.separate(video_path, video_id)
vocal_path = sep['vocal_path']
print(f'   Vocal: {vocal_path}')
print()

# Get reference
ref = voice_cloner.extract_reference_audio(vocal_path, video_id)
print(f'4. Reference: {ref}')
print()

# Transcribe
print('5. Transcribing...')
from src.audio.stt import speech_to_text
trans = speech_to_text.transcribe(vocal_path, video_id)
srt_path = trans['srt_path']
print(f'   SRT: {srt_path}')
print(f'   Language: {trans["language"]}')
print(f'   Segments: {trans["segments_count"]}')
print()

# For now, use the original SRT (or create Vietnamese translation)
# Just use the original for testing gender detection
import shutil
import srt
with open(srt_path, 'r', encoding='utf-8') as f:
    subs = list(srt.parse(f.read()))

# Create simple Vietnamese translation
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
with open(translated_srt, 'w', encoding='utf-8') as f:
    f.write(srt.compose(new_subs))
print(f'6. Created: {translated_srt}')
print()

# Generate dubbed audio with AUTO gender detection
print('7. Generating dubbed audio with AUTOMATIC gender detection...')
print('   (Will detect male/female for each segment)')
print()

result = voice_cloner.generate_dubbed_audio(
    translated_srt,
    ref,
    video_id,
    'vi',
    voice_style='auto',
    original_vocal_path=vocal_path
)
print(f'   Dubbed: {result["dubbed_audio_path"]}')
print(f'   Segments: {result["segments_generated"]}')
print()

# Mix with original audio
print('8. Mixing with original audio...')
full_audio = vocal_separator.extract_audio_from_video(video_path, 
                                           f'data/processed/{video_id}/full_audio.wav')
mix = audio_mixer.mix(
    result['dubbed_audio_path'],
    sep['bgm_path'],
    video_id,
    full_audio_path=full_audio
)
print(f'   Mixed: {mix["mixed_audio_path"]}')
print()

# Remove hardsubs
print('9. Removing hardsubs...')
region = hardsub_remover.detect_subtitle_region(video_path)
print(f'   Region: y=[{region["y_start"]}:{region["y_end"]}]')
clean = hardsub_remover.remove_subtitles(video_path, video_id, 'blur', region)
print(f'   Clean: {clean["output_path"]}')
print()

# Render final video
print('10. Rendering final video...')
render = video_renderer.render(
    video_id,
    clean['output_path'],
    mix['mixed_audio_path'],
    translated_srt,
    subtitle_region=region
)
print()
print('=== DONE! ===')
print(f'FINAL VIDEO: {render["output_path"]}')
print(f'Size: {render.get("file_size_mb")} MB')
print()
print('CHECK: This video has AUTOMATIC gender detection!')
print('  - Male segments → Male voice')
print('  - Female segments → Female voice')
