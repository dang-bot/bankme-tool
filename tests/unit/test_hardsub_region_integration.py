"""Unit tests cho `HardSubRemover.detect_subtitle_region` sau khi tích hợp
VideoSubFinder (Phase 5).

Không chạy binary thật và không mở video thật. Mock AI detector + OpenCV
để verify logic routing.
"""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from src.audio.hardsub_remover import HardSubRemover


def _fake_vsf_result(region: dict, frame_count: int = 10):
    """Build a mock SubtitleDetectionResult-like object."""
    from src.audio.subtitle_detector import SubtitleDetectionResult
    return SubtitleDetectionResult(
        detector="videosubfinder",
        region=region,
        frame_count=frame_count,
        total_duration_seconds=20.0,
    )


def test_ai_detector_used_when_available(monkeypatch):
    """If VideoSubFinder binary is available, its result should be returned."""
    remover = HardSubRemover()

    fake_det = MagicMock()
    fake_det.is_available.return_value = True
    fake_det.detect.return_value = _fake_vsf_result({
        "y_start": 920, "y_end": 1020, "x_start": 100, "x_end": 1820,
        "frame_height": 1080, "frame_width": 1920,
        "source": "videosubfinder", "frame_count": 10,
    })
    remover._ai_detector = fake_det

    region = remover.detect_subtitle_region("dummy.mp4", video_id=99)
    assert region["source"] == "videosubfinder"
    assert region["y_start"] == 920
    fake_det.detect.assert_called_once()


def test_fallback_to_heuristic_when_ai_unavailable(monkeypatch):
    """If AI detector is not available, fall through to heuristic."""
    remover = HardSubRemover()

    fake_det = MagicMock()
    fake_det.is_available.return_value = False
    remover._ai_detector = fake_det

    # Stub the heuristic path entirely
    heuristic_region = {
        "y_start": 864, "y_end": 1080, "x_start": 384, "x_end": 1536,
        "frame_height": 1080, "frame_width": 1920, "source": "heuristic",
    }
    monkeypatch.setattr(
        remover, "_detect_region_heuristic",
        lambda *args, **kwargs: heuristic_region,
    )

    region = remover.detect_subtitle_region("dummy.mp4")
    assert region["source"] == "heuristic"
    fake_det.detect.assert_not_called()


def test_fallback_when_ai_detect_raises(monkeypatch):
    """If AI detector raises mid-way, log warning and use heuristic."""
    remover = HardSubRemover()

    fake_det = MagicMock()
    fake_det.is_available.return_value = True
    fake_det.detect.side_effect = RuntimeError("VSF crashed")
    remover._ai_detector = fake_det

    heuristic_region = {
        "y_start": 0, "y_end": 100, "x_start": 0, "x_end": 100,
        "frame_height": 100, "frame_width": 100, "source": "heuristic",
    }
    monkeypatch.setattr(
        remover, "_detect_region_heuristic",
        lambda *args, **kwargs: heuristic_region,
    )

    region = remover.detect_subtitle_region("dummy.mp4")
    assert region["source"] == "heuristic"
    fake_det.detect.assert_called_once()


def test_force_heuristic_skips_ai(monkeypatch):
    """force_heuristic=True must bypass the AI detector entirely."""
    remover = HardSubRemover()

    fake_det = MagicMock()
    fake_det.is_available.return_value = True
    remover._ai_detector = fake_det

    called = {"count": 0}

    def _heur(*args, **kwargs):
        called["count"] += 1
        return {"y_start": 0, "y_end": 1, "x_start": 0, "x_end": 1,
                "frame_height": 1, "frame_width": 1, "source": "heuristic"}

    monkeypatch.setattr(remover, "_detect_region_heuristic", _heur)
    remover.detect_subtitle_region("dummy.mp4", force_heuristic=True)

    fake_det.detect.assert_not_called()
    assert called["count"] == 1


def test_ai_result_empty_region_falls_through(monkeypatch):
    """If VSF returns empty region dict, heuristic is used as fallback."""
    remover = HardSubRemover()

    fake_det = MagicMock()
    fake_det.is_available.return_value = True
    fake_det.detect.return_value = _fake_vsf_result({})
    remover._ai_detector = fake_det

    heuristic_region = {
        "y_start": 864, "y_end": 1080, "x_start": 0, "x_end": 1920,
        "frame_height": 1080, "frame_width": 1920, "source": "heuristic",
    }
    monkeypatch.setattr(
        remover, "_detect_region_heuristic",
        lambda *args, **kwargs: heuristic_region,
    )

    region = remover.detect_subtitle_region("dummy.mp4")
    assert region["source"] == "heuristic"
