"""
OCR-First Translator Module
Provides a high-accuracy translation pipeline by extracting hard-coded subtitles from non-English videos (e.g. Chinese/Japanese) using VideoSubFinder + OCR, and translating them directly.
"""
from pathlib import Path
import srt
from loguru import logger
from datetime import timedelta
from src.audio.subtitle_detector import subtitle_detector
from src.audio.ocr import get_ocr_adapter
from src.translation.srt_translator import srt_translator
from config.settings import settings

class OCRFirstTranslator:
    """Extracts hardsubs from video, OCRs them, and translates directly without Whisper."""

    def __init__(self):
        self.processed_dir = Path(settings.processed_dir)

    def extract_and_translate(self, video_path: str, video_id: int, 
                              source_lang: str = "zh", target_lang: str = "vi") -> dict:
        """
        Runs VideoSubFinder to extract text frames, runs OCR on them, 
        composes an original SRT, and translates it to target language.
        """
        video_path = Path(video_path)
        if not video_path.exists():
            raise FileNotFoundError(f"Video file not found at: {video_path}")

        logger.info(f"[ocr-translator] Starting OCR-First pipeline for video {video_id} (source: {source_lang})")

        # Step 1: Detect subtitle timings and images using VideoSubFinder
        if not subtitle_detector.is_available():
            raise RuntimeError("VideoSubFinder binary is not available. Please install it first.")

        vsf_result = subtitle_detector.detect(video_path, video_id=video_id)
        timings = vsf_result.subtitle_timings

        if not timings:
            logger.warning("[ocr-translator] No hard subtitles detected by VideoSubFinder.")
            return {"success": False, "error": "No hardsubs detected"}

        # Step 2: Initialize OCR Adapter
        ocr_adapter = get_ocr_adapter(allow_null=True)
        logger.info(f"[ocr-translator] Using OCR engine: {ocr_adapter.name}")

        original_subs = []
        out_idx = 1

        # Step 3: Run OCR on each frame
        for i, t in enumerate(timings):
            if not t.frame_path or not t.frame_path.exists():
                continue

            ocr_res = ocr_adapter.recognize(t.frame_path, lang=source_lang)
            text = ocr_res.text.strip()

            if not text or ocr_res.confidence < 0.4:
                continue

            original_subs.append(
                srt.Subtitle(
                    index=out_idx,
                    start=timedelta(seconds=t.start_seconds),
                    end=timedelta(seconds=t.end_seconds),
                    content=text
                )
            )
            out_idx += 1

        if not original_subs:
            logger.warning("[ocr-translator] OCR extracted zero valid text lines.")
            return {"success": False, "error": "OCR returned empty text"}

        # Save to original.srt inside processed directory
        output_dir = self.processed_dir / str(video_id)
        output_dir.mkdir(parents=True, exist_ok=True)
        
        original_srt_path = output_dir / "original.srt"
        original_srt_path.write_text(srt.compose(original_subs), encoding="utf-8")
        logger.info(f"[ocr-translator] OCR-First original SRT saved to: {original_srt_path}")

        # Step 4: Translate SRT to target language using standard srt_translator
        translation_result = srt_translator.translate_srt(
            str(original_srt_path), video_id, target_lang=target_lang
        )

        return {
            "success": True,
            "video_id": video_id,
            "original_srt_path": str(original_srt_path),
            "translated_srt_path": translation_result["srt_path"],
            "segments_count": len(original_subs),
            "translation_stats": translation_result.get("pipeline_stages")
        }

ocr_first_translator = OCRFirstTranslator()
