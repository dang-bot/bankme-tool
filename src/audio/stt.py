"""
Speech-to-Text Module
Uses OpenAI Whisper to transcribe vocal audio to SRT with precise timestamps.
"""
from faster_whisper import WhisperModel
import srt
from datetime import timedelta
from pathlib import Path
from loguru import logger
import torch
from config.settings import settings
from src.utils.retry import with_retry
from src.translation.deduplicator import SRTDeduplicator


def _similarity_ratio(a: str, b: str) -> float:
    """
    Levenshtein-based similarity ratio in [0, 1].
    Prefer rapidfuzz (C-backed), fall back to python-Levenshtein, then to
    stdlib difflib.SequenceMatcher so the pipeline never breaks on missing
    optional deps.
    """
    try:
        from rapidfuzz import fuzz
        return fuzz.ratio(a, b) / 100.0
    except ImportError:
        pass
    try:
        from Levenshtein import ratio as _lev_ratio
        return _lev_ratio(a, b)
    except ImportError:
        from difflib import SequenceMatcher
        return SequenceMatcher(None, a, b).ratio()


class SpeechToText:
    """Transcribes audio to SRT using Faster-Whisper (4x speed boost)."""

    def __init__(self):
        self.model_name = settings.whisper_model
        self._model = None
        self.processed_dir = Path(settings.processed_dir)
        # Tự động chọn CUDA nếu có GPU, ngược lại dùng CPU
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.compute_type = "float16" if self.device == "cuda" else "int8"

    @property
    def model(self):
        """Lazy load Faster-Whisper model."""
        if self._model is None:
            logger.info(f"Loading Faster-Whisper model: {self.model_name} on {self.device} ({self.compute_type})")
            self._model = WhisperModel(
                self.model_name, 
                device=self.device, 
                compute_type=self.compute_type
            )
            logger.info("Faster-Whisper model loaded successfully")
        return self._model

    @with_retry(max_attempts=2)
    def transcribe(self, audio_path: str, video_id: int,
                   language: str = None,
                   video_path: str | None = None,
                   enable_ocr_fallback: bool = True,
                   low_confidence_threshold: float = -0.7) -> dict:
        """
        Transcribe audio file to SRT format using Faster-Whisper.

        Phase 5 Task 5 — OCR fallback: if `video_path` is provided AND
        `enable_ocr_fallback=True` AND `VideoSubFinder` is available, run
        subtitle detection + OCR cross-check to override low-confidence
        Whisper segments with hardsub text.

        Args:
            audio_path: Path to vocal audio file
            video_id: Video ID for output naming
            language: Source language (auto-detect if None)
            video_path: Path to the source video (for OCR fallback). If None,
                no OCR fallback is attempted even when enabled.
            enable_ocr_fallback: Whether to attempt the OCR cross-check stage.
                Default True — safe because it's a no-op when VSF binary or
                OCR engine aren't installed.
            low_confidence_threshold: Whisper avg_logprob below this is
                considered "unreliable". Defaults to -0.7 (≈50% probability).

        Returns:
            dict with srt_path, meta_path, language, segments count, and
            OCR fallback stats (if applied).
        """
        audio_path = Path(audio_path)
        if not audio_path.exists():
            raise FileNotFoundError(f"Audio file not found: {audio_path}")

        output_dir = self.processed_dir / str(video_id)
        output_dir.mkdir(parents=True, exist_ok=True)

        # Run Whisper transcription
        logger.info(f"Transcribing audio: {audio_path}")
        
        # Faster-Whisper returns a generator for segments and info object
        segments, info = self.model.transcribe(
            str(audio_path),
            beam_size=5,
            word_timestamps=True,
            language=language
        )

        detected_lang = info.language
        logger.info(f"Detected language: {detected_lang} (probability: {info.language_probability:.2f})")

        # Convert segments to SRT
        srt_subtitles = []
        # Convert segments generator to list to iterate
        segments = list(segments)

        # Levenshtein dedup: gộp các segment có text giống nhau liên tiếp
        # (Whisper hay bị lặp text khi audio có noise/nhạc nền).
        # Phase 5 Task 4: dùng SRTDeduplicator thống nhất thay cho inline loop.
        # Vẫn track avg_logprob / no_speech_prob cho cross-checker.
        raw_list: list[dict] = []
        for segment in segments:
            text = segment.text.strip()
            if not text:
                continue
            raw_list.append({
                "start": segment.start,
                "end": segment.end,
                "text": text,
                "avg_logprob": getattr(segment, "avg_logprob", 0.0) or 0.0,
                "no_speech_prob": getattr(segment, "no_speech_prob", 0.0) or 0.0,
            })

        # Apply Levenshtein-based dedup (similarity >= 90%, window=1 for Whisper).
        dedup = SRTDeduplicator(
            similarity_threshold=0.85,   # keep previous behavior
            max_gap_seconds=5.0,         # Whisper can have small gaps
            window_size=1,
            content_strategy="longest",
        )
        merged, dedup_stats = dedup.deduplicate_dicts(raw_list)

        if dedup_stats.segments_removed > 0:
            logger.info(
                f"Levenshtein dedup: {dedup_stats.input_count} -> "
                f"{dedup_stats.output_count} segments "
                f"({dedup_stats.segments_removed} merged)"
            )

        # Post-process: for merged clusters, keep MIN avg_logprob and MAX no_speech_prob
        # (pessimistic — if any part of the cluster was low-confidence, the merged one is too).
        # NOTE: deduplicator returns dict of the "winning" segment, but we want
        # cluster-aggregated confidence. Compute by grouping input segments by
        # merged timing overlap.
        merged = self._aggregate_confidence_over_clusters(raw_list, merged)

        for i, seg in enumerate(merged, start=1):
            start = timedelta(seconds=seg["start"])
            end = timedelta(seconds=seg["end"])
            text = seg["text"].strip()

            if text:  # Skip empty segments
                srt_subtitles.append(
                    srt.Subtitle(
                        index=i,
                        start=start,
                        end=end,
                        content=text,
                    )
                )

        # Write SRT file
        srt_content = srt.compose(srt_subtitles)
        srt_path = output_dir / "original.srt"
        srt_path.write_text(srt_content, encoding="utf-8")

        # Phase 5 Task 2: write confidence sidecar for cross-checker
        import json as _json
        meta_path = output_dir / "original_meta.json"
        meta_path.write_text(
            _json.dumps(
                {
                    "video_id": video_id,
                    "language": detected_lang,
                    "language_probability": info.language_probability,
                    "duration": info.duration,
                    "segments": [
                        {
                            "index": i,
                            "start": seg["start"],
                            "end": seg["end"],
                            "avg_logprob": seg.get("avg_logprob", 0.0),
                            "no_speech_prob": seg.get("no_speech_prob", 0.0),
                            "confidence": seg.get("avg_logprob", 0.0),
                        }
                        for i, seg in enumerate(merged, start=1)
                    ],
                },
                ensure_ascii=False, indent=2,
            ),
            encoding="utf-8",
        )

        logger.info(f"Transcription complete: {len(srt_subtitles)} segments -> {srt_path}")

        result = {
            "video_id": video_id,
            "srt_path": str(srt_path),
            "meta_path": str(meta_path),
            "language": detected_lang,
            "segments_count": len(srt_subtitles),
            "duration": info.duration,
        }

        # ─── Phase 5 Task 5: OCR Fallback for low-confidence segments ──────
        if enable_ocr_fallback and video_path:
            ocr_stats = self._apply_ocr_fallback(
                video_path=video_path,
                srt_path=srt_path,
                meta_path=meta_path,
                video_id=video_id,
                language=detected_lang,
                low_confidence_threshold=low_confidence_threshold,
                output_dir=output_dir,
            )
            if ocr_stats is not None:
                result["ocr_fallback"] = ocr_stats

        return result

    @staticmethod
    def _aggregate_confidence_over_clusters(
        raw: list[dict], merged: list[dict]
    ) -> list[dict]:
        """
        SRTDeduplicator only returns the winning segment's dict (with its
        single avg_logprob / no_speech_prob). For cross-checker correctness,
        aggregate confidence pessimistically across all input segments whose
        [start, end] overlaps the merged span:
          - avg_logprob = min across cluster (lowest confidence wins)
          - no_speech_prob = max across cluster (highest silence prob wins)
        """
        if not raw or not merged:
            return merged

        out: list[dict] = []
        for m in merged:
            m_start = float(m["start"])
            m_end = float(m["end"])
            logprobs = []
            no_speech = []
            for r in raw:
                # Overlap check (inclusive on touching)
                if float(r["end"]) < m_start or float(r["start"]) > m_end:
                    continue
                lp = r.get("avg_logprob")
                if lp is not None:
                    logprobs.append(float(lp))
                ns = r.get("no_speech_prob")
                if ns is not None:
                    no_speech.append(float(ns))

            new_m = dict(m)
            if logprobs:
                new_m["avg_logprob"] = min(logprobs)
            if no_speech:
                new_m["no_speech_prob"] = max(no_speech)
            out.append(new_m)
        return out

    def _apply_ocr_fallback(
        self,
        video_path: str,
        srt_path: Path,
        meta_path: Path,
        video_id: int,
        language: str,
        low_confidence_threshold: float,
        output_dir: Path,
    ) -> dict | None:
        """
        Run VideoSubFinder + OCR + cross-check to fix low-confidence Whisper
        segments. Safe no-op when any dependency is missing (VSF binary or
        OCR engine). Overwrites `srt_path` + writes a sidecar `crosscheck.json`.

        Returns stats dict on success, None when skipped (no VSF available).
        """
        # Soft-import to avoid circular deps at module load time
        try:
            from src.audio.subtitle_detector import VideoSubtitleDetector
            from src.audio.subtitle_cross_check import (
                CrossCheckConfig, SubtitleCrossChecker,
            )
            from src.audio.ocr import get_ocr_adapter
        except Exception as e:  # noqa: BLE001
            logger.debug(f"[stt/ocr] imports failed: {e}")
            return None

        detector = VideoSubtitleDetector()
        if not detector.is_available():
            logger.debug("[stt/ocr] VideoSubFinder binary not installed — skip")
            return None

        # 1. Run VSF detection to extract subtitle frames
        try:
            logger.info("[stt/ocr] Running VideoSubFinder...")
            vsf_result = detector.detect(video_path, video_id=video_id)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"[stt/ocr] VideoSubFinder failed: {e}")
            return None

        if vsf_result.frame_count == 0:
            logger.info("[stt/ocr] No hardsub frames detected — skip OCR fallback")
            return None

        # 2. Pick OCR engine (falls back to Null adapter if none installed)
        try:
            ocr = get_ocr_adapter(allow_null=True)
        except Exception as e:  # noqa: BLE001
            logger.debug(f"[stt/ocr] OCR init failed: {e}")
            return None

        if ocr.name == "null":
            logger.info(
                "[stt/ocr] No OCR engine installed — skip. "
                "Install rapidocr-onnxruntime to enable."
            )
            return None

        # 3. Run cross-checker
        checker = SubtitleCrossChecker(
            ocr_adapter=ocr,
            config=CrossCheckConfig(
                whisper_logprob_threshold=low_confidence_threshold,
            ),
        )
        output_crosschecked = output_dir / "original_crosschecked.srt"
        try:
            cc_result = checker.run(
                whisper_srt=srt_path,
                whisper_meta_json=meta_path,
                vsf_output_dir=vsf_result.output_dir,
                output_srt=output_crosschecked,
                language=language,
            )
        except Exception as e:  # noqa: BLE001
            logger.warning(f"[stt/ocr] Cross-check failed: {e}")
            return None

        # 4. If OCR actually overrode anything, replace the main SRT
        if cc_result.stats.get("ocr_overrides", 0) > 0:
            import shutil as _sh
            _sh.copy2(str(output_crosschecked), str(srt_path))
            logger.info(
                f"[stt/ocr] Applied {cc_result.stats['ocr_overrides']} "
                f"OCR overrides (out of {cc_result.stats['total']} segments). "
                f"Primary SRT updated."
            )
        else:
            logger.info(
                "[stt/ocr] No low-confidence segments were overridden by OCR."
            )

        return {
            "detector": "videosubfinder",
            "ocr_engine": ocr.name,
            "frames_detected": vsf_result.frame_count,
            **cc_result.stats,
            "crosschecked_srt": str(output_crosschecked),
        }

    def transcribe_with_word_timestamps(self, audio_path: str, video_id: int) -> dict:
        """
        Transcribe with word-level timestamps for precise lip-sync.
        """
        audio_path = Path(audio_path)
        output_dir = self.processed_dir / str(video_id)
        output_dir.mkdir(parents=True, exist_ok=True)

        segments, _ = self.model.transcribe(
            str(audio_path),
            word_timestamps=True
        )

        # Extract word-level timing
        words_data = []
        for segment in segments:
            if segment.words:
                for word_info in segment.words:
                    words_data.append({
                        "word": word_info.word.strip(),
                        "start": word_info.start,
                        "end": word_info.end,
                    })

        # Save word timestamps as JSON
        import json
        words_path = output_dir / "word_timestamps.json"
        words_path.write_text(json.dumps(words_data, ensure_ascii=False, indent=2), encoding="utf-8")

        return {
            "video_id": video_id,
            "words_path": str(words_path),
            "total_words": len(words_data),
        }


speech_to_text = SpeechToText()
