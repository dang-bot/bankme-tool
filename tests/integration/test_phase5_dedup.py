"""
Phase 5 Task 4 — SRTDeduplicator ↔ SRTTranslator integration smoke test.

Không gọi LLM; patch `_translate_batch` để echo input có một vài segment
trùng lặp. Verify:
  - Post-translation dedup phát hiện và merge lặp LLM
  - Return dict có key `"dedup"` với stats
  - Final SRT có ít segment hơn input
  - Timing span được preserve (earliest start, latest end)

Chạy: venv\\Scripts\\python.exe tests\\integration\\test_phase5_dedup.py
"""
from __future__ import annotations

import shutil
import sys
from datetime import timedelta
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_ROOT))

# On Windows console (cp1258/cp1252), default stdout can't encode Unicode
# output like Vietnamese tone marks. Reconfigure stdout/stderr to UTF-8.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except Exception:
        pass

import srt  # noqa: E402

from src.translation.deduplicator import SRTDeduplicator  # noqa: E402
from src.translation.srt_translator import SRTTranslator  # noqa: E402


def _check(label: str, cond: bool, detail: str = "") -> bool:
    mark = "OK  " if cond else "FAIL"
    suffix = f" - {detail}" if detail else ""
    print(f"[{mark}] {label}{suffix}")
    return cond


def _standalone_test() -> bool:
    """Section 1: SRTDeduplicator on a representative SRT file."""
    print("\n--- Section 1: Standalone SRT dedup ---")

    subs = [
        srt.Subtitle(1, timedelta(seconds=0.0), timedelta(seconds=2.0),
                     "Xin chào các bạn"),
        srt.Subtitle(2, timedelta(seconds=2.0), timedelta(seconds=4.0),
                     "Xin chào các bạn"),                       # exact dup
        srt.Subtitle(3, timedelta(seconds=4.0), timedelta(seconds=6.0),
                     "Xin chào các bạn!"),                      # near-dup
        srt.Subtitle(4, timedelta(seconds=6.0), timedelta(seconds=8.0),
                     "Hôm nay chúng ta nói về AI"),             # different
        srt.Subtitle(5, timedelta(seconds=8.0), timedelta(seconds=10.0),
                     "Cảm ơn các bạn đã xem video"),            # different
    ]

    d = SRTDeduplicator(similarity_threshold=0.9)
    out, stats = d.deduplicate_subtitles(subs)
    print(f"    input={stats.input_count} output={stats.output_count} "
          f"merged_groups={stats.merged_groups} reduction="
          f"{stats.to_dict()['reduction_pct']}%")

    ok = True
    ok &= _check("Input count = 5", stats.input_count == 5)
    ok &= _check("Output count = 3", stats.output_count == 3)
    ok &= _check("Merged groups = 1", stats.merged_groups == 1)
    ok &= _check("Segments removed = 2", stats.segments_removed == 2)
    ok &= _check(
        "Merged cluster span preserved",
        out[0].start.total_seconds() == 0.0
        and out[0].end.total_seconds() == 6.0,
        f"start={out[0].start.total_seconds()} end={out[0].end.total_seconds()}",
    )
    ok &= _check(
        "Unrelated segments kept",
        "AI" in out[1].content and "Cảm ơn" in out[2].content,
    )
    return ok


def _translator_integration() -> bool:
    """Section 2: dedup runs at the end of SRTTranslator.translate_srt()."""
    print("\n--- Section 2: Post-translation dedup via SRTTranslator ---")

    work_dir = _ROOT / "logs" / "phase5_dedup"
    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True)

    # 5 Whisper-style segments; segments 1 and 2 are duplicates; segment 4
    # overlaps with segment 3 in wording (LLM will produce near-dup).
    subs = [
        srt.Subtitle(1, timedelta(seconds=0), timedelta(seconds=2),
                     "hello everyone"),
        srt.Subtitle(2, timedelta(seconds=2), timedelta(seconds=4),
                     "hello everyone"),            # exact dup
        srt.Subtitle(3, timedelta(seconds=4), timedelta(seconds=6),
                     "today we talk about AI"),
        srt.Subtitle(4, timedelta(seconds=6), timedelta(seconds=8),
                     "today we talk about AI."),   # LLM added period
        srt.Subtitle(5, timedelta(seconds=8), timedelta(seconds=10),
                     "thanks for watching"),
    ]
    srt_path = work_dir / "in.srt"
    srt_path.write_text(srt.compose(subs), encoding="utf-8")

    translator = SRTTranslator()
    translator.processed_dir = work_dir / "out"

    # Translator echoes text to "VI(<same>)" — duplicates stay duplicate.
    def _fake_translate(texts, target_lang="vi"):
        return [f"VI({t})" for t in texts]

    translator._translate_batch = _fake_translate  # type: ignore[assignment]

    result = translator.translate_srt(
        str(srt_path), video_id=90404, target_lang="vi",
    )

    ok = True
    ok &= _check(
        "dedup stats in return",
        "dedup" in result,
        f"keys={list(result.keys())}",
    )

    # With the full pipeline (pre-dedup + post-dedup), the combined effect
    # should reduce 5 input segments. Pre-dedup catches exact dups (1+2)
    # and near-dups (3+4). Post-dedup may catch additional LLM-produced dups.
    stages = result.get("pipeline_stages") or {}
    pre_ds = stages.get("pre_dedup") or {}
    post_ds = stages.get("post_dedup") or {}
    total_removed = pre_ds.get("segments_removed", 0) + post_ds.get("segments_removed", 0)

    print(f"    pre_dedup: {pre_ds}")
    print(f"    post_dedup: {post_ds}")
    print(f"    total_removed: {total_removed}")

    ok &= _check(
        "Combined dedup removed >= 2 segments (pre + post)",
        total_removed >= 2,
        f"total_removed={total_removed}",
    )
    ok &= _check(
        "total_subtitles < input (5)",
        result["total_subtitles"] < 5,
        f"total_subtitles={result['total_subtitles']}",
    )

    # Reread final SRT to make sure it's well-formed
    final = list(srt.parse(Path(result["srt_path"]).read_text(encoding="utf-8")))
    ok &= _check(
        "Final SRT segments count matches total_subtitles",
        len(final) == result["total_subtitles"],
        f"file has {len(final)}, result says {result['total_subtitles']}",
    )
    ok &= _check(
        "Timing preserved on first cluster (start=0)",
        final[0].start.total_seconds() == 0.0,
        f"start={final[0].start.total_seconds()}",
    )
    ok &= _check(
        "Final has 3 segments (1+2 merged, 3+4 merged, 5 standalone)",
        len(final) == 3,
        f"got {len(final)}",
    )

    return ok


def main() -> int:
    print("=" * 70)
    print("  PHASE 5 Task 4 — SRTDeduplicator integration")
    print("=" * 70)

    ok = True
    ok &= _standalone_test()
    ok &= _translator_integration()

    print("\n" + "=" * 70)
    print("RESULT:", "ALL GREEN" if ok else "FAILURES FOUND")
    print("=" * 70)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
