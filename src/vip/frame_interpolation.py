"""
RIFE Frame Interpolation - VIP Pro Feature
Uses RIFE (Real-Time Intermediate Flow Estimation) to convert 30fps → 60fps.
Makes videos smoother and helps avoid Content ID fingerprinting.
Automatically downloads model from HuggingFace on first use.
"""
import subprocess
import shutil
import numpy as np
from pathlib import Path
from loguru import logger
from src.utils.retry import with_retry
from config.settings import settings


def _find_ffmpeg() -> str:
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        return ffmpeg
    fallback = r"C:\Users\huy81\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg.Essentials_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-8.1.1-essentials_build\bin\ffmpeg.exe"
    if Path(fallback).exists():
        return fallback
    raise FileNotFoundError("ffmpeg not found")


def _find_ffprobe() -> str:
    ffprobe = shutil.which("ffprobe")
    if ffprobe:
        return ffprobe
    fallback = r"C:\Users\huy81\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg.Essentials_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-8.1.1-essentials_build\bin\ffprobe.exe"
    if Path(fallback).exists():
        return fallback
    raise FileNotFoundError("ffprobe not found")

try:
    import torch
    import torch.nn.functional as F
    _HAS_TORCH = True
except ImportError:
    _HAS_TORCH = False

try:
    import cv2
except ImportError:
    cv2 = None


RIFE_MODEL_REPO = "Alexxy/rife-wrapper"
RIFE_MODEL_NAME = "rife4"


class FrameInterpolator:
    """
    Frame interpolation using RIFE model.
    Doubles frame rate: 30fps → 60fps, 24fps → 48fps, etc.
    """

    def __init__(self):
        self.processed_dir = Path(settings.processed_dir)
        self._model = None
        self._device = "cuda" if _HAS_TORCH and torch.cuda.is_available() else "cpu"
        self.ffmpeg_path = _find_ffmpeg()
        self.ffprobe_path = _find_ffprobe()

    def _load_model(self):
        """Download and load RIFE model on first use."""
        if self._model is not None:
            return

        if not _HAS_TORCH:
            raise RuntimeError("PyTorch is required for RIFE frame interpolation")

        logger.info(f"Loading RIFE model on {self._device}...")
        try:
            self._model = torch.hub.load(RIFE_MODEL_REPO, RIFE_MODEL_NAME)
            self._model = self._model.to(self._device)
            self._model.eval()
            logger.info("RIFE model loaded successfully")
        except Exception as e:
            logger.warning(f"PyTorch Hub RIFE failed ({e}), trying alternate method...")
            self._model = self._load_rife_alternate()

    def _load_rife_alternate(self):
        """Fallback: load RIFE from local files or use simple frame blending."""
        # Try downloading from HuggingFace directly
        try:
            from huggingface_hub import hf_hub_download
            model_path = hf_hub_download(
                repo_id="Alexxy/rife",
                filename="rife4.pt"
            )
            # Load as a simple model
            model = torch.jit.load(model_path, map_location=self._device)
            model.eval()
            return model
        except Exception as e:
            logger.warning(f"Alternate RIFE load failed: {e}")
            return None

    def _interpolate_frames_cv(self, frame1: np.ndarray, frame2: np.ndarray) -> np.ndarray:
        """
        Software fallback using OpenCV optical flow interpolation.
        Used when RIFE model is not available.
        """
        if cv2 is None:
            return frame1

        h, w = frame1.shape[:2]

        # Convert to grayscale for flow
        gray1 = cv2.cvtColor(frame1, cv2.COLOR_BGR2GRAY)
        gray2 = cv2.cvtColor(frame2, cv2.COLOR_BGR2GRAY)

        # Calculate optical flow
        flow = cv2.calcOpticalFlowFarneback(
            gray1, gray2, None, 0.5, 3, 15, 3, 5, 1.2, 0
        )

        # Create mesh grid
        ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)

        # Warp frame1 halfway
        mid_xs = xs + flow[..., 0] * 0.5
        mid_ys = ys + flow[..., 1] * 0.5

        # Remap
        mid_frame = cv2.remap(
            frame2, mid_xs, mid_ys,
            cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT
        )

        return mid_frame

    @with_retry(max_attempts=2)
    def interpolate(self, video_path: str, video_id: int,
                    target_fps: int = 60) -> dict:
        """
        Interpolate video to target FPS using RIFE.
        Doubles frame rate by generating intermediate frames.

        Args:
            video_path: Input video path
            video_id: Video ID
            target_fps: Desired output FPS (default 60)

        Returns:
            dict with output video path
        """
        video_path = Path(video_path)
        output_dir = self.processed_dir / str(video_id)
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = str(output_dir / f"interpolated_{target_fps}fps.mp4")
        temp_dir = output_dir / "interp_frames"
        temp_dir.mkdir(exist_ok=True)
        interp_dir = output_dir / "interp_output"
        interp_dir.mkdir(exist_ok=True)

        # Get input video info
        probe_cmd = [
            self.ffprobe_path, "-v", "quiet", "-show_entries",
            "stream=width,height,r_frame_rate,duration",
            "-of", "csv=p=0", str(video_path)
        ]
        probe = subprocess.run(probe_cmd, capture_output=True, text=True, timeout=30)
        info = probe.stdout.strip().split(",")

        width = int(info[0]) if len(info) > 0 else 1920
        height = int(info[1]) if len(info) > 1 else 1080
        fps_str = info[2] if len(info) > 2 else "30/1"
        # Parse fraction like "30000/1001"
        if "/" in fps_str:
            num, den = fps_str.split("/")
            source_fps = float(num) / float(den)
        else:
            source_fps = float(fps_str)
        duration = float(info[3]) if len(info) > 3 else 60

        # Calculate interpolation ratio
        ratio = target_fps / source_fps
        if ratio <= 1.0:
            logger.info(f"Video already at {target_fps}fps or higher ({source_fps}fps), no interpolation needed")
            return {"video_id": video_id, "output_path": str(video_path), "source_fps": source_fps, "target_fps": target_fps}

        logger.info(f"Interpolating {video_path.name}: {source_fps}fps → {target_fps}fps")

        # Extract frames with FFmpeg
        logger.info("Extracting frames...")
        extract_cmd = [
            self.ffmpeg_path, "-y", "-i", str(video_path),
            "-q:v", "2", "-pix_fmt", "yuv420p",
            str(temp_dir / "frame_%08d.png")
        ]
        subprocess.run(extract_cmd, capture_output=True, text=True, timeout=600)

        frame_paths = sorted(temp_dir.glob("frame_*.png"))
        if not frame_paths:
            raise RuntimeError("No frames extracted from video")

        total_frames = len(frame_paths)
        logger.info(f"Extracted {total_frames} frames. Interpolating...")

        # Try RIFE model
        rife_available = False
        try:
            self._load_model()
            rife_available = self._model is not None
        except Exception as e:
            logger.warning(f"RIFE model unavailable: {e}")
            rife_available = False

        # Process frame pairs
        output_count = 0
        for i in range(total_frames - 1):
            if rife_available:
                try:
                    frame1 = cv2.imread(str(frame_paths[i]))
                    frame2 = cv2.imread(str(frame_paths[i + 1]))
                    if frame1 is None or frame2 is None:
                        continue

                    # Convert to tensor
                    img1 = torch.from_numpy(frame1).float().permute(2, 0, 1).unsqueeze(0) / 255.0
                    img2 = torch.from_numpy(frame2).float().permute(2, 0, 1).unsqueeze(0) / 255.0
                    img1 = img1.to(self._device)
                    img2 = img2.to(self._device)

                    # Pad to multiple of 32
                    _, _, h, w = img1.shape
                    pad_h = (32 - h % 32) % 32
                    pad_w = (32 - w % 32) % 32
                    if pad_h > 0 or pad_w > 0:
                        img1 = F.pad(img1, (0, pad_w, 0, pad_h), mode='reflect')
                        img2 = F.pad(img2, (0, pad_w, 0, pad_h), mode='reflect')

                    # Interpolate with RIFE
                    with torch.no_grad():
                        mid = self._model(img1, img2)

                    # Crop back
                    if pad_h > 0 or pad_w > 0:
                        mid = mid[:, :, :h, :w]

                    # Convert to numpy
                    mid_np = mid.squeeze(0).permute(1, 2, 0).cpu().numpy() * 255
                    mid_np = np.clip(mid_np, 0, 255).astype(np.uint8)

                    # Save: frame1, mid, frame2 (creates smooth transition)
                    cv2.imwrite(str(interp_dir / f"frame_{output_count:08d}.png"), frame1)
                    output_count += 1
                    cv2.imwrite(str(interp_dir / f"frame_{output_count:08d}.png"), mid_np)
                    output_count += 1

                except Exception as e:
                    logger.warning(f"RIFE interpolation failed at frame {i}: {e}")
                    # Fallback to OpenCV
                    frame1 = cv2.imread(str(frame_paths[i]))
                    frame2 = cv2.imread(str(frame_paths[i + 1]))
                    if frame1 is None or frame2 is None:
                        continue
                    mid = self._interpolate_frames_cv(frame1, frame2)
                    cv2.imwrite(str(interp_dir / f"frame_{output_count:08d}.png"), frame1)
                    output_count += 1
                    cv2.imwrite(str(interp_dir / f"frame_{output_count:08d}.png"), mid)
                    output_count += 1
            else:
                # OpenCV fallback
                frame1 = cv2.imread(str(frame_paths[i]))
                frame2 = cv2.imread(str(frame_paths[i + 1]))
                if frame1 is None or frame2 is None:
                    continue
                mid = self._interpolate_frames_cv(frame1, frame2)
                cv2.imwrite(str(interp_dir / f"frame_{output_count:08d}.png"), frame1)
                output_count += 1
                cv2.imwrite(str(interp_dir / f"frame_{output_count:08d}.png"), mid)
                output_count += 1

            if (i + 1) % 100 == 0:
                logger.info(f"  Interpolated {i + 1}/{total_frames} frames")

        # Write last frame
        if total_frames > 0:
            last = cv2.imread(str(frame_paths[-1]))
            if last is not None:
                cv2.imwrite(str(interp_dir / f"frame_{output_count:08d}.png"), last)
                output_count += 1

        # Re-encode to video
        logger.info(f"Re-encoding {output_count} frames to {target_fps}fps...")
        encode_cmd = [
            self.ffmpeg_path, "-y",
            "-framerate", str(target_fps),
            "-i", str(interp_dir / "frame_%08d.png"),
            "-i", str(video_path),  # Original audio
            "-c:v", "libx264", "-preset", "fast", "-crf", "18",
            "-c:a", "copy",
            "-map", "0:v:0", "-map", "1:a:0",
            "-shortest",
            output_path,
        ]
        result = subprocess.run(encode_cmd, capture_output=True, text=True, timeout=600)

        # Cleanup temp frames
        import shutil
        shutil.rmtree(str(temp_dir), ignore_errors=True)
        shutil.rmtree(str(interp_dir), ignore_errors=True)

        if result.returncode != 0 or not Path(output_path).exists():
            raise RuntimeError(f"Frame interpolation re-encode failed: {result.stderr}")

        size_mb = Path(output_path).stat().st_size / (1024 * 1024)
        logger.info(f"Interpolation complete: {output_path} ({size_mb:.1f} MB)")
        return {
            "video_id": video_id,
            "output_path": output_path,
            "source_fps": round(source_fps, 1),
            "target_fps": target_fps,
            "source_frames": total_frames,
            "output_frames": output_count,
            "file_size_mb": round(size_mb, 1),
        }


frame_interpolator = FrameInterpolator()
