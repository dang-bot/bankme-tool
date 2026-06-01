"""
Phase 4 End-to-End Integration Test.

Xác minh các tính năng Phase 4 thực sự chạy chung trong VoiceCloner:
  1. Segment cache: lần 2 gen cùng SRT → CACHE HIT ≥ 1 segment
  2. Monitoring: synthesis_report.json tồn tại với metrics đủ
  3. Quality scoring: report chứa avg_quality > 0
  4. Fallback chain tracking: engines_used có data
  5. Emotion + prosody: không crash khi thiếu original_vocal_path (graceful)

Chạy:
    venv\\Scripts\\python.exe tests\\integration\\test_phase4_e2e.py

Thiết kế để không phụ thuộc network / model lớn: patch TTS engine thành
no-op wav writer. Mục tiêu: chứng minh Phase 4 scaffolding đúng chỗ.
"""
from __future__ import annotations

import json
import math
import shutil
import struct
import sys
import wave
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_ROOT))

from src.voice.cloner import VoiceCloner  # noqa: E402
from src.voice.segment_cache import SegmentCache  # noqa: E402


def _make_sine_wav(path: Path, seconds: float, freq: float = 220, rate: int = 22050,
                   amplitude: float = 0.25) -> Path:
    """Generate a clean sine tone wav without numpy."""
    path.parent.mkdir(parents=True, exist_ok=True)
    n = int(seconds * rate)
    frames = bytearray()
    for i in range(n):
        s = int(amplitude * 32767 * math.sin(2 * math.pi * freq * i / rate))
        frames += struct.pack("<h", s)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(bytes(frames))
    return path


def _check(label: str, cond: bool, detail: str = "") -> bool:
    mark = "OK  " if cond else "FAIL"
    suffix = f" - {detail}" if detail else ""
    print(f"[{mark}] {label}{suffix}")
    return cond


def _make_test_srt(path: Path) -> None:
    srt = """1
00:00:00,000 --> 00:00:02,000
Xin chào các bạn đã quay trở lại kênh.

2
00:00:02,500 --> 00:00:05,000
Hôm nay chúng ta cùng khám phá tính năng mới.

3
00:00:05,500 --> 00:00:08,000
Cảm ơn các bạn đã theo dõi nhé.
"""
    path.write_text(srt, encoding="utf-8")


def run() -> int:
    print("=" * 60)
    print("  PHASE 4 — End-to-End Integration Test")
    print("=" * 60)

    video_id = 999_404
    work_dir = _ROOT / "logs" / "phase4_e2e"
    processed_dir = _ROOT / "data" / "processed" / str(video_id)

    # Clean slate for deterministic results
    if processed_dir.exists():
        shutil.rmtree(processed_dir, ignore_errors=True)
    work_dir.mkdir(parents=True, exist_ok=True)

    srt_path = work_dir / "translated.srt"
    _make_test_srt(srt_path)

    # Build cloner + patch engine calls to avoid network/model dependencies.
    cloner = VoiceCloner()

    synth_calls: list[str] = []

    def _fake_edge(text: str, output_path: str, voice_name: str) -> str:
        """Emulate edge-tts by writing a sine wav."""
        synth_calls.append(text[:20])
        _make_sine_wav(Path(output_path), seconds=2.0)
        return output_path

    # Only patch the concrete engine method (keeps fallback chain logic intact).
    cloner._clone_with_edgetts_voice = _fake_edge  # type: ignore[assignment]

    # Force edge_tts branch (simplest, deterministic).
    cloner.model_type = "edge_tts"

    ok = True

    # ── Run 1: cold cache ────────────────────────────────────────────────────
    print("\n--- Run 1: cold cache ---")
    result1 = cloner.generate_dubbed_audio(
        srt_path=str(srt_path),
        reference_path="",
        video_id=video_id,
        language="vi",
        voice_style="tts_only",
        original_vocal_path=None,
    )
    report1 = result1.get("synthesis_report", {})
    cache1 = result1.get("cache_stats", {})

    ok &= _check(
        "Run 1 produced dubbed audio",
        Path(result1["dubbed_audio_path"]).exists(),
        result1["dubbed_audio_path"],
    )
    ok &= _check(
        "Run 1 synthesis_report present",
        bool(report1),
        f"report={report1}",
    )
    ok &= _check(
        "Run 1 engines_used non-empty",
        bool(report1.get("engines_used")),
        f"engines={report1.get('engines_used')}",
    )
    ok &= _check(
        "Run 1 avg_quality > 0",
        float(report1.get("avg_quality", 0)) > 0,
        f"avg_quality={report1.get('avg_quality')}",
    )
    ok &= _check(
        "Run 1 no cache hits",
        int(report1.get("cache_hits", -1)) == 0,
        f"cache_hits={report1.get('cache_hits')}",
    )

    # Confirm engine was actually invoked (3 unique segments)
    ok &= _check(
        "Run 1 engine was called per segment",
        len(synth_calls) == 3,
        f"synth_calls={len(synth_calls)}",
    )

    # ── Verify monitoring report file on disk ────────────────────────────────
    report_file = processed_dir / "synthesis_report.json"
    ok &= _check(
        "synthesis_report.json written",
        report_file.exists(),
        str(report_file),
    )
    if report_file.exists():
        data = json.loads(report_file.read_text(encoding="utf-8"))
        ok &= _check(
            "Report JSON has segments array",
            isinstance(data.get("segments"), list) and len(data["segments"]) == 3,
            f"len={len(data.get('segments', []))}",
        )
        ok &= _check(
            "Each segment has engine field",
            all("engine" in s for s in data.get("segments", [])),
            "",
        )
        ok &= _check(
            "Each segment has quality_score field",
            all("quality_score" in s for s in data.get("segments", [])),
            "",
        )

    # ── Run 2: warm cache → expect CACHE HIT ─────────────────────────────────
    print("\n--- Run 2: warm cache (same SRT, same engine) ---")
    synth_calls.clear()

    result2 = cloner.generate_dubbed_audio(
        srt_path=str(srt_path),
        reference_path="",
        video_id=video_id,
        language="vi",
        voice_style="tts_only",
        original_vocal_path=None,
    )
    report2 = result2.get("synthesis_report", {})
    cache2 = result2.get("cache_stats", {})

    ok &= _check(
        "Run 2 had cache hits",
        int(report2.get("cache_hits", 0)) >= 1,
        f"cache_hits={report2.get('cache_hits')} cache_stats={cache2}",
    )
    ok &= _check(
        "Run 2 skipped most real TTS calls",
        len(synth_calls) < 3,
        f"synth_calls_this_run={len(synth_calls)}",
    )
    ok &= _check(
        "Run 2 still produced output",
        Path(result2["dubbed_audio_path"]).exists(),
        "",
    )

    # ── Cache invalidation sanity ────────────────────────────────────────────
    print("\n--- Cache invalidation ---")
    from src.voice.segment_cache import segment_cache as _cache

    removed = _cache.invalidate(video_id=video_id)
    ok &= _check(
        "invalidate() removes entries",
        removed >= 2,  # at least 1 wav + 1 json per cached segment
        f"removed={removed}",
    )

    # ── Summary ──────────────────────────────────────────────────────────────
    print("\n" + "=" * 60)
    print("RESULT:", "ALL GREEN" if ok else "FAILURES FOUND")
    print("=" * 60)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(run())
