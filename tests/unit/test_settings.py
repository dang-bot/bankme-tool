"""Unit tests cho config/settings.py (không I/O, không mạng)."""
from __future__ import annotations

from config.settings import Settings


def test_priority_list_default_no_duplicates():
    s = Settings(tts_engine_priority="piper,piper,edge_tts, gtts ,, f5_tts")
    assert s.tts_engine_priority_list == ["piper", "edge_tts", "gtts", "f5_tts"]


def test_priority_list_empty_fallback():
    s = Settings(tts_engine_priority="")
    assert s.tts_engine_priority_list == []


def test_priority_list_is_lowercased():
    s = Settings(tts_engine_priority="PIPER, Edge_TTS, GTTS")
    assert s.tts_engine_priority_list == ["piper", "edge_tts", "gtts"]


def test_default_settings_sane():
    s = Settings()
    # Các field tối thiểu phải có giá trị mặc định hợp lệ
    assert s.download_dir
    assert s.processed_dir
    assert s.output_dir
    assert s.models_dir
    assert s.voice_clone_model in {"gtts", "edge_tts", "xtts_v2", "piper"}
