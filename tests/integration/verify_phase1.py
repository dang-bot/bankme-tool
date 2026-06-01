"""
Smoke-test cho Phase 1:
  1) torch CUDA OK.
  2) settings parse TTS_ENGINE_PRIORITY thành list đúng.
  3) models/ skeleton tồn tại.
  4) BaseTTSEngine có thể import và subclass.
"""
from __future__ import annotations

import sys
import traceback
from pathlib import Path

# Cho phép chạy trực tiếp: python tests/integration/verify_phase1.py
_PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

import torch

from config.settings import settings
from src.voice.engines import (
    BaseTTSEngine,
    TTSCapabilities,
    TTSRequest,
    TTSResult,
    TTSEngineError,
    TTSEngineUnavailable,
)


def check(label: str, cond: bool, detail: str = "") -> bool:
    mark = "OK " if cond else "FAIL"
    print(f"[{mark}] {label}{(' - ' + detail) if detail else ''}")
    return cond


class _DummyEngine(BaseTTSEngine):
    capabilities = TTSCapabilities(
        name="dummy",
        supports_voice_cloning=False,
        supports_languages=("vi", "en"),
        default_priority=999,
    )

    def _synthesize(self, request: TTSRequest) -> TTSResult:
        request.output_path.write_bytes(b"RIFF\x00\x00\x00\x00WAVE")  # 8 bytes
        return TTSResult(
            output_path=request.output_path,
            engine=self.name,
            voice_id=request.voice_id or "dummy-voice",
            metadata={"text_length": len(request.text)},
        )


def main() -> int:
    ok = True

    # 1) torch
    ok &= check("torch.cuda.is_available()", torch.cuda.is_available(),
                f"version={torch.__version__} cuda={torch.version.cuda}")

    # 2) settings
    prio = settings.tts_engine_priority_list
    ok &= check("settings.tts_engine_priority_list non-empty",
                bool(prio), f"priority={prio}")
    ok &= check("settings.models_dir set", bool(settings.models_dir),
                f"models_dir={settings.models_dir}")

    # 3) models/ structure
    root = Path(settings.models_dir)
    for sub in ["xtts_v2", "f5_tts", "whisper", "cache"]:
        ok &= check(f"models/{sub} exists", (root / sub).is_dir())

    # 4) BaseTTSEngine
    try:
        eng = _DummyEngine()
        ok &= check("DummyEngine.is_available()", eng.is_available())
        ok &= check("DummyEngine.supports_language('vi')",
                    eng.supports_language("vi"))
        out = Path("logs") / "phase1_dummy.wav"
        out.parent.mkdir(parents=True, exist_ok=True)
        req = TTSRequest(text="xin chào", output_path=out, language="vi")
        res = eng.synthesize(req)
        ok &= check("DummyEngine.synthesize() produces file",
                    res.output_path.exists() and res.output_path.stat().st_size > 0,
                    f"elapsed={res.elapsed_seconds}s engine={res.engine}")
    except Exception:
        traceback.print_exc()
        ok = False

    # Validate that empty text raises
    try:
        _DummyEngine().synthesize(TTSRequest(text="", output_path=Path("x.wav")))
        ok &= check("Empty text rejected", False)
    except ValueError:
        ok &= check("Empty text rejected", True)
    except Exception:  # noqa: BLE001
        ok &= check("Empty text rejected", False, "unexpected exception type")

    # Sanity: error classes are distinct
    ok &= check("TTSEngineUnavailable subclass of TTSEngineError",
                issubclass(TTSEngineUnavailable, TTSEngineError))

    print()
    print("RESULT:", "ALL GREEN" if ok else "SOME CHECKS FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
