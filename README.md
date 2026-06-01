# Bankme All-In-One Video Tool

Tự động hóa 100% quy trình khai thác video: **Download → Transcribe → Translate → Dub → Render → Publish**.

## Quick start (Windows)

```powershell
# 1. Setup venv
python -m venv venv
./tasks.ps1 install              # cài deps runtime + dev

# 2. Config
cp .env.example .env             # rồi sửa API keys

# 3. Chạy services backend (tùy chọn, cho bulk processing)
docker-compose up -d postgres redis

# 4. Chạy API
./tasks.ps1 api                  # FastAPI dev server
./tasks.ps1 worker               # Celery worker (terminal khác)

# 5. Kéo Piper models cho dubbing tiếng Việt
./tasks.ps1 dl-piper             # ~240 MB, 4 giọng celebrity
```

Xem toàn bộ task có sẵn: `./tasks.ps1 help`.

## Lồng tiếng 1 video (quick path)

Chạy full pipeline (download → tách audio → STT → translate → TTS → mix → render) bằng 1 lệnh:

```powershell
# Cách đơn giản
./tasks.ps1 run "https://www.tiktok.com/@user/video/123"

# Hoặc gọi trực tiếp
python run_full.py "https://www.tiktok.com/@user/video/123"

# Tùy chọn
python run_full.py "URL" --voice male            # Giọng nam
python run_full.py "URL" --bgm-volume 0.25       # BGM to hơn
python run_full.py "URL" --skip-translate        # Dùng bản dịch sẵn có
python run_full.py --video-id 123456789          # Dùng video đã download
```

Output: `data/output/{video_id}_FINAL.mp4`

Pipeline chi tiết xem [docs/PROJECT_STRUCTURE.md](./docs/PROJECT_STRUCTURE.md).

## Cấu trúc thư mục

Xem [docs/PROJECT_STRUCTURE.md](./docs/PROJECT_STRUCTURE.md).

Tổng quan:
```
src/         # Code production (agents, pipeline, API)
config/      # Static config + settings
scripts/     # CLI utilities (benchmark, download...)
tests/       # unit/ + integration/ + legacy/
examples/    # Scratch/demo (stale)
docs/        # Architecture + phase notes
data/ models/ logs/   # Runtime (gitignored)
```

## API endpoints

Mounted by `src/main.py`:

- `POST /api/download/single|bulk` — yt-dlp với proxy rotation
- `POST /api/audio/separate|transcribe` — Demucs + faster-whisper
- `POST /api/translate/srt` — GPT-5.5 (9Router) + Gemini fallback
- `POST /api/voice/clone` — Piper / XTTSv2 / Edge-TTS / gTTS
- `POST /api/render/video` — FFmpeg NVENC
- `POST /api/publish/upload` — TikTok / FB / YT / IG Playwright

## Architecture

Mô hình **Modular Agentic Architecture**: mỗi module trong `src/` là 1 Agent độc lập với Skills / Context / Business Rules riêng.

- [DownloadAgent](./src/downloader/README.md)
- [AudioAgent](./src/audio/README.md)
- [TranslateAgent](./src/translation/README.md)
- [VoiceAgent](./src/voice/README.md) (Piper, XTTSv2, Edge-TTS, gTTS, ElevenLabs)
- [RenderAgent](./src/renderer/README.md)
- [VIPAgent](./src/vip/README.md)
- [PublishAgent](./src/publisher/README.md)

Chi tiết: [docs/ARCHITECTURE.md](./docs/ARCHITECTURE.md) · [docs/SUMMARY.md](./docs/SUMMARY.md)

## Phase log

- [Phase 1 — Foundation](./docs/phases/PHASE1.md) (PyTorch CUDA, BaseTTSEngine)
- [Phase 2 — Piper TTS](./docs/phases/PHASE2.md) (4 celebrity Vietnamese voices, CPU ~30× real-time)
- [Phase 4 — Polish & Production](./docs/phases/PHASE4.md) (emotion/prosody/quality, segment cache, monitoring, tests)
- [Phase 5 — Subtitle & Text Processing](./docs/phases/PHASE5.md) (VideoSubFinder integration for hardsub detection)

## Development

```powershell
./tasks.ps1 test             # pytest (unit + integration)
./tasks.ps1 test-phase1      # smoke Phase 1
./tasks.ps1 test-phase2      # smoke Phase 2
./tasks.ps1 test-phase4      # E2E Phase 4 (cache + monitor + quality)
./tasks.ps1 test-phase5      # Subtitle detection benchmark (VSF vs heuristic)
./tasks.ps1 test-phase5-ocr  # Whisper+OCR cross-check E2E
./tasks.ps1 test-phase5-typo # TypoFixer ↔ translator integration
./tasks.ps1 test-phase5-dedup # SRTDeduplicator integration
./tasks.ps1 test-phase5-all  # Full Phase 5 pipeline integration E2E
./tasks.ps1 lint             # ruff
./tasks.ps1 fmt              # ruff format + auto-fix
./tasks.ps1 typecheck        # mypy
./tasks.ps1 bench-gpu        # GPU / VRAM
./tasks.ps1 bench-tts        # TTS speed compare
./tasks.ps1 clean-cache      # dọn __pycache__
```

Python 3.11 (xem `.python-version`). Config lint/format/test ở `pyproject.toml`.
