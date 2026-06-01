"""
SRT Deduplicator (Phase 5, Task 4)

Gộp các subtitle segment có nội dung gần trùng. Whisper trên audio ồn
thường sinh segment lặp (ảo tưởng nhắc đi nhắc lại 1 câu), khi dịch LLM
→ trùng transcript, trùng voice. Deduplicator nhận diện và merge:

  - **Adjacent**: 2 segment kế tiếp có Levenshtein similarity ≥ threshold.
    Mặc định. Phù hợp cho artifact Whisper hallucination.

  - **Window**: nhìn `window_size` segment lân cận thay vì chỉ 1. Phát
    hiện lặp xen kẽ (1 2 1 2 1 kiểu). Off mặc định (tốn time O(n*w)).

Khi merge:
  - Start = earliest start của cluster
  - End = latest end của cluster
  - Text = segment dài nhất (thông tin nhiều nhất) — cấu hình khác qua
    `content_strategy`: `longest` / `first` / `last` / `concat_unique`.
  - Chỉ merge các segment thỏa thêm 2 condition phụ:
      * Gap thời gian ≤ `max_gap_seconds` (tránh merge 2 câu cách nhau 30s
        trùng text nhưng là 2 câu khác nhau).
      * Tổng thời gian sau merge ≤ `max_merged_duration_seconds` (tránh
        tạo subtitle quá dài không đọc kịp).

Backend Levenshtein: rapidfuzz → python-Levenshtein → stdlib difflib.

Công cụ sử dụng được cả ở tầng STT (sau Whisper) lẫn tầng dịch (sau LLM,
trước TTS).

Usage:

    from src.translation.deduplicator import SRTDeduplicator

    d = SRTDeduplicator(similarity_threshold=0.9)

    # 1. From file → file
    stats = d.deduplicate_file("in.srt", "out.srt")
    # 2. In-memory from srt.Subtitle list
    new_subs, stats = d.deduplicate_subtitles(subs)
    # 3. From plain dict list (stt.py style)
    merged, stats = d.deduplicate_dicts(
        [{"start": 0, "end": 2, "text": "hi"}, ...]
    )
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path
from typing import Callable, Iterable, Literal, Optional

import srt
from loguru import logger


# ─── Similarity backend selection ────────────────────────────────────────────

def _get_similarity_fn() -> Callable[[str, str], float]:
    """
    Returns a callable (a, b) -> similarity in [0, 1].

    Try rapidfuzz (fastest), then python-Levenshtein, then stdlib difflib.
    """
    try:
        from rapidfuzz import fuzz
        return lambda a, b: fuzz.ratio(a, b) / 100.0
    except ImportError:
        pass
    try:
        from Levenshtein import ratio as _lev_ratio
        return _lev_ratio
    except ImportError:
        pass
    from difflib import SequenceMatcher
    return lambda a, b: SequenceMatcher(None, a, b).ratio()


# ─── Data ────────────────────────────────────────────────────────────────────

ContentStrategy = Literal["longest", "first", "last", "concat_unique"]


@dataclass
class DedupStats:
    """Statistics from a deduplication run."""
    input_count: int = 0
    output_count: int = 0
    merged_groups: int = 0             # số cluster được merge (có ≥2 segment)
    segments_removed: int = 0          # input_count - output_count
    pairs_compared: int = 0
    duration_ms: float = 0.0

    def to_dict(self) -> dict:
        return {
            "input_count": self.input_count,
            "output_count": self.output_count,
            "merged_groups": self.merged_groups,
            "segments_removed": self.segments_removed,
            "pairs_compared": self.pairs_compared,
            "reduction_pct": round(
                100.0 * self.segments_removed / self.input_count, 2
            ) if self.input_count else 0.0,
            "duration_ms": round(self.duration_ms, 2),
        }


@dataclass
class _Segment:
    """Internal normalized segment."""
    start: float
    end: float
    text: str
    original_index: int = 0            # for stable ordering

    @property
    def duration(self) -> float:
        return max(0.0, self.end - self.start)


# ─── Core ────────────────────────────────────────────────────────────────────

class SRTDeduplicator:
    """
    Merge near-duplicate subtitle segments.

    Args:
        similarity_threshold: similarity ≥ this → coi là trùng (0..1).
        max_gap_seconds: khoảng cách giữa end seg A và start seg B
            tối đa để merge. Negative = segments overlap, 0 = touching.
            Mặc định 3.0s để tolerate slight spacing.
        max_merged_duration_seconds: cluster sau merge không dài hơn ngưỡng
            (mặc định 30s). Safety guard.
        window_size: số segment phía trước cần so sánh. 1 = chỉ adjacent.
            Tăng lên để bắt lặp xen kẽ, nhưng tốn O(n*window).
        content_strategy: cách merge content khi cluster ≥ 2 segment.
        case_sensitive: compare lower-cased by default (False).
    """

    def __init__(
        self,
        similarity_threshold: float = 0.90,
        max_gap_seconds: float = 3.0,
        max_merged_duration_seconds: float = 30.0,
        window_size: int = 1,
        content_strategy: ContentStrategy = "longest",
        case_sensitive: bool = False,
    ):
        if not 0.0 < similarity_threshold <= 1.0:
            raise ValueError(
                f"similarity_threshold must be in (0, 1], got {similarity_threshold}"
            )
        if window_size < 1:
            raise ValueError(f"window_size must be >= 1, got {window_size}")

        self._threshold = similarity_threshold
        self._max_gap = max_gap_seconds
        self._max_merged = max_merged_duration_seconds
        self._window = window_size
        self._strategy = content_strategy
        self._case_sensitive = case_sensitive
        self._similarity = _get_similarity_fn()

    # ─── Public API ──────────────────────────────────────────────────────────

    def deduplicate_file(
        self, input_path: str | Path, output_path: Optional[str | Path] = None
    ) -> DedupStats:
        """
        Read `input_path` (SRT), dedup, and write to `output_path`.
        If `output_path` is None, overwrite `input_path`.
        """
        input_path = Path(input_path)
        if output_path is None:
            output_path = input_path
        output_path = Path(output_path)

        if not input_path.exists():
            raise FileNotFoundError(f"SRT not found: {input_path}")

        raw = input_path.read_text(encoding="utf-8")
        subs = list(srt.parse(raw))
        new_subs, stats = self.deduplicate_subtitles(subs)

        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(srt.compose(new_subs), encoding="utf-8")
        return stats

    def deduplicate_subtitles(
        self, subtitles: list[srt.Subtitle]
    ) -> tuple[list[srt.Subtitle], DedupStats]:
        """Core entry: list of srt.Subtitle → deduplicated list."""
        segments = [
            _Segment(
                start=sub.start.total_seconds(),
                end=sub.end.total_seconds(),
                text=sub.content.strip(),
                original_index=i,
            )
            for i, sub in enumerate(subtitles)
        ]
        merged_segments, stats = self._dedup_segments(segments)

        # Rebuild as srt.Subtitle list with reindexed indices.
        out_subs = [
            srt.Subtitle(
                index=i + 1,
                start=timedelta(seconds=s.start),
                end=timedelta(seconds=s.end),
                content=s.text,
            )
            for i, s in enumerate(merged_segments)
        ]
        return out_subs, stats

    def deduplicate_dicts(
        self, segments: Iterable[dict],
    ) -> tuple[list[dict], DedupStats]:
        """
        Dedup a list of {"start", "end", "text", ...extras} dicts.
        Extra keys from the kept segment of each cluster are preserved.
        """
        items = list(segments)
        internal = [
            _Segment(
                start=float(it.get("start", 0.0)),
                end=float(it.get("end", 0.0)),
                text=str(it.get("text", "")).strip(),
                original_index=i,
            )
            for i, it in enumerate(items)
        ]
        merged_internal, stats = self._dedup_segments(internal)

        # For each merged segment, find the original dict whose text matches
        # (to preserve extra metadata of the "kept" seg).
        out: list[dict] = []
        for seg in merged_internal:
            # original_index was kept from the "winning" seg of the cluster
            src = items[seg.original_index].copy() \
                if seg.original_index < len(items) else {}
            src["start"] = seg.start
            src["end"] = seg.end
            src["text"] = seg.text
            out.append(src)
        return out, stats

    # ─── Core algorithm ──────────────────────────────────────────────────────

    def _dedup_segments(
        self, segments: list[_Segment]
    ) -> tuple[list[_Segment], DedupStats]:
        """Pure algorithm: list of _Segment → deduplicated list + stats."""
        import time as _time
        t0 = _time.perf_counter()

        stats = DedupStats(input_count=len(segments))
        if not segments:
            stats.duration_ms = (_time.perf_counter() - t0) * 1000.0
            return [], stats

        # Sliding window + greedy merge. When segment i is found similar to a
        # preceding segment j (within window), we merge i into j's cluster.
        # Because segments are ordered by start time, this is effective for
        # both adjacent and near-adjacent repeats.
        result: list[_Segment] = []
        result_is_merged: list[bool] = []
        pairs_compared = 0
        merged_group_count = 0

        for seg in segments:
            merged_into: Optional[int] = None

            # Try to merge `seg` into one of the last `window_size` results
            back_limit = max(0, len(result) - self._window)
            for j in range(len(result) - 1, back_limit - 1, -1):
                prev = result[j]
                pairs_compared += 1

                if not self._can_merge_timing(prev, seg):
                    # If window=1, no point looking further back; break.
                    if self._window == 1:
                        break
                    continue

                if self._is_similar(prev.text, seg.text):
                    merged = self._merge_pair(prev, seg)
                    # Respect max_merged_duration
                    if merged.duration > self._max_merged:
                        # Skip — too long to merge safely
                        continue
                    result[j] = merged
                    if not result_is_merged[j]:
                        merged_group_count += 1
                        result_is_merged[j] = True
                    merged_into = j
                    break

            if merged_into is None:
                result.append(seg)
                result_is_merged.append(False)

        stats.output_count = len(result)
        stats.merged_groups = merged_group_count
        stats.segments_removed = stats.input_count - stats.output_count
        stats.pairs_compared = pairs_compared
        stats.duration_ms = (_time.perf_counter() - t0) * 1000.0
        return result, stats

    # ─── Predicates ──────────────────────────────────────────────────────────

    def _is_similar(self, a: str, b: str) -> bool:
        """Compare text similarity. Empty ↔ non-empty = not similar."""
        if not a or not b:
            return a == b
        if self._case_sensitive:
            return self._similarity(a, b) >= self._threshold
        return self._similarity(a.lower(), b.lower()) >= self._threshold

    def _can_merge_timing(self, prev: _Segment, cur: _Segment) -> bool:
        """Check gap between segments and resulting duration bound."""
        gap = cur.start - prev.end
        if gap > self._max_gap:
            return False
        merged_start = min(prev.start, cur.start)
        merged_end = max(prev.end, cur.end)
        if (merged_end - merged_start) > self._max_merged:
            return False
        return True

    # ─── Merge strategies ────────────────────────────────────────────────────

    def _merge_pair(self, a: _Segment, b: _Segment) -> _Segment:
        """Merge 2 segments honoring content_strategy."""
        merged_start = min(a.start, b.start)
        merged_end = max(a.end, b.end)
        merged_text, winner_idx = self._merge_content(a, b)
        return _Segment(
            start=merged_start, end=merged_end,
            text=merged_text, original_index=winner_idx,
        )

    def _merge_content(self, a: _Segment, b: _Segment) -> tuple[str, int]:
        """Return (merged_text, winning_original_index)."""
        if self._strategy == "first":
            return a.text, a.original_index
        if self._strategy == "last":
            return b.text, b.original_index
        if self._strategy == "concat_unique":
            # Join with " / " avoiding exact string duplicates.
            parts: list[str] = []
            for text in (a.text, b.text):
                text = text.strip()
                if text and text not in parts:
                    parts.append(text)
            merged = " / ".join(parts) if parts else a.text
            # Winner = first (arbitrary, but stable).
            return merged, a.original_index
        # Default = "longest"
        if len(b.text) > len(a.text):
            return b.text, b.original_index
        return a.text, a.original_index


# ─── Module-level singleton ──────────────────────────────────────────────────

srt_deduplicator = SRTDeduplicator()
