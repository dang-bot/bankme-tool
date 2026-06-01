"""
GPU / VRAM Benchmark Utility
---------------------------------

Mục đích:
    - In thông tin GPU và driver hiện tại.
    - Đo VRAM tổng, đã dùng, free (qua `torch.cuda.mem_get_info`).
    - Chạy benchmark matmul đơn giản để tính GFLOPS (FP32 và FP16).
    - Ghi kết quả dưới dạng JSON vào logs/gpu_benchmark.json để dùng
      cho việc chọn TTS engine phù hợp ở các bước sau (ví dụ: XTTSv2
      cần ~4GB, F5-TTS ~3GB, edge_tts ~0GB).

Cách chạy:
    venv\\Scripts\\python.exe scripts\\benchmark_gpu.py
"""
from __future__ import annotations

import json
import time
from datetime import datetime
from pathlib import Path

import torch


def _bytes_to_gb(x: int) -> float:
    return round(x / (1024 ** 3), 3)


def collect_device_info() -> dict:
    info: dict = {
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "torch_version": torch.__version__,
        "cuda_available": torch.cuda.is_available(),
        "cuda_runtime_version": torch.version.cuda,
        "cudnn_version": torch.backends.cudnn.version() if torch.cuda.is_available() else None,
        "device_count": torch.cuda.device_count() if torch.cuda.is_available() else 0,
        "devices": [],
    }

    if not torch.cuda.is_available():
        return info

    for idx in range(torch.cuda.device_count()):
        props = torch.cuda.get_device_properties(idx)
        torch.cuda.set_device(idx)
        free_bytes, total_bytes = torch.cuda.mem_get_info(idx)
        used_bytes = total_bytes - free_bytes

        info["devices"].append(
            {
                "index": idx,
                "name": props.name,
                "compute_capability": f"{props.major}.{props.minor}",
                "multi_processor_count": props.multi_processor_count,
                "vram_total_gb": _bytes_to_gb(total_bytes),
                "vram_used_gb": _bytes_to_gb(used_bytes),
                "vram_free_gb": _bytes_to_gb(free_bytes),
            }
        )
    return info


def benchmark_matmul(device: str, dtype: torch.dtype, size: int = 4096, warmup: int = 2, iters: int = 10) -> dict:
    """Chạy matmul (size x size) để đo TFLOPS xấp xỉ."""
    torch.cuda.empty_cache()
    a = torch.randn((size, size), device=device, dtype=dtype)
    b = torch.randn((size, size), device=device, dtype=dtype)

    # warmup
    for _ in range(warmup):
        c = a @ b
    torch.cuda.synchronize()

    start = time.perf_counter()
    for _ in range(iters):
        c = a @ b
    torch.cuda.synchronize()
    elapsed = time.perf_counter() - start

    # flops per matmul = 2 * N^3
    flops = 2 * (size ** 3) * iters
    gflops = flops / elapsed / 1e9

    # cleanup
    del a, b, c
    torch.cuda.empty_cache()

    return {
        "dtype": str(dtype).replace("torch.", ""),
        "matrix_size": size,
        "iterations": iters,
        "elapsed_seconds": round(elapsed, 4),
        "gflops": round(gflops, 2),
        "tflops": round(gflops / 1000.0, 3),
    }


def recommend_tts_engines(vram_free_gb: float) -> list[str]:
    """
    Gợi ý thứ tự TTS engine dựa trên VRAM free thực tế.

    Heuristic:
      - >= 5GB: có thể chạy XTTSv2 thoải mái -> ưu tiên cloning chất lượng cao
      - 3 - 5GB: chạy được F5-TTS hoặc XTTSv2 (tight) -> ưu tiên F5
      - 1.5 - 3GB: chỉ nên chạy các model nhỏ hoặc edge_tts
      - < 1.5GB: chỉ dùng CPU / cloud (edge_tts, gtts)
    """
    if vram_free_gb >= 5.0:
        return ["xtts_v2", "f5_tts", "edge_tts", "gtts"]
    if vram_free_gb >= 3.0:
        return ["f5_tts", "xtts_v2", "edge_tts", "gtts"]
    if vram_free_gb >= 1.5:
        return ["edge_tts", "gtts", "f5_tts"]
    return ["edge_tts", "gtts"]


def main() -> None:
    result: dict = {"device_info": collect_device_info(), "benchmarks": []}

    if torch.cuda.is_available():
        device = "cuda:0"
        # FP32
        try:
            result["benchmarks"].append(benchmark_matmul(device, torch.float32))
        except Exception as e:  # OOM hoặc lỗi khác
            result["benchmarks"].append({"dtype": "float32", "error": str(e)})

        # FP16 (Tensor Cores)
        try:
            result["benchmarks"].append(benchmark_matmul(device, torch.float16))
        except Exception as e:
            result["benchmarks"].append({"dtype": "float16", "error": str(e)})

        free_gb = result["device_info"]["devices"][0]["vram_free_gb"]
        result["recommended_tts_priority"] = recommend_tts_engines(free_gb)
    else:
        result["recommended_tts_priority"] = ["edge_tts", "gtts"]

    # Ghi vào logs/
    out_path = Path("logs") / "gpu_benchmark.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")

    print(json.dumps(result, indent=2, ensure_ascii=False))
    print(f"\n[OK] Saved benchmark to: {out_path.resolve()}")


if __name__ == "__main__":
    main()
