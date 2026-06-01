"""
9Router API Client
Gateway to access Gemini 3.1 Pro with load balancing and auto-fallback.
"""
import json
import httpx
import asyncio
import random
from pathlib import Path
from loguru import logger
from config.settings import settings
from src.utils.retry import with_retry


class NineRouterClient:
    """Client for 9Router API with Key Rotation and Load Balancing."""

    def __init__(self):
        self.base_url = settings.ninerouter_base_url
        self.keys_file = Path("config/keys.json")
        self.api_keys = self._load_keys()
        self.current_key_index = 0
        self.timeout = 120
        # Model dùng để dịch — config qua .env hoặc settings
        self.model = getattr(settings, "ninerouter_model", "ag/gpt-oss-120b-medium")

    def _load_keys(self) -> list[str]:
        """Load API keys from config file."""
        try:
            if self.keys_file.exists():
                data = json.loads(self.keys_file.read_text())
                keys = data.get("keys", [])
                if keys:
                    logger.info(f"Loaded {len(keys)} API keys for 9Router.")
                    return keys
        except Exception as e:
            logger.error(f"Failed to load keys.json: {e}")
        
        # Fallback to .env key if file not found or empty
        return [settings.ninerouter_api_key] if settings.ninerouter_api_key else []

    def _get_next_key(self) -> str:
        """Round-robin key rotation logic."""
        if not self.api_keys:
            raise RuntimeError("No 9Router API keys available!")
        
        key = self.api_keys[self.current_key_index]
        self.current_key_index = (self.current_key_index + 1) % len(self.api_keys)
        return key

    def _get_headers(self, key: str) -> dict:
        return {
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        }

    @with_retry(max_attempts=3, exceptions=(httpx.HTTPError, TimeoutError))
    def chat_completion(self, messages: list[dict], temperature: float = 0.3,
                        max_tokens: int = 4096) -> str:
        """Send chat completion request with automatic key rotation.

        9Router uses server-sent events (SSE) by default — this handler
        supports both streaming and non-streaming responses.
        """
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
        }

        api_key = self._get_next_key()

        with httpx.Client(timeout=self.timeout, follow_redirects=True) as client:
            response = client.post(
                f"{self.base_url}/chat/completions",
                headers=self._get_headers(api_key),
                json=payload,
            )
            response.raise_for_status()

            content_type = response.headers.get("content-type", "")
            if "text/event-stream" in content_type or response.text.startswith("data:"):
                # Parse SSE response
                full_text = ""
                for line in response.text.strip().split("\n"):
                    line = line.strip()
                    if line.startswith("data:") and line != "data: [DONE]":
                        try:
                            chunk = json.loads(line[5:])
                            delta = chunk.get("choices", [{}])[0].get("delta", {})
                            content = delta.get("content", "")
                            if content:
                                full_text += content
                        except (json.JSONDecodeError, KeyError, IndexError):
                            continue
                if full_text:
                    return full_text
                # Fallback: try regular JSON parse
                try:
                    data = response.json()
                    return data["choices"][0]["message"]["content"]
                except (json.JSONDecodeError, KeyError, IndexError):
                    return response.text
            else:
                data = response.json()
                return data["choices"][0]["message"]["content"]

    async def async_chat_completion(self, messages: list[dict],
                                     temperature: float = 0.3,
                                     max_tokens: int = 4096) -> str:
        """Async version of chat_completion with key rotation."""
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        api_key = self._get_next_key()

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                f"{self.base_url}/chat/completions",
                headers=self._get_headers(api_key),
                json=payload,
            )
            response.raise_for_status()
            data = response.json()

        return data["choices"][0]["message"]["content"]


ninerouter_client = NineRouterClient()
