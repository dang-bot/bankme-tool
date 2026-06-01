"""
FFmpeg Video Renderer Module
Renders final video by combining: video (no hardsub) + mixed audio + translated SRT.
Features dynamic font & color matching using AI Vision analysis.
"""
import subprocess
import shutil
import numpy as np
from pathlib import Path
from loguru import logger
from config.settings import settings
from src.utils.retry import with_retry

try:
    import cv2
except ImportError:
    cv2 = None


class StyleAnalyzer:
    """Analyzes video to determine optimal subtitle font & color matching video style."""

    # Font palette: (font_name, weight, style_tags)
    FONT_OPTIONS = [
        ("Arial", "regular", "sans-serif, modern"),
        ("Times New Roman", "regular", "serif, classic"),
        ("Impact", "bold", "bold, dramatic"),
        ("Segoe UI", "light", "modern, clean"),
        ("Georgia", "regular", "elegant, serif"),
        ("Comic Sans MS", "regular", "playful, casual"),
    ]

    def __init__(self):
        self._last_style = None

    def analyze_video(self, video_path: str, sample_frames: int = 20) -> dict:
        """
        Analyze video frames to extract:
        - Dominant colors (for subtitle color matching)
        - Average brightness (for outline/shadow contrast)
        - Video type (dark/bright, warm/cool, high/low contrast)
        - Recommended font based on video mood
        """
        if cv2 is None:
            return {"mode": "default"}

        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            return {"mode": "default"}

        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        frame_indices = np.linspace(0, max(total_frames - 1, 0), sample_frames, dtype=int)

        all_colors = []
        brightness_values = []
        edge_density = 0
        frame_count = 0

        for idx in frame_indices:
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(idx))
            ret, frame = cap.read()
            if not ret:
                continue

            frame_count += 1
            h, w = frame.shape[:2]

            # Focus on center 60% (ignore borders)
            cy, cx = h // 2, w // 2
            crop = frame[cy - h // 4:cy + h // 4, cx - w // 4:cx + w // 4]

            # Collect dominant colors (k-means on center region)
            pixels = crop.reshape(-1, 3)
            if len(pixels) > 1000:
                pixels = pixels[np.random.choice(len(pixels), 1000, replace=False)]
            all_colors.extend(pixels.tolist())

            # Brightness
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            brightness_values.append(np.mean(gray))

            # Edge density
            edges = cv2.Canny(gray[int(h * 0.65):, :], 50, 150)
            edge_density += np.sum(edges > 0) / (edges.size + 1)

        cap.release()

        if frame_count == 0:
            return {"mode": "default"}

        avg_brightness = np.mean(brightness_values)
        edge_density /= frame_count

        # Determine dominant colors using k-means on sampled pixels
        all_colors = np.array(all_colors, dtype=np.float32)
        if len(all_colors) > 50:
            criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 10, 1.0)
            _, labels, centers = cv2.kmeans(
                all_colors, 4, None, criteria, 10, cv2.KMEANS_RANDOM_CENTERS
            )
            dominant_colors = centers.astype(int).tolist()
            # Sort by frequency
            counts = np.bincount(labels.flatten())
            dominant_colors = [c for _, c in sorted(zip(counts, dominant_colors), reverse=True)]
        else:
            dominant_colors = [[255, 255, 255], [0, 0, 0]]

        # Determine video mood
        r_avg = np.mean([c[2] for c in dominant_colors])
        g_avg = np.mean([c[1] for c in dominant_colors])
        b_avg = np.mean([c[0] for c in dominant_colors])

        is_warm = r_avg > g_avg and r_avg > b_avg
        is_dark = avg_brightness < 80
        is_bright = avg_brightness > 180
        is_dramatic = edge_density > 0.15
        is_calm = edge_density < 0.05

        if is_dark:
            # Dark video → white/light subtitles with soft outline
            primary = "&H00FFFFFF"
            outline = "&H00666666"
            font_choice = "Arial"
        elif is_bright and is_warm:
            # Bright warm video → dark text with white outline
            primary = "&H00333333"
            outline = "&H00FFFFFF"
            font_choice = "Georgia"
        elif is_dramatic:
            # High action/drama → bold impact font
            primary = "&H00FFFFFF"
            outline = "&H00000000"
            font_choice = "Impact"
        elif is_calm:
            # Calm/vlog style → soft elegant
            primary = "&H00EEEEEE"
            outline = "&H00444444"
            font_choice = "Segoe UI"
        else:
            # Balanced
            primary = "&H00FFFFFF"
            outline = "&H00000000"
            font_choice = "Arial"

        # Pick outline color from complementary of dominant
        if dominant_colors:
            dom = dominant_colors[0]
            is_dom_dark = np.mean(dom) < 128
            if is_dom_dark:
                outline = f"&H00{dom[2]:02X}{dom[1]:02X}{dom[0]:02X}"
            else:
                # Use dark complementary
                comp = [255 - c for c in dom]
                outline = f"&H00{comp[2]:02X}{comp[1]:02X}{comp[0]:02X}"

        result = {
            "mode": "auto",
            "primary_color": primary,
            "outline_color": outline,
            "font_name": font_choice,
            "font_size": "6",
            "is_dark": is_dark,
            "is_dramatic": is_dramatic,
        }

        self._last_style = result
        logger.info(f"Video style analyzed: font={font_choice}, dark={is_dark}, dramatic={is_dramatic}")
        return result

    def generate_style_dict(self, analysis: dict = None) -> dict:
        """Generate FFmpeg subtitle style dict from analysis result."""
        base = {
            "FontName": "Arial",
            "FontSize": "6",
            "PrimaryColour": "&H00FFFFFF",
            "OutlineColour": "&H00000000",
            "BorderStyle": "3",
            "Outline": "1",
            "Shadow": "0",
            "Alignment": "6",
            "MarginV": "10",
            "MarginL": "20",
            "MarginR": "20",
            "WrapStyle": "1",
        }
        if analysis is None or analysis.get("mode") == "default":
            return base

        base["FontName"] = analysis.get("font_name", "Arial")
        base["PrimaryColour"] = analysis.get("primary_color", "&H00FFFFFF")
        base["OutlineColour"] = analysis.get("outline_color", "&H00000000")
        return base


style_analyzer = StyleAnalyzer()


class VideoRenderer:
    """Renders final output video with new audio and translated subtitles."""

    def __init__(self):
        self.output_dir = Path(settings.output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.processed_dir = Path(settings.processed_dir)

    def _find_ffmpeg(self) -> str:
        ffmpeg = shutil.which("ffmpeg")
        if ffmpeg:
            return ffmpeg
        for p in [r"C:\Users\huy81\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg.Essentials_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-8.1.1-essentials_build\bin\ffmpeg.exe"]:
            if Path(p).exists():
                return p
        return "ffmpeg"

    @with_retry(max_attempts=2)
    def render(self, video_id: int, video_path: str, audio_path: str,
               srt_path: str = None, burn_subtitles: bool = True,
               subtitle_style: dict = None, auto_style: bool = True,
               subtitle_region: dict = None) -> dict:
        """
        Render final video with new audio and optional burned subtitles.
        
        Args:
            video_id: Video ID
            video_path: Path to video (with hardsub removed)
            audio_path: Path to mixed audio (voice + bgm)
            srt_path: Path to translated SRT (optional)
            burn_subtitles: Whether to burn subtitles into video
            subtitle_style: Custom subtitle style options
            subtitle_region: Dict with y_start, y_end, frame_height for positioning
            
        Returns:
            dict with output video path
        """
        output_path = str(self.output_dir / f"video_{video_id}_final.mp4")

        # If subtitle_region provided, use it to position subtitles exactly where originals were
        if subtitle_region and subtitle_style is None:
            height = subtitle_region.get('frame_height', 720)
            y_end = subtitle_region.get('y_end', height)
            y_start = subtitle_region.get('y_start', y_end - 40)
            
            # MarginV = distance from bottom to subtitle region bottom
            margin_v = max(0, height - y_end)
            
            # Slightly larger font for short (2-line max) subs so they read well
            region_height = y_end - y_start
            font_size = max(14, min(20, int(region_height / 3)))
            
            subtitle_style = {
                "FontName": "Arial",
                "FontSize": str(font_size),
                "PrimaryColour": "&H00FFFFFF",
                "OutlineColour": "&H00000000",
                "BorderStyle": "3",
                "Outline": "2",
                "Shadow": "0",
                "Alignment": "2",  # Bottom center
                "MarginV": str(margin_v),
                "MarginL": "40",
                "MarginR": "40",
                "WrapStyle": "2",  # No auto-wrap; SRT already wrapped
            }
            auto_style = False  # Disable auto style since we have explicit region
            logger.info(f"Using detected subtitle region: y=[{y_start}:{y_end}], MarginV={margin_v}, FontSize={font_size}")
        
        # Auto-detect subtitle style from video content
        elif subtitle_style is None and auto_style:
            logger.info(f"Auto-analyzing video style for subtitle matching...")
            analysis = style_analyzer.analyze_video(video_path)
            subtitle_style = style_analyzer.generate_style_dict(analysis)
            # Force subtitle to bottom with compact, readable style
            subtitle_style["Alignment"] = "2"
            subtitle_style["MarginV"] = "60"
            subtitle_style["MarginL"] = "40"
            subtitle_style["MarginR"] = "40"
            subtitle_style["FontSize"] = "16"
            subtitle_style["Outline"] = "2"
            subtitle_style["WrapStyle"] = "2"
            logger.info(f"Generated style: {subtitle_style['FontName']}, color={subtitle_style['PrimaryColour']}")
        elif subtitle_style is None:
            subtitle_style = {
                "FontName": "Arial",
                "FontSize": "16",
                "PrimaryColour": "&H00FFFFFF",
                "OutlineColour": "&H00000000",
                "BorderStyle": "3",
                "Outline": "2",
                "Shadow": "0",
                "Alignment": "2",
                "MarginV": "60",
                "MarginL": "40",
                "MarginR": "40",
                "WrapStyle": "2",
            }

        # Build FFmpeg command
        ffmpeg = self._find_ffmpeg()
        cmd = [
            ffmpeg, "-y",
            "-i", video_path,   # Video input
            "-i", audio_path,   # Audio input
        ]

        if burn_subtitles and srt_path and Path(srt_path).exists():
            # Burn subtitles using subtitles filter
            # Escape path for FFmpeg filter (Windows needs special handling)
            srt_escaped = srt_path.replace("\\", "/").replace(":", "\\:")

            style_str = ",".join(f"{k}={v}" for k, v in subtitle_style.items())
            vf = f"subtitles='{srt_escaped}':force_style='{style_str}'"

            cmd.extend([
                "-vf", vf,
                "-c:v", "libx264",
                "-preset", "fast",
                "-crf", "18",
            ])
        else:
            # Just copy video stream
            cmd.extend(["-c:v", "copy"])

        cmd.extend([
            "-map", "0:v:0",    # Use video from first input
            "-map", "1:a:0",    # Use audio from second input
            "-c:a", "aac",
            "-b:a", "192k",
            "-shortest",
            output_path,
        ])

        logger.info(f"Rendering final video for {video_id}...")
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=900)

        if result.returncode != 0:
            raise RuntimeError(f"Video render failed: {result.stderr}")

        # Get output file size
        output_size = Path(output_path).stat().st_size / (1024 * 1024)  # MB
        logger.info(f"Render complete: {output_path} ({output_size:.1f} MB)")

        return {
            "video_id": video_id,
            "output_path": output_path,
            "file_size_mb": round(output_size, 1),
        }

    def render_with_soft_sub(self, video_id: int, video_path: str,
                              audio_path: str, srt_path: str) -> dict:
        """Render video with soft subtitles (embedded, toggleable)."""
        output_path = str(self.output_dir / f"video_{video_id}_softsub.mp4")

        cmd = [
            self._find_ffmpeg(), "-y",
            "-i", video_path,
            "-i", audio_path,
            "-i", srt_path,
            "-map", "0:v:0",
            "-map", "1:a:0",
            "-map", "2:0",
        ]
        cmd.extend([
            "-c:v", "libx264",
            "-preset", "fast",
            "-crf", "18",
            "-c:a", "aac", "-b:a", "192k",
            "-c:s", "mov_text",
            "-metadata:s:s:0", "language=vie",
            output_path,
        ])

        result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        if result.returncode != 0:
            raise RuntimeError(f"Soft sub render failed: {result.stderr}")

        return {
            "video_id": video_id,
            "output_path": output_path,
            "subtitle_type": "soft",
        }


video_renderer = VideoRenderer()
