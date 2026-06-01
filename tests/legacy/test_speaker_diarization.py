"""Speaker-based voice assignment with pyannote"""
import sys
sys.stdout.reconfigure(encoding='utf-8')

print('=== SPEAKER-BASED VOICE ASSIGNMENT ===')
print()

# Step1: Fix Hugging Face authentication
print('1. Setting up Hugging Face authentication...')
import os
from pathlib import Path

# Read token from .env
env_file = Path('.env')
hf_token = None
if env_file.exists():
    for line in env_file.read_text():
        if line.startswith('HF_TOKEN='):
            hf_token = line.split('=', 1)[1].strip().strip("'\"")
            break
        elif line.startswith('HF_TOKEN='):
            hf_token = line.split('=', 1)[1].strip()
            break

if hf_token:
    print(f'   Token found: {hf_token[:10]}...')
    os.environ['HF_TOKEN'] = hf_token
    print('   Set HF_TOKEN environment variable')
else:
    print('   No token found in .env')

print()

# Step2: Load pyannote pipeline
print('2. Loading pyannote speaker diarization...')
try:
    import pyannote.audio as pa
    pipeline = pa.Pipeline.from_pretrained(
        "pyannote/speaker-diarization-3.1",
        use_auth_token=hf_token if hf_token else True
    )
    print('   pyannote loaded successfully!')
    print()
    
    # Step3: Test with video
    print('3. Testing with video...')
    audio_path = 'data/processed/12370/vocal.wav'
    
    if Path(audio_path).exists():
        print(f'   Audio: {audio_path}')
        diarization = pipeline(audio_path)
        
        # Get speakers
        speakers = {}
        for turn, _, speaker in diarization.itertracks(yield_label=True):
            if speaker not in speakers:
                speakers[speaker] = []
            speakers[speaker].append({
                'start': turn.start,
                'end': turn.end,
                'duration': turn.end - turn.start
            })
        
        print(f'   Detected {len(speakers)} speaker(s):')
        for speaker, segs in speakers.items():
            total_dur = sum(s['duration'] for s in segs)
            print(f'   - {speaker}: {len(segs)} segments, {total_dur:.1f}s')
        
        print()
        print('4. Detecting gender for each speaker...')
        
        from src.voice.cloner import VoiceCloner
        vc = VoiceCloner()
        
        speaker_info = {}
        for speaker, segs in speakers.items():
            # Get middle segment for gender detection
            mid_idx = len(segs) // 2
            seg = segs[mid_idx]
            
            seg_audio = vc._extract_segment_audio(
                audio_path,
                seg['start'],
                seg['end'],
                f'data/pyannote_test/seg_{speaker}.wav'
            )
            
            if seg_audio:
                gender = vc.detect_gender_from_audio(seg_audio)
                speaker_info[speaker] = {
                    'gender': gender,
                    'segments': segs
                }
                print(f'   {speaker}: {gender.upper()}')
        
        print()
        print('5. Assigning consistent voice to each speaker...')
        
        lang_voices = vc.EDGE_TTS_VOICES.get('vi', {})
        male_voices = lang_voices.get('male', ['vi-VN-NamMinhNeural'])
        female_voices = lang_voices.get('female', ['vi-VN-HoaiMyNeural'])
        
        male_idx = 0
        female_idx = 0
        
        for speaker, info in speaker_info.items():
            if info['gender'] == 'male':
                voice = male_voices[male_idx % len(male_voices)]
                male_idx += 1
            else:
                voice = female_voices[female_idx % len(female_voices)]
                female_idx += 1
            
            info['voice'] = voice
            print(f'   {speaker} ({info["gender"].upper()}): {voice}')
        
        print()
        print('=== RESULT ===')
        print('Now the system knows:')
        print(f'  - {len(speaker_info)} speaker(s) in video')
        print('  - Each speaker has ONE consistent voice')
        print('  - All segments from same speaker use SAME voice!')
        
    else:
        print(f'   Audio not found: {audio_path}')
        print('   Run the pipeline first to extract audio.')
        
except Exception as e:
    print(f'   Error: {e}')
    print('   Trying alternative approach...')
    
    # Alternative: use simple clustering based on pitch
    print()
    print('Using pitch-based clustering...')
    # This is already implemented in the current system
    print('Current system uses per-segment pitch detection.')
    print('For consistent voice per speaker, we need speaker diarization.')
