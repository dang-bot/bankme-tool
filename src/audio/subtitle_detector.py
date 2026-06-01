"""
Video Subtitle Detector (Phase 5, Task 1)

Wrapper around **VideoSubFinder** (Simeon Kosnitsky — SourceForge; mirrored by
SWHL/VideoSubFinder, CLI fork eritpchy/videosubfinder-cli). Đây là công cụ
"true" trong hệ sinh thái (YaoFANGUK/video-subtitle-extractor dùng lại nó để
detect trước khi OCR). User thường gọi cả family bằng cái tên "VideoSubFinder"
nên wrapper này nhận đúng binary đó và fall back về heuristic cũ nếu thiếu.

Mục tiêu:
  - Thay thế `HardSubRemover.detect_subtitle_region()` heuristic bằng AI
    detection chính xác hơn cho hardsub phức tạp (multi-line, shadow, gradient
    background, video chuyển động mạnh).
  - Trả về không chỉ bounding box mà còn list timing (start/end) của mỗi sub
    — hữu ích downstream cho transcribe nếu muốn snap timestamp.

Output binary VideoSubFinder:
  <output_dir>/RGBImages/
      0_00_00_000__0_00_03_500_1080_980_RGBImage.jpeg
      ...
Trong filename: [start_time]__[end_time]_[bottom_y]_[top_y]_RGBImage.jpeg.
Thời gian format h_m_s_ms, y tọa độ tuyệt đối trong frame (pixels).

Cách dùng:
    detector = VideoSubtitleDetector()
    if detector.is_available():
        result = detector.detect(video_path, video_id=123)
        region = result.region              # {y_start, y_end, x_start, x_end, ...}
        timings = result.subtitle_timings   # [(start_sec, end_sec), ...]
    else:
        # fallback sang HardSubRemover.detect_subtitle_region()
        ...

Bên thứ ba chỉ cần binary `VideoSubFinderCli` (Linux) hoặc `VideoSubFinderWXW`
(Windows) — xem `scripts/install_videosubfinder.md` cho hướng dẫn.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from loguru import logger

from config.settings import settings


# ─── Data Classes ────────────────────────────────────────────────────────────

@dataclass
class SubtitleTiming:
    """Một sub cluster do VideoSubFinder phát hiện."""
    start_seconds: float
    end_seconds: float
    y_top: int          # tọa độ y nhỏ hơn = sub nằm trên hơn
    y_bottom: int       # tọa độ y lớn hơn
    frame_path: Optional[Path] = None

    @property
    def duration(self) -> float:
        return max(0.0, self.end_seconds - self.start_seconds)


@dataclass
class SubtitleDetectionResult:
    """Aggregate result từ một lần detect."""
    detector: str = "videosubfinder"
    # Unified region dict để drop-in thay cho heuristic
    region: dict = field(default_factory=dict)
    # Subtitle timings (sorted by start)
    subtitle_timings: list[SubtitleTiming] = field(default_factory=list)
    # Raw output dir (nếu muốn OCR / debug sau)
    output_dir: Optional[Path] = None
    # Stats
    frame_count: int = 0
    total_duration_seconds: float = 0.0
    # Thời gian chạy detector
    elapsed_seconds: float = 0.0


# ─── Filename Parser ─────────────────────────────────────────────────────────

# VideoSubFinder filename format:
#   {h}_{m}_{s}_{ms}__{h}_{m}_{s}_{ms}_{y_bottom}_{y_top}_RGBImage.jpeg
# ví dụ: 0_00_12_345__0_00_15_678_980_1020_RGBImage.jpeg
_FN_RE = re.compile(
    r"^(?P<sh>\d+)_(?P<sm>\d+)_(?P<ss>\d+)_(?P<sms>\d+)"
    r"__(?P<eh>\d+)_(?P<em>\d+)_(?P<es>\d+)_(?P<ems>\d+)"
    r"_(?P<yb>\d+)_(?P<yt>\d+)"
    r"(?:_RGBImage)?\.(?:jpe?g|png|bmp)$",
    re.IGNORECASE,
)


def _to_seconds(h: int, m: int, s: int, ms: int) -> float:
    return h * 3600 + m * 60 + s + ms / 1000.0


def parse_timing_filename(name: str) -> Optional[tuple[float, float, int, int]]:
    """
    Parse một filename VideoSubFinder thành (start_s, end_s, y_bottom, y_top).
    Trả về None nếu không khớp format.
    """
    m = _FN_RE.match(name)
    if not m:
        return None
    g = m.groupdict()
    try:
        start = _to_seconds(int(g["sh"]), int(g["sm"]), int(g["ss"]), int(g["sms"]))
        end = _to_seconds(int(g["eh"]), int(g["em"]), int(g["es"]), int(g["ems"]))
        y_bottom = int(g["yb"])
        y_top = int(g["yt"])
        return start, end, y_bottom, y_top
    except ValueError:
        return None


# ─── Detector ────────────────────────────────────────────────────────────────

class VideoSubtitleDetector:
    """
    Wrapper điều phối VideoSubFinder binary.

    Lifecycle:
        det = VideoSubtitleDetector(binary_path="optional/path")
        if det.is_available():
            result = det.detect(video_path, video_id=1)
    """

    # Tên binary theo platform (tìm trong PATH)
    _BINARIES = (
        "VideoSubFinderCli",
        "VideoSubFinderCli.run",
        "VideoSubFinderWXW",
        "VideoSubFinderWXW.exe",
    )

    # Env var override
    _ENV_OVERRIDE = "VIDEOSUBFINDER_BIN"

    def __init__(
        self,
        binary_path: Optional[str | Path] = None,
        use_cuda: bool = False,
        num_threads: int = 0,
    ):
        """
        Args:
            binary_path: Explicit path to VideoSubFinder executable.
                         Nếu None → tự tìm (env var, models_dir, PATH).
            use_cuda: Bật CUDA khi binary hỗ trợ (`-uc` flag). CPU-only nếu không có.
            num_threads: `-nthr`. 0 = để binary tự chọn.
        """
        self._explicit_path = Path(binary_path) if binary_path else None
        self._use_cuda = bool(use_cuda)
        self._num_threads = int(num_threads)
        self._resolved: Optional[Path] = None
        self._lock = threading.Lock()

    # ─── Resolution ──────────────────────────────────────────────────────────

    def _candidate_paths(self) -> list[Path]:
        """Returns a ordered list of paths to try (highest priority first)."""
        paths: list[Path] = []

        if self._explicit_path is not None:
            paths.append(self._explicit_path)

        env_path = os.environ.get(self._ENV_OVERRIDE)
        if env_path:
            paths.append(Path(env_path))

        # models_dir/videosubfinder/<binary>
        models_dir = Path(settings.models_dir) / "videosubfinder"
        for name in self._BINARIES:
            paths.append(models_dir / name)
            # nested folder after unzip
            paths.extend(models_dir.glob(f"*/{name}"))
            paths.extend(models_dir.glob(f"*/*/{name}"))

        # PATH
        for name in self._BINARIES:
            found = shutil.which(name)
            if found:
                paths.append(Path(found))

        # De-duplicate while preserving order
        seen: set[str] = set()
        unique: list[Path] = []
        for p in paths:
            key = str(p.resolve()) if p.exists() else str(p)
            if key not in seen:
                seen.add(key)
                unique.append(p)
        return unique

    def resolve_binary(self) -> Optional[Path]:
        """Locate the VideoSubFinder binary. Cached after first successful find."""
        with self._lock:
            if self._resolved is not None and self._resolved.exists():
                return self._resolved

            for candidate in self._candidate_paths():
                if candidate.exists() and candidate.is_file():
                    self._resolved = candidate
                    logger.debug(f"[vsf] Resolved binary: {candidate}")
                    return candidate

            return None

    def is_available(self) -> bool:
        """True nếu tìm được binary VideoSubFinder có thể chạy."""
        return self.resolve_binary() is not None

    # ─── Detection ───────────────────────────────────────────────────────────

    def detect(
        self,
        video_path: str | Path,
        video_id: Optional[int] = None,
        output_dir: Optional[str | Path] = None,
        top_percent: float = 1.0,      # -te: upper bound from bottom
        bottom_percent: float = 0.0,   # -be: lower bound from bottom
        left_percent: float = 0.0,     # -le
        right_percent: float = 1.0,    # -re
        start_time: Optional[str] = None,   # "h:mm:ss:mmm"
        end_time: Optional[str] = None,
        timeout: int = 1800,                # 30 phút max
    ) -> SubtitleDetectionResult:
        """
        Chạy VideoSubFinder và trả về kết quả đã parse.

        Raises:
            FileNotFoundError: nếu binary không tìm thấy hoặc video không tồn tại.
            RuntimeError: nếu binary trả exit code != 0 và không produce output.
        """
        import time as _time

        binary = self.resolve_binary()
        if binary is None:
            raise FileNotFoundError(
                "VideoSubFinder binary not found. "
                "Set VIDEOSUBFINDER_BIN env var, drop binary in "
                f"{Path(settings.models_dir) / 'videosubfinder'}, or add to PATH. "
                "See scripts/install_videosubfinder.md."
            )

        video_path = Path(video_path)
        if not video_path.exists():
            raise FileNotFoundError(f"Video not found: {video_path}")

        # Resolve output dir
        if output_dir is None:
            base = Path(settings.processed_dir) / str(video_id or "vsf_tmp")
            output_dir = base / "videosubfinder_out"
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        # Build CLI args
        args: list[str] = [
            str(binary),
            "-c",                  # clear output dir first
            "-r",                  # run search
            "-i", str(video_path),
            "-o", str(output_dir),
            "-te", f"{top_percent:.3f}",
            "-be", f"{bottom_percent:.3f}",
            "-le", f"{left_percent:.3f}",
            "-re", f"{right_percent:.3f}",
            "-dsi",                # don't save unnecessary images (faster)
        ]
        if self._use_cuda:
            args.append("-uc")
        if self._num_threads > 0:
            args += ["-nthr", str(self._num_threads)]
        if start_time:
            args += ["-s", start_time]
        if end_time:
            args += ["-e", end_time]

        logger.info(f"[vsf] Running: {' '.join(args)}")
        t0 = _time.perf_counter()
        try:
            proc = subprocess.run(
                args,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as e:
            raise RuntimeError(f"VideoSubFinder timeout after {timeout}s") from e
        elapsed = _time.perf_counter() - t0

        if proc.returncode != 0 and not self._has_output_images(output_dir):
            logger.error(
                f"[vsf] exit={proc.returncode}\nstdout={proc.stdout[-400:]}\n"
                f"stderr={proc.stderr[-400:]}"
            )
            raise RuntimeError(
                f"VideoSubFinder failed (exit={proc.returncode}). "
                f"stderr: {proc.stderr[-200:]}"
            )

        # Parse output
        result = self._parse_output(output_dir, video_path)
        result.elapsed_seconds = round(elapsed, 2)
        logger.info(
            f"[vsf] Detected {result.frame_count} text frames in "
            f"{result.elapsed_seconds:.1f}s; region={result.region}"
        )
        return result

    # ─── Output Parsing ──────────────────────────────────────────────────────

    @staticmethod
    def _has_output_images(output_dir: Path) -> bool:
        rgb_dir = output_dir / "RGBImages"
        if not rgb_dir.exists():
            return False
        for _ in rgb_dir.iterdir():
            return True
        return False

    def _parse_output(
        self, output_dir: Path, video_path: Path
    ) -> SubtitleDetectionResult:
        """Parse RGBImages/TXTImages directory to build timings + region."""
        # Try RGBImages first, fall back to TXTImages
        rgb_dir = output_dir / "RGBImages"
        txt_dir = output_dir / "TXTImages"
        scan_dir = rgb_dir if rgb_dir.exists() else txt_dir

        timings: list[SubtitleTiming] = []
        if scan_dir.exists():
            for entry in sorted(scan_dir.iterdir()):
                parsed = parse_timing_filename(entry.name)
                if parsed is None:
                    continue
                start_s, end_s, y_bottom, y_top = parsed
                timings.append(SubtitleTiming(
                    start_seconds=start_s,
                    end_seconds=end_s,
                    y_bottom=y_bottom,
                    y_top=y_top,
                    frame_path=entry,
                ))

        # Aggregate region from all timings
        region = self._aggregate_region(timings, video_path)

        return SubtitleDetectionResult(
            detector="videosubfinder",
            region=region,
            subtitle_timings=timings,
            output_dir=output_dir,
            frame_count=len(timings),
            total_duration_seconds=sum(t.duration for t in timings),
        )

    def _aggregate_region(
        self, timings: list[SubtitleTiming], video_path: Path
    ) -> dict:
        """
        Aggregate all per-frame subtitle boxes into one tight region.
        Dùng median y_top và max y_bottom cho robustness (tránh outliers).
        """
        frame_w, frame_h = self._probe_frame_size(video_path)

        if not timings:
            # Fall back to default bottom-20% region
            return {
                "y_start": int(frame_h * 0.8),
                "y_end": frame_h,
                "x_start": int(frame_w * 0.1),
                "x_end": int(frame_w * 0.9),
                "frame_height": frame_h,
                "frame_width": frame_w,
                "source": "videosubfinder_fallback_defaults",
            }

        tops = sorted(t.y_top for t in timings)
        bottoms = sorted(t.y_bottom for t in timings)

        # Use 10th/90th percentile to reject outliers
        def _percentile(values: list[int], p: float) -> int:
            if not values:
                return 0
            idx = max(0, min(len(values) - 1, int(len(values) * p)))
            return values[idx]

        y_start = _percentile(tops, 0.10)
        y_end = _percentile(bottoms, 0.90)

        # Small padding
        padding = max(2, int(frame_h * 0.005))
        y_start = max(0, y_start - padding)
        y_end = min(frame_h, y_end + padding)

        # For x: VideoSubFinder doesn't give per-frame x bounds in filename,
        # so use conservative center 80% — OCR tools typically cover wider.
        x_start = int(frame_w * 0.05)
        x_end = int(frame_w * 0.95)

        return {
            "y_start": int(y_start),
            "y_end": int(y_end),
            "x_start": x_start,
            "x_end": x_end,
            "frame_height": frame_h,
            "frame_width": frame_w,
            "source": "videosubfinder",
            "frame_count": len(timings),
        }

    @staticmethod
    def _probe_frame_size(video_path: Path) -> tuple[int, int]:
        """Probe video WxH via ffprobe or OpenCV (whichever available)."""
        ffprobe = shutil.which("ffprobe")
        if ffprobe:
            try:
                out = subprocess.run(
                    [ffprobe, "-v", "error", "-select_streams", "v:0",
                     "-show_entries", "stream=width,height",
                     "-of", "csv=s=x:p=0", str(video_path)],
                    capture_output=True, text=True, timeout=30,
                )
                if out.returncode == 0 and "x" in out.stdout:
                    w, h = out.stdout.strip().split("x", 1)
                    return int(w), int(h)
            except Exception:  # noqa: BLE001
                pass

        try:
            import cv2  # type: ignore
            cap = cv2.VideoCapture(str(video_path))
            if cap.isOpened():
                w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                cap.release()
                if w > 0 and h > 0:
                    return w, h
        except Exception:  # noqa: BLE001
            pass

        # Last resort
        return 1920, 1080


# ─── Module-level singleton ──────────────────────────────────────────────────

subtitle_detector = VideoSubtitleDetector()
