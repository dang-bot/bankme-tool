"""
Lip-sync Module - VIP Pro Feature
Uses Wav2Lip to synchronize lip movements with new dubbed audio.
Automatically downloads Wav2Lip model if not present.
"""
import subprocess
import urllib.request
import zipfile
import os
from pathlib import Path
from loguru import logger
from src.utils.retry import with_retry
from config.settings import settings


WAV2LIP_URL = "https://github.com/justinjohn0306/Wav2Lip/archive/refs/heads/master.zip"
WAV2LIP_MODEL_URL = "https://github.com/justinjohn0306/Wav2Lip/releases/download/v1.0/wav2lip_gan.pth"
WAV2LIP_DIR = Path("models/wav2lip")
WAV2LIP_CHECKPOINT = WAV2LIP_DIR / "wav2lip_gan.pth"
WAV2LIP_INFERENCE = WAV2LIP_DIR / "inference.py"
FACE_DETECTOR_URL = "https://github.com/justinjohn0306/Wav2Lip/raw/master/face_detection/detection/sfd/s3fd.pth"
SFD_DIR = Path("models/wav2lip/face_detection/detection/sfd")


class LipSyncer:
    """Synchronizes lip movements with dubbed audio using Wav2Lip."""

    def __init__(self):
        self.processed_dir = Path(settings.processed_dir)
        self._model_ready = False

    def _download_wav2lip(self):
        """Download Wav2Lip repo and model if not present."""
        WAV2LIP_DIR.mkdir(parents=True, exist_ok=True)

        if WAV2LIP_CHECKPOINT.exists() and WAV2LIP_INFERENCE.exists():
            self._model_ready = True
            return

        logger.info("Downloading Wav2Lip model (first time setup)...")

        # Download Wav2Lip repo
        zip_path = WAV2LIP_DIR / "wav2lip.zip"
        if not WAV2LIP_INFERENCE.exists():
            logger.info(f"Downloading Wav2Lip source from {WAV2LIP_URL}...")
            urllib.request.urlretrieve(WAV2LIP_URL, zip_path)
            with zipfile.ZipFile(zip_path, 'r') as zf:
                zf.extractall(WAV2LIP_DIR)
            # Move contents up one level
            extracted = WAV2LIP_DIR / "Wav2Lip-master"
            if extracted.exists():
                for item in extracted.iterdir():
                    dest = WAV2LIP_DIR / item.name
                    if not dest.exists():
                        item.rename(dest)
                import shutil
                shutil.rmtree(extracted, ignore_errors=True)
            zip_path.unlink(missing_ok=True)
            logger.info("Wav2Lip source downloaded")

        # Download model checkpoint
        if not WAV2LIP_CHECKPOINT.exists():
            logger.info(f"Downloading Wav2Lip model (350MB)...")
            urllib.request.urlretrieve(WAV2LIP_MODEL_URL, WAV2LIP_CHECKPOINT)
            logger.info("Wav2Lip model downloaded")

        # Download face detector model
        SFD_DIR.mkdir(parents=True, exist_ok=True)
        sfd_path = SFD_DIR / "s3fd.pth"
        if not sfd_path.exists():
            try:
                logger.info("Downloading face detector model...")
                urllib.request.urlretrieve(FACE_DETECTOR_URL, sfd_path)
            except Exception as e:
                logger.warning(f"Face detector download failed ({e}), using s3fd default")

        self._model_ready = True
        logger.info("Wav2Lip setup complete!")

    def enhance_face(self, video_path: str, output_path: str) -> str:
        """Enhances the resolution of faces in the generated video using GFPGAN CLI if available."""
        logger.info("Running Face Restoration on the generated lip-sync video...")
        import shutil

        # GFPGAN command
        gfpgan_cmd = [
            "python", "-m", "gfpgan",
            "-i", video_path,
            "-o", str(Path(output_path).parent),
            "-v", "1.4",
            "-s", "2",
        ]
        
        try:
            logger.info("Attempting to run GFPGAN face enhancer...")
            res = subprocess.run(gfpgan_cmd, capture_output=True, text=True, timeout=600)
            if res.returncode == 0:
                logger.info("GFPGAN Face Restoration completed successfully.")
                enhanced_path = Path(output_path).parent / "results" / Path(video_path).name
                if enhanced_path.exists():
                    shutil.copy2(enhanced_path, output_path)
                    return output_path
        except Exception as e:
            logger.warning(f"GFPGAN restoration failed or not installed: {e}")

        logger.info("Face enhancement skipped or not installed, using standard Wav2Lip output.")
        return video_path

    @with_retry(max_attempts=2)
    def sync_lips(self, video_path: str, audio_path: str, video_id: int,
                  resize_factor: int = 1, nosmooth: bool = True,
                  face_restoration: bool = True) -> dict:
        """
        Apply lip-sync to video using Wav2Lip with automatic model download.

        Args:
            video_path: Input video (face visible)
            audio_path: New dubbed audio
            video_id: Video ID
            resize_factor: 1=full, 2=half (faster), 4=quarter (fastest)
            nosmooth: Skip face detection smoothing (faster)
            face_restoration: Enhance face resolution after lip-sync

        Returns:
            dict with output video path
        """
        self._download_wav2lip()

        output_dir = self.processed_dir / str(video_id)
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = str(output_dir / "lipsync.mp4")

        if not WAV2LIP_CHECKPOINT.exists():
            raise FileNotFoundError(
                f"Wav2Lip checkpoint not found at {WAV2LIP_CHECKPOINT}. "
                "Run again to trigger auto-download."
            )

        # Wav2Lip inference command
        cmd = [
            "python", str(WAV2LIP_INFERENCE),
            "--checkpoint_path", str(WAV2LIP_CHECKPOINT),
            "--face", video_path,
            "--audio", audio_path,
            "--outfile", output_path,
            "--resize_factor", str(resize_factor),
        ]
        if nosmooth:
            cmd.append("--nosmooth")

        # Add face detector path if available
        sfd_path = SFD_DIR / "s3fd.pth"
        if sfd_path.exists():
            cmd.extend(["--face_det_batch_size", "4"])

        logger.info(f"Running Wav2Lip for video {video_id}...")
        logger.info(f"  Video: {video_path}")
        logger.info(f"  Audio: {audio_path}")

        result = subprocess.run(
            cmd, capture_output=True, text=True,
            cwd=str(WAV2LIP_DIR), timeout=900
        )

        if result.returncode != 0:
            error_msg = result.stderr[-500:] if result.stderr else "Unknown error"
            logger.error(f"Wav2Lip failed: {error_msg}")
            # Try with resize_factor=2 for lower memory usage
            if resize_factor == 1:
                logger.info("Retrying with resize_factor=2 (lower memory)...")
                return self.sync_lips(video_path, audio_path, video_id,
                                       resize_factor=2, nosmooth=nosmooth,
                                       face_restoration=face_restoration)
            raise RuntimeError(f"Wav2Lip failed: {error_msg}")

        if not Path(output_path).exists():
            raise RuntimeError("Wav2Lip output not found")

        # Apply face restoration if requested
        if face_restoration:
            output_path = self.enhance_face(output_path, output_path)

        size_mb = Path(output_path).stat().st_size / (1024 * 1024)
        logger.info(f"Lip-sync complete: {output_path} ({size_mb:.1f} MB)")
        return {
            "video_id": video_id,
            "output_path": output_path,
            "file_size_mb": round(size_mb, 1),
        }


lip_syncer = LipSyncer()
