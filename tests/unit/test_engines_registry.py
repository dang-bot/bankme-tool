"""Unit tests for src/voice/engines/registry.py.

Không load model thật; inject các mock engine vào registry._engines.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from src.voice.engines.base import (
    BaseTTSEngine,
    TTSCapabilities,
    TTSEngineError,
    TTSEngineUnavailable,
    TTSRequest,
    TTSResult,
)
from src.voice.engines.registry import TTSEngineRegistry


def _make_engine(
    name: str,
    available: bool = True,
    supports_languages: tuple = ("vi",),
    supports_voice_cloning: bool = False,
    fail_with: type[Exception] | None = None,
) -> BaseTTSEngine:
    """Build a minimal fake engine."""

    class _Fake(BaseTTSEngine):
        capabilities = TTSCapabilities(
            name=name,
            supports_languages=supports_languages,
            supports_voice_cloning=supports_voice_cloning,
        )

        def is_available(self) -> bool:
            return available

        def _synthesize(self, request: TTSRequest) -> TTSResult:
            if fail_with is not None:
                raise fail_with(f"{name} error")
            request.output_path.write_bytes(b"RIFF" + b"\x00" * 200)
            return TTSResult(
                output_path=request.output_path,
                engine=name,
                duration_seconds=0.5,
            )

    return _Fake()


@pytest.fixture
def registry(monkeypatch):
    """Empty registry pre-marked initialized so `_register_engines` is skipped."""
    r = TTSEngineRegistry()
    r._initialized = True  # bypass lazy init
    r._engines = {}

    # Stub settings priority
    def _priority_stub(self_):
        return ["xtts_v2", "piper", "edge_tts"]

    monkeypatch.setattr(
        TTSEngineRegistry, "priority_order",
        property(_priority_stub), raising=False,
    )
    return r


def test_registry_picks_highest_priority_available(registry, tmp_path: Path):
    registry._engines["piper"] = _make_engine("piper")
    registry._engines["edge_tts"] = _make_engine("edge_tts")

    req = TTSRequest(text="hi", output_path=tmp_path / "o.wav", language="vi")
    result = registry.synthesize(req)
    # xtts_v2 missing → fall to piper (next in priority)
    assert result.engine == "piper"


def test_registry_skips_unavailable_engine(registry, tmp_path: Path):
    registry._engines["piper"] = _make_engine("piper", available=False)
    registry._engines["edge_tts"] = _make_engine("edge_tts")

    req = TTSRequest(text="hi", output_path=tmp_path / "o.wav", language="vi")
    result = registry.synthesize(req)
    assert result.engine == "edge_tts"


def test_registry_fallback_on_engine_error(registry, tmp_path: Path):
    registry._engines["piper"] = _make_engine(
        "piper", fail_with=TTSEngineError
    )
    registry._engines["edge_tts"] = _make_engine("edge_tts")

    req = TTSRequest(text="hi", output_path=tmp_path / "o.wav", language="vi")
    result = registry.synthesize(req)
    assert result.engine == "edge_tts"


def test_registry_skips_when_language_not_supported(registry, tmp_path: Path):
    registry._engines["piper"] = _make_engine("piper", supports_languages=("vi",))
    registry._engines["edge_tts"] = _make_engine(
        "edge_tts", supports_languages=("vi", "en")
    )

    req = TTSRequest(text="hi", output_path=tmp_path / "o.wav", language="en")
    result = registry.synthesize(req)
    # Piper doesn't support en → skipped, edge_tts used
    assert result.engine == "edge_tts"


def test_registry_skips_non_cloning_when_reference_audio_present(registry, tmp_path: Path):
    registry._engines["piper"] = _make_engine(
        "piper", supports_voice_cloning=False
    )
    registry._engines["xtts_v2"] = _make_engine(
        "xtts_v2", supports_voice_cloning=True
    )

    ref = tmp_path / "ref.wav"
    ref.write_bytes(b"RIFF" + b"\x00" * 100)

    req = TTSRequest(
        text="hi", output_path=tmp_path / "o.wav", language="vi",
        reference_audio=ref,
    )
    result = registry.synthesize(req)
    # xtts_v2 is tried first, supports cloning → picked
    assert result.engine == "xtts_v2"


def test_registry_all_engines_fail_raises(registry, tmp_path: Path):
    registry._engines["piper"] = _make_engine(
        "piper", fail_with=TTSEngineError
    )
    registry._engines["edge_tts"] = _make_engine(
        "edge_tts", fail_with=TTSEngineUnavailable
    )

    req = TTSRequest(text="hi", output_path=tmp_path / "o.wav", language="vi")
    with pytest.raises(TTSEngineError) as exc_info:
        registry.synthesize(req)
    err = str(exc_info.value)
    assert "piper" in err and "edge_tts" in err


def test_registry_status_reports_all_engines(registry):
    registry._engines["piper"] = _make_engine("piper")
    registry._engines["edge_tts"] = _make_engine("edge_tts", available=False)

    status = registry.status
    assert "engines" in status
    assert status["engines"]["piper"]["available"] is True
    assert status["engines"]["edge_tts"]["available"] is False


def test_get_available_engines_respects_priority(registry):
    registry._engines["xtts_v2"] = _make_engine("xtts_v2", supports_voice_cloning=True)
    registry._engines["piper"] = _make_engine("piper")
    registry._engines["edge_tts"] = _make_engine("edge_tts")

    names = [e.name for e in registry.get_available_engines()]
    assert names == ["xtts_v2", "piper", "edge_tts"]


def test_get_engine_returns_specific(registry):
    registry._engines["piper"] = _make_engine("piper")
    eng = registry.get_engine("piper")
    assert eng is not None
    assert eng.name == "piper"
    assert registry.get_engine("nonexistent") is None
