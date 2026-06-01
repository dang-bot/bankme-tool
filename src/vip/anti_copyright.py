"""
Anti-Copyright Module - VIP Pro Feature
Applies various transformations to make video appear as original content.
"""
import subprocess
import shutil
import random
from pathlib import Path
from loguru import logger
from config.settings import settings
from src.utils.retry import with_retry


def _find_ffmpeg() -> str:
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        return ffmpeg
    fallback = r"C:\Users\huy81\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg.Essentials_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-8.1.1-essentials_build\bin\ffmpeg.exe"
    if Path(fallback).exists():
        return fallback
    raise FileNotFoundError("ffmpeg not found")


class AntiCopyright:
    """Applies anti-detection transformations to bypass copyright systems."""

    def __init__(self):
        self.output_dir = Path(settings.output_dir)
        self.ffmpeg_path = _find_ffmpeg()

    @with_retry(max_attempts=2)
    def apply_transforms(self, video_path: str, video_id: int,
                         transforms: list[str] = None) -> dict:
        """
        Apply multiple anti-copyright transformations.
        
        Available transforms:
        - micro_speed: Slightly change speed (0.97-1.03x)
        - mirror: Horizontal flip
        - color_shift: Subtle color/brightness adjustment
        - frame_interpolation: Add interpolated frames
        - crop_pad: Slight crop and re-pad
        - metadata_strip: Remove all metadata
        - noise: Add imperceptible noise
        """
        if transforms is None:
            transforms = ["micro_speed", "color_shift", "crop_pad", "metadata_strip"]

        output_path = str(self.output_dir / f"video_{video_id}_unique.mp4")

        # Build filter chain
        vf_filters = []
        af_filters = []

        if "micro_speed" in transforms:
            speed = random.uniform(0.97, 1.03)
            vf_filters.append(f"setpts={1/speed}*PTS")
            af_filters.append(f"atempo={speed}")

        if "mirror" in transforms:
            vf_filters.append("hflip")

        if "color_shift" in transforms:
            brightness = random.uniform(-0.02, 0.02)
            contrast = random.uniform(0.98, 1.02)
            saturation = random.uniform(0.95, 1.05)
            vf_filters.append(f"eq=brightness={brightness}:contrast={contrast}:saturation={saturation}")

        if "crop_pad" in transforms:
            # Crop 2% from each edge then scale back
            vf_filters.append("crop=iw*0.96:ih*0.96:iw*0.02:ih*0.02,scale=iw/0.96:ih/0.96")

        if "noise" in transforms:
            vf_filters.append("noise=alls=3:allf=t")

        if "frame_interpolation" in transforms:
            vf_filters.append("minterpolate=fps=31:mi_mode=mci")

        # Build FFmpeg command
        cmd = [self.ffmpeg_path, "-y", "-i", video_path]

        filter_parts = []
        if vf_filters:
            filter_parts.append("-vf")
            filter_parts.append(",".join(vf_filters))
        if af_filters:
            filter_parts.append("-af")
            filter_parts.append(",".join(af_filters))

        cmd.extend(filter_parts)
        cmd.extend([
            "-c:v", "libx264",
            "-preset", "fast",
            "-crf", "18",
            "-c:a", "aac", "-b:a", "192k",
        ])

        if "metadata_strip" in transforms:
            cmd.extend(["-map_metadata", "-1"])

        cmd.append(output_path)

        logger.info(f"Applying anti-copyright transforms: {transforms}")
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)

        if result.returncode != 0:
            raise RuntimeError(f"Anti-copyright transform failed: {result.stderr}")

        logger.info(f"Anti-copyright applied: {output_path}")
        return {
            "video_id": video_id,
            "output_path": output_path,
            "transforms_applied": transforms,
        }


anti_copyright = AntiCopyright()
