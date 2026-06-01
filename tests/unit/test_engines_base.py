"""Unit tests for src/voice/engines/base.py (contract + base behaviour).

Không load model thật; dùng một `_MockEngine` kế thừa BaseTTSEngine để test
validate + timing + lifecycle.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from src.voice.engines.base import (
    BaseTTSEngine,
    TTSCapabilities,
    TTSEngineError,
    TTSRequest,
    TTSResult,
)


class _MockEngine(BaseTTSEngine):
    capabilities = TTSCapabilities(
        name="mock",
        supports_voice_cloning=False,
        supports_languages=("vi", "en"),
        requires_gpu=False,
    )

    def __init__(self, fail: bool = False, **kwargs):
        super().__init__(**kwargs)
        self._fail = fail

    def _synthesize(self, request: TTSRequest) -> TTSResult:
        if self._fail:
            raise RuntimeError("boom")
        request.output_path.write_bytes(b"RIFF" + b"\x00" * 200)
        return TTSResult(
            output_path=request.output_path,
            engine="",  # intentionally empty → base should fill in
            duration_seconds=1.23,
        )


def test_request_validate_rejects_empty_text():
    req = TTSRequest(text="", output_path=Path("out.wav"))
    with pytest.raises(ValueError):
        req.validate()


def test_request_validate_rejects_non_positive_speed():
    req = TTSRequest(text="hi", output_path=Path("out.wav"), speed=0)
    with pytest.raises(ValueError):
        req.validate()


def test_synthesize_fills_engine_name_and_elapsed(tmp_path: Path):
    eng = _MockEngine()
    out = tmp_path / "out.wav"
    req = TTSRequest(text="hello", output_path=out)

    result = eng.synthesize(req)
    assert result.engine == "mock"  # base.synthesize fills name from capabilities
    assert result.elapsed_seconds > 0
    assert result.output_path == out
    assert out.exists()


def test_synthesize_wraps_generic_errors_in_engine_error(tmp_path: Path):
    eng = _MockEngine(fail=True)
    req = TTSRequest(text="hi", output_path=tmp_path / "x.wav")
    with pytest.raises(TTSEngineError) as exc_info:
        eng.synthesize(req)
    # The error string mentions engine name and wrapped original
    assert "mock" in str(exc_info.value)
    assert "boom" in str(exc_info.value)


def test_supports_language_empty_tuple_accepts_all():
    class _AnyLangEngine(BaseTTSEngine):
        capabilities = TTSCapabilities(name="any", supports_languages=())

        def _synthesize(self, request):  # noqa: ARG002
            raise NotImplementedError

    e = _AnyLangEngine()
    assert e.supports_language("vi")
    assert e.supports_language("xx")


def test_supports_language_constrains_to_tuple():
    eng = _MockEngine()
    assert eng.supports_language("vi")
    assert not eng.supports_language("zh")


def test_name_property_mirrors_capabilities_name():
    assert _MockEngine().name == "mock"


def test_default_is_available_returns_true():
    assert _MockEngine().is_available() is True


def test_base_output_directory_is_auto_created(tmp_path: Path):
    eng = _MockEngine()
    nested = tmp_path / "a" / "b" / "c.wav"
    req = TTSRequest(text="hi", output_path=nested)
    eng.synthesize(req)
    assert nested.exists()
