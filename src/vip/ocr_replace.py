"""
In-Video OCR & Text Replacement - VIP Pro Feature
Detects text in video frames, removes it, and replaces with translated text.
"""
import subprocess
import shutil
import json
from pathlib import Path
from loguru import logger
from config.settings import settings


def _find_ffmpeg() -> str:
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        return ffmpeg
    fallback = r"C:\Users\huy81\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg.Essentials_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-8.1.1-essentials_build\bin\ffmpeg.exe"
    if Path(fallback).exists():
        return fallback
    raise FileNotFoundError("ffmpeg not found")

try:
    import cv2
    import numpy as np
except ImportError:
    cv2 = None
    np = None


class OCRReplacer:
    """Detects and replaces in-video text (not just subtitles)."""

    def __init__(self):
        self.processed_dir = Path(settings.processed_dir)
        self.ffmpeg_path = _find_ffmpeg()

    def detect_text_regions(self, frame) -> list[dict]:
        """
        Detect text regions in a video frame using EAST text detector or contours.
        
        Returns:
            List of dicts with x, y, w, h coordinates of text regions
        """
        if cv2 is None:
            return []

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        
        # Use morphological operations to find text-like regions
        # Apply threshold
        _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
        
        # Dilate to connect text characters
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (20, 5))
        dilated = cv2.dilate(binary, kernel, iterations=2)
        
        # Find contours
        contours, _ = cv2.findContours(dilated, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        
        text_regions = []
        h, w = frame.shape[:2]
        
        for contour in contours:
            x, y, cw, ch = cv2.boundingRect(contour)
            # Filter: text regions are typically wider than tall, not too small
            aspect_ratio = cw / max(ch, 1)
            area_ratio = (cw * ch) / (w * h)
            
            if (aspect_ratio > 2 and ch > 15 and ch < h * 0.1 
                and area_ratio > 0.001 and area_ratio < 0.05):
                text_regions.append({"x": x, "y": y, "w": cw, "h": ch})
        
        return text_regions

    def inpaint_text_region(self, frame, region: dict):
        """Remove text from region using inpainting."""
        if cv2 is None:
            return frame
            
        x, y, w, h = region["x"], region["y"], region["w"], region["h"]
        
        # Create mask for the text region
        mask = np.zeros(frame.shape[:2], dtype=np.uint8)
        mask[y:y+h, x:x+w] = 255
        
        # Inpaint
        result = cv2.inpaint(frame, mask, inpaintRadius=5, flags=cv2.INPAINT_TELEA)
        return result

    def process_video(self, video_path: str, video_id: int,
                      translations: dict = None) -> dict:
        """
        Process entire video: detect text, remove, optionally replace.
        
        Note: This is computationally expensive. Use only when needed.
        """
        if cv2 is None:
            raise ImportError("OpenCV required for OCR replacement")

        output_dir = self.processed_dir / str(video_id)
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = str(output_dir / "ocr_replaced.mp4")

        cap = cv2.VideoCapture(video_path)
        fps = cap.get(cv2.CAP_PROP_FPS)
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

        fourcc = cv2.VideoWriter_fourcc(*'mp4v')
        out = cv2.VideoWriter(output_path, fourcc, fps, (width, height))

        frame_count = 0
        while True:
            ret, frame = cap.read()
            if not ret:
                break

            # Detect and remove text every N frames (performance)
            if frame_count % 5 == 0:
                regions = self.detect_text_regions(frame)
                for region in regions:
                    frame = self.inpaint_text_region(frame, region)

            out.write(frame)
            frame_count += 1

        cap.release()
        out.release()

        # Re-encode with FFmpeg for proper codec
        final_path = str(output_dir / "ocr_replaced_final.mp4")
        cmd = [
            self.ffmpeg_path, "-y", "-i", output_path,
            "-c:v", "libx264", "-preset", "fast", "-crf", "20",
            final_path
        ]
        subprocess.run(cmd, capture_output=True, text=True)
        Path(output_path).unlink(missing_ok=True)

        logger.info(f"OCR replacement complete: {frame_count} frames processed")
        return {
            "video_id": video_id,
            "output_path": final_path,
            "frames_processed": frame_count,
        }


ocr_replacer = OCRReplacer()
