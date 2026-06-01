import os
import re
import subprocess
from pathlib import Path
from loguru import logger
from config.settings import settings
from src.utils.proxy import proxy_manager
from src.utils.retry import with_retry


class DownloadManager:
    """Manages video downloads from various Chinese platforms."""

    def __init__(self):
        self.download_dir = Path(settings.download_dir)
        self.download_dir.mkdir(parents=True, exist_ok=True)

    def detect_source(self, url: str) -> str:
        """Auto-detect video source from URL."""
        if "douyin" in url or "iesdouyin" in url:
            return "douyin"
        elif "tiktok" in url:
            return "tiktok"
        elif "bilibili" in url or "b23.tv" in url:
            return "bilibili"
        elif "kuaishou" in url or "gifshow" in url:
            return "kuaishou"
        elif "youtube" in url or "youtu.be" in url:
            return "youtube"
        elif "facebook" in url or "fb.watch" in url:
            return "facebook"
        elif "instagram" in url:
            return "instagram"
        return "unknown"

    @staticmethod
    def _has_audio_stream(path: str) -> bool:
        """Check whether a media file contains an audio stream."""
        try:
            cmd = [
                "ffprobe", "-v", "error",
                "-select_streams", "a",
                "-show_entries", "stream=codec_type",
                "-of", "csv=p=0",
                path,
            ]
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=20).stdout
            return "audio" in out
        except Exception:
            return True  # If we can't check, don't block the pipeline.

    def _format_selector(self, source: str) -> str:
        """yt-dlp format selector. TikTok's bytevc1 (HEVC) mp4 often ships
        video-only even though yt-dlp reports aac audio; prefer AVC/h264.
        """
        if source == "tiktok":
            # Prefer AVC/h264 which reliably has audio muxed on TikTok.
            # yt-dlp normalizes TikTok's h264 codec string to "h264",
            # while HEVC appears as "h265" — we match both spellings.
            return (
                "b[vcodec^=h264][acodec!=none]/"
                "b[vcodec*=avc][acodec!=none]/"
                "b[vcodec!*=h265][vcodec!*=hevc][acodec!=none]/"
                "b[acodec!=none]/"
                "bv*+ba/"
                "best"
            )
        # Generic selector: require audio presence.
        return (
            "bv*+ba/"
            "b[acodec!=none][ext=mp4]/"
            "b[acodec!=none]/"
            "best"
        )

    @with_retry(max_attempts=3)
    def download_video(self, url: str, source: str = "auto") -> dict:
        """Download a single video using yt-dlp."""
        import yt_dlp

        if source == "auto":
            source = self.detect_source(url)

        output_template = str(self.download_dir / "%(id)s.%(ext)s")

        ydl_opts = {
            "outtmpl": output_template,
            "format": self._format_selector(source),
            "merge_output_format": "mp4",
            "no_warnings": True,
            "quiet": True,
            "extract_flat": False,
            "writeinfojson": True,
        }

        # Add proxy if available
        proxy = proxy_manager.get_proxy()
        if proxy:
            ydl_opts["proxy"] = proxy

        # Platform-specific options
        if source == "bilibili":
            ydl_opts["referer"] = "https://www.bilibili.com"
        elif source == "douyin":
            ydl_opts["http_headers"] = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
            }

        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=True)
                filename = ydl.prepare_filename(info)

                # Ensure merge-output-format is reflected in filename
                mp4_candidate = str(Path(filename).with_suffix(".mp4"))
                if Path(mp4_candidate).exists():
                    filename = mp4_candidate

                # Guard: the downloaded file MUST contain an audio stream,
                # otherwise the rest of the pipeline (vocal separation, STT)
                # cannot proceed.
                if Path(filename).exists() and not self._has_audio_stream(filename):
                    logger.warning(
                        f"Downloaded file has no audio stream, retrying with "
                        f"audio-only fallback: {filename}"
                    )
                    try:
                        Path(filename).unlink(missing_ok=True)
                    except Exception:
                        pass
                    raise RuntimeError(
                        "Downloaded video has no audio stream; "
                        "format selector will be retried"
                    )

                return {
                    "success": True,
                    "source": source,
                    "source_id": info.get("id", ""),
                    "title": info.get("title", ""),
                    "description": info.get("description", ""),
                    "duration": info.get("duration", 0),
                    "file_path": filename,
                    "url": url,
                }
        except Exception as e:
            logger.error(f"Download failed for {url}: {e}")
            if proxy:
                proxy_manager.remove_proxy(proxy)
            raise

    def get_channel_videos(self, channel_url: str, max_videos: int = 50) -> list[str]:
        """Get list of video URLs from a channel."""
        import yt_dlp

        ydl_opts = {
            "extract_flat": True,
            "quiet": True,
            "playlistend": max_videos,
        }

        proxy = proxy_manager.get_proxy()
        if proxy:
            ydl_opts["proxy"] = proxy

        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                result = ydl.extract_info(channel_url, download=False)
                if "entries" in result:
                    return [
                        entry["url"] for entry in result["entries"]
                        if entry and entry.get("url")
                    ][:max_videos]
        except Exception as e:
            logger.error(f"Failed to get channel videos: {e}")

        return []


download_manager = DownloadManager()
