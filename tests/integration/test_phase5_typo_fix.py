"""
Phase 5 Task 3 — TypoFixer ↔ SRTTranslator integration smoke test.

Không gọi LLM thật; patch `_translate_batch` để trả identity-with-label.
Verify:
  - Typo fixer được áp dụng TRƯỚC khi gửi vào translator batch
  - Stats typo_fixes xuất hiện trong return dict
  - typoMap.json default ship cùng repo load được

Chạy: venv\\Scripts\\python.exe tests\\integration\\test_phase5_typo_fix.py
"""
from __future__ import annotations

import shutil
import sys
from datetime import timedelta
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_ROOT))

import srt  # noqa: E402

from src.translation.srt_translator import SRTTranslator  # noqa: E402


def _check(label: str, cond: bool, detail: str = "") -> bool:
    mark = "OK  " if cond else "FAIL"
    suffix = f" - {detail}" if detail else ""
    print(f"[{mark}] {label}{suffix}")
    return cond


def main() -> int:
    print("=" * 70)
    print("  PHASE 5 Task 3 — TypoFixer integration")
    print("=" * 70)

    work_dir = _ROOT / "logs" / "phase5_typo"
    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True)

    # Create synthetic Whisper-style SRT with known typos.
    # These match entries in the shipped config/typoMap.json.
    subs = [
        srt.Subtitle(1, timedelta(seconds=0), timedelta(seconds=2),
                     "l'm really happy today"),                  # exact: l'm -> I'm
        srt.Subtitle(2, timedelta(seconds=2), timedelta(seconds=4),
                     "Iife is beautiful"),                        # exact: Iife -> life
        srt.Subtitle(3, timedelta(seconds=4), timedelta(seconds=6),
                     "I'm gonna subscribe"),                      # phonetic: gonna
        srt.Subtitle(4, timedelta(seconds=6), timedelta(seconds=8),
                     "Whaaaat a day"),                            # regex: Wha+t
        srt.Subtitle(5, timedelta(seconds=8), timedelta(seconds=10),
                     "clean text"),                               # no change
    ]
    srt_path = work_dir / "in.srt"
    srt_path.write_text(srt.compose(subs), encoding="utf-8")

    # Patch SRTTranslator to avoid any LLM call.
    translator = SRTTranslator()
    translator.processed_dir = work_dir / "out"

    captured_batches: list[list[str]] = []

    def _fake_translate_batch(texts, target_lang="vi"):
        # Capture what typo fixer produced BEFORE translation.
        captured_batches.append(list(texts))
        # Return identity-with-prefix to produce a deterministic output.
        return [f"VI({t})" for t in texts]

    translator._translate_batch = _fake_translate_batch  # type: ignore[assignment]

    result = translator.translate_srt(
        str(srt_path), video_id=90303, target_lang="vi",
    )

    ok = True
    ok &= _check(
        "Translation produced output SRT",
        Path(result["srt_path"]).exists(),
        result["srt_path"],
    )
    ok &= _check(
        "typo_fixes present in result",
        "typo_fixes" in result,
        f"typo_fixes={result.get('typo_fixes')}",
    )

    stats = result.get("typo_fixes") or {}
    ok &= _check(
        "Exact typos fixed (>=2: l'm + Iife)",
        stats.get("exact", 0) >= 2,
        f"exact={stats.get('exact')}",
    )
    ok &= _check(
        "Phonetic fixed (>=1: gonna)",
        stats.get("phonetic", 0) >= 1,
        f"phonetic={stats.get('phonetic')}",
    )
    ok &= _check(
        "Regex fixed (>=1: Wha+t)",
        stats.get("regex", 0) >= 1,
        f"regex={stats.get('regex')}",
    )

    # What was passed to _translate_batch?
    flat = [t for batch in captured_batches for t in batch]
    joined = " || ".join(flat)
    print(f"\n[DEBUG] Batched into translator:\n  {joined}\n")

    ok &= _check(
        "l'm was replaced with I'm BEFORE translate",
        "I'm really happy today" in joined and "l'm really happy" not in joined,
    )
    ok &= _check(
        "Iife was replaced with life",
        "life is beautiful" in joined,
    )
    ok &= _check(
        "gonna was expanded to 'going to'",
        "going to subscribe" in joined,
    )
    ok &= _check(
        "Whaaaat normalized to What",
        any("What a day" in t for t in flat),
    )
    ok &= _check(
        "Clean segment untouched",
        "clean text" in joined,
    )

    # Final SRT should contain translator's wrapped output
    final = Path(result["srt_path"]).read_text(encoding="utf-8")
    ok &= _check(
        "Final SRT contains wrapped translation",
        "VI(" in final,
    )

    print("\n" + "=" * 70)
    print("RESULT:", "ALL GREEN" if ok else "FAILURES FOUND")
    print("=" * 70)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
