"""
Download 4 Piper Vietnamese celebrity voice models (~250 MB).

Source: nghimestudio/nghitts (https://github.com/nghimestudio/nghitts)
        served via https://nghitts.app/api/model/<name>.onnx(.json)

Models (4 giọng đại diện, phủ đủ nam/nữ + celebrity):
  1. Mỹ Tâm     (female, celebrity singer)
  2. Ngọc Ngạn  (female, famous MC)
  3. Trấn Thành (male, celebrity MC)
  4. Việt Thảo  (male, MC overseas)

Mỗi model gồm 2 files: `.onnx` (~60.6 MB) + `.onnx.json` (~5 KB).
Cấu trúc output:
    models/piper/vi_VN/<slug>/<slug>.onnx
    models/piper/vi_VN/<slug>/<slug>.onnx.json
    models/piper/vi_VN/<slug>/metadata.json
    models/piper/vi_VN/index.json   (dùng cho registry)
"""
from __future__ import annotations

import json
import sys
import time
import unicodedata
import urllib.parse
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import NamedTuple

import httpx
from loguru import logger

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from config.settings import settings


NGHITTS_BASE = "https://nghitts.app/api/model"


class PiperModel(NamedTuple):
    display_name: str   # tên hiển thị trên nghitts.app
    slug: str           # safe filename
    gender: str         # "male" | "female"
    quality: str        # "medium"
    description: str
    celebrity: bool


# 4 models: 2 nam + 2 nữ, celebrity Việt
PIPER_VIETNAMESE_MODELS: list[PiperModel] = [
    PiperModel(
        display_name="Mỹ Tâm",
        slug="my_tam",
        gender="female",
        quality="medium",
        description="Ca sĩ Mỹ Tâm - giọng nữ trẻ, trong, phát âm chuẩn",
        celebrity=True,
    ),
    PiperModel(
        display_name="Ngọc Ngạn",
        slug="ngoc_ngan",
        gender="female",
        quality="medium",
        description="MC Nguyễn Ngọc Ngạn - giọng nữ hải ngoại, kể chuyện",
        celebrity=True,
    ),
    PiperModel(
        display_name="Trấn Thành",
        slug="tran_thanh",
        gender="male",
        quality="medium",
        description="MC Trấn Thành - giọng nam Nam Bộ, vui vẻ",
        celebrity=True,
    ),
    PiperModel(
        display_name="Việt Thảo",
        slug="viet_thao",
        gender="male",
        quality="medium",
        description="MC Việt Thảo - giọng nam hải ngoại, truyền cảm",
        celebrity=True,
    ),
]


def _encode_name(display_name: str) -> str:
    """Escape tên có dấu + space để dùng trong URL (nghitts quote mỗi phần)."""
    # Service dùng tên có dấu + space, cần percent-encode
    return urllib.parse.quote(display_name, safe="")


def _strip_bom_or_fail(path: Path) -> None:
    """Đảm bảo file .onnx là binary hợp lệ (>= 1MB) chứ không phải HTML error."""
    size = path.stat().st_size
    if size < 1_000_000:  # < 1MB chắc chắn không phải ONNX 60MB
        sample = path.read_bytes()[:256]
        raise RuntimeError(
            f"Downloaded file {path.name} too small ({size} bytes). "
            f"Head: {sample[:80]!r}"
        )


def download_file(
    url: str, dest: Path, timeout: int = 600, expected_min_bytes: int = 0
) -> bool:
    """Tải 1 file với stream + progress log mỗi 10%."""
    if dest.exists() and (expected_min_bytes == 0 or dest.stat().st_size >= expected_min_bytes):
        size_mb = dest.stat().st_size / (1024 * 1024)
        logger.info(f"✓ {dest.name} already exists ({size_mb:.1f} MB), skip")
        return True

    tmp = dest.with_suffix(dest.suffix + ".part")
    logger.info(f"↓ {dest.name}  ←  {url}")
    try:
        with httpx.stream(
            "GET", url, follow_redirects=True, timeout=timeout,
            headers={"User-Agent": "bankme-tool/phase2"},
        ) as resp:
            resp.raise_for_status()
            total = int(resp.headers.get("content-length", 0))
            downloaded = 0
            last_pct = -1
            with tmp.open("wb") as f:
                for chunk in resp.iter_bytes(chunk_size=131072):  # 128 KiB
                    f.write(chunk)
                    downloaded += len(chunk)
                    if total:
                        pct = int(downloaded * 100 / total)
                        if pct // 10 != last_pct // 10:
                            last_pct = pct
                            logger.info(
                                f"  {dest.name}: {pct:3d}%  "
                                f"({downloaded / 1e6:6.1f} / {total / 1e6:.1f} MB)"
                            )
        tmp.replace(dest)
        size_mb = dest.stat().st_size / (1024 * 1024)
        logger.success(f"✓ {dest.name} saved ({size_mb:.1f} MB)")
        return True
    except Exception as e:  # noqa: BLE001
        logger.error(f"✗ Failed {url}: {e}")
        if tmp.exists():
            tmp.unlink(missing_ok=True)
        return False


def download_model(model: PiperModel, base_dir: Path) -> bool:
    model_dir = base_dir / model.slug
    model_dir.mkdir(parents=True, exist_ok=True)

    encoded = _encode_name(model.display_name)
    onnx_url = f"{NGHITTS_BASE}/{encoded}.onnx"
    json_url = f"{NGHITTS_BASE}/{encoded}.onnx.json"

    onnx_path = model_dir / f"{model.slug}.onnx"
    json_path = model_dir / f"{model.slug}.onnx.json"

    # json nhỏ, tải trước để validate nhanh
    ok_json = download_file(json_url, json_path, timeout=60)
    if ok_json:
        try:
            json.loads(json_path.read_text(encoding="utf-8"))
        except Exception as e:
            logger.error(f"Invalid config JSON for {model.slug}: {e}")
            ok_json = False

    ok_onnx = download_file(onnx_url, onnx_path, expected_min_bytes=40_000_000)
    if ok_onnx:
        try:
            _strip_bom_or_fail(onnx_path)
        except Exception as e:
            logger.error(f"{model.slug}: {e}")
            onnx_path.unlink(missing_ok=True)
            ok_onnx = False

    meta = {
        "slug": model.slug,
        "display_name": model.display_name,
        "gender": model.gender,
        "quality": model.quality,
        "celebrity": model.celebrity,
        "description": model.description,
        "source": "nghimestudio/nghitts",
        "onnx_url": onnx_url,
        "config_url": json_url,
        "downloaded_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "success": ok_json and ok_onnx,
    }
    (model_dir / "metadata.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return ok_json and ok_onnx


def main() -> int:
    base_dir = Path(settings.models_dir) / "piper" / "vi_VN"
    base_dir.mkdir(parents=True, exist_ok=True)

    logger.info(f"Target dir: {base_dir.resolve()}")
    logger.info(f"Downloading {len(PIPER_VIETNAMESE_MODELS)} models (≈{60.6 * len(PIPER_VIETNAMESE_MODELS):.0f} MB)")

    # Tải tuần tự để VPN/kết nối Việt Nam không bị quá tải
    results: dict[str, bool] = {}
    for m in PIPER_VIETNAMESE_MODELS:
        logger.info(f"▶ {m.display_name} ({m.gender}) — {m.slug}")
        results[m.slug] = download_model(m, base_dir)

    # Build index.json cho registry
    index = []
    for m in PIPER_VIETNAMESE_MODELS:
        model_dir = base_dir / m.slug
        onnx = model_dir / f"{m.slug}.onnx"
        cfg = model_dir / f"{m.slug}.onnx.json"
        if onnx.exists() and cfg.exists():
            index.append(
                {
                    "slug": m.slug,
                    "display_name": m.display_name,
                    "gender": m.gender,
                    "quality": m.quality,
                    "celebrity": m.celebrity,
                    "description": m.description,
                    "onnx_path": str(onnx.resolve()),
                    "config_path": str(cfg.resolve()),
                    "language": "vi",
                }
            )
    (base_dir / "index.json").write_text(
        json.dumps(index, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    succeeded = sum(results.values())
    total_mb = sum(
        (base_dir / m.slug / f"{m.slug}.onnx").stat().st_size
        for m in PIPER_VIETNAMESE_MODELS
        if (base_dir / m.slug / f"{m.slug}.onnx").exists()
    ) / (1024 * 1024)

    logger.info(f"Index written: {(base_dir / 'index.json').resolve()}")
    logger.info(f"Results: {results}")
    logger.success(
        f"Download done: {succeeded}/{len(PIPER_VIETNAMESE_MODELS)} models "
        f"({total_mb:.1f} MB on disk)"
    )
    return 0 if succeeded == len(PIPER_VIETNAMESE_MODELS) else 1


if __name__ == "__main__":
    logger.remove()
    logger.add(
        sys.stderr,
        level="INFO",
        format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | {message}",
    )
    sys.exit(main())
