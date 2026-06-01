"""
Download viXTTS model (Vietnamese fine-tuned XTTS-v2) from HuggingFace.

Model: capleaf/viXTTS (~2GB)
  - Fine-tuned from XTTS-v2.0.3
  - Expanded tokenizer for Vietnamese
  - Trained on viVoice dataset

Usage:
    python scripts/download_xtts_model.py
    python scripts/download_xtts_model.py --model coqui/XTTS-v2  # original model

Requires:
    pip install huggingface_hub
"""
import argparse
import sys
import time
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config.settings import settings


def download_model(repo_id: str, target_dir: str, force: bool = False):
    """Download model from HuggingFace Hub."""
    try:
        from huggingface_hub import snapshot_download
    except ImportError:
        print("ERROR: huggingface_hub not installed.")
        print("  pip install huggingface_hub")
        sys.exit(1)

    target = Path(target_dir)
    target.mkdir(parents=True, exist_ok=True)

    # Check if already downloaded
    config_file = target / "config.json"
    if config_file.exists() and not force:
        print(f"✓ Model already exists at: {target}")
        print(f"  Use --force to re-download")
        return

    print(f"Downloading model: {repo_id}")
    print(f"Target directory: {target}")
    print(f"This may take a while (~2GB)...")
    print()

    t0 = time.time()
    try:
        snapshot_download(
            repo_id=repo_id,
            local_dir=str(target),
            local_dir_use_symlinks=False,
            resume_download=True,
        )
    except Exception as e:
        print(f"\nERROR: Download failed: {e}")
        print("\nTroubleshooting:")
        print("  1. Check internet connection")
        print("  2. Try: huggingface-cli login (if repo is gated)")
        print("  3. Check disk space (need ~2GB free)")
        sys.exit(1)

    elapsed = time.time() - t0
    print(f"\n✓ Download complete in {elapsed:.0f}s")
    print(f"  Location: {target}")

    # Verify key files
    expected_files = ["config.json"]
    missing = [f for f in expected_files if not (target / f).exists()]
    if missing:
        print(f"\n⚠ Warning: Missing expected files: {missing}")
    else:
        print(f"  All key files present ✓")

    # Check for model checkpoint
    pth_files = list(target.glob("*.pth"))
    safetensor_files = list(target.glob("*.safetensors"))
    if pth_files or safetensor_files:
        total_size = sum(f.stat().st_size for f in pth_files + safetensor_files)
        print(f"  Model weights: {total_size / (1024**3):.2f} GB")
    else:
        print("  ⚠ No .pth or .safetensors files found — model may be incomplete")


def main():
    parser = argparse.ArgumentParser(
        description="Download XTTS-v2 Vietnamese model"
    )
    parser.add_argument(
        "--model",
        default="capleaf/viXTTS",
        help="HuggingFace model repo (default: capleaf/viXTTS)",
    )
    parser.add_argument(
        "--target",
        default=None,
        help=f"Target directory (default: {settings.xtts_v2_dir})",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force re-download even if model exists",
    )
    args = parser.parse_args()

    target = args.target or settings.xtts_v2_dir
    download_model(args.model, target, force=args.force)

    print("\n" + "=" * 60)
    print("Next steps:")
    print("  1. Ensure coqui-tts is installed:")
    print("     pip install coqui-tts")
    print("  2. Test the engine:")
    print("     python -c \"from src.voice.engines.xtts_engine import get_xtts_engine; "
          "e = get_xtts_engine(); print(e.status)\"")
    print("=" * 60)


if __name__ == "__main__":
    main()
