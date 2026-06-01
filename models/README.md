# models/

Thư mục chứa các **TTS / STT model weights** được tải về ở máy local.
Không commit file model (đã bổ sung `.gitignore`), chỉ giữ thư mục skeleton.

## Cấu trúc

```
models/
├── xtts_v2/        # viXTTS weights (~2 GB) - Vietnamese voice cloning (Phase 3)
├── f5_tts/         # F5-TTS weights (~1.2 GB) - TTS chất lượng cao
├── piper/          # Piper ONNX models (Phase 2) - celebrity voices
├── whisper/        # faster-whisper cache (large / medium / small)
└── cache/          # huggingface / torch cache chung
```

## Download Models

### XTTS-v2 Vietnamese (Phase 3) ⭐
```bash
# Download viXTTS (~2GB) - Vietnamese fine-tuned XTTS-v2
python scripts/download_xtts_model.py

# Hoặc download model gốc (không fine-tune Vietnamese)
python scripts/download_xtts_model.py --model coqui/XTTS-v2
```

Sau khi download, đặt `VOICE_CLONE_MODEL=xtts_v2` trong `.env` để kích hoạt.

### Piper Vietnamese (Phase 2)
```bash
python scripts/download_piper_models.py
```

## Quy ước
- Đường dẫn được đọc từ biến môi trường (xem `.env.example`):
  - `MODELS_DIR=models` (root)
  - `XTTS_V2_DIR=models/xtts_v2`
  - `F5_TTS_DIR=models/f5_tts`
  - `WHISPER_CACHE_DIR=models/whisper`
  - `HF_HOME=models/cache`
- Subclass của `BaseTTSEngine` sẽ tự động load từ các đường dẫn trên.
- Khi thêm model mới: tạo subfolder riêng, thêm 1 entry vào bảng trên.

## Tại sao tách `cache/` ra?
Huggingface hub và torch hub tải hàng GB file phụ trợ (tokenizer, config,
symbols...). Gom chung vào `models/cache/` để dễ dọn dẹp và sao lưu.
