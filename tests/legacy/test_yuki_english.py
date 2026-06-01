"""Test Yuki English video with SPEAKER MODE (character-based voices)"""
import sys
from pathlib import Path
sys.stdout.reconfigure(encoding='utf-8')

print('=== TESTING: @yuki.english - English Learning Video ===')
print('Goal: Use SPEAKER MODE to detect male/female, assign consistent voices')
print()

# Step 1: Download video
print('1. Downloading video...')
from src.downloader.manager import download_manager

result = download_manager.download_video(
    'https://www.tiktok.com/@_yuki.english/video/7530614565072063762',
    'auto'
)
video_path = result['file_path']
print(f'   Downloaded: {video_path}')
print(f'   Title: {result["title"]}')
print(f'   Duration: {result["duration"]}s')
print()

# Step 2: Separate audio (or skip if no audio stream)
print('2. Checking for audio stream...')
from src.audio.vocal_separator import VocalSeparator

vs = VocalSeparator()

# FIXED: Call has_audio_stream BEFORE trying to extract
has_audio = vs._has_audio_stream(video_path)
print(f'   Has audio stream: {has_audio}')

if has_audio:
    sep = vs.separate(video_path, 12400)
    vocal_path = sep['vocal_path']
    print(f'   Vocal: {vocal_path}')
    print(f'   BGM: {sep["bgm_path"]}')
else:
    print('   ⚠️ No audio stream - will use TTS only')
    vocal_path = None
    sep = {'bgm_path': None}
print()

# Step 3: Transcribe (or skip if no audio)
print('3. Transcribing...')
from src.audio.stt import speech_to_text

if vocal_path:
    trans = speech_to_text.transcribe(vocal_path, 12400)
    srt_path = trans['srt_path']
    print(f'   SRT: {srt_path}')
    print(f'   Language: {trans["language"]}')
    print(f'   Segments: {trans["segments_count"]}')
else:
    # Create placeholder SRT for TTS-only mode
    print('   Creating placeholder SRT for TTS mode...')
    import srt
    from datetime import timedelta
    
    # Create 3 sample segments (10s each)
    subs = [
        srt.Subtitle(index=1, start=timedelta(0), end=timedelta(seconds=10), content="Xin chào, tôi tên là Yuki."),
        srt.Subtitle(index=2, start=timedelta(seconds=10), end=timedelta(seconds=20), content="Hôm nay tôi sẽ chia sẻ về kỹ năng nói tiếng Anh."),
        srt.Subtitle(index=3, start=timedelta(seconds=20), end=timedelta(seconds=30), content="Hãy cùng luyện tập mỗi ngày nhé!"),
    ]
    srt_path = f'data/processed/12400/translated_vi.srt'
    Path(srt_path).parent.mkdir(parents=True, exist_ok=True)
    with open(srt_path, 'w', encoding='utf-8') as f:
        f.write(srt.compose(subs))
    print(f'   Created: {srt_path}')
    print(f'   Segments: {len(subs)}')
print()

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

translated_srt = f'data/processed/12400/translated_vi.srt'
Path(translated_srt).parent.mkdir(parents=True, exist_ok=True)
with open(translated_srt, 'w', encoding='utf-8') as f:
    f.write(srt.compose(new_subs))
print(f'   Created: {translated_srt}')
print()

# Step 5: Generate with SPEAKER MODE (character-based)
print('5. Generating dubbed audio with SPEAKER MODE...')
print('   (Will identify speakers, assign consistent voice per character!)')
print()

from src.voice.cloner import VoiceCloner

vc = VoiceCloner()

if vocal_path:
    ref = vc.extract_reference_audio(vocal_path, 12400)
else:
    # Use predefined reference for TTS mode
    ref = None
    print('   Using default voice (TTS mode)')

result = vc.generate_dubbed_audio(
    translated_srt,
    ref,
    12400,
    'vi',
    voice_style='speaker',  # THIS enables character-based voice assignment!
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
        print(f'  {sid}: {voice}')
    print()
    print('CHECK: Each speaker has ONE consistent voice!')
    print('  - All segments from Speaker A use SAME voice')
    print('  - All segments from Speaker B use SAME voice')
else:
    print('Speaker info not in result')
    print('Check logs above for: "SPEAKER MODE", "Found X speaker(s)"')
print()

# Step 6: Mix with original audio (or skip if no BGM)
print('6. Mixing audio...')
from src.voice.mixer import audio_mixer

if vocal_path and sep.get('bgm_path'):
    full_audio = vs.extract_audio_from_video(video_path, 
                                   f'data/processed/12400/full_audio.wav')
    mix = audio_mixer.mix(
        result['dubbed_audio_path'],
        sep['bgm_path'],
        12400,
        full_audio_path=full_audio
    )
    mixed_path = mix['mixed_audio_path']
elif sep.get('bgm_path'):
    # Has BGM from separation
    mix = audio_mixer.mix(
        result['dubbed_audio_path'],
        sep['bgm_path'],
        12400
    )
    mixed_path = mix['mixed_audio_path']
else:
    # TTS only - use dubbed audio directly
    mixed_path = result['dubbed_audio_path']
    print(f'   Using TTS audio directly (no BGM to mix)')
print(f'   Mixed: {mixed_path}')
print()

# Step 7: Render final video
print('7. Rendering FINAL video with character-based voices...')
from src.renderer.ffmpeg_render import video_renderer
from src.audio.hardsub_remover import hardsub_remover

region = hardsub_remover.detect_subtitle_region(video_path)
print(f'   Region: y=[{region["y_start"]}:{region["y_end"]}]')

clean = hardsub_remover.remove_subtitles(video_path, 12400, 'blur', region)
print(f'   Clean: {clean["output_path"]}')
print()

render = video_renderer.render(
    12400,
    clean['output_path'],
    mixed_path,
    translated_srt,
    subtitle_region=region
)

print()
print('=== FINAL VIDEO WITH SPEAKER-BASED VOICES! ===')
print(f'Path: {render["output_path"]}')
print(f'Size: {render.get("file_size_mb")} MB')
print()
print('CHECK THIS VIDEO:')
print('  - Has automatic speaker detection!')
print('  - Different speakers have DIFFERENT voices!')
print('  - Same speaker uses CONSISTENT voice throughout!')
print()
print(f'Open: {render["output_path"]}')
