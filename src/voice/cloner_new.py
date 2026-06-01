"""
Voice Cloner Module
Generates dubbed voice using Edge-TTS (default), XTTSv2 (local), or ElevenLabs (API).
Edge-TTS provides high-quality multilingual voices via Microsoft Edge's TTS service.
"""
import subprocess
import shutil
import asyncio
import srt
from pathlib import Path
from datetime import timedelta
from loguru import logger
from config.settings import settings
from src.utils.retry import with_retry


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
    fallback = r"C:\Users\huy81\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg.Essentials_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-8.1.1-essentials_build\bin\ffmpeg.exe"
    if Path(fallback).exists():
        return fallback
    raise FileNotFoundError("ffmpeg not found")


def _find_ffprobe() -> str:
    ffprobe = shutil.which("ffprobe")
    if ffprobe:
        return ffprobe
    fallback = r"C:\Users\huy81\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg.Essentials_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-8.1.1-essentials_build\bin\ffprobe.exe"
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

    def detect_gender_from_audio(self, audio_path: str) -> str:
        """
        Detect speaker gender from audio using pitch analysis.
        Male: ~85-180Hz, Female: ~165-255Hz.
        Returns: 'male', 'female', or 'unknown'.
        """
        try:
            import numpy as np
            import wave
            
            with wave.open(audio_path, 'rb') as wav:
                frames = wav.readframes(wav.getnframes())
                sample_rate = wav.getframerate()
                n_channels = wav.getnchannels()
            
            if n_channels > 1:
                # Convert stereo to mono
                samples = np.frombuffer(frames, dtype=np.int16)
                samples = samples[::2]  # Take left channel
            else:
                samples = np.frombuffer(frames, dtype=np.int16)
            
            # Use FFT to find dominant frequency
            fft = np.fft.rfft(samples)
            freqs = np.fft.rfftfreq(len(samples), 1/sample_rate)
            magnitudes = np.abs(fft)
            
            # Find peak frequency (ignore very low frequencies)
            min_idx = np.where(freqs >= 50)[0]
            if len(min_idx) > 0:
                idx = min_idx[0]
                peak_idx = idx + np.argmax(magnitudes[idx:])
                dominant_freq = freqs[peak_idx]
            else:
                dominant_freq = 0
            
            logger.info(f"Detected dominant frequency: {dominant_freq:.1f} Hz")
            
            # Classify gender
            if 85 <= dominant_freq <= 180:
                return "male"
            elif 165 <= dominant_freq <= 255:
                return "female"
            else:
                return "unknown"
                
        except Exception as e:
            logger.warning(f"Gender detection failed: {e}")
            return "unknown"

    def _extract_segment_audio(self, vocal_path: str, start_time: float, 
                              end_time: float, output_path: str) -> str:
        """Extract audio segment from vocal file for gender detection."""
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
    def clone_with_edgetts(self, text: str, output_path: str,
                            voice_name: str) -> str:
        """Generate speech using Edge-TTS with specific voice."""
        from edge_tts import Communicate
        
        async def _speak():
            communicate = Communicate(text, voice_name)
            await communicate.save(output_path)
        
        asyncio.run(_speak())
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
            original_vocal_path: Path to original vocal for gender detection
        """
        srt_path = Path(srt_path)
        output_dir = self.processed_dir / str(video_id)
        output_dir.mkdir(parents=True, exist_ok=True)

        srt_content = srt_path.read_text(encoding="utf-8")
        subtitles = list(srt.parse(srt_content))
        logger.info(f"Generating dubbed audio for {len(subtitles)} segments (style={voice_style})")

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

            # Determine gender for this segment
            gender = "male"  # Default
            if voice_style == "auto" and original_vocal_path:
                # Extract segment audio and detect gender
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
                        logger.info(f"Segment {i}: Detected {gender} speaker")
            
            elif voice_style in ["male", "female"]:
                gender = voice_style

            # Choose voice based on gender
            if gender == "female":
                voice_list = female_voices
            else:
                voice_list = male_voices
            
            current_voice = voice_list[i % len(voice_list)]

            try:
                if self.model_type == "xtts_v2":
                    self.clone_with_xtts(text, reference_path, segment_path, language)
                elif self.model_type == "edge_tts":
                    self.clone_with_edgetts(text, segment_path, current_voice)
                else:
                    # Default to Edge-TTS
                    self.clone_with_edgetts(text, segment_path, current_voice)

                # Adjust speed to fit subtitle duration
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
                continue

        # Combine segments
        final_audio_path = str(output_dir / "dubbed_voice.wav")
        self._combine_segments(segment_files, final_audio_path, subtitles)

        logger.info(f"Dubbed audio generated: {final_audio_path}")
        return {
            "video_id": video_id,
            "dubbed_audio_path": final_audio_path,
            "segments_generated": len(segment_files),
            "total_segments": len(subtitles),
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
