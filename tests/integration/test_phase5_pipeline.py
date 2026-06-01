"""
Phase 5 Task 5 — Pipeline Integration E2E.

Verify the 3 integration points without touching real LLM / OCR / network:

  1. `srt_translator.translate_srt()` explicit pre-processing chain:
        dedup(pre) -> typo-fix -> LLM translate -> dedup(post)
     Return dict exposes `pipeline_stages` with per-stage stats.

  2. `audio.stt.transcribe()` accepts `video_path` + `enable_ocr_fallback`
     params without breaking signature. When VSF binary is absent, it
     silently skips OCR fallback (no crash).

  3. `hardsub_remover.detect_subtitle_region()` uses VideoSubFinder when
     available, else falls back to heuristic. Region dict carries
     `source` key to prove routing.

Chạy: venv\\Scripts\\python.exe tests\\integration\\test_phase5_pipeline.py
"""
from __future__ import annotations

import inspect
import shutil
import sys
from datetime import timedelta
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_ROOT))

# UTF-8 stdout for Windows
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except Exception:
        pass

import srt  # noqa: E402

from src.audio.hardsub_remover import HardSubRemover  # noqa: E402
from src.audio.stt import SpeechToText, speech_to_text  # noqa: E402
from src.translation.srt_translator import SRTTranslator  # noqa: E402


def _check(label: str, cond: bool, detail: str = "") -> bool:
    mark = "OK  " if cond else "FAIL"
    suffix = f" - {detail}" if detail else ""
    print(f"[{mark}] {label}{suffix}")
    return cond


# ─── Section 1: Translator chain ─────────────────────────────────────────────

def _translator_chain() -> bool:
    print("\n--- Section 1: Translator chain (dedup -> typo-fix -> LLM -> dedup) ---")

    work = _ROOT / "logs" / "phase5_pipeline" / "translator"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)

    # Input: 6 segments, containing:
    #   - 2 pre-dedup duplicates (exact text)
    #   - 1 typo ("l'm" → "I'm")
    #   - 2 post-dedup near-duplicates (same after fake-translate)
    subs = [
        srt.Subtitle(1, timedelta(seconds=0), timedelta(seconds=2),
                     "l'm really happy"),                     # typo
        srt.Subtitle(2, timedelta(seconds=2), timedelta(seconds=4),
                     "hello everyone today"),
        srt.Subtitle(3, timedelta(seconds=4), timedelta(seconds=6),
                     "hello everyone today"),                 # pre-dedup dup
        srt.Subtitle(4, timedelta(seconds=6), timedelta(seconds=8),
                     "how are you"),
        srt.Subtitle(5, timedelta(seconds=8), timedelta(seconds=10),
                     "how's it going"),                       # diff text, same tranlsation
        srt.Subtitle(6, timedelta(seconds=10), timedelta(seconds=12),
                     "goodbye for now"),
    ]
    srt_in = work / "in.srt"
    srt_in.write_text(srt.compose(subs), encoding="utf-8")

    tr = SRTTranslator()
    tr.processed_dir = work / "out"

    captured: list[list[str]] = []

    def _fake_batch(texts, target_lang="vi"):
        captured.append(list(texts))
        # Translator maps two semantically-different inputs ("how are you"
        # and "how's it going") to the same output — exercising post-dedup.
        def _translate(t: str) -> str:
            t = t.strip()
            if t in ("how are you", "how's it going"):
                return "bạn khỏe không"
            return f"VI({t})"
        return [_translate(t) for t in texts]

    tr._translate_batch = _fake_batch  # type: ignore[assignment]

    result = tr.translate_srt(str(srt_in), video_id=90500, target_lang="vi")

    ok = True
    ok &= _check(
        "Return dict has pipeline_stages",
        "pipeline_stages" in result,
    )
    stages = result.get("pipeline_stages") or {}
    print(f"    stages = {stages}")

    # Pre-dedup removed segment 3 (duplicate of 2)
    pre = stages.get("pre_dedup") or {}
    ok &= _check(
        "Pre-dedup removed >= 1 segment",
        pre.get("segments_removed", 0) >= 1,
        f"pre-dedup={pre}",
    )

    # Typo fix applied
    ok &= _check(
        "Typo fix applied (>= 1 exact replacement)",
        (stages.get("typo_fixes") or {}).get("exact", 0) >= 1,
        f"typo_fixes={stages.get('typo_fixes')}",
    )

    # LLM received clean text
    flat = [t for b in captured for t in b]
    ok &= _check(
        "LLM received typo-fixed text (I'm, not l'm)",
        any("I'm really happy" in t for t in flat)
        and not any("l'm really happy" in t for t in flat),
    )
    ok &= _check(
        "LLM did NOT see duplicate 'hello everyone today' twice",
        sum(1 for t in flat if "hello everyone today" in t) == 1,
        f"count={sum(1 for t in flat if 'hello everyone today' in t)}",
    )

    # Post-dedup removed segment 5 (near-dup of 4 after fake-translate)
    post = stages.get("post_dedup") or {}
    ok &= _check(
        "Post-dedup removed >= 1 segment",
        post.get("segments_removed", 0) >= 1,
        f"post-dedup={post}",
    )

    # Total in final SRT
    final = list(srt.parse(Path(result["srt_path"]).read_text(encoding="utf-8")))
    ok &= _check(
        "Final SRT has fewer segments than input (6)",
        len(final) < 6,
        f"got {len(final)}",
    )
    print(f"    final SRT has {len(final)} segments")

    return ok


# ─── Section 2: STT OCR fallback (signature + graceful skip) ─────────────────

def _stt_ocr_fallback_signature() -> bool:
    print("\n--- Section 2: STT transcribe() accepts OCR fallback params ---")

    ok = True

    # Inspect transcribe signature: must accept video_path + enable_ocr_fallback
    sig = inspect.signature(speech_to_text.transcribe)
    params = set(sig.parameters.keys())
    ok &= _check(
        "transcribe() has 'video_path' param",
        "video_path" in params,
        f"params={sorted(params)}",
    )
    ok &= _check(
        "transcribe() has 'enable_ocr_fallback' param",
        "enable_ocr_fallback" in params,
    )
    ok &= _check(
        "transcribe() has 'low_confidence_threshold' param",
        "low_confidence_threshold" in params,
    )

    # Directly call the OCR fallback helper with minimal inputs — it should
    # gracefully return None when no VSF binary is installed.
    work = _ROOT / "logs" / "phase5_pipeline" / "stt"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)

    # Fake srt + meta files
    srt_path = work / "original.srt"
    srt_path.write_text(
        "1\n00:00:00,000 --> 00:00:02,000\nhello world\n",
        encoding="utf-8",
    )
    meta_path = work / "original_meta.json"
    meta_path.write_text(
        '{"segments": [{"index": 1, "avg_logprob": -0.5}]}',
        encoding="utf-8",
    )

    stt = SpeechToText()
    out = stt._apply_ocr_fallback(
        video_path=str(work / "fake.mp4"),   # path doesn't exist; VSF check runs first
        srt_path=srt_path,
        meta_path=meta_path,
        video_id=999_505,
        language="en",
        low_confidence_threshold=-0.7,
        output_dir=work,
    )
    ok &= _check(
        "OCR fallback returns None when VSF binary is not installed",
        out is None,
        f"got {out}",
    )

    return ok


# ─── Section 3: HardSub AI detector routing ──────────────────────────────────

def _hardsub_vsf_routing() -> bool:
    print("\n--- Section 3: Hardsub detect_subtitle_region() routes to VSF ---")

    remover = HardSubRemover()

    ok = True

    # 3a. `_ai_detector` getter returns a real VideoSubtitleDetector object.
    det = remover._get_ai_detector()
    ok &= _check(
        "HardSubRemover exposes VideoSubtitleDetector via _get_ai_detector()",
        det is not None
        and det.__class__.__name__ == "VideoSubtitleDetector",
        f"got {type(det).__name__ if det else None}",
    )

    # 3b. `detect_subtitle_region` supports force_heuristic + video_id kwargs
    sig = inspect.signature(remover.detect_subtitle_region)
    ok &= _check(
        "detect_subtitle_region() accepts 'force_heuristic'",
        "force_heuristic" in sig.parameters,
    )
    ok &= _check(
        "detect_subtitle_region() accepts 'video_id'",
        "video_id" in sig.parameters,
    )

    # 3c. If no binary, forced heuristic path still works and stamps `source`.
    # Use an existing small video if any; else skip.
    downloads = _ROOT / "data" / "downloads"
    sample = None
    if downloads.exists():
        candidates = sorted(downloads.glob("*.mp4"))
        if candidates:
            candidates.sort(key=lambda p: p.stat().st_size)
            sample = candidates[0]

    if sample is None:
        print("    (skip) no sample video in data/downloads; routing unit-tested")
        return ok

    try:
        region = remover.detect_subtitle_region(
            str(sample), force_heuristic=True,
        )
        ok &= _check(
            "Heuristic path returns region with source='heuristic'",
            isinstance(region, dict) and region.get("source") == "heuristic",
            f"source={region.get('source')}",
        )
    except Exception as e:  # noqa: BLE001
        ok &= _check(f"heuristic region computed for {sample.name}", False, str(e))

    return ok


def main() -> int:
    print("=" * 70)
    print("  PHASE 5 Task 5 — Pipeline Integration E2E")
    print("=" * 70)

    ok = True
    ok &= _translator_chain()
    ok &= _stt_ocr_fallback_signature()
    ok &= _hardsub_vsf_routing()

    print("\n" + "=" * 70)
    print("RESULT:", "ALL GREEN" if ok else "FAILURES FOUND")
    print("=" * 70)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
