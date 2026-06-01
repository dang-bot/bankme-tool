# VoiceAgent

## Purpose
Responsible for audio synthesis, cloning, quality gating, caching, and final mixing.

## Skills
- **Voice Cloning** (XTTS-v2, Phase 3) — clone giọng từ reference audio 5-30s.
- **Celebrity Voices** (Piper, Phase 2) — 4 giọng Việt (Mỹ Tâm, Ngọc Ngạn, Trấn Thành, Việt Thảo).
- **Dubbing (TTS)** — sinh audio từ SRT dịch, tôn trọng timestamps.
- **Audio Mixing** — blend vocal tổng hợp với BGM gốc.
- **Emotion / Prosody Analysis** (Phase 4) — match cảm xúc & nhịp với vocal gốc.
- **Quality Scoring** (Phase 4) — detect clipping / noise / silence / duration bất thường.
- **Segment Cache** (Phase 4) — tránh re-generate khi rerun cùng text + voice.
- **Monitoring** (Phase 4) — JSON report + log có cấu trúc per segment.

## Modules

```
engines/                 # TTS engine registry + Piper + XTTS-v2 (Phase 1-3)
  base.py                # BaseTTSEngine contract
  registry.py            # Priority-based selector + fallback
  piper_engine.py        # 4 celebrity models
  xtts_engine.py         # viXTTS Vietnamese clone
audio_analysis.py        # EmotionDetector / ProsodyAnalyzer / QualityScorer (Phase 4)
segment_cache.py         # File-based LRU cache per video (Phase 4)
monitoring.py            # SynthesisMonitor — metrics + report JSON (Phase 4)
cloner.py                # Orchestrator: wires TTS + cache + monitor + quality
mixer.py                 # vocal ⊕ BGM FFmpeg pipeline
```

## Context
### Input
- `translated_srt_path`: Translated subtitles.
- `vocal_path`: Reference voice sample (for cloning + pitch/emotion analysis).
- `bgm_path`: Background music for mixing.

### Output
- `dubbed_audio_path`: Path to final mixed audio.
- `synthesis_report`: dict of aggregated metrics (Phase 4).
- `data/processed/{video_id}/synthesis_report.json`: Per-segment detail (Phase 4).
- `data/processed/{video_id}/cache/*.wav + *.json`: Cached segments (Phase 4).

## Business Rules
- **Reference Length**: ≥ 5s clear vocal cho voice cloning (XTTS-v2).
- **Volume Balance**: Voice 20% louder than BGM.
- **Sync**: Duration audio match SRT timestamps (auto-stretch/compress `atempo`).
- **Fallback**: XTTS-v2 → Piper → Edge-TTS, tự động khi engine ưu tiên fail.
- **Quality Gate**: Segment có `is_acceptable=False` sẽ log WARN, **không** cache.
- **Cache Scope**: Per-video, per-engine, per-voice; key hash bao gồm reference audio mtime.
