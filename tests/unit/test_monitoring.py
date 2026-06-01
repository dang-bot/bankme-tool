"""Unit tests for src/voice/monitoring.py."""
from __future__ import annotations

import json
from pathlib import Path

from src.voice.monitoring import SegmentMetric, SynthesisMonitor


def test_record_appends_segment():
    mon = SynthesisMonitor(video_id=1)
    m = mon.record(
        segment_idx=0,
        engine="piper",
        elapsed_seconds=0.5,
        text="hello world",
        quality_score=0.9,
        emotion="happy",
    )
    assert isinstance(m, SegmentMetric)
    assert mon.metrics[0].engine == "piper"
    assert mon.metrics[0].text_length == len("hello world")
    assert mon.metrics[0].emotion == "happy"


def test_record_error_marks_failure():
    mon = SynthesisMonitor(video_id=2)
    mon.record_error(segment_idx=3, engine="xtts_v2", error="OOM")
    m = mon.metrics[0]
    assert m.error == "OOM"
    assert not m.quality_acceptable
    assert m.quality_score == 0.0


def test_aggregate_computes_counts_and_averages():
    mon = SynthesisMonitor(video_id=10)
    # 2 good piper segments
    mon.record(segment_idx=0, engine="piper", elapsed_seconds=0.5, text="a", quality_score=1.0)
    mon.record(segment_idx=1, engine="piper", elapsed_seconds=0.7, text="bb", quality_score=0.8)
    # 1 edge_tts with low quality
    mon.record(
        segment_idx=2, engine="edge_tts", elapsed_seconds=0.3,
        text="ccc", quality_score=0.4, quality_acceptable=False,
        quality_issues=["low SNR"],
    )
    # 1 cache hit
    mon.record(
        segment_idx=3, engine="piper", elapsed_seconds=0.01,
        text="dddd", quality_score=1.0, cached_hit=True,
    )
    # 1 failed
    mon.record_error(segment_idx=4, engine="xtts_v2", error="boom")

    report = mon.finalize(output_dir=None)
    assert report.total_segments == 5
    assert report.succeeded == 4
    assert report.failed == 1
    assert report.cache_hits == 1
    # low_quality_count counts both the explicit low-quality edge_tts entry AND
    # the errored xtts_v2 entry (record_error marks quality_acceptable=False).
    assert report.low_quality_count == 2
    assert report.engines_used == {"piper": 3, "edge_tts": 1, "xtts_v2": 1}
    # avg quality averages non-zero quality scores (excludes the error which had 0)
    assert 0.7 <= report.avg_quality <= 0.9


def test_finalize_writes_report_json(tmp_path: Path):
    mon = SynthesisMonitor(video_id=42)
    mon.record(segment_idx=0, engine="piper", elapsed_seconds=0.1, text="hi",
               quality_score=0.9)
    mon.finalize(output_dir=tmp_path)

    report_path = tmp_path / "synthesis_report.json"
    assert report_path.exists()
    data = json.loads(report_path.read_text(encoding="utf-8"))
    assert data["video_id"] == 42
    assert data["total_segments"] == 1
    assert data["segments"][0]["engine"] == "piper"


def test_summary_contains_engine_breakdown():
    mon = SynthesisMonitor(video_id=7)
    mon.record(segment_idx=0, engine="piper", elapsed_seconds=0.2, text="a",
               quality_score=0.85)
    mon.record(segment_idx=1, engine="edge_tts", elapsed_seconds=0.3, text="b",
               quality_score=0.7)
    text = mon.summary()
    assert "video=7" in text
    assert "segments=2/2" in text
    assert "piper" in text
    assert "edge_tts" in text


def test_empty_monitor_summary_graceful():
    mon = SynthesisMonitor(video_id=999)
    assert "no segments" in mon.summary()


def test_thread_safety_parallel_records():
    """Records from multiple threads should not lose events."""
    import threading

    mon = SynthesisMonitor(video_id=3)
    N = 200

    def worker(start: int):
        for i in range(start, start + 50):
            mon.record(segment_idx=i, engine="piper", elapsed_seconds=0.01,
                       text="x", quality_score=1.0)

    threads = [threading.Thread(target=worker, args=(k * 50,)) for k in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert len(mon.metrics) == N
