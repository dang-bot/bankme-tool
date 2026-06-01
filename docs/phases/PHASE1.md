# Phase 1 — Foundation

**Goal**: Hạ tầng cho TTS engines. Không đụng logic voice hiện có.

## Deliverables (done)

1. **PyTorch CUDA 12.1** — `torch 2.5.1+cu121`, RTX 3050 Laptop 4 GB.
2. **GPU benchmark** — `scripts/benchmark_gpu.py` → `logs/gpu_benchmark.json`.
   - VRAM free: 3.23 GB
   - FP16: 13.47 TFLOPS (Tensor Cores OK)
3. **models/ skeleton** — `xtts_v2/`, `f5_tts/`, `whisper/`, `cache/`.
4. **Config `TTS_ENGINE_PRIORITY`** — `config/settings.py` + `.env`, parse CSV → list.
5. **Abstract `BaseTTSEngine`** — `src/voice/engines/base.py`.
   - `TTSRequest`, `TTSResult`, `TTSCapabilities`
   - Exceptions: `TTSEngineError`, `TTSEngineUnavailable`
   - Lifecycle: `is_available()`, `warmup()`, `unload()`, `_synthesize()`

## Verify

```powershell
./tasks.ps1 test-phase1
```

Expected: 11 checks ALL GREEN.
