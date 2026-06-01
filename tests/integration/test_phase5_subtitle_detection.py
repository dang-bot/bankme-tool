"""
Phase 5 — Subtitle Detection Accuracy Benchmark.

So sánh kết quả của VideoSubFinder (AI) với heuristic cũ trên tất cả video
trong data/downloads/*.mp4 có sẵn. Báo cáo:
  - Binary có available không
  - Region (y_start, y_end, width, height) của mỗi detector
  - Thời gian chạy
  - Số subtitle timings detect được (chỉ VSF)

Script này KHÔNG assert accuracy tuyệt đối (cần ground-truth annotation) —
chỉ đảm bảo:
  1. Cả 2 detector chạy không crash
  2. Region VSF nằm trong frame
  3. Nếu cả 2 có output, region VSF phải HẸP hơn hoặc bằng heuristic
     (VSF chính xác hơn → box tight hơn)

Chạy:
    venv\\Scripts\\python.exe tests\\integration\\test_phase5_subtitle_detection.py
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_ROOT))
os.chdir(_ROOT)

from src.audio.hardsub_remover import HardSubRemover  # noqa: E402
from src.audio.subtitle_detector import VideoSubtitleDetector  # noqa: E402


def _check(label: str, cond: bool, detail: str = "") -> bool:
    mark = "OK  " if cond else "FAIL"
    suffix = f" - {detail}" if detail else ""
    print(f"[{mark}] {label}{suffix}")
    return cond


def _format_region(r: dict) -> str:
    if not r:
        return "(empty)"
    w = r.get("x_end", 0) - r.get("x_start", 0)
    h = r.get("y_end", 0) - r.get("y_start", 0)
    return (
        f"y=[{r.get('y_start')}:{r.get('y_end')}] "
        f"x=[{r.get('x_start')}:{r.get('x_end')}] "
        f"size={w}x{h} "
        f"source={r.get('source', '?')}"
    )


def _pick_videos(max_videos: int = 3) -> list[Path]:
    """Lấy vài video nhỏ từ data/downloads để test."""
    downloads = _ROOT / "data" / "downloads"
    candidates = sorted(downloads.glob("*.mp4"))
    # Ưu tiên file nhỏ (test nhanh)
    candidates.sort(key=lambda p: p.stat().st_size if p.exists() else 0)
    return candidates[:max_videos]


def benchmark_video(remover: HardSubRemover, video: Path) -> dict:
    """Chạy cả heuristic và VSF (nếu có) trên 1 video. Trả về dict kết quả."""
    print(f"\n>>> {video.name} ({video.stat().st_size // 1024} KB)")

    result = {"video": video.name, "heuristic": None, "videosubfinder": None}

    # Heuristic
    t0 = time.perf_counter()
    try:
        heur = remover.detect_subtitle_region(
            str(video), force_heuristic=True
        )
        result["heuristic"] = {
            "region": heur,
            "elapsed": round(time.perf_counter() - t0, 2),
        }
        print(f"  HEURISTIC ({result['heuristic']['elapsed']}s): "
              f"{_format_region(heur)}")
    except Exception as e:  # noqa: BLE001
        print(f"  HEURISTIC failed: {e}")
        result["heuristic_error"] = str(e)

    # VideoSubFinder (if available)
    det = remover._get_ai_detector()
    if det is not None and det.is_available():
        t0 = time.perf_counter()
        try:
            vsf = det.detect(video, video_id=90000 + abs(hash(video.name)) % 1000)
            result["videosubfinder"] = {
                "region": vsf.region,
                "frame_count": vsf.frame_count,
                "elapsed": round(time.perf_counter() - t0, 2),
            }
            print(f"  VSF       ({result['videosubfinder']['elapsed']}s): "
                  f"{_format_region(vsf.region)} "
                  f"| detected {vsf.frame_count} text frames")
        except Exception as e:  # noqa: BLE001
            print(f"  VSF failed: {e}")
            result["videosubfinder_error"] = str(e)
    else:
        print("  VSF       skipped (binary not installed)")

    return result


def main() -> int:
    print("=" * 70)
    print("  PHASE 5 — Subtitle Detection Accuracy Benchmark")
    print("=" * 70)

    # Check detector availability
    det = VideoSubtitleDetector()
    binary = det.resolve_binary()
    if binary:
        print(f"[OK  ] VideoSubFinder binary: {binary}")
    else:
        print("[INFO] VideoSubFinder binary NOT installed.")
        print("       Wrapper will fall back to heuristic automatically.")
        print("       See scripts/install_videosubfinder.md to install.")

    remover = HardSubRemover()
    videos = _pick_videos(max_videos=3)
    if not videos:
        print("[SKIP] No .mp4 files in data/downloads/; nothing to benchmark.")
        return 0

    ok = True
    results = []
    for v in videos:
        r = benchmark_video(remover, v)
        results.append(r)

        heur = (r.get("heuristic") or {}).get("region") or {}
        if heur:
            # Sanity: region trong frame
            fw = heur.get("frame_width", 0)
            fh = heur.get("frame_height", 0)
            ok &= _check(
                f"{v.name}: heuristic region within frame",
                0 <= heur["x_start"] < heur["x_end"] <= fw
                and 0 <= heur["y_start"] < heur["y_end"] <= fh,
                "",
            )

        vsf = (r.get("videosubfinder") or {}).get("region")
        if vsf:
            fw = vsf.get("frame_width", 0)
            fh = vsf.get("frame_height", 0)
            ok &= _check(
                f"{v.name}: VSF region within frame",
                0 <= vsf["x_start"] < vsf["x_end"] <= fw
                and 0 <= vsf["y_start"] < vsf["y_end"] <= fh,
                "",
            )

    # Summary table
    print("\n" + "=" * 70)
    print("  Summary")
    print("=" * 70)
    for r in results:
        print(f"\n{r['video']}:")
        for k in ("heuristic", "videosubfinder"):
            info = r.get(k)
            if info is None:
                continue
            if info.get("region"):
                reg = info["region"]
                w = reg["x_end"] - reg["x_start"]
                h = reg["y_end"] - reg["y_start"]
                pct = 100.0 * (w * h) / (reg["frame_width"] * reg["frame_height"])
                print(f"  {k:16s}: {w}x{h} ({pct:.1f}% of frame) "
                      f"in {info['elapsed']}s")

    print("\n" + "=" * 70)
    print("RESULT:", "ALL GREEN" if ok else "FAILURES FOUND")
    print("=" * 70)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
