"""Unit tests for src/voice/audio_analysis.py.

Khu vực test:
  - EmotionDetector._classify: pure rule-based logic, không cần audio file.
  - ProsodyAnalyzer.compute_target_speed: pure math.
  - QualityScorer: dùng numpy samples giả lập.

Các test thực sự load audio (emotion_detector.detect, prosody_analyzer.analyze,
quality_scorer.score với file) được skip nếu librosa không có.
"""
from __future__ import annotations

import math
import wave
from pathlib import Path

import pytest

from src.voice.audio_analysis import (
    EmotionDetector,
    ProsodyAnalyzer,
    ProsodyFeatures,
    QualityScore,
    QualityScorer,
)


# ─── Helpers ─────────────────────────────────────────────────────────────────

def _write_sine_wav(path: Path, freq: float, seconds: float, amplitude: float = 0.3,
                    rate: int = 22050) -> Path:
    """Generate a sine tone as a valid wav file (no numpy dependency)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    n = int(seconds * rate)
    # Write 16-bit PCM
    frames = bytearray()
    for i in range(n):
        sample = int(amplitude * 32767 * math.sin(2 * math.pi * freq * i / rate))
        # little-endian signed 16-bit
        frames += sample.to_bytes(2, byteorder="little", signed=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(bytes(frames))
    return path


# ─── Emotion Classifier (pure logic) ─────────────────────────────────────────

class TestEmotionClassify:
    def setup_method(self):
        self.det = EmotionDetector()

    def test_neutral_for_medium_values(self):
        emo, conf = self.det._classify(energy=0.5, pitch_var=25, rate=4.0, pitch_mean=150)
        assert emo == "neutral"
        assert 0.0 <= conf <= 1.0

    def test_excited_for_high_energy_and_fast(self):
        emo, _ = self.det._classify(energy=0.8, pitch_var=60, rate=6.5, pitch_mean=180)
        assert emo == "excited"

    def test_happy_for_high_energy_high_pitch_normal_rate(self):
        emo, _ = self.det._classify(energy=0.8, pitch_var=60, rate=4.5, pitch_mean=180)
        assert emo == "happy"

    def test_angry_for_high_energy_low_pitch_variability(self):
        emo, _ = self.det._classify(energy=0.85, pitch_var=10, rate=4.5, pitch_mean=140)
        assert emo == "angry"

    def test_sad_for_low_energy_slow(self):
        emo, _ = self.det._classify(energy=0.2, pitch_var=12, rate=2.5, pitch_mean=120)
        assert emo == "sad"

    def test_calm_for_low_energy_normal_rate(self):
        emo, _ = self.det._classify(energy=0.2, pitch_var=12, rate=4.0, pitch_mean=120)
        assert emo == "calm"


class TestEmotionDetectEdgeCases:
    def test_missing_file_returns_default(self):
        res = EmotionDetector().detect(Path("nonexistent_file_xyz.wav"))
        assert res.emotion == "neutral"
        assert res.confidence == 0.0


# ─── Prosody compute_target_speed (pure math) ────────────────────────────────

class TestProsodyTargetSpeed:
    def setup_method(self):
        self.analyzer = ProsodyAnalyzer()

    def test_zero_duration_returns_1(self):
        p = ProsodyFeatures(duration_seconds=0.0)
        assert self.analyzer.compute_target_speed(p, text_length=50) == 1.0

    def test_short_original_needs_slower_speed(self):
        # original nói trong 10s; text dài → cần TTS nói dài → speed > 1
        p = ProsodyFeatures(duration_seconds=2.0)
        speed = self.analyzer.compute_target_speed(p, text_length=100)
        # 100 chars → 60 syllables → 60/4.5 ≈ 13.3s; ratio 13.3/2 ≈ 6.6 → clamp 1.4
        assert 1.0 < speed <= 1.4

    def test_clamped_between_0_8_and_1_4(self):
        p_slow = ProsodyFeatures(duration_seconds=100.0)  # original rất dài
        speed_slow = self.analyzer.compute_target_speed(p_slow, text_length=5)
        assert 0.8 <= speed_slow <= 1.4

        p_fast = ProsodyFeatures(duration_seconds=0.1)
        speed_fast = self.analyzer.compute_target_speed(p_fast, text_length=200)
        assert 0.8 <= speed_fast <= 1.4


# ─── Quality Scorer (synthetic samples) ──────────────────────────────────────

class TestQualityScorer:
    def setup_method(self):
        self.scorer = QualityScorer()

    def test_missing_file_returns_zero_score(self):
        res = self.scorer.score(Path("nonexistent_audio.wav"))
        assert res.overall == 0.0
        assert not res.is_acceptable
        assert any("exist" in msg.lower() for msg in res.issues)

    def test_silent_file_detects_excessive_silence(self, tmp_path: Path):
        pytest.importorskip("numpy")
        # Write a 0.5s of zeros
        wav = tmp_path / "silent.wav"
        rate = 22050
        with wave.open(str(wav), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(rate)
            wf.writeframes(b"\x00\x00" * (rate // 2))
        res = self.scorer.score(wav)
        assert any("silence" in msg.lower() for msg in res.issues)
        assert not res.is_acceptable

    def test_sine_tone_is_acceptable(self, tmp_path: Path):
        pytest.importorskip("numpy")
        wav = _write_sine_wav(tmp_path / "tone.wav", freq=200, seconds=1.0, amplitude=0.3)
        res = self.scorer.score(wav)
        # A clean sine tone should score well (no clipping, no silence)
        assert res.clipping_ratio <= 0.01
        assert res.silence_ratio < 0.5
        # Overall should be reasonably high
        assert res.overall >= 0.5

    def test_clipping_detected(self, tmp_path: Path):
        pytest.importorskip("numpy")
        # amplitude 0.99 but PCM int16 conversion will exceed threshold 0.95 easily
        wav = _write_sine_wav(tmp_path / "clip.wav", freq=200, seconds=1.0, amplitude=0.99)
        res = self.scorer.score(wav)
        assert res.clipping_ratio > 0.0
