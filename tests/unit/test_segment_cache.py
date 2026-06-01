"""Unit tests for src/voice/segment_cache.py."""
from __future__ import annotations

import wave
from pathlib import Path

import pytest

from src.voice.segment_cache import SegmentCache


def _make_dummy_wav(path: Path, seconds: float = 0.1, rate: int = 22050) -> Path:
    """Create a tiny valid WAV file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    n_frames = int(seconds * rate)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(b"\x00\x00" * n_frames)
    return path


@pytest.fixture
def cache_factory(monkeypatch, tmp_path):
    """Build a SegmentCache whose data dir is redirected to tmp_path."""
    # Redirect settings.processed_dir
    from config import settings as settings_module

    monkeypatch.setattr(
        settings_module.settings, "processed_dir", str(tmp_path), raising=False
    )

    def _factory(max_age_hours: float = 72.0) -> SegmentCache:
        return SegmentCache(max_age_hours=max_age_hours)

    return _factory


def test_cache_miss_returns_none(cache_factory):
    cache = cache_factory()
    assert cache.get(
        video_id=1, text="hello", language="vi", engine="piper"
    ) is None
    assert cache.stats["hits"] == 0
    assert cache.stats["misses"] == 1


def test_cache_put_then_get_hit(cache_factory, tmp_path):
    cache = cache_factory()
    src = _make_dummy_wav(tmp_path / "src.wav")

    stored = cache.put(
        video_id=1, text="hello", language="vi", engine="piper",
        source_path=src, voice_id="my_tam",
    )
    assert stored.exists()

    got = cache.get(
        video_id=1, text="hello", language="vi", engine="piper",
        voice_id="my_tam",
    )
    assert got is not None
    assert got == stored
    assert cache.stats["hits"] == 1


def test_different_text_produces_different_cache_key(cache_factory, tmp_path):
    cache = cache_factory()
    src = _make_dummy_wav(tmp_path / "src.wav")
    cache.put(video_id=1, text="hello", language="vi", engine="piper",
              source_path=src)
    # Different text → miss
    got = cache.get(video_id=1, text="bye", language="vi", engine="piper")
    assert got is None


def test_different_engine_produces_different_key(cache_factory, tmp_path):
    cache = cache_factory()
    src = _make_dummy_wav(tmp_path / "src.wav")
    cache.put(video_id=1, text="hi", language="vi", engine="piper",
              source_path=src)
    # Different engine → miss
    got = cache.get(video_id=1, text="hi", language="vi", engine="edge_tts")
    assert got is None


def test_invalidate_clears_video_cache(cache_factory, tmp_path):
    cache = cache_factory()
    src = _make_dummy_wav(tmp_path / "src.wav")
    cache.put(video_id=5, text="a", language="vi", engine="piper", source_path=src)
    cache.put(video_id=5, text="b", language="vi", engine="piper", source_path=src)

    n = cache.invalidate(video_id=5)
    assert n >= 2  # 2 wav + 2 meta = 4 files

    assert cache.get(video_id=5, text="a", language="vi", engine="piper") is None


def test_stale_entries_treated_as_miss(cache_factory, tmp_path, monkeypatch):
    """Entries older than max_age should count as miss."""
    cache = cache_factory(max_age_hours=0.0001)  # ~0.36 seconds
    src = _make_dummy_wav(tmp_path / "src.wav")
    cache.put(video_id=1, text="x", language="vi", engine="piper", source_path=src)

    import time
    time.sleep(0.5)

    got = cache.get(video_id=1, text="x", language="vi", engine="piper")
    assert got is None


def test_reference_audio_hash_affects_key(cache_factory, tmp_path):
    """Different reference audio should produce different cache key."""
    cache = cache_factory()
    src = _make_dummy_wav(tmp_path / "src.wav")
    ref_a = _make_dummy_wav(tmp_path / "ref_a.wav")
    ref_b = _make_dummy_wav(tmp_path / "ref_b.wav", seconds=0.2)

    cache.put(
        video_id=1, text="hi", language="vi", engine="xtts_v2",
        source_path=src, reference_audio=ref_a,
    )
    # Same text, different reference → miss
    got = cache.get(
        video_id=1, text="hi", language="vi", engine="xtts_v2",
        reference_audio=ref_b,
    )
    assert got is None


def test_empty_file_treated_as_corrupt(cache_factory, tmp_path):
    """File smaller than 100 bytes is treated as invalid."""
    cache = cache_factory()
    src = tmp_path / "tiny.wav"
    src.write_bytes(b"RIFF")  # 4 bytes only

    cache.put(video_id=1, text="x", language="vi", engine="piper", source_path=src)
    got = cache.get(video_id=1, text="x", language="vi", engine="piper")
    assert got is None


def test_stats_hit_rate(cache_factory, tmp_path):
    cache = cache_factory()
    src = _make_dummy_wav(tmp_path / "src.wav")

    cache.get(video_id=1, text="a", language="vi", engine="piper")  # miss
    cache.put(video_id=1, text="a", language="vi", engine="piper", source_path=src)
    cache.get(video_id=1, text="a", language="vi", engine="piper")  # hit

    stats = cache.stats
    assert stats["hits"] == 1
    assert stats["misses"] == 1
    assert stats["hit_rate"] == 0.5
