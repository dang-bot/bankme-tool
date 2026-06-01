"""
TTS Engine package.

Chứa:
  - base.py:          abstract `BaseTTSEngine`
  - piper_engine.py:  `PiperTTSEngine` (Phase 2, celebrity voices)
  - xtts_engine.py:   `XTTSEngine` (Phase 3, voice cloning XTTS-v2 Vietnamese)
  - registry.py:      factory + priority resolver (Phase 3)
"""
from src.voice.engines.base import (
    BaseTTSEngine,
    TTSRequest,
    TTSResult,
    TTSCapabilities,
    TTSEngineError,
    TTSEngineUnavailable,
)
from src.voice.engines.piper_engine import PiperTTSEngine, piper_engine
from src.voice.engines.xtts_engine import XTTSEngine, get_xtts_engine

__all__ = [
    "BaseTTSEngine",
    "TTSRequest",
    "TTSResult",
    "TTSCapabilities",
    "TTSEngineError",
    "TTSEngineUnavailable",
    "PiperTTSEngine",
    "piper_engine",
    "XTTSEngine",
    "get_xtts_engine",
]
