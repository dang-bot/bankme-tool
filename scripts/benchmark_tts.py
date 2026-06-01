"""
Benchmark Piper (CPU) vs Edge-TTS cho nhiều độ dài text.
Output: logs/tts_benchmark.json + console table.

Metric:
  - elapsed: thời gian tổng hợp (s)
  - audio_duration: độ dài file .wav (s)
  - rtf (real-time factor): elapsed / audio_duration (< 1.0 = nhanh hơn real-time)
"""
from __future__ import annotations

import asyncio
import json
import statistics
import sys
import time
import wave
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT))

from src.voice.engines import PiperTTSEngine, TTSRequest  # noqa: E402

OUT_DIR = _ROOT / "logs" / "tts_benchmark"
OUT_DIR.mkdir(parents=True, exist_ok=True)

SAMPLES = {
    "short": "Xin chào các bạn.",
    "medium": "Hôm nay chúng ta sẽ cùng nhau tìm hiểu về công nghệ trí tuệ nhân tạo và ứng dụng thực tế của nó trong đời sống.",
    "long": (
        "Trí tuệ nhân tạo đang ngày càng trở nên phổ biến trong mọi lĩnh vực của đời sống. "
        "Từ y tế, giáo dục, giao thông cho đến giải trí, các hệ thống học máy đều "
        "đóng vai trò quan trọng trong việc cải thiện chất lượng cuộc sống con người. "
        "Trong tương lai, chúng ta sẽ chứng kiến nhiều bước đột phá mới, thay đổi hoàn "
        "toàn cách chúng ta làm việc, học tập và tương tác với thế giới xung quanh."
    ),
}


def wav_duration(path: Path) -> float:
    try:
        with wave.open(str(path), "rb") as wf:
            return wf.getnframes() / float(wf.getframerate() or 1)
    except Exception:
        # Không phải WAV (edge_tts tạo MP3), dùng ffprobe
        import subprocess, shutil
        ffprobe = shutil.which("ffprobe") or r"C:\Users\huy81\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg.Essentials_Microsoft.WinGet.Source_8wekyb3d8bbwe\ffmpeg-8.1.1-essentials_build\bin\ffprobe.exe"
        out = subprocess.run(
            [ffprobe, "-v", "quiet", "-show_entries", "format=duration",
             "-of", "csv=p=0", str(path)],
            capture_output=True, text=True,
        )
        return float(out.stdout.strip() or 0.0)


def bench_piper(runs: int = 2) -> list[dict]:
    engine = PiperTTSEngine()
    # Warm up (load model)
    engine.warmup()
    results = []
    for slug in engine.available_voices[:2]:  # 2 giọng (1 nữ + 1 nam dùng đủ)
        for length, text in SAMPLES.items():
            elapseds: list[float] = []
            audio_dur = 0.0
            for i in range(runs):
                out = OUT_DIR / f"piper_{slug}_{length}_{i}.wav"
                t0 = time.perf_counter()
                res = engine.synthesize(TTSRequest(
                    text=text, output_path=out, voice_id=slug, language="vi",
                ))
                elapseds.append(time.perf_counter() - t0)
                audio_dur = res.duration_seconds
            avg = statistics.mean(elapseds)
            results.append({
                "engine": "piper",
                "voice": slug,
                "length": length,
                "text_chars": len(text),
                "runs": runs,
                "elapsed_avg_s": round(avg, 3),
                "elapsed_all_s": [round(x, 3) for x in elapseds],
                "audio_duration_s": round(audio_dur, 3),
                "rtf": round(avg / max(audio_dur, 0.01), 3),
                "device": "cpu",
            })
    return results


def bench_edge(runs: int = 2) -> list[dict]:
    """Tương tự với Edge-TTS (cần mạng). Nếu lỗi → skip."""
    try:
        from edge_tts import Communicate  # noqa
    except Exception:
        print("edge-tts not installed, skipping")
        return []

    async def synth(text: str, out: Path, voice: str) -> float:
        from edge_tts import Communicate
        t0 = time.perf_counter()
        comm = Communicate(text, voice)
        await comm.save(str(out))
        return time.perf_counter() - t0

    voices = {
        "female": "vi-VN-HoaiMyNeural",
        "male": "vi-VN-NamMinhNeural",
    }
    results = []
    for gender, voice in voices.items():
        for length, text in SAMPLES.items():
            elapseds: list[float] = []
            out_path: Path | None = None
            for i in range(runs):
                out = OUT_DIR / f"edge_{gender}_{length}_{i}.mp3"
                try:
                    t = asyncio.run(synth(text, out, voice))
                    elapseds.append(t)
                    out_path = out
                except Exception as e:
                    print(f"edge-tts {voice} {length} failed: {e}")
                    break
            if not elapseds:
                continue
            audio_dur = wav_duration(out_path) if out_path else 0.0
            avg = statistics.mean(elapseds)
            results.append({
                "engine": "edge_tts",
                "voice": voice,
                "gender": gender,
                "length": length,
                "text_chars": len(text),
                "runs": len(elapseds),
                "elapsed_avg_s": round(avg, 3),
                "elapsed_all_s": [round(x, 3) for x in elapseds],
                "audio_duration_s": round(audio_dur, 3),
                "rtf": round(avg / max(audio_dur, 0.01), 3),
                "device": "network",
            })
    return results


def bench_gtts(runs: int = 2) -> list[dict]:
    """gTTS (Google TTS) - network, free fallback."""
    try:
        from gtts import gTTS  # noqa
    except Exception:
        print("gtts not installed, skipping")
        return []
    results = []
    for length, text in SAMPLES.items():
        elapseds: list[float] = []
        out_path: Path | None = None
        for i in range(runs):
            out = OUT_DIR / f"gtts_{length}_{i}.mp3"
            try:
                from gtts import gTTS
                t0 = time.perf_counter()
                tts = gTTS(text=text, lang="vi", slow=False)
                tts.save(str(out))
                elapseds.append(time.perf_counter() - t0)
                out_path = out
            except Exception as e:
                print(f"gtts {length} failed: {e}")
                break
        if not elapseds:
            continue
        audio_dur = wav_duration(out_path) if out_path else 0.0
        avg = statistics.mean(elapseds)
        results.append({
            "engine": "gtts",
            "voice": "vi",
            "length": length,
            "text_chars": len(text),
            "runs": len(elapseds),
            "elapsed_avg_s": round(avg, 3),
            "elapsed_all_s": [round(x, 3) for x in elapseds],
            "audio_duration_s": round(audio_dur, 3),
            "rtf": round(avg / max(audio_dur, 0.01), 3),
            "device": "network",
        })
    return results


def main() -> None:
    print("Benchmarking Piper (CPU)...")
    piper_results = bench_piper(runs=2)

    print("Benchmarking Edge-TTS (network)...")
    edge_results = bench_edge(runs=2)

    print("Benchmarking gTTS (network)...")
    gtts_results = bench_gtts(runs=2)

    all_results = piper_results + edge_results + gtts_results
    out = _ROOT / "logs" / "tts_benchmark.json"
    out.write_text(json.dumps(all_results, indent=2, ensure_ascii=False), encoding="utf-8")

    # Print table
    print()
    print(f"{'Engine':<10} {'Voice':<24} {'Len':<8} {'Chars':>6} {'Elapsed':>9} {'AudDur':>7} {'RTF':>6}")
    print("-" * 80)
    for r in all_results:
        print(
            f"{r['engine']:<10} {r['voice']:<24} {r['length']:<8} "
            f"{r['text_chars']:>6} {r['elapsed_avg_s']:>8.3f}s "
            f"{r['audio_duration_s']:>6.2f}s {r['rtf']:>5.2f}x"
        )
    print()
    # Summary per engine
    def avg_rtf(results):
        vals = [r["rtf"] for r in results if r["rtf"] > 0]
        return statistics.mean(vals) if vals else 0.0

    piper_rtf = avg_rtf(piper_results)
    edge_rtf = avg_rtf(edge_results)
    gtts_rtf = avg_rtf(gtts_results)
    if piper_rtf:
        print(f"Piper   avg RTF (CPU):     {piper_rtf:.3f}x  ({len(piper_results)} samples)")
    if edge_rtf:
        print(f"Edge-TTS avg RTF (net):    {edge_rtf:.3f}x  ({len(edge_results)} samples)")
    if gtts_rtf:
        print(f"gTTS    avg RTF (net):     {gtts_rtf:.3f}x  ({len(gtts_results)} samples)")
    if piper_rtf and gtts_rtf:
        print(f"\nPiper vs gTTS: Piper is {gtts_rtf / piper_rtf:.1f}× faster (RTF)")
    print(f"\nResults saved: {out}")


if __name__ == "__main__":
    main()
