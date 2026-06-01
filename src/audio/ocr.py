"""
OCR Adapter (Phase 5, Task 2)

Pluggable OCR backend cho subtitle images do VideoSubFinder extract.
Không hardcode 1 engine duy nhất — thử theo priority:

  1. RapidOCR (rapidocr-onnxruntime) — lightweight, ONNX, ~100MB,
     Chinese + English + Vietnamese + Japanese.
  2. PaddleOCR (paddleocr + paddle) — chất lượng cao nhất cho tiếng
     Trung/Nhật/Hàn, nặng ~4GB.
  3. EasyOCR — multilingual, PyTorch-based.
  4. Tesseract (pytesseract) — lightweight binary, cần install system.
  5. Null (no-op) — tests/CI không có OCR engine nào.

Tất cả adapter kế thừa `OCRAdapter` và trả về list[OCRResult].

Thiết kế không import heavy deps ở top-level — mọi adapter chỉ import
thực sự khi được chọn.
"""
from __future__ import annotations

import abc
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Optional

from loguru import logger


# ─── Data ────────────────────────────────────────────────────────────────────

@dataclass
class OCRResult:
    """Kết quả OCR 1 ảnh."""
    text: str
    confidence: float = 1.0          # 0..1
    # Bounding boxes / raw lines nếu engine support (debug/visualize)
    lines: list[str] = field(default_factory=list)
    # Tên engine đã dùng
    engine: str = ""


# ─── Base ────────────────────────────────────────────────────────────────────

class OCRAdapter(abc.ABC):
    """Base interface for any OCR backend."""

    name: str = "base"

    @abc.abstractmethod
    def is_available(self) -> bool: ...

    @abc.abstractmethod
    def _recognize(self, image_path: Path, lang: str = "vi") -> OCRResult: ...

    def recognize(self, image_path: str | Path, lang: str = "vi") -> OCRResult:
        """Public entry — validates path before dispatching."""
        image_path = Path(image_path)
        if not image_path.exists():
            return OCRResult(text="", confidence=0.0, engine=self.name)
        try:
            return self._recognize(image_path, lang=lang)
        except Exception as e:  # noqa: BLE001
            logger.debug(f"[ocr/{self.name}] failed on {image_path.name}: {e}")
            return OCRResult(text="", confidence=0.0, engine=self.name)

    def recognize_batch(
        self, image_paths: list[Path], lang: str = "vi"
    ) -> list[OCRResult]:
        """Default: sequential. Subclass override để batch-GPU nếu engine hỗ trợ."""
        return [self.recognize(p, lang=lang) for p in image_paths]


# ─── RapidOCR (preferred) ────────────────────────────────────────────────────

class RapidOCRAdapter(OCRAdapter):
    """
    RapidOCR via rapidocr-onnxruntime.
    Model ~100MB, ONNX runtime (CPU mặc định, có ONNX-GPU build riêng).
    """

    name = "rapidocr"

    def __init__(self):
        self._engine = None
        self._available: Optional[bool] = None

    def is_available(self) -> bool:
        if self._available is not None:
            return self._available
        try:
            import rapidocr_onnxruntime  # noqa: F401
            self._available = True
        except ImportError:
            self._available = False
        return self._available

    def _ensure_engine(self):
        if self._engine is not None:
            return self._engine
        from rapidocr_onnxruntime import RapidOCR
        self._engine = RapidOCR()
        return self._engine

    def _recognize(self, image_path: Path, lang: str = "vi") -> OCRResult:
        engine = self._ensure_engine()
        # RapidOCR trả về (result, elapse)
        # result = [[box, text, score], ...] hoặc None nếu không text
        raw_result, _ = engine(str(image_path))

        if not raw_result:
            return OCRResult(text="", confidence=0.0, engine=self.name)

        lines: list[str] = []
        confidences: list[float] = []
        for item in raw_result:
            # item[0] = 4-point bbox, item[1] = text, item[2] = score
            if len(item) >= 3:
                text = (item[1] or "").strip()
                if text:
                    lines.append(text)
                    try:
                        confidences.append(float(item[2]))
                    except (TypeError, ValueError):
                        confidences.append(0.5)

        merged = " ".join(lines).strip()
        avg_conf = sum(confidences) / len(confidences) if confidences else 0.0
        return OCRResult(
            text=merged,
            confidence=round(avg_conf, 3),
            lines=lines,
            engine=self.name,
        )


# ─── PaddleOCR ───────────────────────────────────────────────────────────────

class PaddleOCRAdapter(OCRAdapter):
    """PaddleOCR backend (high quality but heavy: ~4GB including paddle runtime)."""

    name = "paddleocr"

    def __init__(self):
        self._engine = None
        self._available: Optional[bool] = None

    def is_available(self) -> bool:
        if self._available is not None:
            return self._available
        try:
            import paddleocr  # noqa: F401
            self._available = True
        except ImportError:
            self._available = False
        return self._available

    def _ensure_engine(self, lang: str):
        if self._engine is not None:
            return self._engine
        from paddleocr import PaddleOCR
        # `lang` options: 'ch', 'en', 'vi' (since 2.6), 'japan', 'korean', etc.
        self._engine = PaddleOCR(use_angle_cls=True, lang=self._map_lang(lang), show_log=False)
        return self._engine

    @staticmethod
    def _map_lang(lang: str) -> str:
        mapping = {
            "vi": "vi",
            "zh": "ch",
            "ja": "japan",
            "ko": "korean",
            "en": "en",
            "th": "th",
        }
        return mapping.get(lang, "en")

    def _recognize(self, image_path: Path, lang: str = "vi") -> OCRResult:
        engine = self._ensure_engine(lang)
        # PaddleOCR.ocr returns list[list[ [box, (text, score)] ]]
        raw = engine.ocr(str(image_path), cls=True)
        if not raw or not raw[0]:
            return OCRResult(text="", confidence=0.0, engine=self.name)

        lines = []
        confidences: list[float] = []
        for line_item in raw[0]:
            if len(line_item) >= 2:
                text_conf = line_item[1]
                if isinstance(text_conf, (tuple, list)) and len(text_conf) >= 2:
                    text = (text_conf[0] or "").strip()
                    if text:
                        lines.append(text)
                        try:
                            confidences.append(float(text_conf[1]))
                        except (TypeError, ValueError):
                            confidences.append(0.5)

        merged = " ".join(lines).strip()
        avg_conf = sum(confidences) / len(confidences) if confidences else 0.0
        return OCRResult(
            text=merged, confidence=round(avg_conf, 3),
            lines=lines, engine=self.name,
        )


# ─── EasyOCR ─────────────────────────────────────────────────────────────────

class EasyOCRAdapter(OCRAdapter):
    name = "easyocr"

    def __init__(self):
        self._reader = None
        self._last_lang: Optional[str] = None
        self._available: Optional[bool] = None

    def is_available(self) -> bool:
        if self._available is not None:
            return self._available
        try:
            import easyocr  # noqa: F401
            self._available = True
        except ImportError:
            self._available = False
        return self._available

    def _ensure_reader(self, lang: str):
        if self._reader is not None and self._last_lang == lang:
            return self._reader
        import easyocr
        # EasyOCR accepts ISO codes: 'vi', 'en', 'ch_sim', 'ja', 'ko', 'th'
        mapping = {"zh": "ch_sim"}
        lang_code = mapping.get(lang, lang)
        self._reader = easyocr.Reader([lang_code, "en"], gpu=False)
        self._last_lang = lang
        return self._reader

    def _recognize(self, image_path: Path, lang: str = "vi") -> OCRResult:
        reader = self._ensure_reader(lang)
        # results: list[(bbox, text, confidence)]
        results = reader.readtext(str(image_path))
        if not results:
            return OCRResult(text="", confidence=0.0, engine=self.name)
        lines = [r[1] for r in results if r[1]]
        confidences = [float(r[2]) for r in results if len(r) >= 3]
        avg = sum(confidences) / len(confidences) if confidences else 0.0
        return OCRResult(
            text=" ".join(lines).strip(),
            confidence=round(avg, 3),
            lines=lines,
            engine=self.name,
        )


# ─── Tesseract ───────────────────────────────────────────────────────────────

class TesseractAdapter(OCRAdapter):
    name = "tesseract"

    def is_available(self) -> bool:
        try:
            import pytesseract  # noqa: F401
            import shutil as _sh
            return _sh.which("tesseract") is not None
        except ImportError:
            return False

    def _recognize(self, image_path: Path, lang: str = "vi") -> OCRResult:
        import pytesseract
        mapping = {"vi": "vie", "zh": "chi_sim", "ja": "jpn", "ko": "kor",
                   "en": "eng", "th": "tha"}
        tess_lang = mapping.get(lang, "eng")
        text = pytesseract.image_to_string(str(image_path), lang=tess_lang).strip()
        # Tesseract doesn't give easy per-image confidence → use 0.5 placeholder
        return OCRResult(
            text=text,
            confidence=0.5 if text else 0.0,
            lines=[line for line in text.splitlines() if line.strip()],
            engine=self.name,
        )


# ─── Null (for tests) ────────────────────────────────────────────────────────

class NullOCRAdapter(OCRAdapter):
    """No-op adapter — `is_available()` returns True but returns empty text."""

    name = "null"

    def is_available(self) -> bool:
        return True

    def _recognize(self, image_path: Path, lang: str = "vi") -> OCRResult:
        return OCRResult(text="", confidence=0.0, engine=self.name)


# ─── Factory ─────────────────────────────────────────────────────────────────

_PRIORITY: tuple[type[OCRAdapter], ...] = (
    RapidOCRAdapter,
    PaddleOCRAdapter,
    EasyOCRAdapter,
    TesseractAdapter,
)


def get_ocr_adapter(
    prefer: Optional[str] = None,
    allow_null: bool = False,
) -> OCRAdapter:
    """
    Trả về adapter đầu tiên available theo priority.

    Args:
        prefer: Force một engine cụ thể (name lowercase) — raises nếu không có.
        allow_null: Nếu True và không có engine nào → trả NullOCRAdapter
                    (để CI / tests chạy được).

    Raises:
        RuntimeError: Không có engine nào và allow_null=False.
    """
    if prefer:
        name = prefer.lower()
        for cls in _PRIORITY + (NullOCRAdapter,):
            adapter = cls()
            if adapter.name == name:
                if adapter.is_available() or name == "null":
                    return adapter
                raise RuntimeError(
                    f"OCR engine '{name}' preferred but not available."
                )
        raise RuntimeError(f"Unknown OCR engine: {name}")

    for cls in _PRIORITY:
        adapter = cls()
        if adapter.is_available():
            logger.info(f"[ocr] Using {adapter.name}")
            return adapter

    if allow_null:
        logger.warning("[ocr] No OCR engine available; using NullOCRAdapter.")
        return NullOCRAdapter()

    raise RuntimeError(
        "No OCR engine available. Install one of: "
        "rapidocr-onnxruntime, paddleocr, easyocr, pytesseract."
    )
