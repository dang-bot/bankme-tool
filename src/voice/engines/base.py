"""
Abstract base class + data contracts cho mọi TTS engine.

Thiết kế (Phase 1):
  - Mọi engine (XTTSv2, F5-TTS, Edge-TTS, gTTS, ElevenLabs...) sẽ kế thừa
    `BaseTTSEngine` và implement `synthesize()`.
  - `TTSRequest` / `TTSResult` là data contract duy nhất đi qua pipeline,
    giúp đổi engine mà không cần đụng code gọi.
  - `is_available()` cho phép registry tự fallback nếu thiếu GPU/model/API key.
  - Không import torch / heavy deps ở tầng base để giữ file nhẹ.
"""
from __future__ import annotations

import abc
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Optional

from loguru import logger

Gender = Literal["male", "female", "auto"]


class TTSEngineError(RuntimeError):
    """Lỗi chung phát sinh khi engine đang tổng hợp giọng."""


class TTSEngineUnavailable(TTSEngineError):
    """Engine không thể khởi tạo được (thiếu GPU / model / API key)."""


@dataclass(frozen=True)
class TTSCapabilities:
    """Khả năng khai báo của engine, dùng để registry quyết định fallback."""

    name: str
    supports_voice_cloning: bool = False
    supports_languages: tuple[str, ...] = ()
    requires_gpu: bool = False
    min_vram_gb: float = 0.0
    requires_network: bool = False
    requires_api_key: bool = False
    # Thứ tự ưu tiên mặc định khi người dùng không chỉ định
    # (số nhỏ = ưu tiên cao). Registry có thể override bằng env.
    default_priority: int = 100


@dataclass
class TTSRequest:
    """Đầu vào chuẩn cho một lần synthesize."""

    text: str
    output_path: Path
    language: str = "vi"
    gender: Gender = "auto"
    # Dùng cho voice-cloning engines (XTTSv2, F5-TTS...)
    reference_audio: Optional[Path] = None
    # Tên voice preset (ví dụ Edge-TTS: "vi-VN-NamMinhNeural")
    voice_id: Optional[str] = None
    # Tốc độ đọc. 1.0 = nguyên bản.
    speed: float = 1.0
    # Metadata tự do (ví dụ speaker_id để phục vụ speaker mode)
    extra: dict = field(default_factory=dict)

    def validate(self) -> None:
        if not self.text or not self.text.strip():
            raise ValueError("TTSRequest.text is empty")
        if self.output_path is None:
            raise ValueError("TTSRequest.output_path is required")
        if self.speed <= 0:
            raise ValueError(f"TTSRequest.speed must be > 0, got {self.speed}")


@dataclass
class TTSResult:
    """Kết quả trả về từ engine."""

    output_path: Path
    engine: str
    duration_seconds: float = 0.0  # độ dài file audio ước tính
    elapsed_seconds: float = 0.0   # thời gian tổng hợp
    voice_id: Optional[str] = None
    metadata: dict = field(default_factory=dict)


class BaseTTSEngine(abc.ABC):
    """
    Hợp đồng tối thiểu mọi engine TTS phải tuân thủ.

    Lifecycle dự kiến:
        engine = ConcreteEngine(...)
        if engine.is_available():
            result = engine.synthesize(request)
    """

    #: Thông tin năng lực (override trong subclass).
    capabilities: TTSCapabilities = TTSCapabilities(name="base")

    def __init__(self, **kwargs) -> None:
        self._config = kwargs

    # -------- Public API --------

    @property
    def name(self) -> str:
        return self.capabilities.name

    def synthesize(self, request: TTSRequest) -> TTSResult:
        """Entry point công khai, có validate + đo thời gian."""
        request.validate()
        request.output_path.parent.mkdir(parents=True, exist_ok=True)

        logger.debug(
            f"[{self.name}] synthesize lang={request.language} "
            f"gender={request.gender} speed={request.speed} "
            f"text_len={len(request.text)}"
        )

        started = time.perf_counter()
        try:
            result = self._synthesize(request)
        except TTSEngineError:
            raise
        except Exception as exc:  # noqa: BLE001 - bọc thành lỗi có ngữ cảnh
            raise TTSEngineError(f"[{self.name}] synth failed: {exc}") from exc

        elapsed = time.perf_counter() - started
        # Cho phép subclass đã set elapsed thì không đè.
        if not result.elapsed_seconds:
            result.elapsed_seconds = round(elapsed, 4)
        if not result.engine:
            result.engine = self.name
        return result

    # -------- Contract cho subclass --------

    @abc.abstractmethod
    def _synthesize(self, request: TTSRequest) -> TTSResult:
        """Thực hiện tổng hợp giọng. Subclass phải implement."""

    def is_available(self) -> bool:
        """
        Trả về True nếu engine sẵn sàng chạy (có GPU/model/API key...).
        Mặc định: True. Subclass override để kiểm tra cụ thể.
        """
        return True

    def warmup(self) -> None:  # optional
        """Tải model / kết nối trước để lần gọi đầu không quá chậm."""
        return None

    def unload(self) -> None:  # optional
        """Giải phóng tài nguyên (GPU memory) khi không còn dùng."""
        return None

    # -------- Helpers --------

    def supports_language(self, language: str) -> bool:
        langs = self.capabilities.supports_languages
        return not langs or language in langs

    def __repr__(self) -> str:  # pragma: no cover - debug only
        caps = self.capabilities
        return (
            f"<TTSEngine {caps.name} cloning={caps.supports_voice_cloning} "
            f"gpu={caps.requires_gpu} langs={len(caps.supports_languages)}>"
        )
