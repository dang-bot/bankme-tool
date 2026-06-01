"""
FULL PIPELINE - 1 lệnh chạy hết:
  Download → Separate audio → STT → Translate → TTS → Mix → Render

Usage:
  python run_full.py <URL>                    # Default: edge-tts, female
  python run_full.py <URL> --voice male       # Giọng nam
  python run_full.py <URL> --skip-download    # Dùng video đã có
"""
import sys, os, subprocess, argparse, re, asyncio, shutil
from datetime import timedelta
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import srt
import edge_tts

# ============================================================
# CLI ARGS
# ============================================================
ap = argparse.ArgumentParser()
ap.add_argument('url', nargs='?', help='URL video (TikTok/YouTube/FB/IG)')
ap.add_argument('--video-id', help='Dùng video đã download sẵn theo ID (bỏ qua URL)')
ap.add_argument('--voice', default='auto',
                help='auto/female/male (Edge-TTS) HOẶC voice ID đầy đủ:\n'
                     '  - vi-VN-NamMinhNeural (Edge-TTS)\n'
                     '  - piper:my_tam (Piper local)\n'
                     '  - vclip:VOICE_ID (VClip API)\n'
                     '  - gtts:vi (Google TTS)')
ap.add_argument('--bgm-volume', type=float, default=0.15, help='Volume BGM 0-1 (default 0.15)')
ap.add_argument('--voice-volume', type=float, default=1.6)
ap.add_argument('--skip-translate', action='store_true',
                help='Dùng translated_vi_accurate.srt sẵn có, không gọi API translate')
args = ap.parse_args()

if not args.url and not args.video_id:
    ap.error('Cần cung cấp URL hoặc --video-id')

# Voice pool cho speaker diarization (khi --voice auto)
VI_MALE_VOICES = [
    'vi-VN-NamMinhNeural',
    # Edge-TTS chỉ có 1 male vi-VN chính thức; thêm fallback là giữ cùng voice nhưng rate khác
]
VI_FEMALE_VOICES = [
    'vi-VN-HoaiMyNeural',
]
# Khi cần nhiều speaker cùng gender hơn số voice có, ta sẽ thay đổi pitch/rate
# để các speaker cùng gender vẫn phân biệt được.
VOICE_VARIATIONS = [
    {'rate_offset': 0,  'pitch': '+0Hz'},
    {'rate_offset': -5, 'pitch': '-4Hz'},   # chậm hơn, trầm hơn
    {'rate_offset': +5, 'pitch': '+4Hz'},   # nhanh hơn, cao hơn
    {'rate_offset': -3, 'pitch': '+6Hz'},
    {'rate_offset': +3, 'pitch': '-6Hz'},
]

# Fallback cho --voice female/male (force 1 giọng)
VOICE_MAP = {
    'female': 'vi-VN-HoaiMyNeural',
    'male':   'vi-VN-NamMinhNeural',
    'auto':   'vi-VN-HoaiMyNeural',  # chỉ dùng khi diarize fail
}

# Detect voice mode: auto / female / male / specific voice
def parse_voice_arg(v):
    """Returns (mode, voice_id) where mode in {auto, female, male, specific}."""
    if v in ('auto', 'female', 'male'):
        return v, VOICE_MAP[v]
    # Specific voice (Edge-TTS, Piper, VClip, gTTS)
    return 'specific', v

VOICE_MODE, EDGE_VOICE = parse_voice_arg(args.voice)

# Detect engine from voice ID prefix
def detect_engine(voice_id):
    if voice_id.startswith('piper:'):
        return 'piper', voice_id[6:]
    if voice_id.startswith('xtts:') or voice_id == 'xtts':
        return 'xtts', voice_id[5:] if ':' in voice_id else 'vixtts'
    if voice_id.startswith('vclip:'):
        return 'vclip', voice_id[6:]
    if voice_id.startswith('gtts:'):
        return 'gtts', voice_id[5:]
    return 'edge', voice_id  # default Edge-TTS

# Load VClip client lazily
_vclip_client = None
def get_vclip_client():
    global _vclip_client
    if _vclip_client is None:
        from src.voice.engines.vclip import get_client_from_env
        _vclip_client = get_client_from_env()
        if _vclip_client is None:
            raise RuntimeError('VCLIP_API_KEY not set in .env')
    return _vclip_client

# ============================================================
# BƯỚC 1: DOWNLOAD VIDEO
# ============================================================
print('\n' + '='*60)
print('[1/7] DOWNLOAD VIDEO')
print('='*60)

if args.video_id:
    video_id = args.video_id
    video_path = Path(f'data/downloads/{video_id}.mp4')
    if not video_path.exists():
        print(f'❌ Video not found: {video_path}')
        sys.exit(1)
    print(f'✅ Dùng video đã có: {video_path.name}')
else:
    from src.downloader.manager import DownloadManager
    dl = DownloadManager()
    result = dl.download_video(args.url, source='auto')
    video_path = Path(result['file_path'])
    video_id = str(result['source_id'])
    print(f'✅ Downloaded: {video_path.name} ({result.get("duration", "?")}s)')

processed_dir = Path(f'data/processed/{video_id}')
processed_dir.mkdir(parents=True, exist_ok=True)
output_dir = Path('data/output')
output_dir.mkdir(parents=True, exist_ok=True)

# Lấy video duration
cmd = ['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
       '-of', 'default=nw=1:nk=1', str(video_path)]
video_dur = float(subprocess.run(cmd, capture_output=True, text=True).stdout.strip())

# Lấy video dimensions cho subtitle margin
cmd = ['ffprobe', '-v', 'error', '-select_streams', 'v:0',
       '-show_entries', 'stream=width,height',
       '-of', 'csv=p=0', str(video_path)]
wh = subprocess.run(cmd, capture_output=True, text=True).stdout.strip().split(',')
vw, vh = int(wh[0]), int(wh[1])
print(f'   Size: {vw}x{vh}, Duration: {video_dur:.1f}s')

# ============================================================
# BƯỚC 2: TÁCH VOCAL + BGM (Demucs)
# ============================================================
print('\n' + '='*60)
print('[2/7] TÁCH VOCAL + BGM (Demucs)')
print('='*60)

vocal_path = processed_dir / 'vocal.wav'
bgm_path = processed_dir / 'bgm.wav'

if vocal_path.exists() and bgm_path.exists():
    print(f'✅ Đã có sẵn vocal.wav + bgm.wav')
else:
    from src.audio.vocal_separator import VocalSeparator
    vs = VocalSeparator()
    sep = vs.separate(str(video_path), video_id)
    print(f'✅ Vocal: {sep["vocal_path"]}')
    print(f'   BGM:   {sep.get("bgm_path", "N/A")}')

# ============================================================
# BƯỚC 3: SPEECH-TO-TEXT (Whisper)
# ============================================================
print('\n' + '='*60)
print('[3/7] SPEECH-TO-TEXT (Whisper)')
print('='*60)

original_srt = processed_dir / 'original.srt'
if original_srt.exists():
    print(f'✅ Đã có original.srt')
else:
    from src.audio.stt import speech_to_text
    trans = speech_to_text.transcribe(str(vocal_path), video_id, enable_ocr_fallback=False)
    print(f'✅ Segments: {trans["segments_count"]}, Lang: {trans["language"]}')

# ============================================================
# BƯỚC 4: TRANSLATE EN → VI
# ============================================================
print('\n' + '='*60)
print('[4/7] TRANSLATE → VIETNAMESE')
print('='*60)

translated_srt = processed_dir / 'translated_vi.srt'
accurate_srt = processed_dir / 'translated_vi_accurate.srt'


def translate_with_google(original_srt_path, out_path):
    """Fallback: Google Translate miễn phí qua deep-translator.
    
    Batch 5 câu/1 request để nhanh + retry 3 lần + fallback MyMemory.
    """
    from deep_translator import GoogleTranslator, MyMemoryTranslator
    import time

    gt = GoogleTranslator(source='en', target='vi')
    try:
        mm = MyMemoryTranslator(source='en-US', target='vi-VN')
    except Exception:
        mm = None

    def _translate_one(text, retries=3):
        """Dịch 1 câu với retry và fallback."""
        if not text.strip():
            return text
        # Google: 3 lần retry với delay
        for attempt in range(retries):
            try:
                r = gt.translate(text)
                if r and r.strip():
                    return r
            except Exception as e:
                if attempt < retries - 1:
                    time.sleep(1.5 * (attempt + 1))
                    continue
        # Fallback MyMemory
        if mm is not None:
            try:
                r = mm.translate(text)
                if r and r.strip():
                    return r
            except Exception:
                pass
        # Fallback: giữ nguyên text gốc
        print(f'      ⚠️  Fallback: giữ text gốc')
        return text

    with open(original_srt_path, 'r', encoding='utf-8') as f:
        en_subs = list(srt.parse(f.read()))

    print(f'   Dịch {len(en_subs)} segments (Google Translate + retry)...')
    out_subs = []
    for i, sub in enumerate(en_subs):
        text = sub.content.strip()
        vi = _translate_one(text)
        out_subs.append(srt.Subtitle(
            index=sub.index, start=sub.start, end=sub.end, content=vi))
        # Progress mỗi 10 câu
        if (i + 1) % 10 == 0 or i == len(en_subs) - 1:
            print(f'   [{i+1}/{len(en_subs)}] ok')

    with open(out_path, 'w', encoding='utf-8') as f:
        f.write(srt.compose(out_subs))
    return out_path


srt_to_dub = None

# Ưu tiên skip-translate dùng file có sẵn
if args.skip_translate:
    for p in (accurate_srt, translated_srt):
        if p.exists():
            srt_to_dub = p
            print(f'✅ Dùng {p.name} (skip-translate)')
            break
    if srt_to_dub is None:
        print('❌ --skip-translate nhưng không có translated_vi.srt')
        sys.exit(1)
else:
    # Thử Google Translate TRƯỚC (nhanh, miễn phí, không retry dài)
    try:
        out_path = processed_dir / 'translated_vi.srt'
        translate_with_google(original_srt, out_path)
        srt_to_dub = out_path
        print(f'✅ Dịch bằng Google Translate: {out_path.name}')
    except Exception as e_google:
        print(f'⚠️  Google Translate lỗi: {e_google}')
        # Fallback 9Router/Gemini
        try:
            from src.translation.srt_translator import SRTTranslator
            tr = SRTTranslator()
            result = tr.translate_srt(str(original_srt), video_id, target_lang='vi')
            srt_to_dub = Path(result['translated_srt_path'])
            print(f'✅ Dịch bằng 9Router/Gemini: {srt_to_dub.name}')
        except Exception as e:
            print(f'⚠️  9Router/Gemini cũng lỗi')
            for p in (accurate_srt, translated_srt):
                if p.exists():
                    srt_to_dub = p
                    print(f'   Dùng file có sẵn: {p.name}')
                    break
            if srt_to_dub is None:
                print('❌ Hết cách.')
                sys.exit(1)

# Load subs
with open(srt_to_dub, 'r', encoding='utf-8') as f:
    subs = list(srt.parse(f.read()))
print(f'   {len(subs)} segments')

# ============================================================
# BƯỚC 4.5: DIARIZATION — nhận diện speaker, gán giọng
# ============================================================
# Mỗi segment nhận 1 speaker_id (MALE_1, FEMALE_1, ...) để TTS biết dùng voice nào.
# Nếu --voice female/male thì bỏ qua diarization, ép cả video 1 giọng.

segment_voice_plan = {}  # segment_idx -> {"voice": str, "rate_offset": int, "pitch": str, "speaker": str}

if VOICE_MODE == 'auto':
    print('\n' + '='*60)
    print('[4.5/7] SPEAKER DIARIZATION')
    print('='*60)

    try:
        from src.voice.speaker_diarizer import speaker_diarizer

        # Extractor gọi ffmpeg để cắt segment từ vocal.wav
        def _extract_for_diarizer(start, end, out_path):
            duration = end - start
            if duration <= 0:
                return None
            cmd = ['ffmpeg', '-y', '-loglevel', 'error',
                   '-ss', str(start), '-t', str(duration),
                   '-i', str(vocal_path),
                   '-ar', '16000', '-ac', '1', out_path]
            r = subprocess.run(cmd, capture_output=True)
            return out_path if r.returncode == 0 and Path(out_path).exists() else None

        segment_specs = [
            {'index': i,
             'start': sub.start.total_seconds(),
             'end':   sub.end.total_seconds()}
            for i, sub in enumerate(subs)
        ]

        analyses, profiles = speaker_diarizer.diarize(segment_specs, _extract_for_diarizer)

        # Assign voice per profile: luân phiên trong pool theo gender
        male_pool = VI_MALE_VOICES
        female_pool = VI_FEMALE_VOICES
        male_i = female_i = 0

        speaker_to_voice = {}
        for p in profiles:
            if p.gender == 'female':
                base_voice = female_pool[female_i % len(female_pool)]
                variation_i = female_i // len(female_pool)
                female_i += 1
            else:
                base_voice = male_pool[male_i % len(male_pool)]
                variation_i = male_i // len(male_pool)
                male_i += 1
            variation = VOICE_VARIATIONS[variation_i % len(VOICE_VARIATIONS)]
            speaker_to_voice[p.speaker_id] = {
                'voice': base_voice,
                'rate_offset': variation['rate_offset'],
                'pitch': variation['pitch'],
                'gender': p.gender,
            }
            print(f'   {p.speaker_id:10s} gender={p.gender:6s} '
                  f'pitch~{p.pitch_median:.0f}Hz  segs={len(p.segment_indices)}  '
                  f'→ {base_voice} (rate{variation["rate_offset"]:+d}%, pitch{variation["pitch"]})')

        # Map segment → speaker
        segment_to_speaker = {}
        for p in profiles:
            for idx in p.segment_indices:
                segment_to_speaker[idx] = p.speaker_id

        for i in range(len(subs)):
            sid = segment_to_speaker.get(i)
            if sid is None:
                # Fallback: dùng voice female mặc định
                segment_voice_plan[i] = {
                    'voice': female_pool[0], 'rate_offset': 0,
                    'pitch': '+0Hz', 'speaker': 'UNKNOWN'
                }
            else:
                info = speaker_to_voice[sid]
                segment_voice_plan[i] = {
                    'voice': info['voice'],
                    'rate_offset': info['rate_offset'],
                    'pitch': info['pitch'],
                    'speaker': sid,
                }

        print(f'✅ Tổng {len(profiles)} speaker phát hiện')
    except Exception as e:
        print(f'⚠️  Diarization lỗi ({e}), fallback 1 giọng Hoài My')
        for i in range(len(subs)):
            segment_voice_plan[i] = {
                'voice': 'vi-VN-HoaiMyNeural', 'rate_offset': 0,
                'pitch': '+0Hz', 'speaker': 'DEFAULT'
            }
else:
    # Force 1 voice (female / male / specific voice ID)
    speaker_label = (
        args.voice.upper() if VOICE_MODE in ('female', 'male') else 'CUSTOM'
    )
    for i in range(len(subs)):
        segment_voice_plan[i] = {
            'voice': EDGE_VOICE, 'rate_offset': 0,
            'pitch': '+0Hz', 'speaker': speaker_label
        }

# ============================================================
# BƯỚC 5: TTS TỪNG SEGMENT — voice theo speaker diarization
# ============================================================
print('\n' + '='*60)
if VOICE_MODE == 'auto':
    distinct_voices = sorted({p['voice'] for p in segment_voice_plan.values()})
    distinct_speakers = sorted({p['speaker'] for p in segment_voice_plan.values()})
    print(f'[5/7] TTS — {len(distinct_speakers)} speaker, '
          f'{len(distinct_voices)} base voice')
else:
    engine_name, _ = detect_engine(EDGE_VOICE)
    print(f'[5/7] TTS [{engine_name.upper()}] {EDGE_VOICE} — forced single voice')
print('='*60)

tts_dir = processed_dir / 'tts_full'
tts_dir.mkdir(exist_ok=True)

async def gen_tts(text, out_path, voice, rate='+0%', pitch='+0Hz'):
    """Gọi edge-tts với progressive fallback nếu NoAudioReceived.
    Thử theo thứ tự: (voice, rate, pitch) → (voice, rate, +0Hz)
    → (voice, +0%, +0Hz) → (fallback voice theo gender, +0%, +0Hz)."""
    from edge_tts.exceptions import NoAudioReceived

    # Fallback voice nếu voice gốc không work
    fallback_voice_by_gender = {
        'vi-VN-NamMinhNeural': 'vi-VN-HoaiMyNeural',  # nếu nam fail thì nữ
        'vi-VN-HoaiMyNeural':  'vi-VN-NamMinhNeural',
    }
    attempts = [
        (voice, rate, pitch),
        (voice, rate, '+0Hz'),
        (voice, '+0%', '+0Hz'),
        (fallback_voice_by_gender.get(voice, 'vi-VN-HoaiMyNeural'), '+0%', '+0Hz'),
    ]
    last_err = None
    for v, r, p in attempts:
        try:
            comm = edge_tts.Communicate(text, v, rate=r, pitch=p)
            await comm.save(str(out_path))
            return  # success
        except NoAudioReceived as e:
            last_err = e
            continue
        except Exception as e:
            last_err = e
            continue
    raise RuntimeError(f'edge-tts failed after all fallbacks: {last_err}')


def synth_with_vclip(text, out_path, voice_id, speed=1.0):
    """Synthesize via VClip API. Saves WAV directly."""
    client = get_vclip_client()
    # VClip max wait: 60s for short text, 120s for long
    client.synthesize(text=text, voice_id=voice_id, out_path=out_path, speed=speed, max_wait=120)


def synth_with_piper(text, out_path, slug):
    """Synthesize via Piper TTS local."""
    from src.voice.engines import PiperTTSEngine, TTSRequest
    if not hasattr(synth_with_piper, '_engine'):
        synth_with_piper._engine = PiperTTSEngine()
    engine = synth_with_piper._engine
    engine.synthesize(TTSRequest(text=text, voice=slug, output_path=str(out_path)))


def synth_with_xtts(text, out_path, reference_audio, language='vi'):
    """Synthesize via local XTTSv2 voice cloning."""
    from src.voice.engines import get_xtts_engine, TTSRequest
    engine = get_xtts_engine()
    if not engine.is_available():
        raise RuntimeError('XTTS-v2 engine is not available. Ensure models are downloaded.')
    req = TTSRequest(
        text=text,
        output_path=Path(out_path),
        language=language,
        reference_audio=Path(reference_audio),
    )
    engine.synthesize(req)


def extract_ref_audio(vocal, out_path, duration=10):
    """Extract reference voice segment for voice cloning."""
    cmd = ['ffmpeg', '-y', '-loglevel', 'error',
           '-i', str(vocal), '-t', str(duration),
           '-acodec', 'pcm_s16le', '-ar', '22050', '-ac', '1',
           str(out_path)]
    subprocess.run(cmd, capture_output=True)
    return out_path


def synth_with_gtts(text, out_path, lang='vi'):
    """Synthesize via Google gTTS."""
    from gtts import gTTS
    tts = gTTS(text=text, lang=lang, slow=False)
    tts.save(str(out_path))

tts_info = []
for i, sub in enumerate(subs):
    text = sub.content.strip()
    start = sub.start.total_seconds()
    end = sub.end.total_seconds()
    target_dur = end - start

    plan = segment_voice_plan[i]
    seg_voice = plan['voice']
    seg_pitch = plan['pitch']
    seg_speaker = plan['speaker']
    rate_offset = plan['rate_offset']  # baseline speed bias per speaker

    mp3_path = tts_dir / f'seg_{i:02d}.mp3'
    wav_path = tts_dir / f'seg_{i:02d}.wav'

    # Detect engine từ voice ID
    engine_name, engine_voice = detect_engine(seg_voice)

    # Tính rate (edge-tts only). VClip dùng speed 0.5-2.0
    expected_dur = len(text) / 14.0
    target_tts_dur = target_dur * 0.98
    if expected_dur > target_tts_dur:
        speed_pct = min(50, max(0, int((expected_dur / target_tts_dur - 1) * 100) + 5))
    else:
        speed_pct = 0
    speed_pct = max(-20, min(50, speed_pct + rate_offset))
    rate = f'{speed_pct:+d}%'
    speed_factor = 1.0 + speed_pct / 100.0  # convert to multiplier for VClip

    try:
        if engine_name == 'edge':
            asyncio.run(gen_tts(text, mp3_path, engine_voice, rate, seg_pitch))
        elif engine_name == 'xtts':
            ref_path = processed_dir / 'reference_voice.wav'
            if not ref_path.exists():
                extract_ref_audio(vocal_path, ref_path)
            synth_with_xtts(text, wav_path, ref_path)
            mp3_path = wav_path
        elif engine_name == 'vclip':
            # VClip outputs WAV directly
            synth_with_vclip(text, wav_path, engine_voice, speed=min(2.0, max(0.5, speed_factor)))
            # Skip mp3->wav conversion below
            mp3_path = wav_path
        elif engine_name == 'piper':
            synth_with_piper(text, wav_path, engine_voice)
            mp3_path = wav_path
        elif engine_name == 'gtts':
            synth_with_gtts(text, mp3_path, lang=engine_voice or 'vi')
        else:
            raise RuntimeError(f'Unknown engine: {engine_name}')
    except Exception as e:
        print(f'   ⚠️  Seg {i+1} TTS fail ({e}), tạo silence')
        silence_cmd = ['ffmpeg', '-y', '-f', 'lavfi',
                       '-i', f'anullsrc=r=22050:cl=mono',
                       '-t', f'{max(target_dur, 0.5):.3f}',
                       '-q:a', '0', str(mp3_path)]
        subprocess.run(silence_cmd, capture_output=True)

    # Convert to wav (skip if already wav from VClip/Piper)
    if mp3_path != wav_path:
        cmd = ['ffmpeg', '-y', '-i', str(mp3_path),
               '-ar', '22050', '-ac', '1', str(wav_path)]
        subprocess.run(cmd, capture_output=True)
    elif Path(wav_path).exists():
        # Re-encode VClip/Piper output to consistent format
        tmp_wav = tts_dir / f'seg_{i:02d}_norm.wav'
        cmd = ['ffmpeg', '-y', '-i', str(wav_path),
               '-ar', '22050', '-ac', '1', str(tmp_wav)]
        subprocess.run(cmd, capture_output=True)
        if tmp_wav.exists():
            wav_path.unlink(missing_ok=True)
            tmp_wav.rename(wav_path)

    # Đo duration
    cmd = ['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
           '-of', 'default=nw=1:nk=1', str(wav_path)]
    tts_dur = float(subprocess.run(cmd, capture_output=True, text=True).stdout.strip())

    # Atempo để chắc chắn không lấn segment sau
    final_wav = wav_path
    max_allowed = target_dur * 0.98
    if tts_dur > max_allowed:
        speed = min(1.5, tts_dur / max_allowed)
        adj = tts_dir / f'seg_{i:02d}_adj.wav'
        cmd = ['ffmpeg', '-y', '-i', str(wav_path),
               '-filter:a', f'atempo={speed:.3f}',
               '-ar', '22050', '-ac', '1', str(adj)]
        subprocess.run(cmd, capture_output=True)
        final_wav = adj
        cmd = ['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
               '-of', 'default=nw=1:nk=1', str(adj)]
        tts_dur = float(subprocess.run(cmd, capture_output=True, text=True).stdout.strip())

    # Pretty voice label
    if engine_name == 'vclip':
        voice_label = f'VClip:{engine_voice[:8]}'
    elif engine_name == 'piper':
        voice_label = f'Piper:{engine_voice}'
    elif engine_name == 'gtts':
        voice_label = f'gTTS:{engine_voice}'
    else:
        voice_label = seg_voice.split("-")[-1]

    print(f'   Seg {i+1}: [{seg_speaker}] {voice_label} '
          f'rate={rate} pitch={seg_pitch} | {len(text)} chars '
          f'dur={tts_dur:.1f}s / target {target_dur:.1f}s')
    tts_info.append({
        'start': start, 'tts_end': start + tts_dur,
        'target_end': end, 'path': final_wav, 'text': text,
        'speaker': seg_speaker, 'voice': seg_voice,
    })

# ============================================================
# BƯỚC 6: MIX AUDIO (voice + BGM)
# ============================================================
print('\n' + '='*60)
print('[6/7] MIX VOICE + BGM')
print('='*60)

# Build voice track
inputs = []
parts = []
streams = []
for i, s in enumerate(tts_info):
    inputs.extend(['-i', str(s['path'])])
    delay_ms = int(s['start'] * 1000)
    parts.append(f"[{i}:a]aformat=sample_rates=44100:channel_layouts=stereo,adelay={delay_ms}|{delay_ms}[s{i}]")
    streams.append(f'[s{i}]')

filt = ';'.join(parts) + ';' + ''.join(streams) + f'amix=inputs={len(tts_info)}:duration=longest:normalize=0,apad,atrim=0:{video_dur:.3f}[voice]'

voice_track = tts_dir / 'voice_track.wav'
cmd = ['ffmpeg', '-y'] + inputs + [
    '-filter_complex', filt,
    '-map', '[voice]',
    '-ar', '44100', '-ac', '2', str(voice_track)]
r = subprocess.run(cmd, capture_output=True, text=True)
if r.returncode != 0:
    print(f'❌ Voice track: {r.stderr[-300:]}'); sys.exit(1)

# Mix voice + bgm
mixed = tts_dir / 'mixed.wav'
if bgm_path.exists():
    cmd = ['ffmpeg', '-y',
           '-i', str(voice_track), '-i', str(bgm_path),
           '-filter_complex',
           f'[0:a]volume={args.voice_volume}[v];'
           f'[1:a]volume={args.bgm_volume},atrim=0:{video_dur:.3f}[b];'
           f'[v][b]amix=inputs=2:duration=first:normalize=0[out]',
           '-map', '[out]', '-ar', '44100', '-ac', '2', str(mixed)]
    subprocess.run(cmd, capture_output=True)
    print(f'✅ Voice ({args.voice_volume}x) + BGM ({args.bgm_volume}x)')
else:
    shutil.copy(voice_track, mixed)
    print('⚠️  Không có BGM, voice only')

# ============================================================
# BƯỚC 7: TẠO PHỤ ĐỀ KHỚP TTS + RENDER VIDEO
# ============================================================
print('\n' + '='*60)
print('[7/7] RENDER VIDEO FINAL')
print('='*60)

# Chia phụ đề theo câu khớp TTS thực tế
split_subs = []
idx = 1
for info in tts_info:
    text = info['text']
    sentences = re.split(r'(?<=[.!?;:])\s+', text)
    sentences = [s.strip() for s in sentences if s.strip()]
    if not sentences:
        continue

    tts_start = info['start']
    tts_end = info['tts_end']
    total_dur = tts_end - tts_start
    total_chars = sum(len(s) for s in sentences)
    if total_chars == 0 or total_dur <= 0:
        continue

    cur = tts_start
    for s in sentences:
        dur = total_dur * (len(s) / total_chars)
        nxt = cur + dur
        split_subs.append(srt.Subtitle(
            index=idx, start=timedelta(seconds=cur),
            end=timedelta(seconds=nxt), content=s))
        idx += 1
        cur = nxt

split_srt = processed_dir / 'translated_vi_sync.srt'
with open(split_srt, 'w', encoding='utf-8') as f:
    f.write(srt.compose(split_subs))
print(f'   Phụ đề chia: {len(split_subs)} câu khớp TTS')

# Tính margin theo dimension
margin_side = int(vw * 0.08)
font_size = '11' if vh > vw else '13'  # portrait nhỏ hơn

style = {
    "FontName": "Arial", "FontSize": font_size,
    "PrimaryColour": "&H00FFFFFF", "OutlineColour": "&H00000000",
    "BorderStyle": "1", "Outline": "1.2", "Shadow": "0",
    "Alignment": "2", "MarginV": "30",
    "MarginL": str(margin_side), "MarginR": str(margin_side),
    "WrapStyle": "0",
}
srt_esc = str(split_srt).replace('\\', '/').replace(':', '\\:')
style_str = ','.join(f'{k}={v}' for k, v in style.items())

output_video = output_dir / f'{video_id}_FINAL.mp4'
cmd = ['ffmpeg', '-y',
       '-i', str(video_path), '-i', str(mixed),
       '-vf', f"subtitles='{srt_esc}':force_style='{style_str}'",
       '-c:v', 'libx264', '-preset', 'fast', '-crf', '20',
       '-c:a', 'aac', '-b:a', '192k',
       '-map', '0:v:0', '-map', '1:a:0',
       '-shortest', str(output_video)]
r = subprocess.run(cmd, capture_output=True, text=True)
if r.returncode != 0:
    print(f'❌ Render: {r.stderr[-300:]}'); sys.exit(1)

size = output_video.stat().st_size / 1024 / 1024

# Verify sync
cmd = ['ffprobe', '-v', 'error', '-show_entries', 'stream=duration',
       '-of', 'csv=p=0', str(output_video)]
durs = [float(x) for x in subprocess.run(cmd, capture_output=True, text=True).stdout.strip().split('\n') if x]

print(f'\n{"="*60}')
print(f'🎉 HOÀN THÀNH!')
print(f'{"="*60}')
print(f'📁 {output_video}')
print(f'📦 {size:.1f} MB')
if len(durs) >= 2:
    print(f'🎬 Video: {durs[0]:.2f}s | 🔊 Audio: {durs[1]:.2f}s | Sync: {abs(durs[0]-durs[1]):.3f}s')
print(f'🎙️  Voice: {EDGE_VOICE}')
print(f'🎵 BGM: {args.bgm_volume}x | Voice: {args.voice_volume}x')
