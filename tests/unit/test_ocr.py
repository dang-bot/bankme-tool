"""Unit tests for src/audio/ocr.py (no real OCR engine required)."""
from __future__ import annotations

from pathlib import Path

import pytest

from src.audio.ocr import (
    NullOCRAdapter,
    OCRAdapter,
    OCRResult,
    RapidOCRAdapter,
    get_ocr_adapter,
)


def test_null_adapter_always_available():
    adapter = NullOCRAdapter()
    assert adapter.is_available() is True
    result = adapter.recognize(Path("nonexistent.png"))
    assert isinstance(result, OCRResult)
    assert result.text == ""
    assert result.confidence == 0.0
    assert result.engine == "null"


def test_recognize_returns_empty_when_file_missing(tmp_path: Path):
    # Even a normal adapter should gracefully return empty on missing file.
    class _Dummy(OCRAdapter):
        name = "dummy"

        def is_available(self) -> bool:
            return True

        def _recognize(self, image_path, lang="vi"):
            # Should NOT be called — base class checks existence first.
            raise AssertionError("_recognize called despite missing file")

    adapter = _Dummy()
    result = adapter.recognize(tmp_path / "no.png")
    assert result.text == ""
    assert result.confidence == 0.0


def test_recognize_wraps_adapter_exception(tmp_path: Path):
    img = tmp_path / "fake.png"
    img.write_bytes(b"\x89PNG\r\n")

    class _Boom(OCRAdapter):
        name = "boom"

        def is_available(self) -> bool:
            return True

        def _recognize(self, image_path, lang="vi"):
            raise RuntimeError("engine crashed")

    result = _Boom().recognize(img)
    assert result.text == ""
    assert result.confidence == 0.0


def test_recognize_batch_default_is_sequential(tmp_path: Path):
    img_a = tmp_path / "a.png"
    img_b = tmp_path / "b.png"
    img_a.write_bytes(b"x")
    img_b.write_bytes(b"x")

    class _Counter(OCRAdapter):
        name = "counter"

        def __init__(self):
            self.calls = 0

        def is_available(self) -> bool:
            return True

        def _recognize(self, image_path, lang="vi"):
            self.calls += 1
            return OCRResult(text=str(self.calls), confidence=1.0, engine=self.name)

    adapter = _Counter()
    results = adapter.recognize_batch([img_a, img_b])
    assert adapter.calls == 2
    assert [r.text for r in results] == ["1", "2"]


def test_get_ocr_adapter_falls_back_to_null(monkeypatch):
    """When no real engine is installed, allow_null=True returns NullOCRAdapter."""
    # Mark all real adapters unavailable via monkeypatching is_available.
    import src.audio.ocr as ocr

    monkeypatch.setattr(ocr.RapidOCRAdapter, "is_available", lambda self: False)
    monkeypatch.setattr(ocr.PaddleOCRAdapter, "is_available", lambda self: False)
    monkeypatch.setattr(ocr.EasyOCRAdapter, "is_available", lambda self: False)
    monkeypatch.setattr(ocr.TesseractAdapter, "is_available", lambda self: False)

    adapter = get_ocr_adapter(allow_null=True)
    assert adapter.name == "null"


def test_get_ocr_adapter_raises_without_null(monkeypatch):
    import src.audio.ocr as ocr

    monkeypatch.setattr(ocr.RapidOCRAdapter, "is_available", lambda self: False)
    monkeypatch.setattr(ocr.PaddleOCRAdapter, "is_available", lambda self: False)
    monkeypatch.setattr(ocr.EasyOCRAdapter, "is_available", lambda self: False)
    monkeypatch.setattr(ocr.TesseractAdapter, "is_available", lambda self: False)

    with pytest.raises(RuntimeError):
        get_ocr_adapter(allow_null=False)


def test_get_ocr_adapter_prefer_name(monkeypatch):
    """prefer='null' should always work even if others are available."""
    adapter = get_ocr_adapter(prefer="null")
    assert adapter.name == "null"


def test_get_ocr_adapter_unknown_engine_raises():
    with pytest.raises(RuntimeError):
        get_ocr_adapter(prefer="definitely_not_a_real_engine")


def test_get_ocr_adapter_picks_highest_priority(monkeypatch):
    """RapidOCR should be preferred over others if both available."""
    import src.audio.ocr as ocr

    monkeypatch.setattr(ocr.RapidOCRAdapter, "is_available", lambda self: True)
    monkeypatch.setattr(ocr.PaddleOCRAdapter, "is_available", lambda self: True)
    monkeypatch.setattr(ocr.EasyOCRAdapter, "is_available", lambda self: True)
    monkeypatch.setattr(ocr.TesseractAdapter, "is_available", lambda self: True)

    adapter = get_ocr_adapter()
    assert adapter.name == "rapidocr"


def test_get_ocr_adapter_prefer_unavailable_raises(monkeypatch):
    import src.audio.ocr as ocr
    monkeypatch.setattr(ocr.RapidOCRAdapter, "is_available", lambda self: False)
    with pytest.raises(RuntimeError):
        get_ocr_adapter(prefer="rapidocr")
