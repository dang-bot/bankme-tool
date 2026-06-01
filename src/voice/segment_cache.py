"""
Segment Cache (Phase 4)
Cache dubbed audio segments để tránh re-generate khi:
  - Re-run pipeline với cùng text + voice + params
  - Retry failed segments (chỉ generate lại segment lỗi)
  - A/B test giữa các engine

Cache key = hash(text + language + engine + voice_id + speed + reference_audio_hash)
Storage: file-based trong data/processed/{video_id}/cache/
"""
from __future__ import annotations

import hashlib
import json
import shutil
import time
from pathlib import Path
from typing import Optional

from loguru import logger

from config.settings import settings


class SegmentCache:
    """
    File-based cache cho dubbed audio segments.
    Mỗi video có cache riêng trong processed/{video_id}/cache/.
    """

    def __init__(self, max_age_hours: float = 72.0):
        """
        Args:
            max_age_hours: Cache entries older than this are considered stale.
        """
        self._max_age_seconds = max_age_hours * 3600
        self._hits = 0
        self._misses = 0

    def _cache_dir(self, video_id: int) -> Path:
        """Get cache directory for a video."""
        return Path(settings.processed_dir) / str(video_id) / "cache"

    def _make_key(
        self,
        text: str,
        language: str,
        engine: str,
        voice_id: str = "",
        speed: float = 1.0,
        reference_hash: str = "",
    ) -> str:
        """Generate cache key from synthesis parameters."""
        raw = f"{text}|{language}|{engine}|{voice_id}|{speed:.2f}|{reference_hash}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]

    def _reference_hash(self, reference_audio: Optional[Path]) -> str:
        """Hash reference audio file for cache key."""
        if reference_audio is None or not reference_audio.exists():
            return ""
        stat = reference_audio.stat()
        raw = f"{reference_audio.name}:{stat.st_size}:{stat.st_mtime_ns}"
        return hashlib.md5(raw.encode()).hexdigest()[:12]

    def get(
        self,
        video_id: int,
        text: str,
        language: str,
        engine: str,
        voice_id: str = "",
        speed: float = 1.0,
        reference_audio: Optional[Path] = None,
    ) -> Optional[Path]:
        """
        Look up cached segment. Returns path to cached .wav if found and valid.
        """
        ref_hash = self._reference_hash(reference_audio)
        key = self._make_key(text, language, engine, voice_id, speed, ref_hash)
        cache_dir = self._cache_dir(video_id)
        cached_wav = cache_dir / f"{key}.wav"
        meta_file = cache_dir / f"{key}.json"

        if not cached_wav.exists():
            self._misses += 1
            return None

        # Check staleness
        if meta_file.exists():
            try:
                meta = json.loads(meta_file.read_text(encoding="utf-8"))
                created_at = meta.get("created_at", 0)
                if time.time() - created_at > self._max_age_seconds:
                    logger.debug(f"[cache] Stale entry: {key}")
                    self._misses += 1
                    return None
            except Exception:
                pass

        # Verify file is not empty/corrupt
        if cached_wav.stat().st_size < 100:
            self._misses += 1
            return None

        self._hits += 1
        logger.debug(f"[cache] HIT: {key[:10]}... ({cached_wav.name})")
        return cached_wav

    def put(
        self,
        video_id: int,
        text: str,
        language: str,
        engine: str,
        source_path: Path,
        voice_id: str = "",
        speed: float = 1.0,
        reference_audio: Optional[Path] = None,
        metadata: Optional[dict] = None,
    ) -> Path:
        """
        Store a synthesized segment in cache.
        Copies source_path to cache directory.
        Returns the cached file path.
        """
        ref_hash = self._reference_hash(reference_audio)
        key = self._make_key(text, language, engine, voice_id, speed, ref_hash)
        cache_dir = self._cache_dir(video_id)
        cache_dir.mkdir(parents=True, exist_ok=True)

        cached_wav = cache_dir / f"{key}.wav"
        meta_file = cache_dir / f"{key}.json"

        # Copy audio file
        shutil.copy2(str(source_path), str(cached_wav))

        # Write metadata
        meta = {
            "created_at": time.time(),
            "text": text[:100],  # truncate for readability
            "language": language,
            "engine": engine,
            "voice_id": voice_id,
            "speed": speed,
            "reference_hash": ref_hash,
            **(metadata or {}),
        }
        meta_file.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

        logger.debug(f"[cache] PUT: {key[:10]}... ({cached_wav.name})")
        return cached_wav

    def invalidate(self, video_id: int) -> int:
        """Clear all cached segments for a video. Returns count of removed files."""
        cache_dir = self._cache_dir(video_id)
        if not cache_dir.exists():
            return 0
        count = 0
        for f in cache_dir.iterdir():
            f.unlink()
            count += 1
        logger.info(f"[cache] Invalidated {count} entries for video {video_id}")
        return count

    @property
    def stats(self) -> dict:
        """Cache hit/miss statistics."""
        total = self._hits + self._misses
        hit_rate = self._hits / total if total > 0 else 0.0
        return {
            "hits": self._hits,
            "misses": self._misses,
            "total": total,
            "hit_rate": round(hit_rate, 3),
        }


# Module-level singleton
segment_cache = SegmentCache()
