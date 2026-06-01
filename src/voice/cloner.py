"""
Voice Cloner Module
Generates dubbed voice using Edge-TTS (default), XTTSv2 (local), or ElevenLabs (API).
Phase 4: + emotion detection, prosody transfer, quality scoring, segment caching, monitoring.
"""
import subprocess
import shutil
import asyncio
import time
import srt
from pathlib import Path
from datetime import timedelta
from loguru import logger
from config.settings import settings
from src.utils.retry import with_retry
from src.voice.engines import (
    PiperTTSEngine,
    XTTSEngine,
    get_xtts_engine,
    TTSRequest,
    TTSEngineError,
    TTSEngineUnavailable,
)
from src.voice.audio_analysis import (
    emotion_detector,
    prosody_analyzer,
    quality_scorer,
    EmotionResult,
    ProsodyFeatures,
)
from src.voice.segment_cache import segment_cache
from src.voice.monitoring import SynthesisMonitor

# Voice mapping for Edge-TTS with multiple options per language
EDGE_TTS_VOICES = {
    "vi": {
        "male": [
            "vi-VN-NamMinhNeural",      # Male, warm
            "vi-VN-MinhKhoiNeural",     # Male, strong
            "vi-VN-HoangTrungNeural",  # Male, deep
        ],
        "female": [
            "vi-VN-HoaiMyNeural",       # Female, gentle
            "vi-VN-NgocLinhNeural",     # Female, cheerful
            "vi-VN-ThanhHuongNeural",   # Female, soft
        ],
    },
    "en": {"male": ["en-US-GuyNeural"], "female": ["en-US-JennyNeural"]},
    "zh": {"male": ["zh-CN-YunxiNeural"], "female": ["zh-CN-XiaoxiaoNeural"]},
    "ja": {"male": ["ja-JP-KeitaNeural"], "female": ["ja-JP-NanamiNeural"]},
    "ko": {"male": ["ko-KR-InJoonNeural"], "female": ["ko-KR-SunHiNeural"]},
    "th": {"male": ["th-TH-NiwatNeural"], "female": ["th-TH-PremwadeeNeural"]},
}


def _find_ffmpeg() -> str:
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        return ffmpeg
    fallback = r"C:\Users\huy81\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg.Essentials_Microsoft.WinGet.Source_8wekyb3d8bbwe\ffmpeg-8.1.1-essentials_build\bin\ffmpeg.exe"
    if Path(fallback).exists():
        return fallback
    raise FileNotFoundError("ffmpeg not found")


def _find_ffprobe() -> str:
    ffprobe = shutil.which("ffprobe")
    if ffprobe:
        return ffprobe
    fallback = r"C:\Users\huy81\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg.Essentials_Microsoft.WinGet.Source_8wekyb3d8bbwe\ffmpeg-8.1.1-essentials_build\bin\ffprobe.exe"
    if Path(fallback).exists():
        return fallback
    raise FileNotFoundError("ffprobe not found")


class VoiceCloner:
    """Generates dubbed voice using Edge-TTS (default), XTTSv2 (local), or ElevenLabs (API)."""
    
    def __init__(self):
        self.processed_dir = Path(settings.processed_dir)
        self.model_type = settings.voice_clone_model
        self.reference_duration = 10
        self.voice_gender = "male"
        self.voice_rate = "+0%"
        self.ffmpeg_path = _find_ffmpeg()
        self.ffprobe_path = _find_ffprobe()
        self._detected_gender = None
        # Piper engine (lazy, None nếu model_type != 'piper' hoặc không có model)
        self._piper: PiperTTSEngine | None = None
        # XTTS engine (lazy, None nếu model_type != 'xtts_v2' hoặc không có model)
        self._xtts: XTTSEngine | None = None

    def detect_gender_from_audio(self, audio_path: str) -> str:
        """
        Detect speaker gender from audio using librosa pitch detection.
        Male: ~85-180Hz, Female: ~165-255Hz.
        """
        try:
            import librosa
            import numpy as np
            
            y, sr = librosa.load(audio_path, sr=16000, mono=True)
            
            # Extract pitch using librosa
            f0 = librosa.yin(y, fmin=50, fmax=500, sr=sr)
            f0_voiced = f0[f0 > 0]
            
            if len(f0_voiced) < 10:
                logger.warning("Not enough voiced frames for gender detection")
                return "female"  # Default to female for vlog/voiceover content
            
            median_f0 = np.median(f0_voiced)
            mean_f0 = np.mean(f0_voiced)
            
            logger.info(f"Detected f0: median={median_f0:.1f}Hz, mean={mean_f0:.1f}Hz")
            
            # Gender based on pitch
            if median_f0 < 180:
                return "male"
            else:
                return "female"
                
        except Exception as e:
            logger.warning(f"Gender detection failed: {e}")
            return "male"  # Default

    def _extract_segment_audio(self, vocal_path: str, start_time: float, 
                              end_time: float, output_path: str) -> str:
        """Extract audio segment for gender detection."""
        try:
            cmd = [
                self.ffmpeg_path, "-y",
                "-i", vocal_path,
                "-ss", str(start_time),
                "-to", str(end_time),
                "-acodec", "pcm_s16le",
                "-ar", "22050",
                "-ac", "1",
                output_path
            ]
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            if result.returncode == 0 and Path(output_path).exists():
                return output_path
        except Exception as e:
            logger.warning(f"Segment extraction failed: {e}")
        return None

    def extract_reference_audio(self, vocal_path: str, video_id: int,
                                 duration: int = 10) -> str:
        """Extract reference audio sample for voice cloning."""
        output_dir = self.processed_dir / str(video_id)
        output_dir.mkdir(parents=True, exist_ok=True)
        reference_path = str(output_dir / "reference_voice.wav")

        cmd = [
            self.ffmpeg_path, "-y",
            "-i", vocal_path,
            "-t", str(duration),
            "-acodec", "pcm_s16le",
            "-ar", "22050",
            "-ac", "1",
            reference_path,
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if result.returncode != 0:
            raise RuntimeError(f"Reference extraction failed: {result.stderr}")
        
        logger.info(f"Reference audio extracted: {reference_path}")
        return reference_path

    @with_retry(max_attempts=2)
    def clone_with_xtts(self, text: str, reference_path: str,
                         output_path: str, language: str = "vi") -> str:
        """Generate speech using XTTSv2 local model."""
        try:
            from TTS.api import TTS
            tts = TTS("tts_models/multilingual/multi-dataset/xtts_v2")
            tts.tts_to_file(
                text=text,
                file_path=output_path,
                speaker_wav=reference_path,
                language=language,
            )
            return output_path
        except Exception as e:
            logger.error(f"XTTSv2 failed: {e}")
            raise

    @with_retry(max_attempts=3)
    def clone_with_elevenlabs(self, text: str, voice_id: str,
                                output_path: str) -> str:
        """Generate speech using ElevenLabs API."""
        import httpx
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
        headers = {
            "xi-api-key": settings.elevenlabs_api_key,
            "Content-Type": "application/json",
        }
        payload = {
            "text": text,
            "model_id": "eleven_multilingual_v2",
            "voice_settings": {
                "stability": 0.5,
                "similarity_boost": 0.8,
            }
        }
        with httpx.Client(timeout=60) as client:
            response = client.post(url, headers=headers, json=payload)
            response.raise_for_status()
        Path(output_path).write_bytes(response.content)
        return output_path

    @with_retry(max_attempts=2)
    def clone_with_gtts(self, text: str, output_path: str,
                          language: str = "vi") -> str:
        """Generate speech using Google TTS."""
        from gtts import gTTS
        lang_map = {"vi": "vi", "en": "en", "zh": "zh-CN", "ja": "ja", "ko": "ko", "th": "th"}
        tts_lang = lang_map.get(language, "vi")
        tts = gTTS(text=text, lang=tts_lang, slow=False)
        tts.save(output_path)
        return output_path

    @with_retry(max_attempts=2)
    def _clone_with_edgetts_voice(self, text: str, output_path: str,
                                  voice_name: str) -> str:
        """Generate speech using Edge-TTS with specific voice."""
        from edge_tts import Communicate
        
        async def _speak():
            communicate = Communicate(text, voice_name)
            await communicate.save(output_path)
        
        asyncio.run(_speak())
        return output_path

    def _synth_segment(self, text: str, output_path: str,
                        edge_voice: str,
                        piper_slug: str | None = None,
                        gender: str = "female",
                        language: str = "vi",
                        reference_audio: str | None = None,
                        video_id: int | None = None,
                        segment_idx: int = -1,
                        original_segment_audio: str | None = None,
                        target_duration: float = 0.0,
                        monitor: SynthesisMonitor | None = None) -> str:
        """
        Tổng hợp 1 segment theo model_type hiện tại.
        Phase 4 enhancements:
          - Segment caching (skip re-generate nếu đã có)
          - Emotion detection → adjust TTS parameters
          - Prosody transfer → compute target speed
          - Quality scoring → reject bad output
          - Monitoring: log engine used, timing, quality

        Fallback chain: XTTS → Piper → Edge-TTS.
        """
        t0 = time.perf_counter()
        engine_used = "unknown"
        fallback_chain: list[str] = []

        # ── Phase 4: Check segment cache ──
        if video_id is not None:
            cached = segment_cache.get(
                video_id=video_id,
                text=text,
                language=language,
                engine=self.model_type,
                voice_id=piper_slug or edge_voice,
                reference_audio=Path(reference_audio) if reference_audio else None,
            )
            if cached:
                shutil.copy2(str(cached), output_path)
                logger.info(
                    f"[seg {segment_idx:04d}] CACHE HIT | "
                    f"engine={self.model_type} | text={text[:30]}..."
                )
                if monitor is not None:
                    monitor.record(
                        segment_idx=segment_idx,
                        engine=self.model_type,
                        elapsed_seconds=time.perf_counter() - t0,
                        text=text,
                        cached_hit=True,
                        quality_score=1.0,
                        quality_acceptable=True,
                    )
                return output_path

        # ── Phase 4: Emotion detection + Prosody analysis ──
        speed_adjustment = 1.0
        emotion_label = "neutral"

        if original_segment_audio and Path(original_segment_audio).exists():
            # Emotion
            emotion = emotion_detector.detect(original_segment_audio)
            emotion_label = emotion.emotion

            # Prosody → target speed
            prosody = prosody_analyzer.analyze(original_segment_audio)
            if prosody.duration_seconds > 0 and len(text) > 5:
                speed_adjustment = prosody_analyzer.compute_target_speed(prosody, len(text))

        # ── Synthesis with fallback chain ──
        if self.model_type == "xtts_v2" and reference_audio:
            try:
                self._clone_with_xtts_engine(
                    text, output_path,
                    reference_audio=reference_audio,
                    gender=gender,
                    language=language,
                    speed=speed_adjustment,
                )
                engine_used = "xtts_v2"
                fallback_chain.append("xtts_v2")
            except (TTSEngineUnavailable, TTSEngineError) as e:
                logger.warning(f"XTTS-v2 failed ({e}), fallback to Piper/Edge-TTS")
                fallback_chain.append("xtts_v2:fail")
                try:
                    self._clone_with_piper(
                        text, output_path,
                        voice_slug=piper_slug,
                        gender=gender,
                        language=language,
                        speed=speed_adjustment,
                    )
                    engine_used = "piper"
                    fallback_chain.append("piper")
                except (TTSEngineUnavailable, TTSEngineError):
                    fallback_chain.append("piper:fail")
                    self._clone_with_edgetts_voice(text, output_path, edge_voice)
                    engine_used = "edge_tts"
                    fallback_chain.append("edge_tts")
        elif self.model_type == "piper":
            try:
                self._clone_with_piper(
                    text, output_path,
                    voice_slug=piper_slug,
                    gender=gender,
                    language=language,
                    speed=speed_adjustment,
                )
                engine_used = "piper"
                fallback_chain.append("piper")
            except (TTSEngineUnavailable, TTSEngineError) as e:
                logger.warning(f"Piper failed ({e}), fallback to Edge-TTS")
                fallback_chain.append("piper:fail")
                self._clone_with_edgetts_voice(text, output_path, edge_voice)
                engine_used = "edge_tts"
                fallback_chain.append("edge_tts")
        else:
            self._clone_with_edgetts_voice(text, output_path, edge_voice)
            engine_used = "edge_tts"
            fallback_chain.append("edge_tts")

        elapsed = time.perf_counter() - t0

        # ── Phase 4: Quality scoring ──
        quality = quality_scorer.score(output_path, expected_duration=target_duration)

        # ── Phase 4: Cache the result ──
        if video_id is not None and quality.is_acceptable:
            segment_cache.put(
                video_id=video_id,
                text=text,
                language=language,
                engine=engine_used,
                source_path=Path(output_path),
                voice_id=piper_slug or edge_voice,
                reference_audio=Path(reference_audio) if reference_audio else None,
                metadata={
                    "emotion": emotion_label,
                    "speed_adjustment": speed_adjustment,
                    "quality_score": quality.overall,
                },
            )

        # ── Phase 4: Monitoring log ──
        logger.info(
            f"[seg {segment_idx:04d}] {engine_used.upper():8s} | "
            f"{elapsed:.2f}s | quality={quality.overall:.2f} | "
            f"emotion={emotion_label} | speed={speed_adjustment:.2f} | "
            f"text={text[:35]}..."
        )
        if not quality.is_acceptable:
            logger.warning(
                f"[seg {segment_idx:04d}] LOW QUALITY: {quality.issues}"
            )

        if monitor is not None:
            monitor.record(
                segment_idx=segment_idx,
                engine=engine_used,
                elapsed_seconds=elapsed,
                text=text,
                quality_score=quality.overall,
                quality_acceptable=quality.is_acceptable,
                quality_issues=quality.issues,
                emotion=emotion_label,
                speed=speed_adjustment,
                cached_hit=False,
                fallback_chain=fallback_chain,
            )

        return output_path

    # ------------ Piper TTS (Phase 2) ------------

    def _get_piper(self) -> PiperTTSEngine | None:
        """Lazy-init Piper engine, cache on instance."""
        if self._piper is not None:
            return self._piper
        try:
            eng = PiperTTSEngine()
            if not eng.is_available():
                logger.warning("Piper engine unavailable (no models). "
                               "Run scripts/download_piper_models.py")
                return None
            self._piper = eng
            return eng
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Piper engine init failed: {e}")
            return None

    # ------------ XTTS-v2 Voice Cloning (Phase 3) ------------

    def _get_xtts(self) -> XTTSEngine | None:
        """Lazy-init XTTS engine, cache on instance."""
        if self._xtts is not None:
            return self._xtts
        try:
            eng = get_xtts_engine()
            if not eng.is_available():
                logger.warning("XTTS-v2 engine unavailable. "
                               "Run: python scripts/download_xtts_model.py")
                return None
            self._xtts = eng
            return eng
        except Exception as e:  # noqa: BLE001
            logger.warning(f"XTTS-v2 engine init failed: {e}")
            return None

    def _clone_with_xtts_engine(self, text: str, output_path: str,
                                 reference_audio: str,
                                 gender: str = "female",
                                 language: str = "vi",
                                 speed: float = 1.0) -> str:
        """
        Sinh speech bằng XTTS-v2 voice cloning.
        Raise TTSEngineUnavailable nếu engine không available.
        """
        eng = self._get_xtts()
        if eng is None:
            raise TTSEngineUnavailable("XTTS-v2 not available")

        req = TTSRequest(
            text=text,
            output_path=Path(output_path),
            language=language,
            gender=gender,
            reference_audio=Path(reference_audio),
            speed=speed,
        )
        eng.synthesize(req)
        return output_path

    def _piper_voice_for(self, gender: str, language: str = "vi") -> str | None:
        """Chọn slug Piper phù hợp cho gender. None nếu Piper không dùng được."""
        eng = self._get_piper()
        if eng is None or not eng.supports_language(language):
            return None
        voices = eng.list_voices_by_gender(gender)
        return voices[0] if voices else (eng.available_voices[0] if eng.available_voices else None)

    def _assign_piper_speakers(self, speakers: dict, language: str = "vi") -> dict[str, str]:
        """
        Map mỗi speaker_id -> Piper slug, xoay vòng theo gender để các speaker
        khác nhau có giọng khác nhau. Trả về {} nếu Piper không khả dụng.
        """
        eng = self._get_piper()
        if eng is None or not eng.supports_language(language):
            return {}
        male_voices = eng.list_voices_by_gender("male")
        female_voices = eng.list_voices_by_gender("female")
        mapping: dict[str, str] = {}
        mi = fi = 0
        for sid, info in speakers.items():
            if info.get("gender") == "female" and female_voices:
                mapping[sid] = female_voices[fi % len(female_voices)]
                fi += 1
            elif male_voices:
                mapping[sid] = male_voices[mi % len(male_voices)]
                mi += 1
            elif female_voices:
                mapping[sid] = female_voices[fi % len(female_voices)]
                fi += 1
        return mapping

    def _clone_with_piper(self, text: str, output_path: str,
                           voice_slug: str | None = None,
                           gender: str = "female",
                           language: str = "vi",
                           speed: float = 1.0) -> str:
        """Sinh speech bằng Piper. Raise nếu engine không available.

        Không dùng @with_retry: Piper chạy local, lỗi load model thường
        là lỗi vĩnh viễn (file missing, wrong format) — retry vô ích và
        làm fallback sang Edge-TTS bị trễ.
        """
        eng = self._get_piper()
        if eng is None:
            raise TTSEngineUnavailable("Piper not available")

        req = TTSRequest(
            text=text,
            output_path=Path(output_path),
            language=language,
            gender=gender,
            voice_id=voice_slug,
            speed=speed,
        )
        eng.synthesize(req)
        return output_path

    def generate_dubbed_audio(self, srt_path: str, reference_path: str,
                               video_id: int, language: str = "vi",
                               voice_style: str = "auto",
                               original_vocal_path: str = None) -> dict:
        """
        Generate full dubbed audio from translated SRT, matching original timing.
        
        Args:
            srt_path: Path to SRT file
            reference_path: Path to reference voice
            video_id: Video ID
            language: Target language
            voice_style: 'auto' (detect gender per segment), 'male', 'female'
                        or 'speaker' (consistent voice per speaker)
            original_vocal_path: Path to original vocal for gender detection
            
        Process (speaker mode):
        1. Parse translated SRT
        2. Group segments by speaker (using pitch clustering)
        3. For each speaker: detect gender ONCE, assign voice ONCE
        4. Generate audio with SAME voice for each speaker's segments
        """
        srt_path = Path(srt_path)
        output_dir = self.processed_dir / str(video_id)
        output_dir.mkdir(parents=True, exist_ok=True)

        # Parse SRT
        srt_content = srt_path.read_text(encoding="utf-8")
        subtitles = list(srt.parse(srt_content))
        logger.info(f"Generating dubbed audio for {len(subtitles)} segments (style={voice_style})")

        # Phase 4: Synthesis monitor (per video)
        monitor = SynthesisMonitor(video_id=video_id)

        # SPEAKER MODE: Consistent voice per speaker (uses full diarizer)
        if voice_style == "speaker" and original_vocal_path:
            logger.info("Using SPEAKER MODE: consistent voice per speaker/character")

            # Step 1+2: Diarize — embed, cluster, label speakers
            from src.voice.speaker_diarizer import speaker_diarizer

            segment_specs = [
                {
                    "index": i,
                    "start": sub.start.total_seconds(),
                    "end": sub.end.total_seconds(),
                }
                for i, sub in enumerate(subtitles)
            ]

            def _extract(start, end, out_path):
                return self._extract_segment_audio(
                    original_vocal_path, start, end, out_path
                )

            analyses, profiles = speaker_diarizer.diarize(segment_specs, _extract)

            # Record per-segment gender hint for later TTS (used in non-speaker fallbacks)
            segment_info = {
                a.index: {"pitch": a.pitch_median, "gender": a.gender_hint}
                for a in analyses
            }

            # Build legacy `speakers` dict expected by rest of pipeline
            speakers = {}
            for profile in profiles:
                speakers[profile.speaker_id] = {
                    "pitch": profile.pitch_median,
                    "gender": profile.gender,
                    "segments": sorted(set(profile.segment_indices)),
                    "voice": None,
                    "first_appearance": profile.first_appearance,
                }

            # Step 3: Assign voice to each speaker (once)
            logger.info("Step 3: Assigning voice to each speaker...")
            
            lang_voices = EDGE_TTS_VOICES.get(language, {})
            male_voices = lang_voices.get("male", ["vi-VN-NamMinhNeural"])
            female_voices = lang_voices.get("female", ["vi-VN-HoaiMyNeural"])
            
            male_idx = 0
            female_idx = 0
            
            for sid, info in speakers.items():
                if info["gender"] == "female":
                    voice = female_voices[female_idx % len(female_voices)]
                    female_idx += 1
                else:
                    voice = male_voices[male_idx % len(male_voices)]
                    male_idx += 1
                
                info["voice"] = voice
                logger.info(f"  {sid}: {info['gender'].upper()} → {voice}")

            # Phase 2: Nếu đang dùng Piper, gán thêm slug cố định mỗi speaker
            speaker_to_slug = self._assign_piper_speakers(speakers, language) \
                if self.model_type == "piper" else {}
            for sid, slug in speaker_to_slug.items():
                speakers[sid]["piper_slug"] = slug
                logger.info(f"  {sid}: Piper slug → {slug}")

            # Step 4: Generate audio with consistent voice per speaker
            logger.info("Step 4: Generating audio with consistent voices...")
            
            segment_files = []
            segments_dir = output_dir / "voice_segments"
            segments_dir.mkdir(exist_ok=True)
            
            for i, sub in enumerate(subtitles):
                segment_path = str(segments_dir / f"seg_{i:04d}.wav")
                text = sub.content.strip()
                
                if not text:
                    continue
                
                # Find which speaker this segment belongs to
                speaker_voice = male_voices[0]  # Default
                speaker_gender = "male"
                speaker_piper_slug: str | None = None
                for sid, info in speakers.items():
                    if i in info["segments"]:
                        speaker_voice = info["voice"]
                        speaker_gender = info["gender"]
                        speaker_piper_slug = info.get("piper_slug")
                        logger.info(
                            f"Segment {i}: {speaker_gender.upper()} voice="
                            f"{speaker_voice} piper={speaker_piper_slug}"
                        )
                        break
                
                try:
                    self._synth_segment(
                        text=text,
                        output_path=segment_path,
                        edge_voice=speaker_voice,
                        piper_slug=speaker_piper_slug,
                        gender=speaker_gender,
                        language=language,
                        reference_audio=reference_path,
                        video_id=video_id,
                        segment_idx=i,
                        original_segment_audio=str(output_dir / f"orig_seg_{i:04d}.wav"),
                        target_duration=(sub.end - sub.start).total_seconds(),
                        monitor=monitor,
                    )
                    
                    # Adjust speed
                    target_duration = (sub.end - sub.start).total_seconds()
                    adjusted_path = str(segments_dir / f"seg_{i:04d}_adj.wav")
                    self._adjust_duration(segment_path, adjusted_path, target_duration)
                    
                    segment_files.append({
                        "path": adjusted_path,
                        "start": sub.start.total_seconds(),
                        "end": sub.end.total_seconds(),
                    })
                except Exception as e:
                    logger.warning(f"Segment {i} failed: {e}")
                    monitor.record_error(segment_idx=i, engine=self.model_type, error=str(e))
                    continue
            
            # Combine segments
            final_audio_path = str(output_dir / "dubbed_voice.wav")
            self._combine_segments(segment_files, final_audio_path, subtitles)
            
            logger.info(f"Dubbed audio generated: {final_audio_path}")
            logger.info(f"[cache] Stats: {segment_cache.stats}")
            report = monitor.finalize(output_dir)
            logger.info(monitor.summary())
            return {
                "video_id": video_id,
                "dubbed_audio_path": final_audio_path,
                "segments_generated": len(segment_files),
                "total_segments": len(subtitles),
                "speakers": {k: {"gender": v["gender"], "voice": v["voice"]} for k, v in speakers.items()},
                "cache_stats": segment_cache.stats,
                "synthesis_report": {
                    "avg_quality": report.avg_quality,
                    "cache_hits": report.cache_hits,
                    "low_quality_count": report.low_quality_count,
                    "engines_used": report.engines_used,
                    "failed": report.failed,
                },
            }
        
        # AUTO MODE: Per-segment gender detection (original behavior)
        elif voice_style == "auto" and original_vocal_path:
            logger.info("Using AUTO MODE: per-segment gender detection")
            
            # Get available voices
            lang_voices = EDGE_TTS_VOICES.get(language, {})
            male_voices = lang_voices.get("male", ["vi-VN-NamMinhNeural"])
            female_voices = lang_voices.get("female", ["vi-VN-HoaiMyNeural"])
        
            segment_files = []
            segments_dir = output_dir / "voice_segments"
            segments_dir.mkdir(exist_ok=True)
        
            for i, sub in enumerate(subtitles):
                segment_path = str(segments_dir / f"seg_{i:04d}.wav")
                text = sub.content.strip()
            
                if not text:
                    continue
            
                # Detect gender for this segment
                gender = "male"  # Default
                seg_audio = self._extract_segment_audio(
                    original_vocal_path,
                    sub.start.total_seconds(),
                    sub.end.total_seconds(),
                    str(segments_dir / f"orig_seg_{i:04d}.wav")
                )
                if seg_audio:
                    detected = self.detect_gender_from_audio(seg_audio)
                    if detected in ["male", "female"]:
                        gender = detected
                        logger.info(f"🔊 SEGMENT {i}: Detected {gender.upper()} speaker → Using {gender} voice")
                
                # Choose voice based on gender
                if gender == "female":
                    voice_list = female_voices
                else:
                    voice_list = male_voices
                
                current_voice = voice_list[i % len(voice_list)]
                
                try:
                    self._synth_segment(
                        text=text,
                        output_path=segment_path,
                        edge_voice=current_voice,
                        piper_slug=None,  # để Piper tự pick theo gender
                        gender=gender,
                        language=language,
                        reference_audio=reference_path,
                        video_id=video_id,
                        segment_idx=i,
                        original_segment_audio=seg_audio,
                        target_duration=(sub.end - sub.start).total_seconds(),
                        monitor=monitor,
                    )
                    
                    # Adjust speed
                    target_duration = (sub.end - sub.start).total_seconds()
                    adjusted_path = str(segments_dir / f"seg_{i:04d}_adj.wav")
                    self._adjust_duration(segment_path, adjusted_path, target_duration)
                    
                    segment_files.append({
                        "path": adjusted_path,
                        "start": sub.start.total_seconds(),
                        "end": sub.end.total_seconds(),
                    })
                except Exception as e:
                    logger.warning(f"Segment {i} failed: {e}")
                    monitor.record_error(segment_idx=i, engine=self.model_type, error=str(e))
                    continue
        
            # Combine segments
            final_audio_path = str(output_dir / "dubbed_voice.wav")
            self._combine_segments(segment_files, final_audio_path, subtitles)
            
            logger.info(f"Dubbed audio generated: {final_audio_path}")
            report = monitor.finalize(output_dir)
            logger.info(monitor.summary())
            return {
                "video_id": video_id,
                "dubbed_audio_path": final_audio_path,
                "segments_generated": len(segment_files),
                "total_segments": len(subtitles),
                "cache_stats": segment_cache.stats,
                "synthesis_report": {
                    "avg_quality": report.avg_quality,
                    "cache_hits": report.cache_hits,
                    "low_quality_count": report.low_quality_count,
                    "engines_used": report.engines_used,
                    "failed": report.failed,
                },
            }
        
        # TTS-only fallback: when no original_vocal_path (or no audio in video)
        else:
            logger.info("Using TTS-only mode (no original audio)")
            
            lang_voices = EDGE_TTS_VOICES.get(language, {})
            # Use female voice by default for learning content
            female_voices = lang_voices.get("female", ["vi-VN-HoaiMyNeural"])
            current_voice = female_voices[0]
            
            segment_files = []
            segments_dir = output_dir / "voice_segments"
            segments_dir.mkdir(exist_ok=True)
            
            for i, sub in enumerate(subtitles):
                segment_path = str(segments_dir / f"seg_{i:04d}.wav")
                text = sub.content.strip()
                
                if not text:
                    continue
                
                try:
                    self._synth_segment(
                        text=text,
                        output_path=segment_path,
                        edge_voice=current_voice,
                        piper_slug=None,
                        gender="female",
                        language=language,
                        video_id=video_id,
                        segment_idx=i,
                        target_duration=(sub.end - sub.start).total_seconds(),
                        monitor=monitor,
                    )
                    
                    target_duration = (sub.end - sub.start).total_seconds()
                    adjusted_path = str(segments_dir / f"seg_{i:04d}_adj.wav")
                    self._adjust_duration(segment_path, adjusted_path, target_duration)
                    
                    segment_files.append({
                        "path": adjusted_path,
                        "start": sub.start.total_seconds(),
                        "end": sub.end.total_seconds(),
                    })
                except Exception as e:
                    logger.warning(f"Segment {i} failed: {e}")
                    monitor.record_error(segment_idx=i, engine=self.model_type, error=str(e))
                    continue
            
            final_audio_path = str(output_dir / "dubbed_voice.wav")
            self._combine_segments(segment_files, final_audio_path, subtitles)
            
            logger.info(f"Dubbed audio generated: {final_audio_path}")
            report = monitor.finalize(output_dir)
            logger.info(monitor.summary())
            return {
                "video_id": video_id,
                "dubbed_audio_path": final_audio_path,
                "segments_generated": len(segment_files),
                "total_segments": len(subtitles),
                "cache_stats": segment_cache.stats,
                "synthesis_report": {
                    "avg_quality": report.avg_quality,
                    "cache_hits": report.cache_hits,
                    "low_quality_count": report.low_quality_count,
                    "engines_used": report.engines_used,
                    "failed": report.failed,
                },
            }

    def _adjust_duration(self, input_path: str, output_path: str, target_duration: float):
        """Adjust audio speed to fit target duration using FFmpeg atempo."""
        cmd = [self.ffprobe_path, "-v", "quiet", "-show_entries", "format=duration",
             "-of", "csv=p=0", input_path]
        result = subprocess.run(cmd, capture_output=True, text=True)
        current_duration = float(result.stdout.strip() or "1")
        
        if current_duration <= 0:
            current_duration = 1
        
        speed_ratio = current_duration / target_duration
        
        if speed_ratio < 0.5:
            speed_ratio = 0.5
        elif speed_ratio > 2.0:
            speed_ratio = 2.0
        
        cmd = [
            self.ffmpeg_path, "-y", "-i", input_path,
            "-filter:a", f"atempo={speed_ratio}",
            "-acodec", "pcm_s16le",
            output_path,
        ]
        subprocess.run(cmd, capture_output=True, text=True)

    def _combine_segments(self, segments: list[dict], output_path: str,
                          subtitles: list):
        """Combine voice segments with silence padding at correct timestamps."""
        if not segments:
            cmd = [self.ffmpeg_path, "-y", "-f", "lavfi", "-i",
                   f"anullsrc=r=22050:cl=mono", "-t", "1", output_path]
            subprocess.run(cmd, capture_output=True, text=True)
            return
        
        total_duration = max(s["end"] for s in segments) + 1
        
        silent_path = output_path + ".silent.wav"
        cmd = [
            self.ffmpeg_path, "-y", "-f", "lavfi", "-i",
            f"anullsrc=r=22050:cl=mono", "-t", str(total_duration),
            "-acodec", "pcm_s16le", silent_path
        ]
        subprocess.run(cmd, capture_output=True, text=True)
        
        inputs = ["-i", silent_path]
        filter_parts = []
        
        for i, seg in enumerate(segments):
            inputs.extend(["-i", seg["path"]])
            delay_ms = int(seg["start"] * 1000)
            filter_parts.append(f"[{i+1}]adelay={delay_ms}|{delay_ms}[d{i}]")
        
        mix_inputs = "[0]" + "".join(f"[d{i}]" for i in range(len(segments)))
        filter_parts.append(f"{mix_inputs}amix=inputs={len(segments)+1}:normalize=0[out]")
        
        filter_str = ";".join(filter_parts)
        
        cmd = [self.ffmpeg_path, "-y"] + inputs + [
            "-filter_complex", filter_str,
            "-map", "[out]",
            "-acodec", "pcm_s16le",
            "-ar", "22050",
            "-ac", "2",
            output_path,
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        
        Path(silent_path).unlink(missing_ok=True)
        
        if result.returncode != 0:
            logger.warning(f"Segment combining had issues: {result.stderr[:200]}")


voice_cloner = VoiceCloner()
