"""
Regression test cho Phase 2: đảm bảo khi VOICE_CLONE_MODEL != 'piper',
VoiceCloner vẫn hoạt động như cũ (không dùng Piper).

Ta patch `_clone_with_edgetts_voice` để không cần network, xác nhận
_synth_segment rơi vào đúng nhánh Edge-TTS khi model_type=edge_tts.
"""
from __future__ import annotations

import os
import sys
import wave
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_ROOT))

os.environ["VOICE_CLONE_MODEL"] = "edge_tts"

from src.voice.cloner import VoiceCloner  # noqa: E402


def make_silent_wav(path: Path, seconds: float = 1.0, sr: int = 22050) -> None:
    import struct
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(b"\x00\x00" * int(seconds * sr))


def main() -> int:
    cloner = VoiceCloner()
    assert cloner.model_type == "edge_tts", f"got {cloner.model_type!r}"

    # Monkey-patch: thay thế TCP call bằng ghi file rỗng
    calls: list[tuple[str, str, str]] = []

    def fake_edge(text, output_path, voice_name):
        calls.append(("edge", text, voice_name))
        make_silent_wav(Path(output_path), seconds=2.0)
        return output_path

    # Bỏ decorator with_retry -> dùng wrapped function ref
    cloner._clone_with_edgetts_voice = fake_edge  # type: ignore[assignment]

    out = Path(_ROOT) / "logs" / "phase2_regression.wav"
    cloner._synth_segment(
        text="Xin chào",
        output_path=str(out),
        edge_voice="vi-VN-HoaiMyNeural",
        piper_slug=None,
        gender="female",
        language="vi",
    )
    assert out.exists(), "segment file not created"
    assert len(calls) == 1 and calls[0][0] == "edge", f"unexpected calls={calls}"

    print(f"[OK] edge_tts mode: _synth_segment → Edge-TTS (calls={len(calls)})")

    # Switch to piper mode and ensure _get_piper is invoked
    os.environ["VOICE_CLONE_MODEL"] = "piper"
    from importlib import reload
    import config.settings as s
    reload(s)
    import src.voice.cloner as c
    reload(c)

    cloner2 = c.VoiceCloner()
    print(f"[OK] piper mode model_type = {cloner2.model_type}")

    # Đảm bảo fall-back Edge-TTS khi piper bị unavail (patch engine)
    cloner2._piper = None
    # Fake _get_piper -> luôn trả None để test fallback
    def fake_piper():
        return None
    cloner2._get_piper = fake_piper  # type: ignore[assignment]

    calls2: list[str] = []
    def fake_edge2(text, output_path, voice_name):
        calls2.append("edge")
        make_silent_wav(Path(output_path), seconds=1.0)
        return output_path
    cloner2._clone_with_edgetts_voice = fake_edge2  # type: ignore[assignment]

    cloner2._synth_segment(
        text="fallback test",
        output_path=str(_ROOT / "logs" / "phase2_regression_fallback.wav"),
        edge_voice="vi-VN-HoaiMyNeural",
        piper_slug="my_tam",
        gender="female",
        language="vi",
    )
    # Với fake_piper=None, _clone_with_piper sẽ raise TTSEngineUnavailable
    # và fallback Edge-TTS.
    assert calls2 == ["edge"], f"fallback failed: {calls2}"
    print(f"[OK] piper mode falls back to Edge-TTS when Piper unavailable")
    print("\nRESULT: ALL GREEN")
    return 0


if __name__ == "__main__":
    sys.exit(main())
