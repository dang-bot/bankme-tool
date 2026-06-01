"""Unit test cho PiperTTSEngine.resolve_voice (không load model, không I/O)."""
from __future__ import annotations

from pathlib import Path

import pytest

from src.voice.engines.base import TTSRequest
from src.voice.engines.piper_engine import PiperTTSEngine


@pytest.fixture
def engine(monkeypatch) -> PiperTTSEngine:
    """Tạo engine với fake model index, không thực sự tải ONNX."""
    fake_models = {
        "my_tam":     {"slug": "my_tam",     "gender": "female", "onnx_path": "X", "config_path": "X"},
        "ngoc_ngan":  {"slug": "ngoc_ngan",  "gender": "female", "onnx_path": "X", "config_path": "X"},
        "tran_thanh": {"slug": "tran_thanh", "gender": "male",   "onnx_path": "X", "config_path": "X"},
        "viet_thao":  {"slug": "viet_thao",  "gender": "male",   "onnx_path": "X", "config_path": "X"},
    }
    e = PiperTTSEngine.__new__(PiperTTSEngine)
    e._use_cuda = False
    e._default_gender = "female"
    e._voice_map = {
        "voices": {},
        "default_by_gender": {
            "male": ["tran_thanh", "viet_thao"],
            "female": ["my_tam", "ngoc_ngan"],
        },
        "fallback_order": ["my_tam"],
    }
    e._models = fake_models
    # Bypass file existence check
    monkeypatch.setattr(Path, "exists", lambda self: True)
    return e


def test_resolve_voice_explicit_voice_id(engine):
    req = TTSRequest(text="x", output_path=Path("x.wav"), voice_id="viet_thao")
    assert engine.resolve_voice(req) == "viet_thao"


def test_resolve_voice_by_gender_female(engine):
    req = TTSRequest(text="x", output_path=Path("x.wav"), gender="female")
    assert engine.resolve_voice(req) == "my_tam"


def test_resolve_voice_by_gender_male(engine):
    req = TTSRequest(text="x", output_path=Path("x.wav"), gender="male")
    assert engine.resolve_voice(req) == "tran_thanh"


def test_resolve_voice_auto_defaults_to_female(engine):
    req = TTSRequest(text="x", output_path=Path("x.wav"), gender="auto")
    assert engine.resolve_voice(req) == "my_tam"  # engine._default_gender = female


def test_resolve_voice_speaker_map(engine):
    req = TTSRequest(
        text="x", output_path=Path("x.wav"),
        gender="male",
        extra={"speaker_id": "SPEAKER_1", "speaker_to_slug": {"SPEAKER_1": "viet_thao"}},
    )
    # speaker_to_slug ưu tiên hơn gender fallback
    assert engine.resolve_voice(req) == "viet_thao"


def test_list_voices_by_gender(engine):
    assert set(engine.list_voices_by_gender("female")) == {"my_tam", "ngoc_ngan"}
    assert set(engine.list_voices_by_gender("male")) == {"tran_thanh", "viet_thao"}
