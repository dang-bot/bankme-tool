"""
PiperTTSEngine — wrapper cho piper-tts (OHF-Voice) dùng model Piper
fine-tune của nghimestudio/nghitts (giọng Mỹ Tâm, Trấn Thành, Ngọc Ngạn, Việt Thảo).

Điểm mấu chốt:
  - Chỉ load model ONCE per slug (LRU cache) để tránh tải lại 60MB mỗi segment.
  - `is_available()` kiểm tra có ít nhất 1 model trong `models/piper/vi_VN/index.json`.
  - `speed` → Piper `length_scale` (1.0 bình thường, <1.0 nhanh hơn, >1.0 chậm hơn).
  - Gender-based voice selection: nếu request không chỉ định `voice_id`, pick
    giọng đầu tiên trong `default_by_gender[gender]`.
  - Output: .wav, 22050 Hz mono 16-bit (đúng chuẩn Piper medium).

Không import heavy deps ở top-level, để `is_available()` an toàn.
"""
from __future__ import annotations

import json
import threading
import time
import wave
from functools import lru_cache
from pathlib import Path
from typing import Any, Optional

from loguru import logger

from config.settings import settings
from src.voice.engines.base import (
    BaseTTSEngine,
    TTSCapabilities,
    TTSEngineError,
    TTSEngineUnavailable,
    TTSRequest,
    TTSResult,
)


_PIPER_DIR_REL = Path("piper") / "vi_VN"
_VOICE_MAP_FILE = Path("config") / "piper_voices.json"

# Process-global cache cho PiperVoice (tránh tải ONNX runtime 60MB nhiều lần).
_voice_cache: dict[str, Any] = {}
_voice_cache_lock = threading.Lock()


def _load_voice_map() -> dict:
    """Load config/piper_voices.json (metadata về giọng)."""
    path = _VOICE_MAP_FILE
    if not path.exists():
        return {"voices": {}, "default_by_gender": {}, "fallback_order": []}
    return json.loads(path.read_text(encoding="utf-8"))


def _load_model_index() -> list[dict]:
    """Load index.json ghi bởi scripts/download_piper_models.py."""
    idx = Path(settings.models_dir) / _PIPER_DIR_REL / "index.json"
    if not idx.exists():
        return []
    return json.loads(idx.read_text(encoding="utf-8"))


class PiperTTSEngine(BaseTTSEngine):
    """TTS engine chạy Piper local (CPU mặc định, có thể bật use_cuda nếu có
    onnxruntime-gpu)."""

    capabilities = TTSCapabilities(
        name="piper",
        supports_voice_cloning=False,  # Piper không clone, chỉ chạy pretrained
        supports_languages=("vi",),
        requires_gpu=False,
        min_vram_gb=0.0,
        requires_network=False,
        requires_api_key=False,
        default_priority=20,  # Cao hơn edge_tts (50), thấp hơn f5_tts/xtts (10)
    )

    def __init__(
        self,
        use_cuda: bool = False,
        default_gender: str = "female",
        **kwargs,
    ) -> None:
        super().__init__(**kwargs)
        self._use_cuda = use_cuda
        self._default_gender = default_gender
        self._voice_map = _load_voice_map()
        self._models: dict[str, dict] = {m["slug"]: m for m in _load_model_index()}
        
        # Resolve all paths to be absolute based on the current models_dir to prevent stale path breaks
        for slug, m in self._models.items():
            onnx_path = Path(m["onnx_path"])
            if not onnx_path.exists():
                local_path = Path(settings.models_dir) / "piper" / "vi_VN" / slug / f"{slug}.onnx"
                if local_path.exists():
                    m["onnx_path"] = str(local_path.resolve())
            
            config_path = Path(m["config_path"])
            if not config_path.exists():
                local_cfg = Path(settings.models_dir) / "piper" / "vi_VN" / slug / f"{slug}.onnx.json"
                if local_cfg.exists():
                    m["config_path"] = str(local_cfg.resolve())

        logger.debug(
            f"[piper] loaded {len(self._models)} models: {list(self._models.keys())}"
        )

    # -------- Availability --------

    def is_available(self) -> bool:
        if not self._models:
            return False
        # Kiểm tra file .onnx còn tồn tại (có thể user xóa)
        for m in self._models.values():
            if Path(m["onnx_path"]).exists():
                return True
        return False

    # -------- Public helpers --------

    @property
    def available_voices(self) -> list[str]:
        return [s for s, m in self._models.items() if Path(m["onnx_path"]).exists()]

    def list_voices_by_gender(self, gender: str) -> list[str]:
        wanted = gender.lower()
        return [
            s for s, m in self._models.items()
            if m["gender"] == wanted and Path(m["onnx_path"]).exists()
        ]

    # -------- Voice resolution --------

    def resolve_voice(self, request: TTSRequest) -> str:
        """
        Xác định slug sẽ dùng cho request này.
        Thứ tự ưu tiên:
          1. `request.voice_id` (nếu có và tồn tại)
          2. `request.extra["speaker_id"]` -> map theo `speaker_to_slug` nếu có
          3. `request.gender` -> chọn slug đầu tiên trong default_by_gender
          4. fallback_order
        """
        # 1) voice_id explicit
        if request.voice_id and request.voice_id in self._models:
            return request.voice_id

        # 2) consistent per speaker
        speaker_id = request.extra.get("speaker_id") if request.extra else None
        speaker_map = request.extra.get("speaker_to_slug") if request.extra else None
        if speaker_id and speaker_map and speaker_id in speaker_map:
            slug = speaker_map[speaker_id]
            if slug in self._models:
                return slug

        # 3) by gender
        gender = (request.gender or self._default_gender).lower()
        if gender == "auto":
            gender = self._default_gender
        prefs = self._voice_map.get("default_by_gender", {}).get(gender, [])
        for slug in prefs:
            if slug in self._models:
                return slug

        # 4) fallback
        fallback = self._voice_map.get("fallback_order", [])
        for slug in fallback:
            if slug in self._models:
                return slug

        # Cuối cùng: slug đầu tiên available
        avail = self.available_voices
        if not avail:
            raise TTSEngineUnavailable("No Piper models available")
        return avail[0]

    # -------- Core load + synth --------

    def _load_voice(self, slug: str) -> Any:
        """Load + cache PiperVoice. Thread-safe."""
        with _voice_cache_lock:
            if slug in _voice_cache:
                return _voice_cache[slug]

            meta = self._models.get(slug)
            if not meta:
                raise TTSEngineError(f"Unknown Piper slug: {slug}")
            onnx_path = meta["onnx_path"]
            if not Path(onnx_path).exists():
                raise TTSEngineError(f"Piper ONNX missing: {onnx_path}")

            try:
                from piper import PiperVoice  # type: ignore
            except ImportError as e:
                raise TTSEngineUnavailable(
                    "piper-tts not installed. Run: pip install piper-tts"
                ) from e

            logger.info(f"[piper] loading voice '{slug}' from {onnx_path}")
            t0 = time.perf_counter()
            try:
                voice = PiperVoice.load(onnx_path, use_cuda=self._use_cuda)
            except Exception as e:  # noqa: BLE001
                raise TTSEngineError(f"Failed to load Piper voice {slug}: {e}") from e
            logger.info(f"[piper] loaded '{slug}' in {time.perf_counter() - t0:.2f}s")
            _voice_cache[slug] = voice
            return voice

    def warmup(self) -> None:
        """Preload giọng đầu tiên để lần sử dụng đầu không chậm."""
        avail = self.available_voices
        if avail:
            self._load_voice(avail[0])

    def unload(self) -> None:
        with _voice_cache_lock:
            _voice_cache.clear()

    def _build_syn_config(self, request: TTSRequest) -> Any:
        """Tạo SynthesisConfig của Piper (nếu có). speed -> length_scale nghịch đảo."""
        try:
            from piper import SynthesisConfig  # type: ignore
        except ImportError:
            return None

        # speed=1 → length_scale=1; speed=1.25 → length_scale=1/1.25=0.8 (nhanh hơn)
        speed = max(0.5, min(2.0, request.speed))
        length_scale = 1.0 / speed
        return SynthesisConfig(
            length_scale=length_scale,
            noise_scale=0.667,
            noise_w_scale=0.8,
            normalize_audio=True,
        )

    def _synthesize(self, request: TTSRequest) -> TTSResult:
        if not self.is_available():
            raise TTSEngineUnavailable("Piper: no models available")
        if not self.supports_language(request.language):
            # Piper nghitts chỉ tiếng Việt; nếu request ngôn ngữ khác, từ chối
            # để registry tự fallback sang engine khác.
            raise TTSEngineUnavailable(
                f"Piper (vi) does not support language={request.language!r}"
            )

        slug = self.resolve_voice(request)
        voice = self._load_voice(slug)
        syn_config = self._build_syn_config(request)

        out = Path(request.output_path)
        out.parent.mkdir(parents=True, exist_ok=True)

        try:
            with wave.open(str(out), "wb") as wf:
                if syn_config is not None:
                    voice.synthesize_wav(request.text, wf, syn_config=syn_config)
                else:
                    voice.synthesize_wav(request.text, wf)
        except Exception as e:  # noqa: BLE001
            raise TTSEngineError(f"Piper synth failed ({slug}): {e}") from e

        # Đo duration của file wav tạo ra
        try:
            with wave.open(str(out), "rb") as wf:
                frames = wf.getnframes()
                rate = wf.getframerate() or 22050
                duration_s = frames / float(rate)
        except Exception:
            duration_s = 0.0

        meta = self._models.get(slug, {})
        return TTSResult(
            output_path=out,
            engine=self.name,
            duration_seconds=round(duration_s, 3),
            voice_id=slug,
            metadata={
                "display_name": meta.get("display_name"),
                "gender": meta.get("gender"),
                "use_cuda": self._use_cuda,
                "length_scale": 1.0 / max(0.5, min(2.0, request.speed)),
            },
        )


# Module-level singleton tiện dùng
piper_engine = PiperTTSEngine()
