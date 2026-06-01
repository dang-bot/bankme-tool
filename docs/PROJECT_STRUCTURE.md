# Project Structure

Bố cục sau khi dọn dẹp ở Phase 2.1. Mục tiêu: dễ tìm, dễ sửa, dễ mở rộng.

```
bankme-tool/
├── pyproject.toml              # Build system + ruff/pytest/mypy config
├── requirements.txt            # Runtime dependencies
├── requirements-dev.txt        # + pytest, ruff, mypy...
├── tasks.ps1                   # Quick command runner (Windows)
├── .python-version             # Python 3.11
├── .env / .env.example         # Config qua pydantic-settings
├── README.md
│
├── config/                     # Static config (KHÔNG code nghiệp vụ)
│   ├── settings.py             # Pydantic BaseSettings
│   ├── piper_voices.json       # Map celebrity voice → gender
│   ├── keys.json
│   ├── typoMap.json
│   └── accounts/
│
├── src/                        # Code nghiệp vụ
│   ├── main.py                 # FastAPI entry
│   ├── celery_app.py           # Celery worker entry
│   ├── pipeline.py             # Pipeline chính
│   ├── pipeline_router.py
│   │
│   ├── audio/                  # AudioAgent (vocal separation, STT)
│   ├── downloader/             # DownloadAgent (yt-dlp, proxy)
│   ├── models/                 # SQLAlchemy ORM (DB models)
│   ├── publisher/              # PublishAgent (TikTok, FB, YT, IG)
│   ├── renderer/               # RenderAgent (FFmpeg, NVENC)
│   ├── translation/            # TranslateAgent (GPT-5.5 via 9Router)
│   ├── utils/                  # Helpers (retry, logging...)
│   ├── vip/                    # VIPAgent (lip-sync, bypass)
│   └── voice/                  # VoiceAgent (TTS + dubbing)
│       ├── cloner.py           # Main VoiceCloner orchestrator
│       ├── mixer.py
│       ├── router.py           # FastAPI subrouter
│       ├── tasks.py            # Celery tasks
│       └── engines/            # TTS engine abstractions
│           ├── base.py         # BaseTTSEngine (Phase 1)
│           └── piper_engine.py # Piper celebrity voices (Phase 2)
│
├── scripts/                    # CLI utilities (chạy 1 lần, không phải service)
│   ├── benchmark_gpu.py        # Benchmark CUDA / VRAM
│   ├── benchmark_tts.py        # So sánh Piper vs Edge-TTS vs gTTS
│   └── download_piper_models.py# Tải 4 Piper models (~240 MB)
│
├── tests/
│   ├── conftest.py             # sys.path + cwd setup
│   ├── unit/                   # Unit tests (pytest, nhanh, không I/O)
│   ├── integration/            # End-to-end, có thể cần mạng/GPU
│   │   ├── verify_phase1.py        # Smoke test Phase 1
│   │   ├── smoke_piper.py          # Piper load + synth
│   │   ├── test_piper_integration.py
│   │   ├── test_phase2_regression.py
│   │   ├── test_all.py             # (legacy) pipeline checks
│   │   └── test_pipeline.py
│   └── legacy/                 # Manual scripts cũ, không phải pytest.
│                               # Giữ để reference, KHÔNG chạy trong CI.
│
├── examples/                   # Demo/scratch code (speaker_demo.py, ...)
│                               # Có thể stale; dùng để xem nhanh pattern.
│
├── docs/
│   ├── ARCHITECTURE.md
│   ├── SUMMARY.md
│   ├── PROJECT_STRUCTURE.md    # File này
│   └── phases/                 # Milestone notes
│
├── data/                       # Runtime data (gitignored)
│   ├── downloads/              # Video tải về
│   ├── processed/              # Intermediate (vocal, SRT, dubbed...)
│   ├── output/                 # Final videos
│   └── scratch/                # Test samples cá nhân
│
├── models/                     # Weights (gitignored)
│   ├── piper/vi_VN/            # 4 celebrity voices
│   ├── xtts_v2/                # (reserved Phase 3)
│   ├── f5_tts/                 # (reserved Phase 3)
│   ├── whisper/                # faster-whisper cache
│   └── cache/                  # HF hub cache
│
├── logs/                       # App logs (gitignored except .gitkeep)
├── Dockerfile
└── docker-compose.yml
```

## Quy ước

**`src/` vs `scripts/` vs `tests/`**
- `src/`: module production (được import bởi API/worker). Không có `if __name__ == "__main__"` chạy logic nghiệp vụ.
- `scripts/`: tool chạy tay (benchmark, download, migration). Mỗi file self-contained, có `__main__`.
- `tests/unit/`: pytest thuần, không I/O thật. Fast.
- `tests/integration/`: có thể gọi mạng, GPU, file lớn. Chạy lâu.
- `tests/legacy/`: scratch cũ (KHÔNG đụng, không chạy CI).

**Thêm module mới vào `src/`**
1. Tạo subfolder `src/<domain>/` với `__init__.py`.
2. README ngắn trong folder mô tả Skills/Context/Rules (Agent pattern).
3. Code chính ở 1-2 file, logic phức tạp tách thành `engines/`, `providers/`, `strategies/`...
4. Nếu cần state/DB, dùng SQLAlchemy model trong `src/models/`.

**Thêm config**
1. Thêm field vào `config/settings.py::Settings`.
2. Thêm ENV tương ứng vào `.env.example` (kèm comment giải thích).
3. Ở runtime dùng `from config.settings import settings`.

**Thêm test**
- Unit → `tests/unit/<domain>/test_<feature>.py`, bắt đầu bằng `test_`, class `Test*`, function `test_*`.
- Integration → `tests/integration/test_<scenario>.py`.

**Chạy**
```powershell
./tasks.ps1 help              # xem tất cả task
./tasks.ps1 install           # cài deps + dev tools
./tasks.ps1 test              # pytest
./tasks.ps1 lint              # ruff check
./tasks.ps1 fmt               # ruff format + fix
./tasks.ps1 dl-piper          # tải Piper models
./tasks.ps1 bench-tts         # so sánh TTS engines
```
