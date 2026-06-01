# Phase 4 — Polish & Production (Reliability)

**Goal**: Stable cho production dài hạn. Pipeline đã chạy OK ở Phase 3 (XTTS-v2 clone);
Phase 4 thêm **observability + caching + quality gate + test coverage** để duy trì
tốc độ phát triển mà không hồi quy.

## Deliverables (done)

### 1. Emotion detection — `src/voice/audio_analysis.py :: EmotionDetector`
Rule-based classifier trên pitch / energy / speaking rate. Không cần GPU, không
tải model. 6 label: `neutral / happy / sad / angry / excited / calm`.
Kết quả → truyền vào pipeline để có thể chỉnh TTS (dự phòng cho Phase 5).

### 2. Prosody transfer — `ProsodyAnalyzer`
Extract pitch contour (mean/std/range), energy envelope (dB), pause ratio
và speaking rate từ vocal gốc. `compute_target_speed()` → speed factor cho TTS
để bản dub match nhịp gốc (clamped 0.8..1.4).

### 3. Voice quality scoring — `QualityScorer`
Detect 4 vấn đề:
- Clipping (>0.95 amplitude trên >1% samples)
- Low SNR (<15dB)
- Excessive silence (>70%)
- Duration too short (<30% expected)

Trả về `QualityScore(overall, is_acceptable, issues[])`. Dùng để từ chối /
không cache segment tệ.

### 4. Segment cache — `src/voice/segment_cache.py :: SegmentCache`
- File-based trong `data/processed/{video_id}/cache/`
- Key = sha256(text + lang + engine + voice_id + speed + reference_hash)
- TTL 72h, staleness check, corruption detect (>100 bytes)
- `get() / put() / invalidate()` thread-safe
- Stats hit/miss hit_rate

Re-run pipeline cùng input → 100% cache hit, bỏ qua TTS hoàn toàn.

### 5. Monitoring — `src/voice/monitoring.py :: SynthesisMonitor`
Per-video logger cho toàn bộ segment:
- Engine dùng, elapsed, quality, emotion, speed, fallback chain
- Thread-safe `record()`, aggregate, finalize
- Xuất `synthesis_report.json` per video
- Summary line cho end-of-pipeline log

Log format per segment:
```
[seg 0007] PIPER    | 0.42s | quality=0.89 | emotion=happy | speed=1.05 | text=…
```

### 6. Unit tests (58 pass, <3s)
- `tests/unit/test_monitoring.py` (7 tests) — record/aggregate/finalize/threading
- `tests/unit/test_segment_cache.py` (9 tests) — hit/miss/staleness/ref-hash
- `tests/unit/test_audio_analysis.py` (11 tests) — classifier rules, speed math, QA scoring
- `tests/unit/test_engines_base.py` (8 tests) — contract, validation, timing, wrapping
- `tests/unit/test_engines_registry.py` (9 tests) — priority/fallback/filtering/status
- `tests/unit/test_piper_voice_map.py` (6 tests, Phase 2)
- `tests/unit/test_settings.py` (4 tests)

Chạy: `./tasks.ps1 test`

### 7. Integration test — `tests/integration/test_phase4_e2e.py`
End-to-end: 2 lần chạy `generate_dubbed_audio()` trên cùng SRT.
Xác minh:
- Run 1: engine được gọi, report JSON sinh ra, avg_quality > 0
- Run 2: cache hits ≥ 1, không gọi TTS thật
- Cache invalidate xoá đúng số entries

Chạy: `./tasks.ps1 test-phase4`

## File mới (code)

```
src/voice/monitoring.py          # SynthesisMonitor + SegmentMetric + SynthesisReport
src/voice/audio_analysis.py      # (đã có từ trước; giữ nguyên) EmotionDetector, ProsodyAnalyzer, QualityScorer
src/voice/segment_cache.py       # (đã có từ trước) SegmentCache
```

## File mới (test)

```
tests/unit/test_monitoring.py
tests/unit/test_segment_cache.py
tests/unit/test_audio_analysis.py
tests/unit/test_engines_base.py
tests/unit/test_engines_registry.py
tests/integration/test_phase4_e2e.py
```

## Thay đổi quan trọng trong cloner.py

1. `_synth_segment()` nhận thêm param `monitor: SynthesisMonitor | None`.
   Mọi path (cache-hit / synth thành công / failure) đều call `monitor.record()`
   để data không bị miss.
2. `generate_dubbed_audio()` khởi tạo 1 `SynthesisMonitor(video_id)` cho cả
   pipeline, truyền vào mọi `_synth_segment()`.
3. Cuối mỗi branch: `monitor.finalize(output_dir)` → xuất JSON,
   `logger.info(monitor.summary())` → summary line.
4. Return value có thêm `"synthesis_report": {avg_quality, cache_hits,
   engines_used, low_quality_count, failed}`.
5. Fallback chain được track qua `fallback_chain` list (ví dụ
   `["xtts_v2:fail", "piper"]`), hiện trong JSON report.

## Quick start

```powershell
# Chạy full test suite (unit + integration)
./tasks.ps1 test            # unit tests (~3s)
./tasks.ps1 test-phase4     # E2E (~5s)

# Xem report 1 video sau khi pipeline chạy:
type data\processed\{video_id}\synthesis_report.json
```

## Cache invalidation

```python
from src.voice.segment_cache import segment_cache
segment_cache.invalidate(video_id=123)   # xoá toàn bộ cache của video
```

## Nhìn xa hơn

- **Phase 5 (optional)**: Emotion-aware TTS tuning (truyền emotion vào
  XTTS temperature, Piper length_scale).
- Prosody features hiện đã collect nhưng chỉ dùng để compute `target_speed`.
  Có thể mở rộng: dùng pause_positions để insert silence vào TTS output,
  match rhythm gốc chính xác hơn.
- Quality score hiện không block pipeline khi `is_acceptable=False`, chỉ
  log warning + không cache. Có thể thêm logic retry với engine khác nếu
  chất lượng quá thấp.
