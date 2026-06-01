# AudioAgent (Performance Optimized)

## Purpose
High-speed audio processing engine using optimized AI models for separation and transcription.

## Skills
- **Faster-Whisper STT**: Transcription engine running on CTranslate2, providing 4x speedup over standard Whisper.
- **Vocal Separation**: Using `htdemucs` for studio-quality isolation of voice and music.
- **Hardware-Accelerated Removal**: Using OpenCV to detect and FFmpeg to cover hard-burned subtitles.

## Context
### Input
- `video_path`: Source file.
- `compute_device`: (cuda/cpu) Auto-detected based on hardware availability.

### Output
- `vocal_path`, `bgm_path`, `srt_path`.

## Business Rules
- **Speed over Latency**: Use `large-v3` model with `faster-whisper` for the best balance of speed and accuracy.
- **Resource Priority**: Dedicate GPU resources to STT and Separation sequentially to avoid VRAM overflow.
