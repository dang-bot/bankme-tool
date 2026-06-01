"""
TTS Engine Registry — Priority-based engine selection with auto-fallback.

Quản lý danh sách engine theo thứ tự ưu tiên (từ settings.tts_engine_priority).
Khi engine ưu tiên cao nhất fail (OOM, unavailable), tự động fallback xuống
engine tiếp theo.

Usage:
    from src.voice.engines.registry import tts_registry

    result = tts_registry.synthesize(request)  # auto-select best engine
    # hoặc
    engine = tts_registry.get_engine("xtts_v2")  # get specific engine
"""
from __future__ import annotations

import threading
from typing import Optional

from loguru import logger

from config.settings import settings
from src.voice.engines.base import (
    BaseTTSEngine,
    TTSEngineError,
    TTSEngineUnavailable,
    TTSRequest,
    TTSResult,
)


class TTSEngineRegistry:
    """
    Registry quản lý tất cả TTS engines theo priority.
    Thread-safe, lazy initialization.
    """

    def __init__(self):
        self._engines: dict[str, BaseTTSEngine] = {}
        self._lock = threading.Lock()
        self._initialized = False

    def _ensure_initialized(self):
        """Lazy-init engines on first access."""
        if self._initialized:
            return
        with self._lock:
            if self._initialized:
                return
            self._register_engines()
            self._initialized = True

    def _register_engines(self):
        """Register all available engines."""
        # Piper (Phase 2)
        try:
            from src.voice.engines.piper_engine import PiperTTSEngine
            eng = PiperTTSEngine()
            self._engines["piper"] = eng
            logger.debug(f"[registry] Registered: piper (available={eng.is_available()})")
        except Exception as e:
            logger.debug(f"[registry] Piper registration skipped: {e}")

        # XTTS-v2 (Phase 3)
        try:
            from src.voice.engines.xtts_engine import get_xtts_engine
            eng = get_xtts_engine()
            self._engines["xtts_v2"] = eng
            logger.debug(f"[registry] Registered: xtts_v2 (available={eng.is_available()})")
        except Exception as e:
            logger.debug(f"[registry] XTTS-v2 registration skipped: {e}")

    @property
    def priority_order(self) -> list[str]:
        """Get engine names in priority order from settings."""
        return settings.tts_engine_priority_list

    def get_engine(self, name: str) -> Optional[BaseTTSEngine]:
        """Get a specific engine by name."""
        self._ensure_initialized()
        return self._engines.get(name)

    def get_available_engines(self) -> list[BaseTTSEngine]:
        """Get all available engines in priority order."""
        self._ensure_initialized()
        result = []
        for name in self.priority_order:
            eng = self._engines.get(name)
            if eng and eng.is_available():
                result.append(eng)
        return result

    def synthesize(self, request: TTSRequest) -> TTSResult:
        """
        Synthesize using the highest-priority available engine.
        Auto-fallback on failure.
        """
        self._ensure_initialized()
        errors: list[str] = []

        for name in self.priority_order:
            eng = self._engines.get(name)
            if eng is None:
                continue
            if not eng.is_available():
                logger.debug(f"[registry] {name} not available, skipping")
                continue

            # Check language support
            if not eng.supports_language(request.language):
                logger.debug(f"[registry] {name} doesn't support {request.language}")
                continue

            # Check voice cloning requirement
            if request.reference_audio and not eng.capabilities.supports_voice_cloning:
                logger.debug(f"[registry] {name} doesn't support voice cloning")
                continue

            try:
                logger.info(f"[registry] Trying engine: {name}")
                return eng.synthesize(request)
            except TTSEngineUnavailable as e:
                errors.append(f"{name}: unavailable ({e})")
                logger.warning(f"[registry] {name} unavailable: {e}")
                continue
            except TTSEngineError as e:
                errors.append(f"{name}: error ({e})")
                logger.warning(f"[registry] {name} failed: {e}")
                continue

        raise TTSEngineError(
            f"All engines failed for request. Errors: {'; '.join(errors)}"
        )

    @property
    def status(self) -> dict:
        """Get status of all registered engines."""
        self._ensure_initialized()
        return {
            "priority_order": self.priority_order,
            "engines": {
                name: {
                    "available": eng.is_available(),
                    "capabilities": {
                        "voice_cloning": eng.capabilities.supports_voice_cloning,
                        "gpu_required": eng.capabilities.requires_gpu,
                        "languages": eng.capabilities.supports_languages,
                    },
                }
                for name, eng in self._engines.items()
            },
        }


# Module-level singleton
tts_registry = TTSEngineRegistry()
