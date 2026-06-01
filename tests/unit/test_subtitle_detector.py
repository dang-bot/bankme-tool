"""Unit tests cho src/audio/subtitle_detector.py.

Không chạy binary VideoSubFinder thật. Chỉ test:
  - Filename parser (pure regex)
  - Binary resolution logic (path candidates, env var, models_dir)
  - Region aggregation từ fake timing list
  - Fallback behavior khi thiếu binary
"""
from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from src.audio.subtitle_detector import (
    SubtitleTiming,
    VideoSubtitleDetector,
    parse_timing_filename,
)


# ─── Filename Parser ─────────────────────────────────────────────────────────

class TestParseTimingFilename:
    def test_standard_rgb_filename(self):
        # 0:00:12.345 → 0:00:15.678, y_bottom=1020, y_top=980
        out = parse_timing_filename(
            "0_00_12_345__0_00_15_678_1020_980_RGBImage.jpeg"
        )
        assert out is not None
        start, end, yb, yt = out
        assert start == pytest.approx(12.345)
        assert end == pytest.approx(15.678)
        assert yb == 1020
        assert yt == 980

    def test_hours_minutes(self):
        out = parse_timing_filename(
            "1_23_45_000__1_23_50_500_1080_1000_RGBImage.jpeg"
        )
        assert out is not None
        start, end, _, _ = out
        assert start == pytest.approx(1 * 3600 + 23 * 60 + 45)
        assert end == pytest.approx(1 * 3600 + 23 * 60 + 50.5)

    def test_accepts_jpg_png_bmp(self):
        assert parse_timing_filename(
            "0_00_01_000__0_00_02_000_500_480.jpg"
        ) is not None
        assert parse_timing_filename(
            "0_00_01_000__0_00_02_000_500_480.png"
        ) is not None
        assert parse_timing_filename(
            "0_00_01_000__0_00_02_000_500_480.bmp"
        ) is not None

    def test_rejects_garbage(self):
        assert parse_timing_filename("random_file.jpg") is None
        assert parse_timing_filename("not_a_video_output.txt") is None
        assert parse_timing_filename("") is None

    def test_rejects_wrong_coord_count(self):
        # Missing one coordinate
        assert parse_timing_filename(
            "0_00_12_345__0_00_15_678_1020_RGBImage.jpeg"
        ) is None


# ─── Binary Resolution ───────────────────────────────────────────────────────

class TestBinaryResolution:
    def test_no_binary_returns_none(self, monkeypatch, tmp_path):
        # Isolate: redirect models_dir, clear env, blank out shutil.which
        from config import settings as s
        monkeypatch.setattr(s.settings, "models_dir", str(tmp_path), raising=False)
        monkeypatch.delenv("VIDEOSUBFINDER_BIN", raising=False)
        monkeypatch.setattr(
            "src.audio.subtitle_detector.shutil.which",
            lambda _: None,
        )
        det = VideoSubtitleDetector()
        assert det.resolve_binary() is None
        assert det.is_available() is False

    def test_env_var_override(self, monkeypatch, tmp_path):
        from config import settings as s
        monkeypatch.setattr(s.settings, "models_dir", str(tmp_path), raising=False)

        fake_bin = tmp_path / "vsf_custom.exe"
        fake_bin.write_bytes(b"MZ")  # needs to exist as file

        monkeypatch.setenv("VIDEOSUBFINDER_BIN", str(fake_bin))
        monkeypatch.setattr(
            "src.audio.subtitle_detector.shutil.which",
            lambda _: None,
        )
        det = VideoSubtitleDetector()
        assert det.resolve_binary() == fake_bin
        assert det.is_available() is True

    def test_models_dir_fallback(self, monkeypatch, tmp_path):
        from config import settings as s
        monkeypatch.setattr(s.settings, "models_dir", str(tmp_path), raising=False)
        monkeypatch.delenv("VIDEOSUBFINDER_BIN", raising=False)
        monkeypatch.setattr(
            "src.audio.subtitle_detector.shutil.which",
            lambda _: None,
        )

        vsf_dir = tmp_path / "videosubfinder"
        vsf_dir.mkdir()
        bin_path = vsf_dir / "VideoSubFinderCli"
        bin_path.write_bytes(b"\x7fELF")  # pretend Linux binary
        # Make executable on non-Windows
        try:
            bin_path.chmod(0o755)
        except Exception:
            pass

        det = VideoSubtitleDetector()
        assert det.resolve_binary() == bin_path

    def test_nested_folder_lookup(self, monkeypatch, tmp_path):
        """Zip giải nén thường tạo nested folder. Resolver phải glob vào."""
        from config import settings as s
        monkeypatch.setattr(s.settings, "models_dir", str(tmp_path), raising=False)
        monkeypatch.delenv("VIDEOSUBFINDER_BIN", raising=False)
        monkeypatch.setattr(
            "src.audio.subtitle_detector.shutil.which",
            lambda _: None,
        )

        nested = tmp_path / "videosubfinder" / "VideoSubFinder_6.10_x64"
        nested.mkdir(parents=True)
        bin_path = nested / "VideoSubFinderWXW.exe"
        bin_path.write_bytes(b"MZ")

        det = VideoSubtitleDetector()
        resolved = det.resolve_binary()
        assert resolved is not None
        assert resolved.name == "VideoSubFinderWXW.exe"

    def test_explicit_path_wins(self, monkeypatch, tmp_path):
        explicit = tmp_path / "my_vsf.exe"
        explicit.write_bytes(b"MZ")

        # Even if env var points elsewhere, explicit must win
        other = tmp_path / "other.exe"
        other.write_bytes(b"MZ")
        monkeypatch.setenv("VIDEOSUBFINDER_BIN", str(other))

        det = VideoSubtitleDetector(binary_path=explicit)
        assert det.resolve_binary() == explicit


# ─── Region Aggregation ──────────────────────────────────────────────────────

class TestRegionAggregation:
    def test_empty_timings_returns_default_bottom_region(self, monkeypatch):
        det = VideoSubtitleDetector()
        # Mock frame size probe to avoid ffprobe
        monkeypatch.setattr(
            VideoSubtitleDetector, "_probe_frame_size",
            staticmethod(lambda v: (1920, 1080)),
        )
        region = det._aggregate_region([], Path("dummy.mp4"))
        assert region["frame_width"] == 1920
        assert region["frame_height"] == 1080
        # Default bottom 20%
        assert region["y_start"] >= int(1080 * 0.7)
        assert region["y_end"] == 1080
        assert region["source"].startswith("videosubfinder_fallback")

    def test_timings_produce_tight_region(self, monkeypatch):
        det = VideoSubtitleDetector()
        monkeypatch.setattr(
            VideoSubtitleDetector, "_probe_frame_size",
            staticmethod(lambda v: (1920, 1080)),
        )

        # 5 sub timings clustered near bottom (y_top≈980, y_bottom≈1020)
        timings = [
            SubtitleTiming(0.0, 2.0, y_top=980, y_bottom=1020),
            SubtitleTiming(3.0, 5.0, y_top=985, y_bottom=1022),
            SubtitleTiming(6.0, 8.0, y_top=975, y_bottom=1018),
            SubtitleTiming(9.0, 11.0, y_top=982, y_bottom=1021),
            SubtitleTiming(12.0, 14.0, y_top=983, y_bottom=1019),
        ]
        region = det._aggregate_region(timings, Path("dummy.mp4"))
        # Region should be tight around the cluster
        assert 965 <= region["y_start"] <= 990
        assert 1015 <= region["y_end"] <= 1080
        # x default 5-95%
        assert region["x_start"] == int(1920 * 0.05)
        assert region["x_end"] == int(1920 * 0.95)
        assert region["source"] == "videosubfinder"
        assert region["frame_count"] == 5

    def test_outliers_are_trimmed(self, monkeypatch):
        det = VideoSubtitleDetector()
        monkeypatch.setattr(
            VideoSubtitleDetector, "_probe_frame_size",
            staticmethod(lambda v: (1920, 1080)),
        )

        # Most timings around y=980..1020, plus one far outlier at top of frame
        timings = [
            SubtitleTiming(0.0, 1.0, y_top=100, y_bottom=150),   # outlier
        ] + [
            SubtitleTiming(float(i), float(i + 1), y_top=980, y_bottom=1020)
            for i in range(20)
        ]
        region = det._aggregate_region(timings, Path("dummy.mp4"))
        # p10 of tops should NOT be the single outlier at 100 (only 1 of 21 = ~5%)
        # With idx = 0.10 * 21 = 2 → third smallest top → 980
        assert region["y_start"] > 500


# ─── Detect dispatch (bypassing subprocess) ──────────────────────────────────

class TestDetectDispatch:
    def test_detect_raises_when_binary_missing(self, monkeypatch, tmp_path):
        from config import settings as s
        monkeypatch.setattr(s.settings, "models_dir", str(tmp_path), raising=False)
        monkeypatch.delenv("VIDEOSUBFINDER_BIN", raising=False)
        monkeypatch.setattr(
            "src.audio.subtitle_detector.shutil.which",
            lambda _: None,
        )

        video = tmp_path / "v.mp4"
        video.write_bytes(b"\x00" * 1024)

        det = VideoSubtitleDetector()
        with pytest.raises(FileNotFoundError):
            det.detect(video, video_id=1)

    def test_detect_raises_when_video_missing(self, monkeypatch, tmp_path):
        fake_bin = tmp_path / "vsf.exe"
        fake_bin.write_bytes(b"MZ")
        det = VideoSubtitleDetector(binary_path=fake_bin)
        with pytest.raises(FileNotFoundError):
            det.detect(tmp_path / "nonexistent.mp4", video_id=1)

    def test_detect_parses_mocked_output(self, monkeypatch, tmp_path):
        """Simulate a successful VideoSubFinder run with pre-written output files."""
        from config import settings as s
        monkeypatch.setattr(s.settings, "processed_dir", str(tmp_path), raising=False)

        fake_bin = tmp_path / "vsf.exe"
        fake_bin.write_bytes(b"MZ")

        video = tmp_path / "video.mp4"
        video.write_bytes(b"\x00" * 1024)

        # Pre-create the output dir with fake RGBImages to simulate binary output
        out_dir = tmp_path / "555" / "videosubfinder_out"
        rgb_dir = out_dir / "RGBImages"
        rgb_dir.mkdir(parents=True)
        (rgb_dir / "0_00_01_000__0_00_03_000_1020_980_RGBImage.jpeg").write_bytes(b"fake")
        (rgb_dir / "0_00_05_500__0_00_07_200_1022_985_RGBImage.jpeg").write_bytes(b"fake")

        # Mock subprocess.run to simulate successful binary call
        import src.audio.subtitle_detector as sd

        def _fake_run(*args, **kwargs):
            # The files already exist; just return success
            class _R:
                returncode = 0
                stdout = "ok"
                stderr = ""
            return _R()

        monkeypatch.setattr(sd.subprocess, "run", _fake_run)
        monkeypatch.setattr(
            VideoSubtitleDetector, "_probe_frame_size",
            staticmethod(lambda v: (1920, 1080)),
        )

        det = VideoSubtitleDetector(binary_path=fake_bin)
        result = det.detect(video, video_id=555)

        assert result.frame_count == 2
        assert result.detector == "videosubfinder"
        assert len(result.subtitle_timings) == 2
        assert result.subtitle_timings[0].start_seconds == pytest.approx(1.0)
        assert result.subtitle_timings[1].end_seconds == pytest.approx(7.2)
        assert result.region["source"] == "videosubfinder"
        assert result.region["frame_count"] == 2
