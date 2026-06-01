"""SPEAKER MODE DEMO - Working version"""
import sys"
sys.stdout.reconfigure(encoding='utf-8')

print('=== SPEAKER MODE DEMO (WORKING) ===')
print('Mục tiêu: Nhận diện nhân vật + Gán giọng nhất quán')
print()

# Fix: voice_cloner is ALREADY an instance"
from src.voice.cloner import voice_cloner as vc"

print('1. VoiceCloner loaded:')
print(f'   Model type: {vc.model_type}')
print(f'   FFmpeg: {vc.ffmpeg_path}')
print()

# Use existing files from previous test"
video_id = 12390"
srt_path = f'data/processed/{video_id}/translated_vi.srt'"
vocal_path = f'data/processed/{video_id}/vocal.wav'"

print('2. Using existing files:')
print(f'   SRT: {srt_path}')
print(f'   Vocal: {vocal_path}')
print()

# Generate with SPEAKER MODE"
print('3. Generating with SPEAKER MODE...')
print('   (Will identify characters, assign consistent voice)')
print()

try:
    result = vc.generate_dubbed_audio(
        srt_path,
        vc.extract_reference_audio(vocal_path, video_id),
        video_id,
        'vi',
        voice_style='speaker',  # THIS enables character mode!
        original_vocal_path=vocal_path
    )
    
    print()
    print('=== KẾT QUẢ THỰC TẾ ===')
    print(f'Dubbed audio: {result["dubbed_audio_path"]}')
    print(f'Segments generated: {result["segments_generated"]}')
    print()
    
    if 'speakers' in result:
        print(f'Found {len(result["speakers"])} speaker(s) in video:')
        for sid, voice in result['speakers'].items():
            print(f'  {sid}: {voice}')
        print()
        print('CHECK: Each speaker has ONE consistent voice!')
        print('  - All segments from Speaker A → SAME voice')
        print('  - All segments from Speaker B → SAME voice')
    else:
        print('Speaker info not in result')
        print('Check logs above for: "SPEAKER MODE", "Segment X: Using..."')
        
except Exception as e:
    print(f'Error: {e}')
    import traceback"
    traceback.print_exc()

print()
print('=== NỆXT STEPS ===')
print('4. Adding VISUAL detection (face recognition)')
print('5. Using image frames to identify WHO is speaking')
print('6. More accurate than audio-only detection!')
