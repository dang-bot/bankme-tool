"""
Audio Analysis Module (Phase 4)
- Emotion detection from original vocal
- Prosody analysis (rhythm, pause patterns)
- Voice quality scoring (clipping, noise, SNR)

Dùng cho pipeline dubbing để:
  1. Detect emotion → truyền vào TTS engine (temperature, speed)
  2. Phân tích prosody gốc → match rhythm khi synthesize
  3. Score chất lượng output → reject/retry nếu quá tệ
"""
from __future__ import annotations

import subprocess
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Optional

from loguru import logger


# ─── Data Classes ────────────────────────────────────────────────────────────

Emotion = Literal["neutral", "happy", "sad", "angry", "excited", "calm"]


@dataclass
class EmotionResult:
    """Kết quả phân tích emotion từ audio segment."""
    emotion: Emotion = "neutral"
    confidence: float = 0.0
    energy_level: float = 0.0  # 0-1, mức năng lượng giọng
    pitch_variability: float = 0.0  # Độ biến thiên pitch (cao = expressive)
    speaking_rate: float = 1.0  # Tốc độ nói tương đối (1.0 = bình thường)


@dataclass
class ProsodyFeatures:
    """Đặc trưng prosody của một audio segment."""
    # Timing
    duration_seconds: float = 0.0
    speaking_rate_sps: float = 0.0  # syllables per second (ước tính)
    pause_ratio: float = 0.0  # % thời gian im lặng

    # Pitch contour
    pitch_mean_hz: float = 0.0
    pitch_std_hz: float = 0.0
    pitch_range_hz: float = 0.0

    # Energy
    energy_mean_db: float = 0.0
    energy_std_db: float = 0.0
    energy_peak_db: float = 0.0

    # Rhythm
    has_pauses: bool = False
    pause_positions: list[float] = field(default_factory=list)  # normalized 0-1


@dataclass
class QualityScore:
    """Điểm chất lượng audio output."""
    overall: float = 0.0  # 0-1, tổng hợp
    clipping_ratio: float = 0.0  # % samples bị clip (>0.95 amplitude)
    noise_floor_db: float = -60.0  # Noise floor estimate
    snr_db: float = 30.0  # Signal-to-noise ratio
    silence_ratio: float = 0.0  # % thời gian im lặng bất thường
    is_acceptable: bool = True  # Có đạt ngưỡng chất lượng không
    issues: list[str] = field(default_factory=list)


# ─── Emotion Detection ───────────────────────────────────────────────────────

class EmotionDetector:
    """
    Detect emotion từ audio segment dựa trên acoustic features.
    Không dùng ML model nặng — chỉ dùng pitch, energy, speaking rate
    để ước tính emotion (lightweight, CPU-only).
    """

    # Thresholds cho emotion classification
    _ENERGY_HIGH = 0.7
    _ENERGY_LOW = 0.3
    _PITCH_VAR_HIGH = 40.0  # Hz std
    _PITCH_VAR_LOW = 15.0
    _RATE_FAST = 5.5  # syllables/sec
    _RATE_SLOW = 3.0

    def detect(self, audio_path: str | Path) -> EmotionResult:
        """
        Phân tích emotion từ audio file.
        Returns EmotionResult với emotion label + confidence.
        """
        audio_path = Path(audio_path)
        if not audio_path.exists():
            return EmotionResult()

        try:
            import librosa
            import numpy as np

            y, sr = librosa.load(str(audio_path), sr=16000, mono=True)
            if len(y) < sr * 0.5:  # < 0.5s, too short
                return EmotionResult()

            # Extract features
            # 1. Energy (RMS)
            rms = librosa.feature.rms(y=y, frame_length=512, hop_length=256)[0]
            energy_mean = float(np.mean(rms))
            energy_max = float(np.max(rms))
            energy_level = min(1.0, energy_mean / max(energy_max, 1e-6))

            # 2. Pitch variability
            f0 = librosa.yin(y, fmin=50, fmax=500, sr=sr)
            f0_voiced = f0[f0 > 0]
            if len(f0_voiced) < 5:
                pitch_var = 0.0
                pitch_mean = 0.0
            else:
                pitch_var = float(np.std(f0_voiced))
                pitch_mean = float(np.mean(f0_voiced))

            # 3. Speaking rate (estimate via onset detection)
            onset_frames = librosa.onset.onset_detect(y=y, sr=sr)
            duration = len(y) / sr
            speaking_rate = len(onset_frames) / max(duration, 0.1)

            # 4. Classify emotion
            emotion, confidence = self._classify(
                energy_level, pitch_var, speaking_rate, pitch_mean
            )

            return EmotionResult(
                emotion=emotion,
                confidence=confidence,
                energy_level=energy_level,
                pitch_variability=pitch_var,
                speaking_rate=speaking_rate,
            )

        except Exception as e:
            logger.debug(f"Emotion detection failed: {e}")
            return EmotionResult()

    def _classify(
        self, energy: float, pitch_var: float, rate: float, pitch_mean: float
    ) -> tuple[Emotion, float]:
        """Rule-based emotion classification."""
        # High energy + high pitch var + fast = excited/happy
        if energy > self._ENERGY_HIGH and pitch_var > self._PITCH_VAR_HIGH:
            if rate > self._RATE_FAST:
                return "excited", 0.7
            return "happy", 0.6

        # High energy + low pitch var = angry (monotone loud)
        if energy > self._ENERGY_HIGH and pitch_var < self._PITCH_VAR_LOW:
            return "angry", 0.5

        # Low energy + low rate = sad/calm
        if energy < self._ENERGY_LOW:
            if rate < self._RATE_SLOW:
                return "sad", 0.5
            return "calm", 0.5

        # Medium everything = neutral
        return "neutral", 0.8


# ─── Prosody Analysis ────────────────────────────────────────────────────────

class ProsodyAnalyzer:
    """
    Phân tích prosody (rhythm, pauses, intonation) từ audio gốc.
    Dùng để match rhythm khi synthesize dubbed audio.
    """

    def analyze(self, audio_path: str | Path) -> ProsodyFeatures:
        """Extract prosody features from audio segment."""
        audio_path = Path(audio_path)
        if not audio_path.exists():
            return ProsodyFeatures()

        try:
            import librosa
            import numpy as np

            y, sr = librosa.load(str(audio_path), sr=16000, mono=True)
            duration = len(y) / sr

            if duration < 0.3:
                return ProsodyFeatures(duration_seconds=duration)

            # Pitch analysis
            f0 = librosa.yin(y, fmin=50, fmax=500, sr=sr)
            f0_voiced = f0[f0 > 0]
            pitch_mean = float(np.mean(f0_voiced)) if len(f0_voiced) > 0 else 0
            pitch_std = float(np.std(f0_voiced)) if len(f0_voiced) > 0 else 0
            pitch_range = float(np.ptp(f0_voiced)) if len(f0_voiced) > 0 else 0

            # Energy analysis (dB)
            rms = librosa.feature.rms(y=y, frame_length=512, hop_length=256)[0]
            rms_db = librosa.amplitude_to_db(rms, ref=np.max)
            energy_mean = float(np.mean(rms_db))
            energy_std = float(np.std(rms_db))
            energy_peak = float(np.max(rms_db))

            # Pause detection (frames below -40dB relative)
            silence_threshold = energy_peak - 40
            is_silent = rms_db < silence_threshold
            pause_ratio = float(np.mean(is_silent))

            # Pause positions (normalized 0-1)
            pause_positions = []
            if pause_ratio > 0.05:
                silent_frames = np.where(is_silent)[0]
                if len(silent_frames) > 0:
                    # Find pause clusters
                    gaps = np.diff(silent_frames)
                    pause_starts = silent_frames[np.concatenate([[0], np.where(gaps > 3)[0] + 1])]
                    pause_positions = (pause_starts / len(rms_db)).tolist()

            # Speaking rate (syllables/sec estimate via spectral flux)
            onset_env = librosa.onset.onset_strength(y=y, sr=sr)
            onsets = librosa.onset.onset_detect(onset_envelope=onset_env, sr=sr)
            speaking_rate = len(onsets) / max(duration, 0.1)

            return ProsodyFeatures(
                duration_seconds=duration,
                speaking_rate_sps=speaking_rate,
                pause_ratio=pause_ratio,
                pitch_mean_hz=pitch_mean,
                pitch_std_hz=pitch_std,
                pitch_range_hz=pitch_range,
                energy_mean_db=energy_mean,
                energy_std_db=energy_std,
                energy_peak_db=energy_peak,
                has_pauses=pause_ratio > 0.1,
                pause_positions=pause_positions[:5],  # max 5 pauses
            )

        except Exception as e:
            logger.debug(f"Prosody analysis failed: {e}")
            return ProsodyFeatures()

    def compute_target_speed(
        self, original_prosody: ProsodyFeatures, text_length: int
    ) -> float:
        """
        Tính tốc độ TTS phù hợp dựa trên prosody gốc.
        Nếu original nói nhanh → TTS cũng nhanh, và ngược lại.
        """
        if original_prosody.duration_seconds <= 0:
            return 1.0

        # Estimate target speaking rate based on Vietnamese syllable density
        # Vietnamese: ~4-5 syllables/sec normal, text chars ≈ syllables
        estimated_syllables = text_length * 0.6  # rough: 60% chars are syllables
        natural_duration = estimated_syllables / 4.5  # 4.5 syl/sec = normal

        if natural_duration <= 0:
            return 1.0

        # Ratio: if original is faster than natural, speed up TTS
        speed = natural_duration / original_prosody.duration_seconds
        # Clamp to reasonable range
        return max(0.8, min(1.4, speed))


# ─── Voice Quality Scoring ───────────────────────────────────────────────────

class QualityScorer:
    """
    Đánh giá chất lượng audio output.
    Detect: clipping, noise, silence bất thường, artifacts.
    """

    # Thresholds
    CLIPPING_THRESHOLD = 0.95  # amplitude > 95% = clipping
    MAX_CLIPPING_RATIO = 0.01  # > 1% clipped = bad
    MIN_SNR_DB = 15.0  # < 15dB SNR = noisy
    MAX_SILENCE_RATIO = 0.7  # > 70% silence = probably failed
    MIN_DURATION_RATIO = 0.3  # output < 30% expected = too short

    def score(
        self,
        audio_path: str | Path,
        expected_duration: float = 0.0,
    ) -> QualityScore:
        """
        Score audio quality. Returns QualityScore with issues list.

        Args:
            audio_path: Path to synthesized audio
            expected_duration: Expected duration (from SRT timing)
        """
        audio_path = Path(audio_path)
        if not audio_path.exists():
            return QualityScore(
                overall=0.0, is_acceptable=False,
                issues=["File does not exist"]
            )

        try:
            import numpy as np

            # Load audio
            samples = self._load_audio_samples(audio_path)
            if samples is None or len(samples) == 0:
                return QualityScore(
                    overall=0.0, is_acceptable=False,
                    issues=["Failed to load audio"]
                )

            issues: list[str] = []
            scores: list[float] = []

            # 1. Clipping detection
            clipping_ratio = float(np.mean(np.abs(samples) > self.CLIPPING_THRESHOLD))
            if clipping_ratio > self.MAX_CLIPPING_RATIO:
                issues.append(f"Clipping detected: {clipping_ratio*100:.1f}% samples")
                scores.append(max(0, 1.0 - clipping_ratio * 10))
            else:
                scores.append(1.0)

            # 2. Noise floor / SNR estimation
            # Simple: compare top 10% energy to bottom 10%
            frame_size = 512
            n_frames = len(samples) // frame_size
            if n_frames > 10:
                frame_energies = np.array([
                    np.sqrt(np.mean(samples[i*frame_size:(i+1)*frame_size]**2))
                    for i in range(n_frames)
                ])
                frame_energies_db = 20 * np.log10(frame_energies + 1e-10)

                signal_db = float(np.percentile(frame_energies_db, 90))
                noise_db = float(np.percentile(frame_energies_db, 10))
                snr_db = signal_db - noise_db
            else:
                signal_db = 0.0
                noise_db = -60.0
                snr_db = 30.0

            if snr_db < self.MIN_SNR_DB:
                issues.append(f"Low SNR: {snr_db:.1f}dB")
                scores.append(max(0, snr_db / self.MIN_SNR_DB))
            else:
                scores.append(1.0)

            # 3. Silence ratio
            silence_threshold = 0.01
            silence_ratio = float(np.mean(np.abs(samples) < silence_threshold))
            if silence_ratio > self.MAX_SILENCE_RATIO:
                issues.append(f"Excessive silence: {silence_ratio*100:.0f}%")
                scores.append(max(0, 1.0 - silence_ratio))
            else:
                scores.append(1.0)

            # 4. Duration check
            actual_duration = len(samples) / 22050.0  # assume 22050 Hz
            if expected_duration > 0:
                duration_ratio = actual_duration / expected_duration
                if duration_ratio < self.MIN_DURATION_RATIO:
                    issues.append(
                        f"Too short: {actual_duration:.1f}s vs expected {expected_duration:.1f}s"
                    )
                    scores.append(duration_ratio)
                else:
                    scores.append(1.0)

            # Overall score
            overall = float(np.mean(scores)) if scores else 0.5
            is_acceptable = overall >= 0.5 and len(issues) <= 1

            return QualityScore(
                overall=round(overall, 3),
                clipping_ratio=round(clipping_ratio, 4),
                noise_floor_db=round(noise_db, 1),
                snr_db=round(snr_db, 1),
                silence_ratio=round(silence_ratio, 3),
                is_acceptable=is_acceptable,
                issues=issues,
            )

        except Exception as e:
            logger.debug(f"Quality scoring failed: {e}")
            return QualityScore(overall=0.5, issues=[f"Scoring error: {e}"])

    @staticmethod
    def _load_audio_samples(audio_path: Path):
        """Load audio as numpy float32 array."""
        try:
            import librosa
            y, _ = librosa.load(str(audio_path), sr=22050, mono=True)
            return y
        except Exception:
            pass
        # Fallback: wave module
        try:
            import wave
            import numpy as np
            with wave.open(str(audio_path), "rb") as wf:
                raw = wf.readframes(wf.getnframes())
                samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32)
                samples /= 32768.0
                return samples
        except Exception:
            return None


# ─── Module-level singletons ─────────────────────────────────────────────────

emotion_detector = EmotionDetector()
prosody_analyzer = ProsodyAnalyzer()
quality_scorer = QualityScorer()
