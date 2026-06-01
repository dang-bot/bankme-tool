"""
Integration test cho Phase 2:
  1) PiperTTSEngine.is_available()
  2) Synth 4 giọng, 4 file wav riêng (validate từng model)
  3) VoiceCloner.generate_dubbed_audio() chạy end-to-end với SRT giả
     (tts-only mode, model_type='piper')
  4) Verify output file tồn tại và có audio

Chạy: venv\\Scripts\\python.exe scripts\\test_piper_integration.py
"""
from __future__ import annotations

import json
import os
import sys
import time
import wave
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_ROOT))

# Ép model_type="piper" cho test này
os.environ["VOICE_CLONE_MODEL"] = "piper"

from config.settings import settings  # noqa: E402
from src.voice.engines import PiperTTSEngine, TTSRequest  # noqa: E402


def check(label: str, cond: bool, detail: str = "") -> bool:
    mark = "OK  " if cond else "FAIL"
    print(f"[{mark}] {label}{(' - ' + detail) if detail else ''}")
    return cond


def wav_duration(path: Path) -> float:
    with wave.open(str(path), "rb") as wf:
        return wf.getnframes() / float(wf.getframerate() or 1)


def test_engine() -> bool:
    ok = True
    eng = PiperTTSEngine()
    ok &= check("engine.is_available()", eng.is_available(),
                f"voices={eng.available_voices}")
    ok &= check("4 voices available",
                len(eng.available_voices) == 4,
                f"got {len(eng.available_voices)}")

    out_dir = _ROOT / "logs" / "phase2_piper_samples"
    out_dir.mkdir(parents=True, exist_ok=True)

    sample_text = "Xin chào, đây là bản thử giọng đọc tiếng Việt của Phase Hai."
    for slug in eng.available_voices:
        out = out_dir / f"{slug}.wav"
        t0 = time.perf_counter()
        req = TTSRequest(
            text=sample_text,
            output_path=out,
            language="vi",
            voice_id=slug,
        )
        res = eng.synthesize(req)
        dt = time.perf_counter() - t0
        ok &= check(
            f"synth {slug}",
            out.exists() and out.stat().st_size > 10_000,
            f"size={out.stat().st_size // 1024}KB "
            f"dur={res.duration_seconds:.2f}s elapsed={dt:.2f}s "
            f"rtf={dt / max(res.duration_seconds, 0.01):.2f}"
        )
    return ok


def test_cloner_integration() -> bool:
    """Chạy generate_dubbed_audio với SRT giả, Piper qua VoiceCloner."""
    ok = True
    from src.voice.cloner import VoiceCloner

    cloner = VoiceCloner()
    ok &= check("VoiceCloner.model_type == 'piper'",
                cloner.model_type == "piper",
                f"got {cloner.model_type!r}")

    # Tạo SRT tạm (3 segments, ~2s mỗi cái)
    srt_content = """1
00:00:00,000 --> 00:00:02,000
Xin chào các bạn, tôi là người dẫn chương trình.

2
00:00:02,500 --> 00:00:05,000
Hôm nay chúng ta sẽ nói về công nghệ nhân tạo.

3
00:00:05,500 --> 00:00:08,000
Cảm ơn các bạn đã theo dõi video này.
"""
    tmp_srt = _ROOT / "logs" / "phase2_test.srt"
    tmp_srt.write_text(srt_content, encoding="utf-8")

    video_id = 999001
    t0 = time.perf_counter()
    result = cloner.generate_dubbed_audio(
        srt_path=str(tmp_srt),
        reference_path="",  # không dùng cho Piper
        video_id=video_id,
        language="vi",
        voice_style="tts_only",  # dùng nhánh TTS-only, đơn giản nhất
        original_vocal_path=None,
    )
    elapsed = time.perf_counter() - t0

    out_path = Path(result["dubbed_audio_path"])
    ok &= check("generate_dubbed_audio returned file",
                out_path.exists() and out_path.stat().st_size > 10_000,
                f"path={out_path} size={out_path.stat().st_size // 1024}KB")

    if out_path.exists():
        dur = wav_duration(out_path)
        ok &= check("dubbed_voice.wav duration >= 5s",
                    dur >= 5.0,
                    f"dur={dur:.2f}s elapsed={elapsed:.2f}s")

    ok &= check("segments_generated == 3",
                result["segments_generated"] == 3,
                f"got {result['segments_generated']}")
    return ok


def main() -> int:
    print(f"model_type = {settings.voice_clone_model}")
    print(f"models_dir = {Path(settings.models_dir).resolve()}")
    print()

    ok = True
    print("=== Test 1: PiperTTSEngine ===")
    ok &= test_engine()
    print()

    print("=== Test 2: VoiceCloner integration (tts-only mode) ===")
    ok &= test_cloner_integration()
    print()

    print("RESULT:", "ALL GREEN" if ok else "FAILURES FOUND")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
