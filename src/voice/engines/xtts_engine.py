"""
XTTSEngine — XTTS-v2 Vietnamese voice cloning engine.

Sử dụng model viXTTS (capleaf/viXTTS) fine-tuned từ XTTS-v2 cho tiếng Việt,
hoặc fallback về model gốc coqui/XTTS-v2.

Tính năng chính:
  - Voice cloning thực sự: clone giọng từ reference audio 6-30s
  - GPU memory management: fp16, auto device selection
  - Voice embedding cache: tránh re-encode reference mỗi segment
  - OOM detection + auto fallback: nếu GPU OOM → chuyển CPU hoặc báo registry
  - Thread-safe model loading

Yêu cầu:
  - coqui-tts >= 0.22.0 (pip install coqui-tts)
  - torch >= 2.0 (đã có trong requirements)
  - GPU VRAM >= 4GB (khuyến nghị 6GB+), hoặc chạy CPU (chậm hơn ~5x)
"""
from __future__ import annotations

import gc
import hashlib
import threading
import time
from contextlib import nullcontext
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

# ─── Constants ───────────────────────────────────────────────────────────────

_VIXTTS_REPO = "capleaf/viXTTS"
_XTTS_REPO = "coqui/XTTS-v2"
_SAMPLE_RATE = 24000
_MIN_REFERENCE_SECONDS = 3
_MAX_REFERENCE_SECONDS = 30

# Inference defaults tuned for Vietnamese
_DEFAULT_TEMPERATURE = 0.65
_DEFAULT_LENGTH_PENALTY = 1.0
_DEFAULT_REPETITION_PENALTY = 2.0
_DEFAULT_TOP_K = 50
_DEFAULT_TOP_P = 0.8


class _EmbeddingCache:
    """
    LRU cache cho speaker embeddings (gpt_cond_latent + speaker_embedding).
    Key = hash(reference_audio_path + mtime) để invalidate khi file thay đổi.
    """

    def __init__(self, max_size: int = 16):
        self._cache: dict[str, tuple[Any, Any]] = {}
        self._order: list[str] = []
        self._max_size = max_size
        self._lock = threading.Lock()

    def _make_key(self, audio_path: Path) -> str:
        """Hash path + file modification time."""
        stat = audio_path.stat()
        raw = f"{audio_path.resolve()}:{stat.st_size}:{stat.st_mtime_ns}"
        return hashlib.sha256(raw.encode()).hexdigest()[:16]

    def get(self, audio_path: Path) -> Optional[tuple[Any, Any]]:
        key = self._make_key(audio_path)
        with self._lock:
            if key in self._cache:
                # Move to end (most recently used)
                self._order.remove(key)
                self._order.append(key)
                return self._cache[key]
        return None

    def put(self, audio_path: Path, gpt_cond_latent: Any, speaker_embedding: Any):
        key = self._make_key(audio_path)
        with self._lock:
            if key in self._cache:
                self._order.remove(key)
            elif len(self._cache) >= self._max_size:
                # Evict oldest
                oldest = self._order.pop(0)
                del self._cache[oldest]
            self._cache[key] = (gpt_cond_latent, speaker_embedding)
            self._order.append(key)

    def clear(self):
        with self._lock:
            self._cache.clear()
            self._order.clear()

    @property
    def size(self) -> int:
        return len(self._cache)


class XTTSEngine(BaseTTSEngine):
    """
    XTTS-v2 Vietnamese voice cloning engine.

    Lifecycle:
        engine = XTTSEngine(use_fp16=True)
        if engine.is_available():
            engine.warmup()
            result = engine.synthesize(request)  # request.reference_audio required
        engine.unload()  # free GPU memory
    """

    capabilities = TTSCapabilities(
        name="xtts_v2",
        supports_voice_cloning=True,
        supports_languages=("vi", "en", "es", "fr", "de", "it", "pt", "pl",
                            "tr", "ru", "nl", "cs", "ar", "zh-cn", "ja",
                            "hu", "ko", "hi"),
        requires_gpu=False,  # Có thể chạy CPU (chậm), GPU khuyến nghị
        min_vram_gb=3.5,  # fp16 chỉ cần ~1.8GB, để 3.5 cho an toàn
        requires_network=False,  # Sau khi download model
        requires_api_key=False,
        default_priority=10,  # Cao nhất (voice cloning quality)
    )

    def __init__(
        self,
        use_fp16: bool = True,
        use_deepspeed: bool = False,
        prefer_gpu: bool = True,
        max_retries_on_oom: int = 1,
        use_vixtts: bool = True,
        **kwargs,
    ) -> None:
        """
        Args:
            use_fp16: Dùng float16 để giảm VRAM (~50%). Mặc định True.
            use_deepspeed: Bật DeepSpeed inference (cần cài deepspeed). Nhanh hơn.
            prefer_gpu: Ưu tiên GPU nếu có. False = force CPU.
            max_retries_on_oom: Số lần retry khi OOM (chuyển CPU).
            use_vixtts: Dùng viXTTS (Vietnamese fine-tuned) thay vì XTTS gốc.
        """
        super().__init__(**kwargs)
        self._use_fp16 = use_fp16
        self._use_deepspeed = use_deepspeed
        self._prefer_gpu = prefer_gpu
        self._max_retries_on_oom = max_retries_on_oom
        self._use_vixtts = use_vixtts

        self._model: Any = None
        self._device: str = "cpu"
        self._model_lock = threading.Lock()
        self._embedding_cache = _EmbeddingCache(max_size=32)

        # Track OOM events for adaptive behavior
        self._oom_count = 0
        self._last_oom_time = 0.0

    # ─── Availability ────────────────────────────────────────────────────────

    def is_available(self) -> bool:
        """Check if XTTS can run (model files exist or can be downloaded)."""
        # Check if model directory has files
        model_dir = Path(settings.xtts_v2_dir)
        if model_dir.exists() and any(model_dir.glob("*.pth")):
            return True
        # Check if we can import TTS library
        try:
            import TTS  # noqa: F401
            return True
        except ImportError:
            return False

    # ─── GPU Management ──────────────────────────────────────────────────────

    def _detect_device(self) -> str:
        """Detect best available device."""
        if not self._prefer_gpu:
            return "cpu"
        try:
            import torch
            if torch.cuda.is_available():
                vram_gb = torch.cuda.get_device_properties(0).total_memory / (1024**3)
                if vram_gb >= self.capabilities.min_vram_gb:
                    logger.info(
                        f"[xtts_v2] CUDA available: {torch.cuda.get_device_name(0)} "
                        f"({vram_gb:.1f} GB VRAM)"
                    )
                    return "cuda"
                else:
                    logger.warning(
                        f"[xtts_v2] GPU has only {vram_gb:.1f}GB VRAM "
                        f"(need >{self.capabilities.min_vram_gb}GB). Using CPU."
                    )
                    return "cpu"
        except Exception:
            pass
        return "cpu"

    def _get_gpu_memory_info(self) -> dict:
        """Get current GPU memory usage."""
        try:
            import torch
            if torch.cuda.is_available():
                allocated = torch.cuda.memory_allocated() / (1024**3)
                reserved = torch.cuda.memory_reserved() / (1024**3)
                total = torch.cuda.get_device_properties(0).total_memory / (1024**3)
                return {
                    "allocated_gb": round(allocated, 2),
                    "reserved_gb": round(reserved, 2),
                    "total_gb": round(total, 2),
                    "free_gb": round(total - allocated, 2),
                }
        except Exception:
            pass
        return {}

    def _free_gpu_memory(self):
        """Aggressive GPU memory cleanup."""
        try:
            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
                gc.collect()
                torch.cuda.synchronize()
        except Exception:
            pass

    # ─── Model Loading ───────────────────────────────────────────────────────

    def _load_model(self, force_cpu: bool = False) -> Any:
        """Load XTTS model. Thread-safe, cached."""
        with self._model_lock:
            if self._model is not None:
                return self._model

            device = "cpu" if force_cpu else self._detect_device()
            self._device = device

            logger.info(f"[xtts_v2] Loading model on {device}...")
            t0 = time.perf_counter()

            try:
                model = self._load_vixtts(device) if self._use_vixtts else None
                if model is None:
                    model = self._load_coqui_xtts(device)
            except Exception as e:
                raise TTSEngineUnavailable(
                    f"Failed to load XTTS model: {e}"
                ) from e

            elapsed = time.perf_counter() - t0
            logger.info(f"[xtts_v2] Model loaded in {elapsed:.1f}s on {device}")

            self._model = model
            return model

    def _load_vixtts(self, device: str) -> Any:
        """
        Load viXTTS model (Vietnamese fine-tuned).
        Tries local path first, then downloads from HuggingFace.

        viXTTS mở rộng tokenizer gốc của XTTS-v2 để hỗ trợ tiếng Việt.
        Cần patch tokenizer trước khi load model.
        """
        import torch

        model_dir = Path(settings.xtts_v2_dir)

        # Check for local viXTTS files
        config_path = model_dir / "config.json"
        if not config_path.exists():
            # Try downloading from HuggingFace
            logger.info(f"[xtts_v2] Downloading viXTTS from {_VIXTTS_REPO}...")
            try:
                from huggingface_hub import snapshot_download
                snapshot_download(
                    repo_id=_VIXTTS_REPO,
                    local_dir=str(model_dir),
                    local_dir_use_symlinks=False,
                )
                logger.info(f"[xtts_v2] viXTTS downloaded to {model_dir}")
            except Exception as e:
                logger.warning(f"[xtts_v2] viXTTS download failed: {e}")
                return None

        if not config_path.exists():
            logger.warning("[xtts_v2] viXTTS config.json not found after download")
            return None

        try:
            from TTS.tts.configs.xtts_config import XttsConfig
            from TTS.tts.models.xtts import Xtts

            # Patch tokenizer to support Vietnamese BEFORE loading model
            self._patch_tokenizer_for_vietnamese()

            config = XttsConfig()
            config.load_json(str(config_path))
            model = Xtts.init_from_config(config)

            # Check for vocab.json (viXTTS has custom tokenizer)
            vocab_path = model_dir / "vocab.json"
            checkpoint_dir = str(model_dir)

            load_kwargs = {
                "config": config,
                "checkpoint_dir": checkpoint_dir,
                "use_deepspeed": self._use_deepspeed and device == "cuda",
            }
            if vocab_path.exists():
                load_kwargs["vocab_path"] = str(vocab_path)

            model.load_checkpoint(**load_kwargs)

            # Move to device
            if device == "cuda":
                model.cuda()
                # XTTS model fp32 trên GPU chỉ dùng ~1.8GB VRAM
                # Không dùng .half() vì speaker encoder không tương thích
                logger.info("[xtts_v2] Model on CUDA fp32 (~1.8GB VRAM)")
            else:
                # CPU: always fp32
                model.float()

            model.eval()
            logger.info("[xtts_v2] viXTTS model loaded successfully")
            return model

        except Exception as e:
            logger.warning(f"[xtts_v2] viXTTS load failed: {e}")
            return None

    @staticmethod
    def _patch_tokenizer_for_vietnamese():
        """
        Monkey-patch TTS tokenizer to support Vietnamese language.
        viXTTS expanded the tokenizer vocab to include Vietnamese characters,
        but the standard coqui-tts library doesn't have 'vi' in its
        supported language list for text preprocessing.
        """
        try:
            from TTS.tts.layers.xtts.tokenizer import VoiceBpeTokenizer

            original_preprocess = VoiceBpeTokenizer.preprocess_text

            def patched_preprocess_text(self, txt, lang):
                """Allow Vietnamese through without special preprocessing."""
                if lang == "vi":
                    # Vietnamese: basic cleanup, no special phonemization needed
                    # viXTTS was trained with raw Vietnamese text
                    txt = txt.strip()
                    # Remove multiple spaces
                    import re
                    txt = re.sub(r'\s+', ' ', txt)
                    return txt
                return original_preprocess(self, txt, lang)

            VoiceBpeTokenizer.preprocess_text = patched_preprocess_text
            logger.debug("[xtts_v2] Patched tokenizer for Vietnamese support")
        except Exception as e:
            logger.warning(f"[xtts_v2] Tokenizer patch failed: {e}")

    def _load_coqui_xtts(self, device: str) -> Any:
        """
        Fallback: Load standard XTTS-v2 via TTS API.
        Vietnamese support is limited but functional.
        """
        import torch

        try:
            from TTS.api import TTS

            model_name = "tts_models/multilingual/multi-dataset/xtts_v2"
            logger.info(f"[xtts_v2] Loading via TTS API: {model_name}")

            tts = TTS(model_name)
            if device == "cuda":
                tts = tts.to("cuda")

            # Wrap TTS API in a compatible interface
            return _TTSApiWrapper(tts, device)

        except ImportError as e:
            raise TTSEngineUnavailable(
                "coqui-tts not installed. Run: pip install coqui-tts"
            ) from e

    # ─── Speaker Embedding ───────────────────────────────────────────────────

    def _get_speaker_embedding(
        self, reference_audio: Path, model: Any
    ) -> tuple[Any, Any]:
        """
        Get speaker conditioning latents from reference audio.
        Uses cache to avoid re-encoding the same reference.
        """
        # Check cache first
        cached = self._embedding_cache.get(reference_audio)
        if cached is not None:
            logger.debug(f"[xtts_v2] Speaker embedding cache HIT: {reference_audio.name}")
            return cached

        logger.info(f"[xtts_v2] Computing speaker embedding from: {reference_audio.name}")
        t0 = time.perf_counter()

        if isinstance(model, _TTSApiWrapper):
            # TTS API doesn't expose embeddings directly; skip caching
            return (None, None)

        # Direct model API
        gpt_cond_latent, speaker_embedding = model.get_conditioning_latents(
            audio_path=[str(reference_audio)]
        )

        elapsed = time.perf_counter() - t0
        logger.info(f"[xtts_v2] Speaker embedding computed in {elapsed:.2f}s")

        # Cache it
        self._embedding_cache.put(reference_audio, gpt_cond_latent, speaker_embedding)
        return gpt_cond_latent, speaker_embedding

    # ─── Core Synthesis ──────────────────────────────────────────────────────

    def _synthesize(self, request: TTSRequest) -> TTSResult:
        """Synthesize speech with voice cloning."""
        if not request.reference_audio or not request.reference_audio.exists():
            raise TTSEngineError(
                "[xtts_v2] reference_audio is required for voice cloning. "
                f"Got: {request.reference_audio}"
            )

        # Validate reference audio duration
        ref_duration = self._get_audio_duration(request.reference_audio)
        if ref_duration < _MIN_REFERENCE_SECONDS:
            logger.warning(
                f"[xtts_v2] Reference audio too short ({ref_duration:.1f}s < "
                f"{_MIN_REFERENCE_SECONDS}s). Quality may be poor."
            )

        # Try synthesis with OOM fallback
        try:
            return self._do_synthesize(request, force_cpu=False)
        except (RuntimeError, MemoryError) as e:
            if self._is_oom_error(e):
                return self._handle_oom(request, e)
            raise TTSEngineError(f"[xtts_v2] Synthesis failed: {e}") from e

    def _do_synthesize(self, request: TTSRequest, force_cpu: bool = False) -> TTSResult:
        """Actual synthesis logic."""
        import torch
        import torchaudio

        model = self._load_model(force_cpu=force_cpu)

        # Map language code
        language = self._map_language(request.language)

        # Handle TTS API wrapper differently
        if isinstance(model, _TTSApiWrapper):
            return self._synthesize_via_api(model, request, language)

        # Direct model inference (viXTTS path)
        gpt_cond_latent, speaker_embedding = self._get_speaker_embedding(
            request.reference_audio, model
        )

        # Inference parameters
        speed = max(0.8, min(1.5, request.speed))

        with torch.no_grad():
            # Use autocast for mixed precision inference (saves VRAM during compute)
            use_amp = self._use_fp16 and self._device == "cuda"
            ctx = torch.amp.autocast("cuda") if use_amp else nullcontext()
            with ctx:
                out = model.inference(
                    text=request.text,
                    language=language,
                    gpt_cond_latent=gpt_cond_latent,
                    speaker_embedding=speaker_embedding,
                    temperature=_DEFAULT_TEMPERATURE,
                    length_penalty=_DEFAULT_LENGTH_PENALTY,
                    repetition_penalty=_DEFAULT_REPETITION_PENALTY,
                    top_k=_DEFAULT_TOP_K,
                    top_p=_DEFAULT_TOP_P,
                    speed=speed,
                    enable_text_splitting=len(request.text) > 200,
                )

        # Save output
        wav_tensor = torch.tensor(out["wav"]).unsqueeze(0).float()  # ensure fp32 for saving
        output_path = request.output_path

        # Ensure .wav extension for torchaudio
        if output_path.suffix.lower() != ".wav":
            output_path = output_path.with_suffix(".wav")

        torchaudio.save(str(output_path), wav_tensor.cpu(), _SAMPLE_RATE)

        # Calculate duration
        duration_s = wav_tensor.shape[-1] / _SAMPLE_RATE

        return TTSResult(
            output_path=output_path,
            engine=self.name,
            duration_seconds=round(duration_s, 3),
            voice_id="vixtts_clone",
            metadata={
                "device": self._device,
                "fp16": self._use_fp16 and self._device == "cuda",
                "language": language,
                "reference_audio": str(request.reference_audio),
                "embedding_cached": self._embedding_cache.get(request.reference_audio) is not None,
                "speed": speed,
            },
        )

    def _synthesize_via_api(
        self, wrapper: "_TTSApiWrapper", request: TTSRequest, language: str
    ) -> TTSResult:
        """Synthesis via TTS API (fallback path)."""
        import torch

        output_path = request.output_path
        if output_path.suffix.lower() != ".wav":
            output_path = output_path.with_suffix(".wav")

        wrapper.tts.tts_to_file(
            text=request.text,
            file_path=str(output_path),
            speaker_wav=[str(request.reference_audio)],
            language=language,
            split_sentences=len(request.text) > 200,
        )

        # Get duration
        duration_s = self._get_audio_duration(output_path)

        return TTSResult(
            output_path=output_path,
            engine=self.name,
            duration_seconds=round(duration_s, 3),
            voice_id="xtts_v2_api_clone",
            metadata={
                "device": wrapper.device,
                "api_mode": True,
                "language": language,
                "reference_audio": str(request.reference_audio),
            },
        )

    # ─── OOM Handling ────────────────────────────────────────────────────────

    def _is_oom_error(self, error: Exception) -> bool:
        """Detect if error is an Out-Of-Memory error."""
        error_str = str(error).lower()
        oom_indicators = [
            "out of memory",
            "cuda out of memory",
            "oom",
            "cudnn_status_alloc_failed",
            "cublas_status_alloc_failed",
            "not enough memory",
        ]
        return any(indicator in error_str for indicator in oom_indicators)

    def _handle_oom(self, request: TTSRequest, original_error: Exception) -> TTSResult:
        """
        Handle OOM: free memory, retry on CPU if allowed.
        """
        self._oom_count += 1
        self._last_oom_time = time.time()

        logger.warning(
            f"[xtts_v2] OOM detected (count={self._oom_count}). "
            f"Attempting recovery..."
        )

        # Step 1: Unload model and free GPU memory
        self._unload_model()
        self._free_gpu_memory()

        # Step 2: Retry on CPU if we haven't exceeded max retries
        if self._oom_count <= self._max_retries_on_oom:
            logger.info("[xtts_v2] Retrying on CPU after OOM...")
            try:
                return self._do_synthesize(request, force_cpu=True)
            except Exception as e:
                logger.error(f"[xtts_v2] CPU retry also failed: {e}")
                raise TTSEngineError(
                    f"[xtts_v2] OOM on GPU and CPU retry failed: {e}"
                ) from e

        # Step 3: If too many OOMs, raise unavailable to trigger registry fallback
        raise TTSEngineUnavailable(
            f"[xtts_v2] Repeated OOM errors ({self._oom_count}x). "
            f"Engine marked unavailable. Original: {original_error}"
        )

    # ─── Lifecycle ───────────────────────────────────────────────────────────

    def warmup(self) -> None:
        """Pre-load model to avoid cold start on first synthesis."""
        try:
            self._load_model()
            logger.info("[xtts_v2] Warmup complete")
        except Exception as e:
            logger.warning(f"[xtts_v2] Warmup failed (will retry on first use): {e}")

    def unload(self) -> None:
        """Release GPU memory and clear caches."""
        self._unload_model()
        self._embedding_cache.clear()
        logger.info("[xtts_v2] Unloaded model and cleared caches")

    def _unload_model(self):
        """Internal: release model from memory."""
        with self._model_lock:
            if self._model is not None:
                if isinstance(self._model, _TTSApiWrapper):
                    del self._model.tts
                del self._model
                self._model = None
        self._free_gpu_memory()

    # ─── Helpers ─────────────────────────────────────────────────────────────

    @staticmethod
    def _map_language(lang: str) -> str:
        """Map our language codes to XTTS language codes."""
        mapping = {
            "vi": "vi",
            "en": "en",
            "zh": "zh-cn",
            "ja": "ja",
            "ko": "ko",
            "fr": "fr",
            "de": "de",
            "es": "es",
            "it": "it",
            "pt": "pt",
            "ru": "ru",
            "pl": "pl",
            "tr": "tr",
            "nl": "nl",
            "cs": "cs",
            "ar": "ar",
            "hu": "hu",
            "hi": "hi",
        }
        return mapping.get(lang, lang)

    @staticmethod
    def _get_audio_duration(audio_path: Path) -> float:
        """Get audio duration in seconds."""
        try:
            import torchaudio
            info = torchaudio.info(str(audio_path))
            return info.num_frames / info.sample_rate
        except Exception:
            pass
        # Fallback: wave module
        try:
            import wave
            with wave.open(str(audio_path), "rb") as wf:
                return wf.getnframes() / float(wf.getframerate() or 22050)
        except Exception:
            return 0.0

    # ─── Status / Debug ──────────────────────────────────────────────────────

    @property
    def status(self) -> dict:
        """Get engine status for debugging."""
        return {
            "name": self.name,
            "model_loaded": self._model is not None,
            "device": self._device,
            "fp16": self._use_fp16,
            "deepspeed": self._use_deepspeed,
            "use_vixtts": self._use_vixtts,
            "embedding_cache_size": self._embedding_cache.size,
            "oom_count": self._oom_count,
            "gpu_memory": self._get_gpu_memory_info(),
        }


class _TTSApiWrapper:
    """Thin wrapper around TTS API to provide a uniform interface."""

    def __init__(self, tts: Any, device: str):
        self.tts = tts
        self.device = device


# ─── Module-level singleton ──────────────────────────────────────────────────

def create_xtts_engine(**kwargs) -> XTTSEngine:
    """Factory function with sensible defaults based on available hardware."""
    import torch

    use_fp16 = torch.cuda.is_available()
    prefer_gpu = torch.cuda.is_available()

    return XTTSEngine(
        use_fp16=use_fp16,
        prefer_gpu=prefer_gpu,
        **kwargs,
    )


# Lazy singleton — only instantiated when first accessed
_xtts_engine: Optional[XTTSEngine] = None
_xtts_engine_lock = threading.Lock()


def get_xtts_engine() -> XTTSEngine:
    """Get or create the global XTTS engine instance."""
    global _xtts_engine
    if _xtts_engine is None:
        with _xtts_engine_lock:
            if _xtts_engine is None:
                _xtts_engine = create_xtts_engine()
    return _xtts_engine
