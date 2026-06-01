"""Test CHARACTER-BASED voice assignment with new video"""
import sys"
sys.stdout.reconfigure(encoding='utf-8')

print('=== TESTING CHARACTER-BASED VOICE ASSIGNMENT ===')
print()

# Step 1: Download video"
from src.downloader.manager import download_manager"

result = download_manager.download_video(
    'https://www.tiktok.com/@nvn.kdrama/video/7551448145603939592',
    'auto'
)
video_path = result['file_path']
print(f'1. Downloaded: {video_path}')
print(f'   Title: {result["title"]}')
print(f'   Duration: {result["duration"]}s')
print()

# Step 2: Separate audio"
from src.audio.vocal_separator import VocalSeparator"
vs = VocalSeparator()
sep = vs.separate(video_path, 12380)
vocal_path = sep['vocal_path']
print(f'2. Vocal: {vocal_path}')
print()

# Step 3: Transcribe"
from src.audio.stt import speech_to_text"
trans = speech_to_text.transcribe(vocal_path, 12380)
srt_path = trans['srt_path']
print(f'3. SRT: {srt_path}')
print(f'   Language: {trans["language"]}')
print(f'   Segments: {trans["segments_count"]}')
print()

# Step 4: Create Vietnamese SRT"
import srt"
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

translated_srt = f'data/processed/12380/translated_vi.srt'"
with open(translated_srt, 'w', encoding='utf-8') as f:
    f.write(srt.compose(new_subs))
print(f'4. Created: {translated_srt}')
print()

# Step 5: Generate with SPEAKER MODE (character-based)"
print('5. Generating with SPEAKER MODE (consistent voice per character)...')
print('   (Will identify characters, assign consistent voice)')
print()

from src.voice.cloner import voice_cloner as vc"
ref = vc.extract_reference_audio(vocal_path, 12380)

result = vc.generate_dubbed_audio(
    translated_srt,
    ref,
    12380,
    'vi',
    voice_style='speaker',  # CHARACTER-BASED!
    original_vocal_path=vocal_path
)

print()
print('=== SPEAKER DETECTION RESULTS ===')
if 'speakers' in result:
    print(f'Found {len(result["speakers"])} speaker(s) in video:')
    for sid, gender in result['speakers'].items():
        print(f'  {sid}: {gender.upper()}')
    print()
    print('CHECK: Each speaker has ONE consistent voice!')
    print('  - All segments from Speaker A use SAME voice')
    print('  - All segments from Speaker B use SAME voice')
else:
    print('Speaker info not found in result')
    print('Check logs above for: "SPEAKER MODE" and "Segment X: Using..."')
print()
print(f'Dubbed audio: {result["dubbed_audio_path"]}')
print(f'Segments generated: {result["segments_generated"]}')
