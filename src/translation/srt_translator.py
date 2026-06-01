"""
SRT Translator Module
Translates SRT subtitle files using 9Router + Gemini while preserving timestamps.

Phase 5 Task 3: typo fixing is delegated to `TypoFixer` (regex + phonetic +
Levenshtein fuzzy match) before translation. Old inline `_fix_typo` logic
kept as a thin wrapper for backward compat.
"""
import srt
import re
import json
from pathlib import Path
from loguru import logger
from config.settings import settings
from src.translation.ninerouter import ninerouter_client
from src.translation.gemini import gemini_client
from src.translation.typo_fixer import typo_fixer, TypoFixerStats
from src.translation.deduplicator import SRTDeduplicator
from src.utils.retry import with_retry


class SRTTranslator:
    """Translates SRT files using LLM while preserving timing."""

    def __init__(self):
        self.processed_dir = Path(settings.processed_dir)
        self.batch_size = 20  # Translate 20 subtitles at a time
        # Phase 5 Task 3: use TypoFixer singleton (lazy-loaded typoMap.json).
        self._typo_fixer = typo_fixer

    @property
    def typo_map(self) -> dict:
        """Backward-compat: expose loaded rules as a summary dict."""
        return self._typo_fixer.stats_summary

    def _fix_typo(self, text: str) -> str:
        """Apply typo fixes (kept for backward compat)."""
        return self._typo_fixer.fix_text(text)

    def _build_translation_prompt(self, subtitles_text: str,
                                   target_lang: str = "vi") -> list[dict]:
        """Build prompt for translating SRT content."""
        system_prompt = f"""You are a professional video subtitle translator.
Your task is to translate subtitles to {target_lang} (Vietnamese).

RULES:
1. Translate naturally and fluently, preserving the original meaning and tone.
2. Keep each translated line SHORT — ideally under 40 characters, max 2 short clauses. This is for short-form vertical video subtitles.
3. Prefer concise, punchy phrasing over literal verbose translations. Drop filler words.
4. Maintain the same number of lines as input.
5. Each line in your response corresponds to the same numbered line in the input.
6. Do NOT add any explanation, just output the translations line by line.
7. Preserve special characters, numbers, or proper nouns.
8. If the original is Chinese slang/internet speak, translate to equivalent Vietnamese slang.

OUTPUT FORMAT:
Return ONLY the translated lines, one per line, in the same order as input.
"""

        user_prompt = f"""Translate the following subtitle lines to Vietnamese:

{subtitles_text}"""

        return [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

    @with_retry(max_attempts=3)
    def _translate_batch(self, texts: list[str], target_lang: str = "vi") -> list[str]:
        """Translate a batch of subtitle texts."""
        numbered_text = "\n".join(f"{i+1}. {text}" for i, text in enumerate(texts))
        messages = self._build_translation_prompt(numbered_text, target_lang)

        try:
            response = ninerouter_client.chat_completion(messages, temperature=0.2)
        except Exception as e:
            logger.warning(f"9Router translation failed ({e}), trying Gemini fallback...")
            if settings.gemini_api_key:
                response = gemini_client.chat_completion(messages, temperature=0.2)
            else:
                raise

        # Parse response - each line is a translation
        translated_lines = []
        for line in response.strip().split("\n"):
            # Remove numbering if present (e.g., "1. translated text")
            line = line.strip()
            if line and line[0].isdigit() and ". " in line:
                line = line.split(". ", 1)[1]
            translated_lines.append(line)

        # Ensure same number of translations
        if len(translated_lines) != len(texts):
            logger.warning(
                f"Translation count mismatch: got {len(translated_lines)}, expected {len(texts)}. Padding..."
            )
            while len(translated_lines) < len(texts):
                translated_lines.append(texts[len(translated_lines)])
            translated_lines = translated_lines[:len(texts)]

        return translated_lines

    def translate_srt(self, srt_path: str, video_id: int,
                      target_lang: str = "vi") -> dict:
        """
        Translate an entire SRT file through a clearly-staged pre-processing
        chain (Phase 5 Task 5):

            1. Pre-deduplication  (Levenshtein; drops Whisper hallucinations)
            2. Typo fixing         (typoMap.json — exact/regex/phonetic/fuzzy)
            3. LLM translation     (9Router → Gemini fallback)
            4. Post-deduplication  (catches LLM-generated near-duplicates)

        Returns dict with srt_path + per-stage stats.
        """
        srt_path = Path(srt_path)
        if not srt_path.exists():
            raise FileNotFoundError(f"SRT file not found: {srt_path}")

        output_dir = self.processed_dir / str(video_id)
        output_dir.mkdir(parents=True, exist_ok=True)

        # Parse original SRT
        srt_content = srt_path.read_text(encoding="utf-8")
        subtitles = list(srt.parse(srt_content))
        logger.info(
            f"Translating {len(subtitles)} subtitles for video {video_id}"
        )

        # ─── Stage 1: Pre-translation deduplication ─────────────────────────
        # Drops near-duplicates BEFORE we spend LLM tokens on them. Often
        # cuts ~10-30% of segments when source is Whisper on noisy audio.
        pre_dedup = SRTDeduplicator(
            similarity_threshold=0.90,
            max_gap_seconds=3.0,
            content_strategy="longest",
        )
        subtitles, pre_dedup_stats = pre_dedup.deduplicate_subtitles(subtitles)
        if pre_dedup_stats.segments_removed > 0:
            logger.info(
                f"[dedup/pre] {pre_dedup_stats.input_count} -> "
                f"{pre_dedup_stats.output_count} "
                f"({pre_dedup_stats.segments_removed} merged)"
            )

        # ─── Stage 2: Typo fixing + garbage filter ──────────────────────────
        all_texts: list[str] = []
        skip_indices: set[int] = set()
        typo_stats_agg = TypoFixerStats()
        for idx, sub in enumerate(subtitles):
            text = sub.content.strip()
            # Typo fixing (Phase 5 Task 3 — exact/regex/phonetic/fuzzy)
            text, typo_stats = self._typo_fixer.fix(text)
            typo_stats_agg.merge(typo_stats)
            # Garbage filters (length, symbols-only, music markers)
            if len(text) <= 2:
                skip_indices.add(idx)
                all_texts.append("")
                continue
            if re.match(
                r'^[\d\s\.\,\!\?\-\_\#\@\$\%\^\&\*\(\)\[\]\{\}\/\\\'\"]+$',
                text,
            ):
                skip_indices.add(idx)
                all_texts.append("")
                continue
            if '♪' in text or '♫' in text:
                skip_indices.add(idx)
                all_texts.append("")
                continue
            all_texts.append(text)

        if typo_stats_agg.total > 0:
            logger.info(
                f"[typo] Applied {typo_stats_agg.total} fixes: "
                f"{typo_stats_agg.to_dict()}"
            )
        logger.info(
            f"Filtered {len(skip_indices)} garbage segments out of "
            f"{len(subtitles)}"
        )

        # ─── Stage 3: LLM translation in batches ────────────────────────────
        non_empty = [(i, t) for i, t in enumerate(all_texts) if t]
        translated_texts = [""] * len(all_texts)

        if non_empty:
            total_batches = (len(non_empty) - 1) // self.batch_size + 1
        else:
            total_batches = 0

        for batch_start in range(0, len(non_empty), self.batch_size):
            batch_items = non_empty[batch_start:batch_start + self.batch_size]
            batch_texts = [item[1] for item in batch_items]
            batch_indices = [item[0] for item in batch_items]
            logger.info(
                f"Translating batch "
                f"{batch_start // self.batch_size + 1}/{total_batches}"
            )
            translated_batch = self._translate_batch(batch_texts, target_lang)
            for idx, t in zip(batch_indices, translated_batch):
                translated_texts[idx] = t

        # Build translated SRT (short wrap + auto-split for readability)
        # For vertical short-form video (TikTok/Reels) we keep each subtitle
        # to at most 2 short lines (~22 chars). If content is longer, we
        # split it into multiple consecutive subtitles proportional to length
        # so the viewer sees "a little at a time" instead of a wall of text.
        MAX_LINE_CHARS = 22
        MAX_LINES_PER_SUB = 2
        MAX_SUB_CHARS = MAX_LINE_CHARS * MAX_LINES_PER_SUB  # 44

        def _wrap_to_lines(text: str, max_chars: int) -> list[str]:
            """Word-aware wrap: never break mid-word when possible."""
            words = text.split()
            lines: list[str] = []
            cur = ""
            for w in words:
                if not cur:
                    cur = w
                elif len(cur) + 1 + len(w) <= max_chars:
                    cur += " " + w
                else:
                    lines.append(cur)
                    cur = w
            if cur:
                lines.append(cur)
            return lines

        def _chunk_lines(lines: list[str], per_chunk: int) -> list[str]:
            """Group wrapped lines into chunks of up to `per_chunk` lines."""
            return [
                "\n".join(lines[i:i + per_chunk])
                for i in range(0, len(lines), per_chunk)
            ]

        translated_subtitles: list[srt.Subtitle] = []
        out_index = 1
        for i, sub in enumerate(subtitles):
            content = translated_texts[i] if i < len(translated_texts) else sub.content
            content = content.strip()
            if not content:
                continue

            # Short content → single subtitle, just wrap
            if len(content) <= MAX_SUB_CHARS:
                wrapped = _wrap_to_lines(content, MAX_LINE_CHARS)
                translated_subtitles.append(
                    srt.Subtitle(
                        index=out_index,
                        start=sub.start,
                        end=sub.end,
                        content="\n".join(wrapped),
                    )
                )
                out_index += 1
                continue

            # Long content → split into multiple consecutive subtitles
            wrapped_lines = _wrap_to_lines(content, MAX_LINE_CHARS)
            chunks = _chunk_lines(wrapped_lines, MAX_LINES_PER_SUB)
            if not chunks:
                continue

            total_chars = sum(len(c) for c in chunks) or 1
            total_dur = (sub.end - sub.start).total_seconds()
            cur_start = sub.start
            for j, chunk in enumerate(chunks):
                # Allocate time proportional to chunk length
                if j == len(chunks) - 1:
                    chunk_end = sub.end
                else:
                    chunk_dur = total_dur * (len(chunk) / total_chars)
                    from datetime import timedelta as _td
                    chunk_end = cur_start + _td(seconds=chunk_dur)
                translated_subtitles.append(
                    srt.Subtitle(
                        index=out_index,
                        start=cur_start,
                        end=chunk_end,
                        content=chunk,
                    )
                )
                out_index += 1
                cur_start = chunk_end

        output_path = output_dir / f"translated_{target_lang}.srt"
        output_content = srt.compose(translated_subtitles)
        output_path.write_text(output_content, encoding="utf-8")

        # ─── Stage 4: Post-translation deduplication ────────────────────────
        # LLM can reintroduce dupes when 2 different source sentences have
        # the same meaning, or when prompts produce slightly different
        # phrasings of identical Whisper echoes.
        post_dedup = SRTDeduplicator(
            similarity_threshold=0.90,
            max_gap_seconds=3.0,
            content_strategy="longest",
        )
        post_dedup_stats = post_dedup.deduplicate_file(output_path)
        if post_dedup_stats.segments_removed > 0:
            logger.info(
                f"[dedup/post] {post_dedup_stats.input_count} -> "
                f"{post_dedup_stats.output_count} "
                f"({post_dedup_stats.segments_removed} merged)"
            )

        logger.info(f"Translation complete: {output_path}")
        return {
            "video_id": video_id,
            "srt_path": str(output_path),
            "target_lang": target_lang,
            "total_subtitles": post_dedup_stats.output_count,
            "pipeline_stages": {
                "pre_dedup": pre_dedup_stats.to_dict(),
                "typo_fixes": typo_stats_agg.to_dict(),
                "skipped": len(skip_indices),
                "llm_batches": total_batches,
                "post_dedup": post_dedup_stats.to_dict(),
            },
            # Backward-compat: keep top-level keys from previous versions
            "typo_fixes": typo_stats_agg.to_dict(),
            "dedup": post_dedup_stats.to_dict(),
        }


srt_translator = SRTTranslator()
