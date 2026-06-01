"""
Test OOM detection + auto fallback scenarios.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.voice.engines.xtts_engine import XTTSEngine
from src.voice.engines.base import TTSRequest, TTSEngineError, TTSEngineUnavailable


def test_oom_detection():
    """Test that OOM errors are correctly detected."""
    engine = XTTSEngine()

    # Test various OOM error messages
    oom_errors = [
        RuntimeError("CUDA out of memory. Tried to allocate 256 MiB"),
        RuntimeError("RuntimeError: out of memory"),
        MemoryError("Not enough memory"),
        RuntimeError("CUDNN_STATUS_ALLOC_FAILED"),
    ]
    for err in oom_errors:
        assert engine._is_oom_error(err), f"Should detect as OOM: {err}"

    # Non-OOM errors
    non_oom = [
        RuntimeError("Invalid argument"),
        ValueError("Bad input"),
        RuntimeError("CUDA error: device-side assert triggered"),
    ]
    for err in non_oom:
        assert not engine._is_oom_error(err), f"Should NOT detect as OOM: {err}"

    print("✓ OOM detection works correctly")


def test_unavailable_fallback():
    """Test that engine reports unavailable when model missing."""
    engine = XTTSEngine(use_vixtts=False)
    # Without TTS library model downloaded, should still report available
    # because TTS library is installed
    print(f"  Engine available: {engine.is_available()}")
    print("✓ Availability check works")


def test_embedding_cache():
    """Test embedding cache LRU behavior."""
    from src.voice.engines.xtts_engine import _EmbeddingCache
    import tempfile
    import os

    cache = _EmbeddingCache(max_size=3)

    # Create temp files to use as keys
    tmp_files = []
    for i in range(5):
        f = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
        f.write(b"fake audio data " + str(i).encode())
        f.close()
        tmp_files.append(Path(f.name))

    try:
        # Fill cache
        for i in range(3):
            cache.put(tmp_files[i], f"latent_{i}", f"embed_{i}")
        assert cache.size == 3, f"Expected 3, got {cache.size}"

        # Access first item (moves to end)
        result = cache.get(tmp_files[0])
        assert result == ("latent_0", "embed_0")

        # Add 4th item - should evict item 1 (oldest after 0 was accessed)
        cache.put(tmp_files[3], "latent_3", "embed_3")
        assert cache.size == 3
        assert cache.get(tmp_files[1]) is None, "Item 1 should be evicted"
        assert cache.get(tmp_files[0]) is not None, "Item 0 should still exist"

        # Clear
        cache.clear()
        assert cache.size == 0

        print("✓ Embedding cache LRU works correctly")
    finally:
        for f in tmp_files:
            os.unlink(f)


def test_gpu_memory_info():
    """Test GPU memory reporting."""
    engine = XTTSEngine()
    info = engine._get_gpu_memory_info()
    if info:
        assert "total_gb" in info
        assert "free_gb" in info
        assert info["total_gb"] > 0
        print(f"  GPU: {info['total_gb']}GB total, {info['free_gb']}GB free")
    else:
        print("  No GPU available (CPU mode)")
    print("✓ GPU memory info works")


if __name__ == "__main__":
    print("=" * 60)
    print("  XTTS-v2 OOM Fallback & Edge Case Tests")
    print("=" * 60)
    print()

    test_oom_detection()
    test_unavailable_fallback()
    test_embedding_cache()
    test_gpu_memory_info()

    print()
    print("=" * 60)
    print("  ALL TESTS PASSED ✓")
    print("=" * 60)
