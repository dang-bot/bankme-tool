"""
Synthesis Monitor (Phase 4)
Thu thập metric từng segment synthesize để phục vụ:
  - Logging có cấu trúc (engine / elapsed / quality / emotion / fallback)
  - Báo cáo JSON per video (dùng để debug hậu kỳ / so sánh engine)
  - Summary text ngắn in ra cuối pipeline

Design:
  - Stateful object (mỗi video 1 instance) để không chia sẻ data giữa videos.
  - Thread-safe append để không crash khi worker celery chạy song song.
  - Không import heavy deps (numpy, torch...) — chỉ stdlib + loguru.

Sử dụng:
    mon = SynthesisMonitor(video_id=123)
    mon.record(segment_idx=0, engine="xtts_v2", elapsed=1.2, quality=0.9, ...)
    mon.finalize(output_dir=Path("data/processed/123"))
    print(mon.summary())
"""
from __future__ import annotations

import json
import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional

from loguru import logger


# ─── Data Classes ────────────────────────────────────────────────────────────

@dataclass
class SegmentMetric:
    """Metric thô của 1 segment."""
    segment_idx: int
    engine: str
    elapsed_seconds: float
    text_length: int
    quality_score: float = 0.0
    quality_acceptable: bool = True
    quality_issues: list[str] = field(default_factory=list)
    emotion: str = "neutral"
    speed: float = 1.0
    cached_hit: bool = False
    fallback_chain: list[str] = field(default_factory=list)  # engines tried in order
    error: Optional[str] = None


@dataclass
class SynthesisReport:
    """Báo cáo tổng của 1 video."""
    video_id: int
    started_at: float
    finished_at: float = 0.0
    total_segments: int = 0
    succeeded: int = 0
    failed: int = 0
    total_elapsed_seconds: float = 0.0
    engines_used: dict[str, int] = field(default_factory=dict)
    cache_hits: int = 0
    avg_quality: float = 0.0
    avg_elapsed_seconds: float = 0.0
    low_quality_count: int = 0
    segments: list[SegmentMetric] = field(default_factory=list)


# ─── Monitor ─────────────────────────────────────────────────────────────────

class SynthesisMonitor:
    """
    Track metrics for synthesis operations per video.

    - `record()` thread-safe, append into metrics list.
    - `finalize()` compute aggregate + write JSON report.
    - `summary()` trả về string gọn để log ra cuối pipeline.
    """

    def __init__(self, video_id: int):
        self._video_id = int(video_id)
        self._started_at = time.time()
        self._metrics: list[SegmentMetric] = []
        self._lock = threading.Lock()
        self._report: Optional[SynthesisReport] = None

    # ─── Recording ───────────────────────────────────────────────────────────

    def record(
        self,
        segment_idx: int,
        engine: str,
        elapsed_seconds: float,
        text: str = "",
        quality_score: float = 1.0,
        quality_acceptable: bool = True,
        quality_issues: Optional[list[str]] = None,
        emotion: str = "neutral",
        speed: float = 1.0,
        cached_hit: bool = False,
        fallback_chain: Optional[list[str]] = None,
        error: Optional[str] = None,
    ) -> SegmentMetric:
        """Record a synthesis attempt (success or failure)."""
        m = SegmentMetric(
            segment_idx=segment_idx,
            engine=engine,
            elapsed_seconds=round(float(elapsed_seconds), 4),
            text_length=len(text or ""),
            quality_score=round(float(quality_score), 3),
            quality_acceptable=bool(quality_acceptable),
            quality_issues=list(quality_issues or []),
            emotion=emotion or "neutral",
            speed=round(float(speed), 3),
            cached_hit=bool(cached_hit),
            fallback_chain=list(fallback_chain or []),
            error=error,
        )
        with self._lock:
            self._metrics.append(m)
        return m

    def record_error(
        self, segment_idx: int, engine: str, error: str, elapsed_seconds: float = 0.0
    ) -> SegmentMetric:
        """Convenience: record a failure."""
        return self.record(
            segment_idx=segment_idx,
            engine=engine,
            elapsed_seconds=elapsed_seconds,
            quality_score=0.0,
            quality_acceptable=False,
            quality_issues=[error[:120]],
            error=error,
        )

    # ─── Aggregation ─────────────────────────────────────────────────────────

    def _aggregate(self) -> SynthesisReport:
        """Compute aggregate report from collected metrics."""
        with self._lock:
            metrics = list(self._metrics)

        r = SynthesisReport(
            video_id=self._video_id,
            started_at=self._started_at,
            finished_at=time.time(),
            total_segments=len(metrics),
            segments=metrics,
        )

        if not metrics:
            return r

        quality_sum = 0.0
        quality_count = 0
        for m in metrics:
            if m.error:
                r.failed += 1
            else:
                r.succeeded += 1
            r.total_elapsed_seconds += m.elapsed_seconds
            r.engines_used[m.engine] = r.engines_used.get(m.engine, 0) + 1
            if m.cached_hit:
                r.cache_hits += 1
            if not m.quality_acceptable:
                r.low_quality_count += 1
            if m.quality_score > 0:
                quality_sum += m.quality_score
                quality_count += 1

        r.avg_quality = round(quality_sum / quality_count, 3) if quality_count else 0.0
        r.avg_elapsed_seconds = round(
            r.total_elapsed_seconds / len(metrics), 4
        )
        r.total_elapsed_seconds = round(r.total_elapsed_seconds, 3)
        return r

    # ─── Finalize / Export ───────────────────────────────────────────────────

    def finalize(self, output_dir: Optional[Path] = None) -> SynthesisReport:
        """Compute aggregate + persist report JSON."""
        report = self._aggregate()
        self._report = report

        if output_dir is not None:
            try:
                output_dir = Path(output_dir)
                output_dir.mkdir(parents=True, exist_ok=True)
                report_path = output_dir / "synthesis_report.json"
                payload = asdict(report)
                # Convert nested dataclasses already handled by asdict
                report_path.write_text(
                    json.dumps(payload, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
                logger.info(f"[monitor] Report written → {report_path}")
            except Exception as e:  # noqa: BLE001
                logger.warning(f"[monitor] Failed to write report: {e}")

        return report

    # ─── Summary / Introspection ─────────────────────────────────────────────

    @property
    def report(self) -> Optional[SynthesisReport]:
        return self._report

    @property
    def metrics(self) -> list[SegmentMetric]:
        with self._lock:
            return list(self._metrics)

    def summary(self) -> str:
        """Short single-line style summary (multi-line) for end-of-pipeline log."""
        r = self._report or self._aggregate()
        if r.total_segments == 0:
            return f"[monitor] video={self._video_id} (no segments)"

        engines_str = ", ".join(
            f"{name}={cnt}" for name, cnt in sorted(
                r.engines_used.items(), key=lambda kv: -kv[1]
            )
        )
        wall_clock = round(r.finished_at - r.started_at, 2) if r.finished_at else 0.0

        return (
            f"[monitor] video={r.video_id} | "
            f"segments={r.succeeded}/{r.total_segments} | "
            f"failed={r.failed} | "
            f"cache_hits={r.cache_hits} | "
            f"low_quality={r.low_quality_count} | "
            f"avg_quality={r.avg_quality:.2f} | "
            f"avg_elapsed={r.avg_elapsed_seconds:.2f}s | "
            f"wall={wall_clock}s | "
            f"engines={{{engines_str}}}"
        )
