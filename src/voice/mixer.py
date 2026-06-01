"""
Audio Mixer Module
Mixes dubbed voice with original BGM for natural-sounding output.
"""
import subprocess
import shutil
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


class AudioMixer:
    """Mixes voice track with BGM for final audio output."""

    def __init__(self):
        self.processed_dir = Path(settings.processed_dir)
        self.ffmpeg_path = _find_ffmpeg()

    @with_retry(max_attempts=2)
    def mix(self, voice_path: str, bgm_path: str, video_id: int,
            voice_volume: float = 1.0, bgm_volume: float = 0.3,  # Increased voice_volume from 0.8 to 1.0
            full_audio_path: str = None) -> dict:
        """
        Mix dubbed voice with original full audio (preserves sound effects & music).
        
        Uses full_audio_path as base (has all original audio including sound effects),
        overlays the new voice on top. Original vocal is reduced via sidechain ducking
        or volume reduction.
        
        Args:
            voice_path: Path to dubbed voice audio
            bgm_path: Path to BGM audio (from vocal separation, unused if full_audio_path given)
            video_id: Video ID
            voice_volume: Volume multiplier for new voice
            bgm_volume: Ignored (use full_audio_path instead)
            full_audio_path: Original full audio (keeps sound effects & music intact)
            
        Returns:
            dict with mixed audio path
        """
        output_dir = self.processed_dir / str(video_id)
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = str(output_dir / "mixed_audio.wav")

        if full_audio_path and Path(full_audio_path).exists():
            # Overlay new voice on original audio
            # Keep original audio LOUD (1.2) to make background sounds clearly audible
            logger.info(f"Overlaying voice on original audio (louder background)")
            filter_complex = (
                f"[0:a]volume={voice_volume}[voice];"
                f"[1:a]volume=1.2[original];"  # Bumped to 1.2 so background is clearly heard
                f"[voice][original]amix=inputs=2:duration=longest:normalize=0,dynaudnorm=f=150:g=15[out]"
            )
            cmd = [
                self.ffmpeg_path, "-y",
                "-i", voice_path,
                "-i", full_audio_path,
                "-filter_complex", filter_complex,
                "-map", "[out]",
                "-acodec", "pcm_s16le",
                "-ar", "44100",
                "-ac", "2",
                output_path,
            ]
        elif bgm_path and Path(bgm_path).exists():
            # Fallback: mix voice with BGM only
            if bgm_volume <= 0:
                logger.info(f"Using voice only (no BGM)")
                cmd = [
                    self.ffmpeg_path, "-y",
                    "-i", voice_path,
                    "-acodec", "pcm_s16le",
                    "-ar", "44100",
                    "-ac", "2",
                    output_path,
                ]
            else:
                # Louder BGM (1.2) so background is clearly heard
                filter_complex = (
                    f"[0:a]volume={voice_volume}[voice];"
                    f"[1:a]volume=1.2[bgm];"  # Bumped to 1.2 for loud background
                    f"[voice][bgm]amix=inputs=2:duration=longest:normalize=0,dynaudnorm=f=150:g=15[out]"
                )
                cmd = [
                    self.ffmpeg_path, "-y",
                    "-i", voice_path,
                    "-i", bgm_path,
                    "-filter_complex", filter_complex,
                    "-map", "[out]",
                    "-acodec", "pcm_s16le",
                    "-ar", "44100",
                    "-ac", "2",
                    output_path,
                ]

        else:
            # Voice only fallback
            logger.info(f"Using voice only (fallback)")
            cmd = [
                self.ffmpeg_path, "-y",
                "-i", voice_path,
                "-acodec", "pcm_s16le",
                "-ar", "44100",
                "-ac", "2",
                output_path,
            ]

        logger.info(f"Mixing audio for video {video_id}...")
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)

        if result.returncode != 0:
            raise RuntimeError(f"Audio mixing failed: {result.stderr}")

        logger.info(f"Audio mixed: {output_path}")
        return {
            "video_id": video_id,
            "mixed_audio_path": output_path,
        }


audio_mixer = AudioMixer()
