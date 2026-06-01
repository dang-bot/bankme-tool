"""VClip TTS API client.

API: https://api-tts.vclip.io/json-rpc

Usage:
    client = VClipClient(api_key="sk_live_xxx")
    audio_path = client.synthesize(text="Xin chào", voice_id="voice_id_xxx", out_path="out.wav")
"""
from __future__ import annotations

import os
import time
import json
import urllib.request
import urllib.error
from pathlib import Path
from typing import Optional


VCLIP_API_URL = "https://api-tts.vclip.io/json-rpc"


class VClipError(Exception):
    pass


class VClipClient:
    def __init__(self, api_key: str, timeout: int = 60):
        if not api_key:
            raise VClipError("API key is required")
        self.api_key = api_key
        self.timeout = timeout

    def _rpc(self, method: str, params: dict) -> dict:
        body = json.dumps({
            "method": method,
            "input": params,
        }).encode("utf-8")

        req = urllib.request.Request(
            VCLIP_API_URL,
            data=body,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": "BankmeTool/1.0",
            },
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                data = json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            try:
                err_body = e.read().decode("utf-8")
            except Exception:
                err_body = ""
            raise VClipError(f"HTTP {e.code}: {e.reason} | {err_body[:300]}")

        if "error" in data:
            raise VClipError(f"VClip API error: {data['error']}")
        return data

    def create_tts(self, text: str, voice_id: str, speed: float = 1.0) -> str:
        """Submit TTS job. Returns projectExportId (jobId)."""
        result = self._rpc("ttsLongText", {
            "text": text,
            "userVoiceId": voice_id,
            "speed": speed,
        })
        export_id = result.get("result", {}).get("projectExportId")
        if not export_id:
            raise VClipError(f"Unexpected response: {result}")
        return export_id

    def get_status(self, export_id: str) -> dict:
        """Returns dict with 'state' (active/completed/failed) and possibly 'url'."""
        result = self._rpc("getExportStatus", {
            "projectExportId": export_id,
        })
        return result.get("result", result)

    def wait_for_completion(
        self,
        export_id: str,
        poll_interval: float = 2.0,
        max_wait: float = 300,
    ) -> str:
        """Poll until state='completed'. Returns audio URL."""
        start = time.time()
        while time.time() - start < max_wait:
            data = self.get_status(export_id)
            state = (data.get("state") or data.get("status") or "").lower()

            if state in ("completed", "done", "success"):
                url = data.get("url") or data.get("audioUrl") or data.get("downloadUrl")
                if not url:
                    raise VClipError(f"Completed but no URL: {data}")
                return url

            if state in ("failed", "error", "cancelled"):
                raise VClipError(f"Job failed: {data}")

            time.sleep(poll_interval)

        raise VClipError(f"Timeout after {max_wait}s")

    def download_audio(self, url: str, out_path: str | Path) -> Path:
        out_path = Path(out_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "BankmeTool/1.0"},
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            with open(out_path, "wb") as f:
                while chunk := r.read(8192):
                    f.write(chunk)
        return out_path

    def synthesize(
        self,
        text: str,
        voice_id: str,
        out_path: str | Path,
        speed: float = 1.0,
        max_wait: float = 300,
    ) -> Path:
        """End-to-end: text -> audio file.

        Returns path to downloaded audio (typically .wav).
        """
        export_id = self.create_tts(text, voice_id, speed)
        url = self.wait_for_completion(export_id, max_wait=max_wait)
        return self.download_audio(url, out_path)

    def list_user_voices(self, page: int = 1, limit: int = 50) -> dict:
        """List user's custom voices. Returns {items: [...], total, page, ...}."""
        result = self._rpc("getUserVoices", {"page": page, "limit": limit})
        return result.get("result", result)


def get_client_from_env() -> Optional[VClipClient]:
    """Build client from VCLIP_API_KEY env var. Returns None if not set."""
    key = os.getenv("VCLIP_API_KEY")
    if not key:
        # Try loading from .env via python-dotenv if available
        try:
            from dotenv import load_dotenv
            load_dotenv()
            key = os.getenv("VCLIP_API_KEY")
        except Exception:
            pass

    if not key:
        # Last resort: try Settings (pydantic)
        try:
            from config.settings import settings
            key = getattr(settings, "vclip_api_key", "") or None
        except Exception:
            pass

    if not key:
        return None
    return VClipClient(api_key=key)
