"""
Test XTTS-v2 Vietnamese voice cloning end-to-end.
Dùng reference audio từ viXTTS model samples.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.voice.engines.xtts_engine import get_xtts_engine
from src.voice.engines.base import TTSRequest


def main():
    # Setup
    model_dir = Path("models/xtts_v2")
    output_dir = Path("data/output")
    output_dir.mkdir(parents=True, exist_ok=True)

    # Find a reference audio from the downloaded model samples
    ref_candidates = list(model_dir.glob("*.wav"))
    if not ref_candidates:
        print("ERROR: No reference .wav files found in models/xtts_v2/")
        sys.exit(1)

    reference_audio = ref_candidates[0]  # Use first available sample
    print(f"Reference audio: {reference_audio.name}")

    # Test text
    test_text = "Xin chào, đây là bài test giọng nói tiếng Việt bằng mô hình XTTS phiên bản hai."
    output_path = output_dir / "test_xtts_v2_vietnamese.wav"

    # Get engine
    engine = get_xtts_engine()
    print(f"Engine available: {engine.is_available()}")
    print(f"GPU memory before: {engine._get_gpu_memory_info()}")

    # Warmup (load model)
    print("\nLoading model...")
    t0 = time.time()
    engine.warmup()
    print(f"Model loaded in {time.time() - t0:.1f}s")
    print(f"GPU memory after load: {engine._get_gpu_memory_info()}")

    # Synthesize
    print(f"\nSynthesizing: '{test_text[:50]}...'")
    request = TTSRequest(
        text=test_text,
        output_path=output_path,
        language="vi",
        gender="male",
        reference_audio=reference_audio,
        speed=1.0,
    )

    t0 = time.time()
    result = engine.synthesize(request)
    elapsed = time.time() - t0

    print(f"\n{'='*60}")
    print(f"  RESULT")
    print(f"{'='*60}")
    print(f"  Output: {result.output_path}")
    print(f"  Duration: {result.duration_seconds:.2f}s")
    print(f"  Synth time: {elapsed:.2f}s")
    print(f"  RTF: {elapsed / max(result.duration_seconds, 0.1):.2f}x")
    print(f"  Engine: {result.engine}")
    print(f"  Voice ID: {result.voice_id}")
    print(f"  Metadata: {result.metadata}")
    print(f"  GPU memory after synth: {engine._get_gpu_memory_info()}")
    print(f"{'='*60}")

    # Test embedding cache
    print(f"\nEmbedding cache size: {engine._embedding_cache.size}")
    print("Running second synthesis (should use cached embedding)...")
    
    output_path2 = output_dir / "test_xtts_v2_vietnamese_2.wav"
    request2 = TTSRequest(
        text="Đây là câu thứ hai để kiểm tra bộ nhớ đệm giọng nói.",
        output_path=output_path2,
        language="vi",
        gender="male",
        reference_audio=reference_audio,
        speed=1.0,
    )
    t0 = time.time()
    result2 = engine.synthesize(request2)
    elapsed2 = time.time() - t0
    print(f"  Second synth: {elapsed2:.2f}s (cache hit = faster embedding)")
    print(f"  Embedding cache size: {engine._embedding_cache.size}")

    # Cleanup
    engine.unload()
    print(f"\nGPU memory after unload: {engine._get_gpu_memory_info()}")
    print("\n✓ XTTS-v2 Vietnamese test PASSED!")


if __name__ == "__main__":
    main()
