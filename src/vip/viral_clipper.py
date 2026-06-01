"""
AI Viral Clipper - VIP Pro Feature
Automatically detects highlight segments using:
- Audio energy analysis (FFmpeg loudness)
- Motion/activity detection (OpenCV)
- LLM subtitle analysis (9Router)
Cuts and exports viral-ready short clips.
"""
import srt
import json
import subprocess
import shutil
import numpy as np
from pathlib import Path
from loguru import logger
from src.translation.ninerouter import ninerouter_client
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
    import cv2
except ImportError:
    cv2 = None


class ViralClipper:
    """Cuts highlight clips from long videos using multi-modal analysis."""

    def __init__(self):
        self.output_dir = Path(settings.output_dir)
        self.min_clip_duration = 15
        self.max_clip_duration = 60
        self.target_fps = 30
        self.ffmpeg_path = _find_ffmpeg()
        self.ffprobe_path = _find_ffprobe()

    # ─── Audio Energy Detection ──────────────────────────────

    def _detect_audio_peaks(self, video_path: str, window_sec: float = 2.0) -> list[dict]:
        """
        Analyze audio loudness over time to find high-energy segments.
        Uses FFmpeg astats + volume detection.
        Returns list of (start_time, end_time, energy_score) sorted by score.
        """
        logger.info("Analyzing audio energy...")
        cmd = [
            self.ffmpeg_path, "-y", "-i", video_path,
            "-af", f"astats=metadata=1:reset=1,ametadata=print:key=lavfi.astats.Overall.RMS_level:file=-",
            "-f", "null", "-"
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        output = result.stderr or result.stdout or ""

        # Parse RMS levels from ffmpeg output
        levels = []
        for line in output.split("\n"):
            if "RMS_level" in line:
                try:
                    val = float(line.split("=")[-1].strip())
                    levels.append(val)
                except (ValueError, IndexError):
                    continue

        if not levels:
            logger.warning("No audio peaks detected (silent video)")
            return []

        # Get video duration
        dur_cmd = [self.ffprobe_path, "-v", "quiet", "-show_entries", "format=duration",
                    "-of", "csv=p=0", video_path]
        dur_result = subprocess.run(dur_cmd, capture_output=True, text=True, timeout=30)
        duration = float(dur_result.stdout.strip() or "60")

        # Normalize and find peaks
        levels = np.array(levels)
        levels = np.clip(levels, -60, 0)
        # Higher RMS (closer to 0) = louder
        normalized = 1.0 - (levels + 60) / 60

        # Sliding window average
        window_size = max(1, int(window_sec * len(levels) / max(duration, 1)))
        if window_size > len(normalized):
            window_size = len(normalized)
        kernel = np.ones(window_size) / window_size
        smoothed = np.convolve(normalized, kernel, mode='same')

        # Find peaks above threshold
        threshold = np.mean(smoothed) + 0.5 * np.std(smoothed)
        above_threshold = smoothed > threshold

        # Extract continuous segments
        segments = []
        start_idx = None
        for i, val in enumerate(above_threshold):
            if val and start_idx is None:
                start_idx = i
            elif not val and start_idx is not None:
                t_start = start_idx * duration / len(smoothed)
                t_end = i * duration / len(smoothed)
                seg_len = t_end - t_start
                if seg_len >= self.min_clip_duration:
                    score = float(np.mean(smoothed[start_idx:i]))
                    segments.append({"start": t_start, "end": t_end, "energy_score": round(score, 3)})
                start_idx = None

        if start_idx is not None:
            t_start = start_idx * duration / len(smoothed)
            t_end = duration
            if t_end - t_start >= self.min_clip_duration:
                score = float(np.mean(smoothed[start_idx:]))
                segments.append({"start": t_start, "end": t_end, "energy_score": round(score, 3)})

        segments.sort(key=lambda x: x["energy_score"], reverse=True)
        logger.info(f"Found {len(segments)} high-energy audio segments")
        return segments

    # ─── Motion Detection ────────────────────────────────────

    def _detect_motion(self, video_path: str, sample_rate: int = 5) -> list[dict]:
        """
        Analyze video motion intensity using OpenCV frame differencing.
        Detects scene changes, fast action, high activity.
        """
        if cv2 is None:
            return []

        logger.info("Analyzing motion intensity...")
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            return []

        fps = cap.get(cv2.CAP_PROP_FPS)
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        duration = total_frames / fps if fps > 0 else 60

        prev_gray = None
        motion_segments = []
        frame_idx = 0

        while True:
            ret, frame = cap.read()
            if not ret:
                break

            if frame_idx % sample_rate != 0:
                frame_idx += 1
                continue

            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            gray = cv2.GaussianBlur(gray, (21, 21), 0)

            if prev_gray is not None:
                diff = cv2.absdiff(prev_gray, gray)
                motion_intensity = np.mean(diff) / 255.0
                t = frame_idx / fps
                motion_segments.append({"time": t, "motion_score": float(motion_intensity)})

            prev_gray = gray
            frame_idx += 1

        cap.release()

        if not motion_segments:
            return []

        scores = np.array([s["motion_score"] for s in motion_segments])
        threshold = np.mean(scores) + 0.8 * np.std(scores)

        # Find high-motion continuous segments
        times = np.array([s["time"] for s in motion_segments])
        is_active = np.array([s["motion_score"] > threshold for s in motion_segments])

        segments = []
        start_t = None
        for i, active in enumerate(is_active):
            if active and start_t is None:
                start_t = times[i]
            elif not active and start_t is not None:
                end_t = times[i]
                if end_t - start_t >= self.min_clip_duration:
                    mask = (times >= start_t) & (times <= end_t)
                    avg_motion = float(np.mean(scores[mask]))
                    segments.append({"start": start_t, "end": end_t, "motion_score": round(avg_motion, 3)})
                start_t = None

        if start_t is not None:
            end_t = times[-1]
            if end_t - start_t >= self.min_clip_duration:
                mask = times >= start_t
                avg_motion = float(np.mean(scores[mask]))
                segments.append({"start": start_t, "end": end_t, "motion_score": round(avg_motion, 3)})

        segments.sort(key=lambda x: x["motion_score"], reverse=True)
        logger.info(f"Found {len(segments)} high-motion segments")
        return segments

    # ─── Combined Analysis ──────────────────────────────────

    def analyze_highlights(self, video_path: str, srt_path: str = None,
                           max_clips: int = 5) -> list[dict]:
        """
        Multi-modal highlight detection:
        1. Audio energy analysis
        2. Motion analysis
        3. LLM subtitle analysis (if SRT available)
        Combines all signals into ranked clip candidates.
        """
        # Detect audio peaks
        audio_segments = self._detect_audio_peaks(video_path)

        # Detect motion
        motion_segments = self._detect_motion(video_path)

        # Combine scores into merged timeline
        duration_cmd = [self.ffprobe_path, "-v", "quiet", "-show_entries", "format=duration",
                        "-of", "csv=p=0", video_path]
        dur_result = subprocess.run(duration_cmd, capture_output=True, text=True, timeout=30)
        total_duration = float(dur_result.stdout.strip() or "60")

        # Create time bins (every 5 seconds)
        bin_size = 5
        num_bins = max(1, int(total_duration / bin_size))
        bins = [{"start": i * bin_size, "end": min((i + 1) * bin_size, total_duration),
                 "energy_score": 0.0, "motion_score": 0.0} for i in range(num_bins)]

        # Fill audio scores
        for seg in audio_segments:
            for b in bins:
                if seg["start"] < b["end"] and seg["end"] > b["start"]:
                    b["energy_score"] = max(b["energy_score"], seg["energy_score"])

        # Fill motion scores
        for seg in motion_segments:
            for b in bins:
                if seg["start"] < b["end"] and seg["end"] > b["start"]:
                    b["motion_score"] = max(b["motion_score"], seg["motion_score"])

        # Composite score (60% audio, 40% motion)
        for b in bins:
            b["composite_score"] = b["energy_score"] * 0.6 + b["motion_score"] * 0.4

        # Find best contiguous segments
        all_scores = np.array([b["composite_score"] for b in bins])
        threshold = np.mean(all_scores) + 0.3 * np.std(all_scores)
        is_good = all_scores > threshold

        combined = []
        start_idx = None
        for i, good in enumerate(is_good):
            if good and start_idx is None:
                start_idx = i
            elif not good and start_idx is not None:
                t_start = bins[start_idx]["start"]
                t_end = bins[i - 1]["end"]
                seg_len = t_end - t_start
                if seg_len >= self.min_clip_duration:
                    avg_score = float(np.mean(all_scores[start_idx:i]))
                    combined.append({
                        "start_time": round(t_start, 1),
                        "end_time": round(t_end, 1),
                        "viral_score": round(min(avg_score * 10, 10), 1),
                        "reason": "High energy + motion detected",
                        "duration": round(seg_len, 1),
                    })
                start_idx = None

        if start_idx is not None:
            t_start = bins[start_idx]["start"]
            t_end = bins[-1]["end"]
            seg_len = t_end - t_start
            if seg_len >= self.min_clip_duration:
                avg_score = float(np.mean(all_scores[start_idx:]))
                combined.append({
                    "start_time": round(t_start, 1),
                    "end_time": round(t_end, 1),
                    "viral_score": round(min(avg_score * 10, 10), 1),
                    "reason": "High energy + motion detected",
                    "duration": round(seg_len, 1),
                })

        # If SRT available, use LLM to enhance selection
        if srt_path and Path(srt_path).exists():
            llm_clips = self._analyze_with_llm(srt_path, max_clips)
            for lc in llm_clips:
                for c in combined:
                    if abs(c["start_time"] - lc["start_time"]) < 5:
                        c["reason"] = lc.get("reason", c["reason"])
                        c["viral_score"] = max(c["viral_score"], lc.get("viral_score", 0))

        # If no combined clips, fallback to best 30% of video
        if not combined:
            logger.warning("No highlight clips detected, using middle 30% of video")
            mid = total_duration / 2
            combined.append({
                "start_time": round(mid - total_duration * 0.15, 1),
                "end_time": round(mid + total_duration * 0.15, 1),
                "viral_score": 5.0,
                "reason": "Auto-crop (center portion)",
                "duration": round(total_duration * 0.3, 1),
            })

        combined.sort(key=lambda x: x["viral_score"], reverse=True)
        result = combined[:max_clips]

        # Clip durations to max
        for c in result:
            if c["end_time"] - c["start_time"] > self.max_clip_duration:
                mid = (c["start_time"] + c["end_time"]) / 2
                c["start_time"] = round(mid - self.max_clip_duration / 2, 1)
                c["end_time"] = round(mid + self.max_clip_duration / 2, 1)
                c["duration"] = self.max_clip_duration

        logger.info(f"Final highlights: {len(result)} clips")
        return result

    def _analyze_with_llm(self, srt_path: str, max_clips: int = 5) -> list[dict]:
        """Use LLM to find viral moments from subtitles."""
        srt_content = Path(srt_path).read_text(encoding="utf-8")
        subtitles = list(srt.parse(srt_content))

        formatted = []
        for sub in subtitles:
            start_sec = sub.start.total_seconds()
            end_sec = sub.end.total_seconds()
            formatted.append(f"[{start_sec:.1f}s - {end_sec:.1f}s] {sub.content}")

        srt_text = "\n".join(formatted)

        messages = [
            {
                "role": "system",
                "content": f"""You are a viral video editor AI. Analyze the subtitles and find the {max_clips} most engaging/viral moments.
Look for: emotional peaks, plot twists, funny moments, climax.
Each clip should be {self.min_clip_duration}-{self.max_clip_duration} seconds.

Respond in JSON:
[{{"start_time": 10.0, "end_time": 55.0, "reason": "...", "viral_score": 9}}]"""
            },
            {
                "role": "user",
                "content": f"Find the best viral clips:\n\n{srt_text}"
            }
        ]

        try:
            response = ninerouter_client.chat_completion(messages, temperature=0.5, max_tokens=2000)
            if "```json" in response:
                response = response.split("```json")[1].split("```")[0]
            elif "```" in response:
                response = response.split("```")[1].split("```")[0]
            clips = json.loads(response.strip())
            return sorted(clips, key=lambda x: x.get("viral_score", 0), reverse=True)[:max_clips]
        except Exception as e:
            logger.warning(f"LLM highlight analysis failed: {e}")
            return []

    # ─── Clip Cutting ────────────────────────────────────────

    def cut_clip(self, video_path: str, start_time: float, end_time: float,
                 output_path: str, add_effects: bool = True) -> str:
        """Cut a clip with optional viral effects (zoom, transitions)."""
        duration = end_time - start_time

        vf_filters = []
        if add_effects:
            vf_filters.append(
                f"zoompan=z='min(zoom+0.0005,1.2)':"
                f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
                f"d={int(duration*self.target_fps)}:s=1080x1920:fps={self.target_fps}"
            )

        cmd = [self.ffmpeg_path, "-y", "-i", video_path,
               "-ss", str(start_time), "-t", str(duration)]
        if vf_filters:
            cmd.extend(["-vf", ",".join(vf_filters)])
        cmd.extend(["-c:v", "libx264", "-preset", "fast", "-crf", "20",
                    "-c:a", "aac", "-b:a", "128k", output_path])

        result = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        if result.returncode != 0 or not Path(output_path).exists():
            logger.warning("Zoom effect failed, cutting without effects")
            cmd_plain = [self.ffmpeg_path, "-y", "-i", video_path,
                         "-ss", str(start_time), "-t", str(duration),
                         "-c:v", "libx264", "-preset", "fast", "-crf", "20",
                         "-c:a", "aac", "-b:a", "128k", output_path]
            subprocess.run(cmd_plain, capture_output=True, text=True, timeout=180)

        return output_path

    def create_viral_clips(self, video_path: str, srt_path: str = None,
                           video_id: int = 0, max_clips: int = 5) -> dict:
        """
        Full pipeline: multi-modal analysis -> cut -> save.
        """
        clips_dir = self.output_dir / f"clips_{video_id}"
        clips_dir.mkdir(parents=True, exist_ok=True)

        highlights = self.analyze_highlights(video_path, srt_path, max_clips)
        logger.info(f"Creating {len(highlights)} viral clips")

        clip_results = []
        for i, clip in enumerate(highlights):
            output_path = str(clips_dir / f"clip_{i+1}.mp4")
            try:
                self.cut_clip(video_path, clip["start_time"], clip["end_time"],
                              output_path, add_effects=True)
                clip_results.append({
                    "path": output_path,
                    "start": clip["start_time"],
                    "end": clip["end_time"],
                    "reason": clip.get("reason", ""),
                    "viral_score": clip.get("viral_score", 0),
                    "duration": clip.get("duration", 0),
                })
                logger.info(f"Clip {i+1}: {clip.get('reason', '')} (score: {clip.get('viral_score', 0)})")
            except Exception as e:
                logger.error(f"Clip {i+1} failed: {e}")

        return {
            "video_id": video_id,
            "clips_dir": str(clips_dir),
            "clips": clip_results,
            "total_clips": len(clip_results),
        }


viral_clipper = ViralClipper()
