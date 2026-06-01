"""
Phase 5 Task 2 — Subtitle Cross-Check End-to-End.

Kịch bản:
  - Tạo SRT giả lập output Whisper với 3 segment (segment 2 low-confidence)
  - Tạo meta JSON với avg_logprob tương ứng
  - Tạo cây VideoSubFinder output giả + fake OCR adapter trả canned text
  - Chạy SubtitleCrossChecker.run()
  - Verify SRT cuối có text OCR cho segment low-conf, giữ Whisper cho segment khác

Không phụ thuộc engine OCR thật → chạy được trong CI.

Chạy: venv\\Scripts\\python.exe tests\\integration\\test_phase5_cross_check.py
"""
from __future__ import annotations

import json
import shutil
import sys
from datetime import timedelta
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_ROOT))

import srt  # noqa: E402

from src.audio.ocr import OCRAdapter, OCRResult  # noqa: E402
from src.audio.subtitle_cross_check import (  # noqa: E402
    CrossCheckConfig,
    SubtitleCrossChecker,
)


class _FakeOCRAdapter(OCRAdapter):
    """Echoes canned OCR results by image filename."""
    name = "fake"

    def __init__(self, by_filename: dict[str, OCRResult]):
        self._by = by_filename

    def is_available(self) -> bool:
        return True

    def _recognize(self, image_path, lang="vi"):
        return self._by.get(
            image_path.name, OCRResult(text="", confidence=0.0, engine="fake")
        )


def _check(label: str, cond: bool, detail: str = "") -> bool:
    mark = "OK  " if cond else "FAIL"
    suffix = f" - {detail}" if detail else ""
    print(f"[{mark}] {label}{suffix}")
    return cond


def _vsf_filename(start: float, end: float) -> str:
    h = int(start // 3600)
    m = int((start % 3600) // 60)
    s = int(start % 60)
    ms = int(round((start - int(start)) * 1000))
    eh = int(end // 3600)
    em = int((end % 3600) // 60)
    es = int(end % 60)
    ems = int(round((end - int(end)) * 1000))
    return (
        f"{h}_{m:02d}_{s:02d}_{ms:03d}__"
        f"{eh}_{em:02d}_{es:02d}_{ems:03d}_"
        f"1020_980_RGBImage.jpeg"
    )


def main() -> int:
    print("=" * 70)
    print("  PHASE 5 Task 2 — Subtitle Cross-Check E2E")
    print("=" * 70)

    work_dir = _ROOT / "logs" / "phase5_crosscheck"
    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True)

    # 1. Whisper SRT with 3 segments — middle one badly transcribed
    srt_path = work_dir / "original.srt"
    subs = [
        srt.Subtitle(1, timedelta(seconds=0.0), timedelta(seconds=2.0),
                     "Xin chào các bạn"),
        srt.Subtitle(2, timedelta(seconds=2.5), timedelta(seconds=5.0),
                     "hem nay tjung ta"),             # low conf, garbled
        srt.Subtitle(3, timedelta(seconds=5.5), timedelta(seconds=8.0),
                     "Cảm ơn rất nhiều"),
    ]
    srt_path.write_text(srt.compose(subs), encoding="utf-8")

    # 2. Whisper meta (avg_logprob sidecar)
    meta_path = work_dir / "original_meta.json"
    meta_path.write_text(
        json.dumps({
            "segments": [
                {"index": 1, "avg_logprob": -0.25, "no_speech_prob": 0.01},
                {"index": 2, "avg_logprob": -1.15, "no_speech_prob": 0.35},
                {"index": 3, "avg_logprob": -0.22, "no_speech_prob": 0.02},
            ]
        }),
        encoding="utf-8",
    )

    # 3. Fake VideoSubFinder output tree
    vsf_dir = work_dir / "vsf_out"
    rgb_dir = vsf_dir / "RGBImages"
    rgb_dir.mkdir(parents=True)
    timings = [(0.0, 2.0), (2.5, 5.0), (5.5, 8.0)]
    canned: dict[str, OCRResult] = {}
    texts = [
        "Xin chào các bạn",           # matches Whisper (unused since high conf)
        "Hôm nay chúng ta",           # fixes middle garbled segment
        "Cảm ơn rất nhiều",           # matches Whisper
    ]
    for (start, end), text in zip(timings, texts):
        name = _vsf_filename(start, end)
        (rgb_dir / name).write_bytes(b"fake-png")
        canned[name] = OCRResult(text=text, confidence=0.93, engine="fake")

    # 4. Run cross-checker with fake OCR
    checker = SubtitleCrossChecker(
        ocr_adapter=_FakeOCRAdapter(canned),
        config=CrossCheckConfig(
            whisper_logprob_threshold=-0.7,
            ocr_confidence_threshold=0.6,
            min_time_overlap_seconds=0.3,
            min_ocr_length_ratio=0.3,
        ),
    )

    out_srt = work_dir / "crosschecked.srt"
    result = checker.run(
        whisper_srt=srt_path,
        whisper_meta_json=meta_path,
        vsf_output_dir=vsf_dir,
        output_srt=out_srt,
        language="vi",
    )

    ok = True

    ok &= _check(
        "Output SRT created",
        out_srt.exists(),
        str(out_srt),
    )

    ok &= _check(
        "Sidecar JSON created",
        (out_srt.with_suffix(".crosscheck.json")).exists(),
    )

    ok &= _check(
        "Total segments preserved",
        result.stats["total"] == 3,
        f"{result.stats['total']}/3",
    )

    ok &= _check(
        "Exactly 1 OCR override (middle segment)",
        result.stats["ocr_overrides"] == 1,
        f"overrides={result.stats['ocr_overrides']}",
    )

    ok &= _check(
        "2 Whisper segments kept",
        result.stats["whisper_kept"] == 2,
        f"kept={result.stats['whisper_kept']}",
    )

    # Inspect the final SRT content
    final_text = out_srt.read_text(encoding="utf-8")
    ok &= _check(
        "Middle segment replaced with OCR text",
        "Hôm nay chúng ta" in final_text,
        "",
    )
    ok &= _check(
        "Middle garbled Whisper text removed",
        "hem nay tjung ta" not in final_text,
        "",
    )
    ok &= _check(
        "First Whisper segment preserved",
        "Xin chào các bạn" in final_text,
        "",
    )

    # Sidecar JSON must have source info per segment
    sidecar = json.loads(
        out_srt.with_suffix(".crosscheck.json").read_text(encoding="utf-8")
    )
    sources = [s["source"] for s in sidecar["segments"]]
    ok &= _check(
        "Sidecar records source per segment",
        len(sources) == 3 and "ocr" in sources,
        f"sources={sources}",
    )

    print()
    print(json.dumps(result.stats, ensure_ascii=False, indent=2))

    print("\n" + "=" * 70)
    print("RESULT:", "ALL GREEN" if ok else "FAILURES FOUND")
    print("=" * 70)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
