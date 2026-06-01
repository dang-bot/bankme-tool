"""Test SPEAKER MODE with consistent voice per character"""
import sys
sys.stdout.reconfigure(encoding='utf-8')

print('=== TESTING SPEAKER MODE (consistent voice per character) ===')
print()

# Step 1: Download video
print('1. Downloading video...')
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
sep = vs.separate(video_path, 12380)
vocal_path = sep['vocal_path']
print(f'   Vocal: {vocal_path}')
print()

# Step 3: Transcribe
print('3. Transcribing...')
from src.audio.stt import speech_to_text
trans = speech_to_text.transcribe(vocal_path, 12380)
srt_path = trans['srt_path']
print(f'   SRT: {srt_path}')
print(f'   Segments: {trans["segments_count"]}')
print()

# Step 4: Create simple Vietnamese SRT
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

translated_srt = f'data/processed/12380/translated_vi.srt'
with open(translated_srt, 'w', encoding='utf-8') as f:
    f.write(srt.compose(new_subs))
print(f'   Created: {translated_srt}')
print()

# Step 5: Generate with SPEAKER MODE
print('5. Generating with SPEAKER MODE (consistent voice per character)...')
print('   (Will identify characters, assign consistent voice)')
print()

from src.voice.cloner import voice_cloner
vc = voice_cloner()

ref = vc.extract_reference_audio(vocal_path, 12380)

result = vc.generate_dubbed_audio(
    translated_srt,
    ref,
    12380,
    'vi',
    voice_style='speaker',  # THIS enables character-based voice assignment!
    original_vocal_path=vocal_path
)

print()
print('=== SPEAKER DETECTION RESULTS ===')
print(f'Video ID: 12380')
print(f'Dubbed audio: {result["dubbed_audio_path"]}')
print(f'Segments generated: {result["segments_generated"]}')
print()

# Show speaker info
if 'speakers' in result:
    print(f'Found {len(result["speakers"])} speaker(s) in video:')
    for sid, voice in result['speakers'].items():
        print(f'  {sid}: VOICE = {voice}')
    print()
    print('CHECK: Each speaker has ONE consistent voice!')
    print('  - All segments from Speaker A use SAME voice')
    print('  - All segments from Speaker B use SAME voice')
else:
    print('Speaker info not available in result')
    print('Check logs above for: "SPEAKER MODE: consistent voice per speaker"')
print()
print('=== DONE! ===')
