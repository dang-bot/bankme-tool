"""
Hard Subtitle Remover Module
Uses FFmpeg + OpenCV + AI Inpainting (LaMa) to remove hard-burned subtitles.
"""
import subprocess
import shutil
import numpy as np
from pathlib import Path
from loguru import logger
from src.utils.retry import with_retry
from config.settings import settings


def _find_ffmpeg() -> str:
    """Find ffmpeg executable."""
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        return ffmpeg
    fallback = r"C:\Users\huy81\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg.Essentials_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-8.1.1-essentials_build\bin\ffmpeg.exe"
    if Path(fallback).exists():
        return fallback
    raise FileNotFoundError("ffmpeg not found in PATH or fallback paths")

try:
    import cv2
except ImportError:
    cv2 = None

try:
    import torch
    _HAS_TORCH = True
except ImportError:
    _HAS_TORCH = False


class HardSubRemover:
    """Detects and removes hard-burned subtitles from video frames."""

    def __init__(self):
        self.ffmpeg_path = _find_ffmpeg()
        self.processed_dir = Path(settings.processed_dir)
        # Phase 5: AI-based detector (VideoSubFinder). Falls back to heuristic
        # if binary is not installed.
        self._ai_detector = None  # lazy

    def _get_ai_detector(self):
        """Lazy-init VideoSubtitleDetector wrapper."""
        if self._ai_detector is not None:
            return self._ai_detector
        try:
            from src.audio.subtitle_detector import VideoSubtitleDetector
            det = VideoSubtitleDetector()
            self._ai_detector = det
            return det
        except Exception as e:  # noqa: BLE001
            logger.debug(f"[hardsub] AI detector init failed: {e}")
            return None

    def detect_subtitle_region(
        self,
        video_path: str,
        sample_frames: int = 30,
        force_heuristic: bool = False,
        video_id: int | None = None,
    ) -> dict:
        """
        Detect subtitle region. Phase 5: prefer VideoSubFinder AI detection,
        fall back to heuristic if binary not available or fails.

        Args:
            video_path: path to video
            sample_frames: number of frames to sample in heuristic mode
            force_heuristic: skip AI detector (for benchmarking / testing)
            video_id: passed to AI detector for output folder naming
        """
        if not force_heuristic:
            det = self._get_ai_detector()
            if det is not None and det.is_available():
                try:
                    result = det.detect(video_path, video_id=video_id)
                    if result.region:
                        logger.info(
                            f"[hardsub] VideoSubFinder region: "
                            f"y=[{result.region['y_start']}:{result.region['y_end']}], "
                            f"x=[{result.region['x_start']}:{result.region['x_end']}] "
                            f"(frames={result.frame_count})"
                        )
                        return result.region
                except Exception as e:  # noqa: BLE001
                    logger.warning(
                        f"[hardsub] VideoSubFinder failed ({e}), "
                        f"falling back to heuristic"
                    )

        return self._detect_region_heuristic(video_path, sample_frames)

    def _detect_region_heuristic(
        self, video_path: str, sample_frames: int = 30
    ) -> dict:
        """
        Heuristic fallback: detect subtitle region by sampling frames
        and accumulating edge-density heatmap. Used when VideoSubFinder
        binary is not available or fails.

        Subtitles are assumed to be in the bottom 15% of the frame.
        Returns dict with y_start, y_end, x_start, x_end.
        """
        if cv2 is None:
            raise ImportError("OpenCV is required for subtitle detection")

        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            raise RuntimeError(f"Cannot open video: {video_path}")

        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

        # Sample frames evenly across the video
        frame_indices = np.linspace(0, total_frames - 1, sample_frames, dtype=int)
        
        # Accumulate text detection heatmap
        heatmap = np.zeros((height, width), dtype=np.float32)

        for idx in frame_indices:
            cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
            ret, frame = cap.read()
            if not ret:
                continue

            # Convert to grayscale
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

            # Focus on bottom 15% where subs usually are
            bottom_region = gray[int(height * 0.85):, :]

            # Edge detection to find text (tighter params)
            edges = cv2.Canny(bottom_region, 150, 250)

            # Dilate with very small kernel for tighter detection
            kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 1))
            dilated = cv2.dilate(edges, kernel, iterations=1)

            # Add to heatmap
            heatmap[int(height * 0.85):, :] += dilated.astype(np.float32)

        cap.release()

        # Find the region with highest text density
        row_density = np.sum(heatmap, axis=1)
        threshold = np.max(row_density) * 0.7  # Higher threshold for tighter detection

        text_rows = np.where(row_density > threshold)[0]

        # Detect actual subtitle position (use the detected text region)
        if len(text_rows) > 0:
            # Use detected region with minimal padding
            y_start = max(0, text_rows[0] - 2)
            y_end = min(height, text_rows[-1] + 2)
        else:
            # Default: bottom 10% as fallback
            y_start = int(height * 0.9)
            y_end = height

        # Horizontal: cover just the subtitle area (center 60%)
        x_start = int(width * 0.2)
        x_end = int(width * 0.8)

        logger.info(f"Detected subtitle region: y=[{y_start}:{y_end}], x=[{x_start}:{x_end}]")

        return {
            "y_start": y_start,
            "y_end": y_end,
            "x_start": x_start,
            "x_end": x_end,
            "frame_height": height,
            "frame_width": width,
            "source": "heuristic",
        }

    def _inpaint_frame_opencv(self, frame: np.ndarray, mask: np.ndarray) -> np.ndarray:
        """Inpaint a single frame using OpenCV Telea algorithm."""
        if cv2 is None:
            return frame
        return cv2.inpaint(frame, mask, inpaintRadius=3, flags=cv2.INPAINT_TELEA)

    def _inpaint_with_opencv(self, video_path: str, region: dict, video_id: int) -> str:
        """Remove subtitles using OpenCV inpainting per frame (no AI model needed)."""
        if cv2 is None:
            raise ImportError("OpenCV required for inpaint method")

        output_dir = self.processed_dir / str(video_id)
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = str(output_dir / "no_hardsub_inpaint.mp4")
        temp_dir = output_dir / "inpaint_frames"
        temp_dir.mkdir(exist_ok=True)

        y1, y2 = region["y_start"], region["y_end"]
        x1, x2 = region["x_start"], region["x_end"]
        sub_h, sub_w = y2 - y1, x2 - x1

        mask = np.zeros((sub_h, sub_w), dtype=np.uint8)
        mask[:, :] = 255

        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            raise RuntimeError(f"Cannot open video: {video_path}")

        fps = cap.get(cv2.CAP_PROP_FPS)
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        frame_idx = 0

        while True:
            ret, frame = cap.read()
            if not ret:
                break

            sub_region = frame[y1:y2, x1:x2]
            inpainted = self._inpaint_frame_opencv(sub_region, mask)
            frame[y1:y2, x1:x2] = inpainted

            temp_path = str(temp_dir / f"frame_{frame_idx:08d}.png")
            cv2.imwrite(temp_path, frame)
            frame_idx += 1

            if frame_idx % 100 == 0:
                logger.info(f"  Inpainted {frame_idx}/{total_frames} frames")

        cap.release()

        if frame_idx == 0:
            raise RuntimeError("No frames extracted from video")

        cmd = [
            self.ffmpeg_path, "-y",
            "-framerate", str(fps),
            "-i", str(temp_dir / "frame_%08d.png"),
            "-i", video_path,
            "-c:v", "libx264",
            "-preset", "fast", "-crf", "18",
            "-c:a", "copy",
            "-map", "0:v:0",
            "-map", "1:a:0",
            "-shortest",
            output_path,
        ]
        subprocess.run(cmd, capture_output=True, text=True, timeout=600)

        shutil.rmtree(str(temp_dir), ignore_errors=True)

        if not Path(output_path).exists():
            raise RuntimeError("OpenCV inpainting re-encode failed")

        logger.info(f"OpenCV inpainting complete: {output_path}")
        return output_path

    @with_retry(max_attempts=2)
    def _inpaint_with_lama(self, video_path: str, region: dict, video_id: int) -> str:
        """
        Use LaMa AI model for high-quality subtitle removal.
        Falls back to OpenCV inpainting if LaMa not available.
        """
        if cv2 is None:
            raise ImportError("OpenCV required for LaMa inpainting")

        output_dir = self.processed_dir / str(video_id)
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = str(output_dir / "no_hardsub_lama.mp4")
        temp_dir = output_dir / "lama_frames"
        temp_dir.mkdir(exist_ok=True)
        inpainted_dir = output_dir / "lama_inpainted"
        inpainted_dir.mkdir(exist_ok=True)

        y1, y2 = region["y_start"], region["y_end"]
        x1, x2 = region["x_start"], region["x_end"]
        sub_h, sub_w = y2 - y1, x2 - x1

        # Extract subtitle region mask
        mask = np.zeros((sub_h, sub_w), dtype=np.uint8)
        mask[:, :] = 255

        logger.info(f"Extracting frames from {video_path}...")
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            raise RuntimeError(f"Cannot open video: {video_path}")

        fps = cap.get(cv2.CAP_PROP_FPS)
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        frame_idx = 0

        # Try loading LaMa from torch.hub
        lama_model = None
        if _HAS_TORCH:
            try:
                logger.info("Loading LaMa model from PyTorch Hub...")
                lama_model = torch.hub.load('advimman/lama', 'lama')
                lama_model = lama_model.to("cuda" if torch.cuda.is_available() else "cpu")
                lama_model.eval()
                logger.info("LaMa model loaded successfully")
            except Exception as e:
                logger.warning(f"LaMa model load failed ({e}), using OpenCV inpainting")
                lama_model = None

        logger.info(f"Inpainting {total_frames} frames (region: y=[{y1}:{y2}], x=[{x1}:{x2}])...")

        while True:
            ret, frame = cap.read()
            if not ret:
                break

            # Extract subtitle region
            sub_region = frame[y1:y2, x1:x2]

            if lama_model is not None:
                try:
                    # LaMa expects RGB, normalized to [0,1], shape (1,3,H,W)
                    import torch
                    import torch.nn.functional as F

                    sub_rgb = cv2.cvtColor(sub_region, cv2.COLOR_BGR2RGB)
                    img_t = torch.from_numpy(sub_rgb).float().permute(2, 0, 1).unsqueeze(0) / 255.0
                    mask_t = torch.from_numpy(mask).float().unsqueeze(0).unsqueeze(0) / 255.0

                    # Pad to multiples of 8
                    old_h, old_w = sub_rgb.shape[:2]
                    pad_h = (8 - old_h % 8) % 8
                    pad_w = (8 - old_w % 8) % 8
                    img_t = F.pad(img_t, (0, pad_w, 0, pad_h), mode='reflect')
                    mask_t = F.pad(mask_t, (0, pad_w, 0, pad_h), mode='reflect')

                    with torch.no_grad():
                        img_t = img_t.to(next(lama_model.parameters()).device)
                        mask_t = mask_t.to(next(lama_model.parameters()).device)
                        result = lama_model(img_t, mask_t)
                        result = result.cpu()

                    # Crop back
                    result = result[:, :, :old_h, :old_w]
                    result_np = result.squeeze(0).permute(1, 2, 0).numpy() * 255
                    result_np = np.clip(result_np, 0, 255).astype(np.uint8)
                    result_bgr = cv2.cvtColor(result_np, cv2.COLOR_RGB2BGR)

                    frame[y1:y2, x1:x2] = result_bgr
                except Exception as e:
                    logger.warning(f"LaMa frame {frame_idx} failed ({e}), using OpenCV fallback")
                    inpainted = self._inpaint_frame_opencv(sub_region, mask)
                    frame[y1:y2, x1:x2] = inpainted
            else:
                inpainted = self._inpaint_frame_opencv(sub_region, mask)
                frame[y1:y2, x1:x2] = inpainted

            # Write temp frame
            temp_path = str(inpainted_dir / f"frame_{frame_idx:08d}.png")
            cv2.imwrite(temp_path, frame)
            frame_idx += 1

            if frame_idx % 100 == 0:
                logger.info(f"  Inpainted {frame_idx}/{total_frames} frames")

        cap.release()

        if frame_idx == 0:
            raise RuntimeError("No frames extracted from video")

        # Re-encode video from inpainted frames
        logger.info(f"Re-encoding {frame_idx} frames to {output_path}...")
        cmd = [
            self.ffmpeg_path, "-y",
            "-framerate", str(fps),
            "-i", str(inpainted_dir / "frame_%08d.png"),
            "-i", video_path,  # For original audio
            "-c:v", "libx264",
            "-preset", "fast", "-crf", "18",
            "-c:a", "copy",
            "-map", "0:v:0",
            "-map", "1:a:0",
            "-shortest",
            output_path,
        ]
        subprocess.run(cmd, capture_output=True, text=True, timeout=600)

        # Cleanup temp frames
        shutil.rmtree(str(temp_dir), ignore_errors=True)
        shutil.rmtree(str(inpainted_dir), ignore_errors=True)

        if not Path(output_path).exists():
            raise RuntimeError("LaMa inpainting re-encode failed")

        logger.info(f"LaMa inpainting complete: {output_path}")
        return output_path

    @with_retry(max_attempts=2)
    def remove_subtitles(self, video_path: str, video_id: int,
                         method: str = "blur", region: dict = None) -> dict:
        """
        Remove hard subtitles from video.
        
        Args:
            video_path: Input video path
            video_id: Video ID
            method: 'blur', 'black', 'gradient'
            region: Optional pre-detected region dict
            
        Returns:
            dict with output video path
        """
        video_path = Path(video_path)
        output_dir = self.processed_dir / str(video_id)
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / "no_hardsub.mp4"

        # Detect subtitle region if not provided
        if region is None:
            region = self.detect_subtitle_region(str(video_path))

        y_start = region["y_start"]
        y_end = region["y_end"]
        x_start = region["x_start"]
        x_end = region["x_end"]
        h = y_end - y_start
        w = x_end - x_start

        # Handle AI inpainting methods
        if method == "lama":
            output_path = self._inpaint_with_lama(str(video_path), region, video_id)
            return {
                "video_id": video_id,
                "output_path": str(output_path),
                "method": method,
                "region": region,
            }

        if method == "inpaint":
            # Use OpenCV inpainting (faster than LaMa, no extra deps)
            output_path = self._inpaint_with_opencv(str(video_path), region, video_id)
            return {
                "video_id": video_id,
                "output_path": str(output_path),
                "method": method,
                "region": region,
            }

        # Build FFmpeg filter based on method
        if method == "blur":
            # Light gaussian blur on subtitle region (just enough to hide text)
            vf = (
                f"split[main][blur];"
                f"[blur]crop={w}:{h}:{x_start}:{y_start},"
                f"boxblur=5:1[blurred];"
                f"[main][blurred]overlay={x_start}:{y_start}"
            )
        elif method == "black":
            # Black bar over subtitle region
            vf = f"drawbox=x={x_start}:y={y_start}:w={w}:h={h}:color=black:t=fill"
        elif method == "gradient":
            # Gradient fade from transparent to black at bottom
            vf = (
                f"split[main][grad];"
                f"[grad]crop={w}:{h}:{x_start}:{y_start},"
                f"colorkey=black:0.1:0.1,"
                f"drawbox=x=0:y=0:w={w}:h={h}:color=black@0.8:t=fill[overlay];"
                f"[main][overlay]overlay={x_start}:{y_start}"
            )
        else:
            vf = f"drawbox=x={x_start}:y={y_start}:w={w}:h={h}:color=black:t=fill"

        # Run FFmpeg
        cmd = [
            self.ffmpeg_path, "-y",
            "-i", str(video_path),
            "-vf", vf,
            "-c:v", "libx264",
            "-preset", "fast",
            "-crf", "18",
            "-c:a", "copy",
            str(output_path)
        ]

        logger.info(f"Removing hard subtitles (method: {method})...")
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)

        if result.returncode != 0:
            raise RuntimeError(f"FFmpeg hardsub removal failed: {result.stderr}")

        logger.info(f"Hard subtitles removed: {output_path}")
        return {
            "video_id": video_id,
            "output_path": str(output_path),
            "method": method,
            "region": region,
        }


hardsub_remover = HardSubRemover()
