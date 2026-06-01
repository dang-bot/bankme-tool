# Phase 2 — Piper TTS Integration (Quick Win)

**Goal**: Có ngay cải thiện chất lượng dubbing Vietnamese, không cần GPU.

## Deliverables (done)

1. **Download 4 Piper celebrity models** (~242 MB) từ nghimestudio/nghitts:
   - Mỹ Tâm (F, ca sĩ)
   - Ngọc Ngạn (F, MC)
   - Trấn Thành (M, MC Nam Bộ)
   - Việt Thảo (M, MC hải ngoại)
2. **`PiperTTSEngine`** (`src/voice/engines/piper_engine.py`)
   - LRU cache thread-safe cho `PiperVoice`
   - `resolve_voice()`: voice_id → speaker_to_slug → gender → fallback
   - Speed → `length_scale` nghịch đảo.
3. **Celebrity voice map** (`config/piper_voices.json`)
4. **Integration vào `generate_dubbed_audio()`**
   - 3 branches (speaker/auto/tts-only) đều qua `_synth_segment`.
   - Auto-fallback Edge-TTS nếu Piper unavailable.
5. **Tests** (all green):
   - `tests/integration/test_piper_integration.py`
   - `tests/integration/test_phase2_regression.py`
6. **Benchmark** (`scripts/benchmark_tts.py`):
   - Piper (CPU): RTF 0.03–0.08 → **~25-33× real-time**
   - gTTS (net): RTF 0.08–0.20
   - Edge-TTS: ❌ Microsoft chặn 403

## Quick start

```powershell
./tasks.ps1 dl-piper          # tải 4 models
./tasks.ps1 test-phase2       # smoke test engine + cloner integration
./tasks.ps1 bench-tts         # benchmark tốc độ
```

Bật Piper:
```ini
# .env
VOICE_CLONE_MODEL=piper
TTS_ENGINE_PRIORITY=piper,f5_tts,xtts_v2,edge_tts,gtts
```
