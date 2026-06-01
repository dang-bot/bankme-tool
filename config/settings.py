from pydantic_settings import BaseSettings
from pathlib import Path
from typing import List


class Settings(BaseSettings):
    # Database
    database_url: str = "postgresql://bankme:bankme123@localhost:5432/bankme_db"

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # 9Router API
    ninerouter_api_key: str = ""
    ninerouter_base_url: str = "https://api.9router.com/v1"
    ninerouter_model: str = "ag/gpt-oss-120b-medium"

    # Gemini API (Direct - free tier)
    gemini_api_key: str = ""

    # ElevenLabs
    elevenlabs_api_key: str = ""

    # Proxy
    proxy_list_file: str = "config/proxies.txt"

    # Paths
    download_dir: str = "data/downloads"
    processed_dir: str = "data/processed"
    output_dir: str = "data/output"

    # Whisper
    whisper_model: str = "medium"

    # Voice Clone (edge_tts recommended for Vietnamese with diacritics)
    voice_clone_model: str = "edge_tts"

    # TTS engine priority (comma-separated string in .env).
    # Parse on-demand via `tts_engine_priority_list` property.
    tts_engine_priority: str = "xtts_v2,piper,f5_tts,edge_tts,gtts"

    # Models directory (local weights)
    models_dir: str = "models"
    xtts_v2_dir: str = "models/xtts_v2"
    f5_tts_dir: str = "models/f5_tts"
    whisper_cache_dir: str = "models/whisper"
    hf_home: str = "models/cache"

    # Upload Cookies
    tiktok_cookies_file: str = "config/cookies/tiktok.json"
    facebook_cookies_file: str = "config/cookies/facebook.json"
    youtube_cookies_file: str = "config/cookies/youtube.json"
    instagram_cookies_file: str = "config/cookies/instagram.json"

    # VClip TTS (https://tts.vclip.io)
    vclip_api_key: str = ""

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"

    @property
    def tts_engine_priority_list(self) -> List[str]:
        """Parse TTS_ENGINE_PRIORITY into a clean, deduplicated list."""
        seen: set[str] = set()
        ordered: List[str] = []
        for item in self.tts_engine_priority.split(","):
            name = item.strip().lower()
            if name and name not in seen:
                seen.add(name)
                ordered.append(name)
        return ordered


settings = Settings()
