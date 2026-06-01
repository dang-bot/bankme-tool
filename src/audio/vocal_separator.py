"""
Vocal Separator Module
Uses Demucs (Meta) to separate vocal and background music from video/audio.
"""
import subprocess
import shutil
from pathlib import Path
from loguru import logger
from config.settings import settings
from src.utils.retry import with_retry


class VocalSeparator:
    """Separates vocal track from background music using Demucs."""

    def __init__(self):
        self.processed_dir = Path(settings.processed_dir)
        self.processed_dir.mkdir(parents=True, exist_ok=True)
        self.model = "htdemucs"  # Best quality model

    def _find_ffmpeg(self) -> str:
        """Find ffmpeg executable path."""
        ffmpeg = shutil.which("ffmpeg")
        if ffmpeg:
            return ffmpeg
        # Common fallback paths
        for p in [r"C:\Users\huy81\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg.Essentials_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-8.1.1-essentials_build\bin\ffmpeg.exe"]:
            if Path(p).exists():
                return p
        return "ffmpeg"

    def _has_audio_stream(self, video_path: str) -> bool:
        """Check if video has audio stream."""
        ffmpeg = self._find_ffmpeg()
        cmd = [
            ffmpeg, "-i", video_path
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        output = result.stderr
        
        # Simple check: if output contains "Stream #" + "Audio:" it's likely has audio
        # Also check for the aac codec which is audio-specific
        has_stream_audio = "Stream #" in output and "Audio:" in output
        
        if has_stream_audio:
            logger.info(f"Audio stream detected in {video_path}")
            return True
        return False

    def extract_audio_from_video(self, video_path: str, output_path: str) -> str:
        """Extract audio track from video file using FFmpeg."""
        ffmpeg = self._find_ffmpeg()
        cmd = [
            ffmpeg, "-y",
            "-i", video_path,
            "-vn",  # No video
            "-acodec", "pcm_s16le",
            "-ar", "44100",
            "-ac", "2",
            output_path
        ]
        logger.info(f"Extracting audio from: {video_path}")
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(f"FFmpeg audio extraction failed: {result.stderr}")
        logger.info(f"Audio extracted to: {output_path}")
        return output_path

    def _fallback_separate(self, audio_path: str, video_id: int) -> dict:
        """Fallback: use FFmpeg highpass/lowpass filter as crude vocal separation."""
        output_dir = self.processed_dir / str(video_id)
        vocal_path = str(output_dir / "vocal.wav")
        bgm_path = str(output_dir / "bgm.wav")

        logger.warning(f"Using FFmpeg fallback separation for video {video_id}")
        ffmpeg = self._find_ffmpeg()
        # Crude vocal extraction: highpass filter (assumes voice > 200Hz)
        cmd_vocal = [
            ffmpeg, "-y", "-i", audio_path,
            "-af", "highpass=f=200, lowpass=f=3000",
            "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1",
            vocal_path
        ]
        subprocess.run(cmd_vocal, capture_output=True, text=True, timeout=120)

        # BGM: what remains (lowpass)
        cmd_bgm = [
            ffmpeg, "-y", "-i", audio_path,
            "-af", "lowpass=f=200",
            "-acodec", "pcm_s16le", "-ar", "44100", "-ac", "2",
            bgm_path
        ]
        subprocess.run(cmd_bgm, capture_output=True, text=True, timeout=120)

        return {
            "video_id": video_id,
            "vocal_path": vocal_path,
            "bgm_path": bgm_path,
        }

    @with_retry(max_attempts=2)
    def separate(self, video_path: str, video_id: int) -> dict:
        """
        Separate vocal and BGM from video.
        
        Returns:
            dict with paths to vocal.wav and bgm.wav
        """
        video_path = Path(video_path)
        output_dir = self.processed_dir / str(video_id)
        output_dir.mkdir(parents=True, exist_ok=True)

        # Step 1: Extract audio from video
        audio_path = str(output_dir / "full_audio.wav")
        self.extract_audio_from_video(str(video_path), audio_path)

        # Step 2: Run Demucs separation (fallback to FFmpeg if OOM/fails)
        try:
            logger.info(f"Running Demucs separation (model: {self.model})...")
            cmd = [
                "python", "-m", "demucs",
                "--two-stems", "vocals",  # Only separate vocals vs rest
                "-n", self.model,
                "--out", str(output_dir / "demucs_output"),
                audio_path
            ]

            result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
            if result.returncode != 0:
                raise RuntimeError(f"Demucs separation failed: {result.stderr}")

            # Step 3: Locate output files
            demucs_out = output_dir / "demucs_output" / self.model / "full_audio"
            vocal_src = demucs_out / "vocals.wav"
            bgm_src = demucs_out / "no_vocals.wav"

            if not vocal_src.exists() or not bgm_src.exists():
                raise FileNotFoundError(f"Demucs output not found in {demucs_out}")

            # Step 4: Move to final locations
            vocal_path = output_dir / "vocal.wav"
            bgm_path = output_dir / "bgm.wav"
            shutil.move(str(vocal_src), str(vocal_path))
            shutil.move(str(bgm_src), str(bgm_path))

            # Cleanup - but keep full_audio.wav for pipeline mixing
            shutil.rmtree(str(output_dir / "demucs_output"), ignore_errors=True)
            # Only delete if it's the temporary file we created, not the one pipeline needs
            if "full_audio_original" not in audio_path:
                Path(audio_path).unlink(missing_ok=True)

            logger.info(f"Separation complete for video {video_id}")
            return {
                "video_id": video_id,
                "vocal_path": str(vocal_path),
                "bgm_path": str(bgm_path),
            }
        except Exception as e:
            logger.warning(f"Demucs failed ({e}), using FFmpeg fallback")
            return self._fallback_separate(audio_path, video_id)


vocal_separator = VocalSeparator()
