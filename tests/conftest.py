"""Shared pytest fixtures + path setup.

Đặt project root vào sys.path để các test có thể `from src...`, `from config...`
mà không cần cài package.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

# Cho phép tests chạy từ bất kỳ cwd nào mà vẫn tìm ra config/settings.py
os.chdir(_ROOT)
