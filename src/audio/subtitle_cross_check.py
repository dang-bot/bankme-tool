"""
Subtitle Cross-Checker (Phase 5, Task 2)

Mục tiêu: Khi audio kém chất lượng (nhạc nền to, nhiều giọng, noise), Whisper
sinh transcript sai → dùng OCR trên hardsub images (VideoSubFinder extract)
để fix.

Algorithm:
  1. Chạy Whisper → list segment với `confidence` (avg_logprob) + timestamps.
  2. Chạy VideoSubFinder → RGBImages/*.jpeg với timing trong filename.
  3. Chạy OCR trên mỗi RGBImage → OCRResult(text, confidence).
  4. Match mỗi OCR timing với segment Whisper bằng time-overlap.
  5. Override Whisper text bằng OCR text nếu:
     - Whisper confidence < threshold (mặc định -0.7 trong log-prob scale),
     - AND OCR confidence >= threshold (mặc định 0.6),
     - AND OCR text "hợp lệ" (không rỗng, không toàn symbol).
  6. Xuất SRT mới với field `source` ghi Whisper / OCR / merged cho debug.

Không cần Whisper rerun — chỉ cần sidecar JSON có confidence. Nếu sidecar
thiếu, fallback treat tất cả Whisper confidence = 0 (override hoàn toàn khi
OCR khả dụng).

Config qua `CrossCheckConfig` hoặc defaults cho vlog tiếng Việt.

Usage:
    checker = SubtitleCrossChecker()
    out = checker.run(
        whisper_srt="original.srt",
        whisper_meta_json="original_meta.json",  # optional
        vsf_output_dir=Path("data/processed/123/videosubfinder_out"),
        output_srt="crosschecked.srt",
        language="vi",
    )
    print(out.stats)   # counts replaced / kept / merged
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path
from typing import Optional

import srt
from loguru import logger

from src.audio.ocr import OCRAdapter, OCRResult, get_ocr_adapter
from src.audio.subtitle_detector import SubtitleTiming, parse_timing_filename


# ─── Config ──────────────────────────────────────────────────────────────────

@dataclass
class CrossCheckConfig:
    """Thresholds + knobs cho cross-check."""

    # Whisper avg_logprob thấp hơn ngưỡng này coi là "kém tin cậy".
    # Faster-whisper dùng avg_logprob (log-prob trung bình, âm), [-1.5, 0].
    # Với -0.7 ≈ 50% probability → segment khó nghe.
    whisper_logprob_threshold: float = -0.7

    # OCR confidence tối thiểu để override (0..1).
    ocr_confidence_threshold: float = 0.60

    # Nếu OCR text quá ngắn so với Whisper text, chưa chắc OCR đúng —
    # có thể chỉ bắt được 1 line. Giữ Whisper.
    min_ocr_length_ratio: float = 0.3   # OCR phải ≥ 30% độ dài Whisper

    # Time overlap tối thiểu (IoU-like) để match OCR với Whisper segment.
    min_time_overlap_seconds: float = 0.3

    # Nếu 1 OCR trùm nhiều Whisper segment → split hay giữ Whisper?
    # True: thay thế cả cụm bằng OCR text.
    replace_multiple_on_overlap: bool = False


# ─── Data ────────────────────────────────────────────────────────────────────

@dataclass
class WhisperSegment:
    """1 segment từ Whisper có confidence metadata."""
    index: int
    start_seconds: float
    end_seconds: float
    text: str
    confidence: float = 0.0           # avg_logprob, âm. 0 nếu không biết.
    is_low_confidence: bool = False


@dataclass
class OCRSegment:
    """1 OCR result gắn với timing từ VideoSubFinder."""
    start_seconds: float
    end_seconds: float
    text: str
    confidence: float = 0.0
    image_path: Optional[Path] = None
    lines: list[str] = field(default_factory=list)


@dataclass
class CrossCheckSegment:
    """1 segment sau khi cross-check."""
    index: int
    start_seconds: float
    end_seconds: float
    text: str
    source: str = "whisper"   # "whisper" | "ocr" | "merged" | "whisper_unchecked"
    whisper_confidence: float = 0.0
    ocr_confidence: float = 0.0
    whisper_text: str = ""
    ocr_text: str = ""


@dataclass
class CrossCheckResult:
    """Kết quả tổng."""
    output_srt_path: Path
    segments: list[CrossCheckSegment] = field(default_factory=list)
    stats: dict = field(default_factory=dict)


# ─── Loaders ─────────────────────────────────────────────────────────────────

def load_whisper_segments(
    srt_path: Path, meta_json_path: Optional[Path] = None
) -> list[WhisperSegment]:
    """
    Load Whisper SRT + (optional) meta JSON chứa confidence per segment.
    Meta JSON format: {"segments": [{"index": 1, "avg_logprob": -0.42, ...}, ...]}
    """
    srt_path = Path(srt_path)
    if not srt_path.exists():
        raise FileNotFoundError(f"Whisper SRT not found: {srt_path}")

    confidences: dict[int, float] = {}
    if meta_json_path:
        meta_json_path = Path(meta_json_path)
        if meta_json_path.exists():
            try:
                data = json.loads(meta_json_path.read_text(encoding="utf-8"))
                for s in data.get("segments", []):
                    idx = int(s.get("index", 0))
                    # Accept both 'confidence' (pre-computed) and 'avg_logprob'
                    conf = s.get("confidence")
                    if conf is None:
                        conf = s.get("avg_logprob", 0.0)
                    confidences[idx] = float(conf)
            except Exception as e:  # noqa: BLE001
                logger.warning(f"[crosscheck] failed to parse meta JSON: {e}")
        else:
            logger.debug(f"[crosscheck] meta JSON not found: {meta_json_path}")

    raw = srt_path.read_text(encoding="utf-8")
    subs = list(srt.parse(raw))

    segments: list[WhisperSegment] = []
    for sub in subs:
        conf = confidences.get(sub.index, 0.0)
        segments.append(WhisperSegment(
            index=sub.index,
            start_seconds=sub.start.total_seconds(),
            end_seconds=sub.end.total_seconds(),
            text=sub.content.strip(),
            confidence=conf,
            is_low_confidence=False,  # set by checker
        ))
    return segments


def load_ocr_segments_from_vsf(
    vsf_output_dir: Path,
    ocr_adapter: OCRAdapter,
    language: str = "vi",
) -> list[OCRSegment]:
    """
    Scan VideoSubFinder output (RGBImages/*.jpeg), run OCR on each, and
    return list of OCRSegment with timing parsed from filename.
    """
    vsf_output_dir = Path(vsf_output_dir)
    rgb_dir = vsf_output_dir / "RGBImages"
    txt_dir = vsf_output_dir / "TXTImages"
    scan_dir = rgb_dir if rgb_dir.exists() else txt_dir
    if not scan_dir.exists():
        logger.warning(
            f"[crosscheck] No VideoSubFinder output in {vsf_output_dir} "
            f"(looked for RGBImages/ and TXTImages/)"
        )
        return []

    images: list[tuple[SubtitleTiming, Path]] = []
    for entry in sorted(scan_dir.iterdir()):
        parsed = parse_timing_filename(entry.name)
        if parsed is None:
            continue
        start_s, end_s, y_b, y_t = parsed
        images.append((
            SubtitleTiming(
                start_seconds=start_s, end_seconds=end_s,
                y_top=y_t, y_bottom=y_b, frame_path=entry,
            ),
            entry,
        ))

    if not images:
        logger.warning(f"[crosscheck] No parseable images in {scan_dir}")
        return []

    logger.info(f"[crosscheck] Running OCR on {len(images)} frames...")
    ocr_segments: list[OCRSegment] = []
    for timing, image_path in images:
        ocr = ocr_adapter.recognize(image_path, lang=language)
        if not ocr.text:
            continue
        ocr_segments.append(OCRSegment(
            start_seconds=timing.start_seconds,
            end_seconds=timing.end_seconds,
            text=ocr.text,
            confidence=ocr.confidence,
            image_path=image_path,
            lines=list(ocr.lines),
        ))
    logger.info(
        f"[crosscheck] OCR produced {len(ocr_segments)}/{len(images)} "
        f"non-empty results (engine={ocr_adapter.name})"
    )
    return ocr_segments


# ─── Overlap helpers ─────────────────────────────────────────────────────────

def _time_overlap(
    a_start: float, a_end: float, b_start: float, b_end: float
) -> float:
    """Returns overlap length in seconds (>=0)."""
    start = max(a_start, b_start)
    end = min(a_end, b_end)
    return max(0.0, end - start)


def _find_best_ocr_match(
    whisper_seg: WhisperSegment,
    ocr_segs: list[OCRSegment],
    min_overlap_s: float,
) -> Optional[OCRSegment]:
    """Find the OCR segment with the largest time overlap to a Whisper segment."""
    best: Optional[OCRSegment] = None
    best_overlap = 0.0
    for ocr in ocr_segs:
        ovl = _time_overlap(
            whisper_seg.start_seconds, whisper_seg.end_seconds,
            ocr.start_seconds, ocr.end_seconds,
        )
        if ovl >= min_overlap_s and ovl > best_overlap:
            best_overlap = ovl
            best = ocr
    return best


def _is_valid_ocr_text(text: str, min_len: int = 2) -> bool:
    """Heuristic: reject OCR text that is too short or only symbols."""
    stripped = text.strip()
    if len(stripped) < min_len:
        return False
    # Must contain at least one alphabetic character (any script).
    # Using broad category check without importing unicodedata per call.
    return any(ch.isalpha() for ch in stripped)


# ─── Core Checker ────────────────────────────────────────────────────────────

class SubtitleCrossChecker:
    """
    Cross-check Whisper transcript with OCR of hardsub images.

    Lifecycle:
        c = SubtitleCrossChecker()   # auto-pick OCR engine
        result = c.run(...)          # writes merged SRT
    """

    def __init__(
        self,
        ocr_adapter: Optional[OCRAdapter] = None,
        config: Optional[CrossCheckConfig] = None,
        allow_null_ocr: bool = True,
    ):
        self._cfg = config or CrossCheckConfig()
        if ocr_adapter is None:
            ocr_adapter = get_ocr_adapter(allow_null=allow_null_ocr)
        self._ocr = ocr_adapter

    @property
    def config(self) -> CrossCheckConfig:
        return self._cfg

    @property
    def ocr_adapter(self) -> OCRAdapter:
        return self._ocr

    # ─── Public entry ────────────────────────────────────────────────────────

    def run(
        self,
        whisper_srt: str | Path,
        vsf_output_dir: str | Path,
        output_srt: str | Path,
        whisper_meta_json: Optional[str | Path] = None,
        language: str = "vi",
    ) -> CrossCheckResult:
        """
        End-to-end cross-check:
          load Whisper → load OCR → match → decide override → write SRT.
        """
        whisper_segs = load_whisper_segments(
            Path(whisper_srt),
            Path(whisper_meta_json) if whisper_meta_json else None,
        )
        ocr_segs = load_ocr_segments_from_vsf(
            Path(vsf_output_dir), self._ocr, language=language,
        )
        merged = self.merge(whisper_segs, ocr_segs)
        output_srt = Path(output_srt)
        self.write_srt(merged, output_srt)

        stats = self._compute_stats(merged)
        logger.info(f"[crosscheck] stats = {stats}")
        return CrossCheckResult(
            output_srt_path=output_srt, segments=merged, stats=stats,
        )

    # ─── Pure merge (testable) ───────────────────────────────────────────────

    def merge(
        self,
        whisper_segs: list[WhisperSegment],
        ocr_segs: list[OCRSegment],
    ) -> list[CrossCheckSegment]:
        """
        Walk through Whisper segments, decide for each whether to keep, override,
        or merge with OCR. Returns a new list of CrossCheckSegment.
        """
        cfg = self._cfg
        # Mark low-confidence segments
        for s in whisper_segs:
            s.is_low_confidence = s.confidence < cfg.whisper_logprob_threshold

        out: list[CrossCheckSegment] = []
        for ws in whisper_segs:
            match = _find_best_ocr_match(ws, ocr_segs, cfg.min_time_overlap_seconds)

            decision = self._decide(ws, match)
            out.append(CrossCheckSegment(
                index=ws.index,
                start_seconds=ws.start_seconds,
                end_seconds=ws.end_seconds,
                text=decision["text"],
                source=decision["source"],
                whisper_confidence=ws.confidence,
                ocr_confidence=match.confidence if match else 0.0,
                whisper_text=ws.text,
                ocr_text=match.text if match else "",
            ))
        return out

    def _decide(
        self, ws: WhisperSegment, match: Optional[OCRSegment]
    ) -> dict:
        """
        Decision logic for a single Whisper segment.
        Returns dict(text, source).
        """
        cfg = self._cfg

        if match is None or not match.text:
            return {
                "text": ws.text,
                "source": "whisper" if ws.is_low_confidence
                else "whisper_unchecked",
            }

        # If Whisper looks fine, keep it but note OCR was checked.
        if not ws.is_low_confidence:
            return {"text": ws.text, "source": "whisper"}

        # Whisper is low confidence → consider OCR override.
        if match.confidence < cfg.ocr_confidence_threshold:
            return {"text": ws.text, "source": "whisper"}  # OCR not trusted

        if not _is_valid_ocr_text(match.text):
            return {"text": ws.text, "source": "whisper"}

        # Length ratio check: OCR shouldn't be dramatically shorter.
        if ws.text:
            ratio = len(match.text) / max(len(ws.text), 1)
            if ratio < cfg.min_ocr_length_ratio:
                return {"text": ws.text, "source": "whisper"}

        return {"text": match.text, "source": "ocr"}

    # ─── SRT writer ──────────────────────────────────────────────────────────

    @staticmethod
    def write_srt(segments: list[CrossCheckSegment], output_path: Path) -> None:
        """Write CrossCheckSegment list to an SRT file (no meta markers)."""
        subs = []
        for i, s in enumerate(segments, start=1):
            subs.append(srt.Subtitle(
                index=i,
                start=timedelta(seconds=s.start_seconds),
                end=timedelta(seconds=s.end_seconds),
                content=s.text.strip(),
            ))
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(srt.compose(subs), encoding="utf-8")

        # Also write sidecar JSON documenting source per segment (for debug)
        sidecar = output_path.with_suffix(".crosscheck.json")
        sidecar.write_text(
            json.dumps(
                {
                    "segments": [
                        {
                            "index": s.index,
                            "source": s.source,
                            "whisper_confidence": s.whisper_confidence,
                            "ocr_confidence": s.ocr_confidence,
                            "whisper_text": s.whisper_text,
                            "ocr_text": s.ocr_text,
                            "text": s.text,
                            "start": s.start_seconds,
                            "end": s.end_seconds,
                        } for s in segments
                    ]
                },
                ensure_ascii=False, indent=2,
            ),
            encoding="utf-8",
        )

    # ─── Stats ───────────────────────────────────────────────────────────────

    @staticmethod
    def _compute_stats(segments: list[CrossCheckSegment]) -> dict:
        counts: dict[str, int] = {}
        for s in segments:
            counts[s.source] = counts.get(s.source, 0) + 1
        return {
            "total": len(segments),
            "by_source": counts,
            "ocr_overrides": counts.get("ocr", 0),
            "whisper_kept": counts.get("whisper", 0) + counts.get("whisper_unchecked", 0),
        }


# ─── Module singleton (lazy OCR adapter) ─────────────────────────────────────

_cached_checker: Optional[SubtitleCrossChecker] = None


def get_cross_checker(
    config: Optional[CrossCheckConfig] = None,
    prefer_ocr: Optional[str] = None,
    allow_null_ocr: bool = True,
) -> SubtitleCrossChecker:
    """Factory — cache 1 instance for default config."""
    global _cached_checker
    if config is not None or prefer_ocr is not None:
        ocr = get_ocr_adapter(prefer=prefer_ocr, allow_null=allow_null_ocr)
        return SubtitleCrossChecker(
            ocr_adapter=ocr, config=config, allow_null_ocr=allow_null_ocr,
        )
    if _cached_checker is None:
        _cached_checker = SubtitleCrossChecker(allow_null_ocr=allow_null_ocr)
    return _cached_checker
