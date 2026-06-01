"""Unit tests for src/translation/deduplicator.py (SRTDeduplicator)."""
from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest
import srt

from src.translation.deduplicator import (
    DedupStats,
    SRTDeduplicator,
    _get_similarity_fn,
)


# ─── Helpers ─────────────────────────────────────────────────────────────────

def _sub(idx: int, start: float, end: float, text: str) -> srt.Subtitle:
    return srt.Subtitle(
        index=idx,
        start=timedelta(seconds=start),
        end=timedelta(seconds=end),
        content=text,
    )


def _dict_seg(start: float, end: float, text: str, **extras) -> dict:
    return {"start": start, "end": end, "text": text, **extras}


# ─── Similarity backend ──────────────────────────────────────────────────────

def test_similarity_fn_returns_1_for_identical():
    sim = _get_similarity_fn()
    assert sim("hello", "hello") == 1.0


def test_similarity_fn_low_for_different():
    sim = _get_similarity_fn()
    assert sim("hello", "world") < 0.5


def test_similarity_fn_mid_for_close():
    sim = _get_similarity_fn()
    # "Vietnam" vs "Vietnaam" — 1 insertion out of ~7 chars
    assert 0.7 < sim("Vietnam", "Vietnaam") < 1.0


# ─── Constructor validation ──────────────────────────────────────────────────

class TestConstructor:
    def test_threshold_out_of_range_raises(self):
        with pytest.raises(ValueError):
            SRTDeduplicator(similarity_threshold=0)
        with pytest.raises(ValueError):
            SRTDeduplicator(similarity_threshold=1.5)
        with pytest.raises(ValueError):
            SRTDeduplicator(similarity_threshold=-0.1)

    def test_window_must_be_positive(self):
        with pytest.raises(ValueError):
            SRTDeduplicator(window_size=0)


# ─── Core: identical and near-identical ──────────────────────────────────────

class TestAdjacentDedup:
    def test_exact_duplicate_merged(self):
        subs = [
            _sub(1, 0, 2, "hello world"),
            _sub(2, 2, 4, "hello world"),
            _sub(3, 4, 6, "different text"),
        ]
        d = SRTDeduplicator(similarity_threshold=0.9)
        out, stats = d.deduplicate_subtitles(subs)
        assert len(out) == 2
        assert stats.merged_groups == 1
        assert stats.segments_removed == 1
        # Start = earliest, end = latest
        assert out[0].start.total_seconds() == 0
        assert out[0].end.total_seconds() == 4

    def test_similar_above_threshold_merged(self):
        subs = [
            _sub(1, 0, 2, "I love Vietnam and its culture"),
            _sub(2, 2, 4, "I love Vietnam and its cultures"),  # plural typo
            _sub(3, 4, 6, "Completely different sentence here"),
        ]
        d = SRTDeduplicator(similarity_threshold=0.9)
        out, _ = d.deduplicate_subtitles(subs)
        assert len(out) == 2

    def test_below_threshold_kept(self):
        subs = [
            _sub(1, 0, 2, "hello world"),
            _sub(2, 2, 4, "goodbye everyone"),
            _sub(3, 4, 6, "hello world"),
        ]
        d = SRTDeduplicator(similarity_threshold=0.9, window_size=1)
        out, _ = d.deduplicate_subtitles(subs)
        assert len(out) == 3

    def test_case_insensitive_by_default(self):
        subs = [
            _sub(1, 0, 2, "Hello World"),
            _sub(2, 2, 4, "HELLO WORLD"),
        ]
        d = SRTDeduplicator(similarity_threshold=0.9)
        out, stats = d.deduplicate_subtitles(subs)
        assert len(out) == 1
        assert stats.merged_groups == 1

    def test_case_sensitive_mode(self):
        subs = [
            _sub(1, 0, 2, "abc def xyz"),
            _sub(2, 2, 4, "ABC DEF XYZ"),
        ]
        d = SRTDeduplicator(similarity_threshold=0.9, case_sensitive=True)
        out, _ = d.deduplicate_subtitles(subs)
        # Case-sensitive compare: "abc..." vs "ABC..." → 0% similarity
        assert len(out) == 2


# ─── Content merge strategies ────────────────────────────────────────────────

class TestContentStrategies:
    def _pair(self):
        return [
            _sub(1, 0, 2, "short"),
            _sub(2, 2, 4, "short text longer version"),
        ]

    def test_longest_keeps_longer_text(self):
        d = SRTDeduplicator(similarity_threshold=0.3, content_strategy="longest")
        out, _ = d.deduplicate_subtitles(self._pair())
        assert len(out) == 1
        assert out[0].content == "short text longer version"

    def test_first_keeps_first(self):
        d = SRTDeduplicator(similarity_threshold=0.3, content_strategy="first")
        out, _ = d.deduplicate_subtitles(self._pair())
        assert out[0].content == "short"

    def test_last_keeps_last(self):
        d = SRTDeduplicator(similarity_threshold=0.3, content_strategy="last")
        out, _ = d.deduplicate_subtitles(self._pair())
        assert out[0].content == "short text longer version"

    def test_concat_unique(self):
        subs = [
            _sub(1, 0, 2, "hello"),
            _sub(2, 2, 4, "hello!"),   # similar but not exact
        ]
        d = SRTDeduplicator(
            similarity_threshold=0.8, content_strategy="concat_unique"
        )
        out, _ = d.deduplicate_subtitles(subs)
        assert out[0].content == "hello / hello!"

    def test_concat_unique_skips_exact_dup(self):
        subs = [
            _sub(1, 0, 2, "hi"),
            _sub(2, 2, 4, "hi"),
        ]
        d = SRTDeduplicator(
            similarity_threshold=0.8, content_strategy="concat_unique"
        )
        out, _ = d.deduplicate_subtitles(subs)
        assert out[0].content == "hi"


# ─── Timing preservation ─────────────────────────────────────────────────────

class TestTiming:
    def test_preserves_timing_span(self):
        subs = [
            _sub(1, 5.0, 7.0, "foo"),
            _sub(2, 7.5, 9.5, "foo"),
            _sub(3, 10.0, 12.0, "foo"),
        ]
        d = SRTDeduplicator(similarity_threshold=0.9, max_gap_seconds=5.0)
        out, _ = d.deduplicate_subtitles(subs)
        assert len(out) == 1
        assert out[0].start.total_seconds() == 5.0
        assert out[0].end.total_seconds() == 12.0

    def test_max_gap_prevents_merge(self):
        subs = [
            _sub(1, 0, 2, "repeated text"),
            _sub(2, 30, 32, "repeated text"),    # 28s gap
        ]
        d = SRTDeduplicator(similarity_threshold=0.9, max_gap_seconds=5.0)
        out, _ = d.deduplicate_subtitles(subs)
        assert len(out) == 2

    def test_max_merged_duration_prevents_merge(self):
        subs = [
            _sub(1, 0, 40, "very long first"),
            _sub(2, 40, 41, "very long first"),
        ]
        # Merged span = 41s > default max_merged_duration=30s → skip
        d = SRTDeduplicator(similarity_threshold=0.8)
        out, _ = d.deduplicate_subtitles(subs)
        assert len(out) == 2

    def test_reindexing(self):
        subs = [
            _sub(1, 0, 2, "a"),
            _sub(2, 2, 4, "a"),
            _sub(3, 4, 6, "b"),
            _sub(4, 6, 8, "c"),
        ]
        d = SRTDeduplicator(similarity_threshold=0.9)
        out, _ = d.deduplicate_subtitles(subs)
        # Indices must be 1, 2, 3 (reindexed after merge)
        assert [s.index for s in out] == [1, 2, 3]


# ─── Window (non-adjacent) ───────────────────────────────────────────────────

class TestWindow:
    def test_window_1_does_not_catch_alternating(self):
        subs = [
            _sub(1, 0, 2, "hello world"),
            _sub(2, 2, 4, "goodbye everyone"),
            _sub(3, 4, 6, "hello world"),
        ]
        d = SRTDeduplicator(similarity_threshold=0.9, window_size=1)
        out, _ = d.deduplicate_subtitles(subs)
        assert len(out) == 3

    def test_window_3_catches_alternating(self):
        subs = [
            _sub(1, 0, 2, "hello world"),
            _sub(2, 2, 4, "goodbye everyone"),
            _sub(3, 4, 6, "hello world"),
        ]
        d = SRTDeduplicator(
            similarity_threshold=0.9, window_size=3, max_gap_seconds=10.0,
        )
        out, _ = d.deduplicate_subtitles(subs)
        # seg3 merges back into seg1 (widening the cluster)
        assert len(out) == 2

    def test_window_beyond_gap_skipped(self):
        subs = [
            _sub(1, 0, 2, "foo"),
            _sub(2, 2, 4, "bar"),
            _sub(3, 30, 32, "foo"),     # too far from seg1
        ]
        d = SRTDeduplicator(
            similarity_threshold=0.9, window_size=3, max_gap_seconds=3.0,
        )
        out, _ = d.deduplicate_subtitles(subs)
        assert len(out) == 3


# ─── Dict interface (used by stt.py) ─────────────────────────────────────────

class TestDictInterface:
    def test_preserves_extra_fields_of_winner(self):
        items = [
            _dict_seg(0, 2, "hello", avg_logprob=-0.3, no_speech_prob=0.05),
            _dict_seg(2, 4, "hello friend", avg_logprob=-0.2, no_speech_prob=0.01),
        ]
        d = SRTDeduplicator(similarity_threshold=0.5, content_strategy="longest")
        out, _ = d.deduplicate_dicts(items)
        assert len(out) == 1
        # "longest" → 2nd seg wins; its avg_logprob is preserved.
        assert out[0]["text"] == "hello friend"
        assert out[0]["avg_logprob"] == -0.2
        assert out[0]["start"] == 0
        assert out[0]["end"] == 4

    def test_content_strategy_first_keeps_first_meta(self):
        items = [
            _dict_seg(0, 2, "hello world everyone", avg_logprob=-0.3),
            _dict_seg(2, 4, "hello world", avg_logprob=-0.1),
        ]
        d = SRTDeduplicator(similarity_threshold=0.6, content_strategy="first")
        out, _ = d.deduplicate_dicts(items)
        assert out[0]["avg_logprob"] == -0.3

    def test_empty_input(self):
        d = SRTDeduplicator()
        out, stats = d.deduplicate_dicts([])
        assert out == []
        assert stats.input_count == 0
        assert stats.output_count == 0


# ─── File I/O ────────────────────────────────────────────────────────────────

class TestFileIO:
    def test_deduplicate_file(self, tmp_path: Path):
        src = tmp_path / "in.srt"
        src.write_text(
            srt.compose([
                _sub(1, 0, 2, "hello"),
                _sub(2, 2, 4, "hello"),
                _sub(3, 4, 6, "goodbye"),
            ]),
            encoding="utf-8",
        )
        dst = tmp_path / "out.srt"
        d = SRTDeduplicator(similarity_threshold=0.9)
        stats = d.deduplicate_file(src, dst)

        assert stats.input_count == 3
        assert stats.output_count == 2
        assert stats.merged_groups == 1

        out_subs = list(srt.parse(dst.read_text(encoding="utf-8")))
        assert len(out_subs) == 2

    def test_missing_file_raises(self):
        with pytest.raises(FileNotFoundError):
            SRTDeduplicator().deduplicate_file("nonexistent.srt")

    def test_in_place_overwrite(self, tmp_path: Path):
        p = tmp_path / "s.srt"
        p.write_text(
            srt.compose([
                _sub(1, 0, 2, "hi"),
                _sub(2, 2, 4, "hi"),
            ]),
            encoding="utf-8",
        )
        stats = SRTDeduplicator(similarity_threshold=0.9).deduplicate_file(p)
        assert stats.output_count == 1
        out = list(srt.parse(p.read_text(encoding="utf-8")))
        assert len(out) == 1


# ─── Stats ───────────────────────────────────────────────────────────────────

def test_dedup_stats_to_dict_shape():
    s = DedupStats(
        input_count=10, output_count=7,
        merged_groups=3, segments_removed=3,
        pairs_compared=9, duration_ms=1.23,
    )
    d = s.to_dict()
    assert d["input_count"] == 10
    assert d["output_count"] == 7
    assert d["merged_groups"] == 3
    assert d["segments_removed"] == 3
    assert d["reduction_pct"] == 30.0
    assert d["duration_ms"] == 1.23


def test_dedup_stats_zero_input_no_divide_error():
    s = DedupStats(input_count=0, output_count=0)
    assert s.to_dict()["reduction_pct"] == 0.0


# ─── Edge cases ──────────────────────────────────────────────────────────────

class TestEdgeCases:
    def test_empty_text_segments_merge_into_one(self):
        """Two empty segments collapse (a == b), which is desired noise behavior."""
        subs = [
            _sub(1, 0, 2, ""),
            _sub(2, 2, 4, ""),
            _sub(3, 4, 6, "real text"),
        ]
        d = SRTDeduplicator(similarity_threshold=0.9)
        out, _ = d.deduplicate_subtitles(subs)
        assert len(out) == 2
        assert out[1].content == "real text"

    def test_whitespace_stripped(self):
        subs = [
            _sub(1, 0, 2, "  hello  "),
            _sub(2, 2, 4, "hello"),
        ]
        d = SRTDeduplicator(similarity_threshold=0.9)
        out, _ = d.deduplicate_subtitles(subs)
        assert len(out) == 1

    def test_single_segment(self):
        subs = [_sub(1, 0, 2, "only")]
        d = SRTDeduplicator()
        out, stats = d.deduplicate_subtitles(subs)
        assert len(out) == 1
        assert stats.merged_groups == 0

    def test_triple_identical_merges_into_one(self):
        subs = [
            _sub(1, 0, 2, "x"),
            _sub(2, 2, 4, "x"),
            _sub(3, 4, 6, "x"),
        ]
        d = SRTDeduplicator(similarity_threshold=0.9)
        out, stats = d.deduplicate_subtitles(subs)
        assert len(out) == 1
        assert out[0].start.total_seconds() == 0
        assert out[0].end.total_seconds() == 6
        assert stats.segments_removed == 2
        # Still just 1 merged group (the first merge created it)
        assert stats.merged_groups == 1
