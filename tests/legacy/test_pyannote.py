"""Test pyannote for speaker diarization with gender detection"""
import sys
sys.stdout.reconfigure(encoding='utf-8')

print('=== TESTING PYANNOTE AI FOR SPEAKER DETECTION ===')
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

# Step 2: Extract audio
print('2. Extracting audio...')
from src.audio.vocal_separator import vocal_separator
audio_path = 'data/processed/pyannote_test/full_audio.wav'
vocal_separator.extract_audio_from_video(video_path, audio_path)
print(f'   Audio: {audio_path}')
print()

# Step 3: Use pyannote for speaker diarization
print('3. Running pyannote AI speaker diarization...')
import pyannote.audio as pa
import numpy as np

# Load pipeline
pipeline = pa.Pipeline.from_pretrained("pyannote/speaker-diarization-3.1")

# Run diarization
diarization = pipeline(audio_path)

# Get speakers
print('   Detected speakers:')
speakers = {}
for turn, _, speaker in diarization.itertracks(yield_label=True):
    if speaker not in speakers:
        speakers[speaker] = []
    speakers[speaker].append({
        'start': turn.start,
        'end': turn.end,
        'duration': turn.end - turn.start
    })

for speaker, segments in speakers.items():
    total_dur = sum(s['duration'] for s in segments)
    print(f'   {speaker}: {len(segments)} segments, {total_dur:.1f}s total')

print()

# Step 4: Detect gender for each speaker
print('4. Detecting gender for each speaker...')
from src.voice.cloner import VoiceCloner
vc = VoiceCloner()

speaker_genders = {}
for speaker, segments in speakers.items():
    # Get middle segment for gender detection
    mid_seg = segments[len(segments)//2]
    seg_audio = vc._extract_segment_audio(
        audio_path,
        mid_seg['start'],
        mid_seg['end'],
        f'data/pyannote_seg_{speaker}.wav'
    )
    if seg_audio:
        gender = vc.detect_gender_from_audio(seg_audio)
        speaker_genders[speaker] = gender
        print(f'   {speaker}: {gender.upper()}')
    else:
        speaker_genders[speaker] = 'unknown'
        print(f'   {speaker}: UNKNOWN')

print()
print('=== RESULTS ===')
print('Speakers and their genders:')
for speaker, gender in speaker_genders.items():
    print(f'   {speaker} → {gender.upper()}')
print()
print('Now the system can:')
print('  - Identify different speakers')
print('  - Know each speaker\'s gender')
print('  - Use appropriate voice for each segment!')
