"""Smoke test: load 1 Piper model và synth 1 câu."""
import sys
import time
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_ROOT))

import wave
from piper import PiperVoice

model_path = _ROOT / "models" / "piper" / "vi_VN" / "my_tam" / "my_tam.onnx"
print(f"Loading: {model_path}")

t0 = time.perf_counter()
voice = PiperVoice.load(str(model_path), use_cuda=False)
print(f"Loaded in {time.perf_counter() - t0:.2f}s")

out = _ROOT / "logs" / "smoke_piper_my_tam.wav"
out.parent.mkdir(exist_ok=True, parents=True)

text = "Xin chào, đây là bản thử giọng Mỹ Tâm từ Piper TTS."
t0 = time.perf_counter()
with wave.open(str(out), "wb") as wf:
    voice.synthesize_wav(text, wf)
elapsed = time.perf_counter() - t0
size_kb = out.stat().st_size / 1024
print(f"Synth OK: {out} ({size_kb:.0f} KB, {elapsed:.2f}s)")
