"""Complete pipeline for video with BOTH genders"""
import sys
sys.stdout.reconfigure(encoding='utf-8')

print('=== FINAL PIPELINE FOR VIDEO WITH BOTH GENDERS ===')
print()

video_id = 12360
video_path = 'data/downloads/7624500607721721109.mp4'

# Step 1: Separate audio
print('1. Separating audio...')
from src.audio.vocal_separator import VocalSeparator
vs = VocalSeparator()
sep = vs.separate(video_path, video_id)
vocal_path = sep['vocal_path']
print(f'   Vocal: {vocal_path}')

# Step 2: Get reference
print('2. Extracting reference...')
from src.voice.cloner import VoiceCloner
vc = VoiceCloner()
ref = vc.extract_reference_audio(vocal_path, video_id)
print(f'   Reference: {ref}')

# Step 3: Transcribe
print('3. Transcribing...')
from src.audio.stt import speech_to_text
trans = speech_to_text.transcribe(vocal_path, video_id)
srt_path = trans['srt_path']
print(f'   SRT: {srt_path}')
print(f'   Segments: {trans["segments_count"]}')

# Step 4: Create Vietnamese SRT (simple for test)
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
with open(translated_srt, 'w', encoding='utf-8') as f:
    f.write(srt.compose(new_subs))
print(f'   Created: {translated_srt}')

# Step 5: Generate dubbed audio with AUTO gender
print('5. Generating dubbed audio with AUTO gender detection...')
print('   (Will use male voice for male, female voice for female)')
result = vc.generate_dubbed_audio(
    translated_srt,
    ref,
    video_id,
    'vi',
    voice_style='auto',
    original_vocal_path=vocal_path
)
print(f'   Dubbed: {result["dubbed_audio_path"]}')
print(f'   Segments generated: {result["segments_generated"]}')

# Step 6: Mix with full audio
print('6. Mixing with original audio...')
from src.voice.mixer import audio_mixer
full_audio = f'data/processed/{video_id}/full_audio.wav'
mix = audio_mixer.mix(
    result['dubbed_audio_path'],
    sep['bgm_path'],
    video_id,
    full_audio_path=full_audio
)
print(f'   Mixed: {mix["mixed_audio_path"]}')

# Step 7: Remove hardsubs
print('7. Removing hardsubs...')
from src.audio.hardsub_remover import hardsub_remover
region = hardsub_remover.detect_subtitle_region(video_path)
print(f'   Region: y=[{region["y_start"]}:{region["y_end"]}]')
clean = hardsub_remover.remove_subtitles(video_path, video_id, 'blur', region)
print(f'   Clean: {clean["output_path"]}')

# Step 8: Render final video
print('8. Rendering FINAL video with BOTH voices...')
from src.renderer.ffmpeg_render import video_renderer
render = video_renderer.render(
    video_id,
    clean['output_path'],
    mix['mixed_audio_path'],
    translated_srt,
    subtitle_region=region
)

print()
print('=== DONE! VIDEO WITH BOTH MALE AND FEMALE VOICES ===')
print(f'FINAL VIDEO: {render["output_path"]}')
print(f'Size: {render.get("file_size_mb")} MB')
print()
print('CHECK: This video has:')
print('  - Male segments → Male voice (vi-VN-NamMinhNeural, etc.)')
print('  - Female segments → Female voice (vi-VN-HoaiMyNeural, etc.)')
print()
print(f'Open: {render["output_path"]}')
