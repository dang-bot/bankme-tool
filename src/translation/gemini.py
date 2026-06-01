"""
Gemini API Client (Direct)
Connects directly to Google Gemini API without needing 9Router.
"""
import httpx
from loguru import logger
from config.settings import settings
from src.utils.retry import with_retry


class GeminiClient:
    """Direct client for Google Gemini API (free tier)."""

    def __init__(self):
        self.api_key = settings.gemini_api_key
        self.model = "gemini-2.0-flash"
        self.base_url = "https://generativelanguage.googleapis.com/v1beta"
        self.timeout = 120

    @with_retry(max_attempts=5, min_wait=2, max_wait=30, exceptions=(httpx.HTTPError, TimeoutError))
    def chat_completion(self, messages: list[dict], temperature: float = 0.3,
                        max_tokens: int = 4096) -> str:
        """
        Send request to Gemini API.
        
        Args:
            messages: List of message dicts [{"role": "user/model", "content": "..."}]
            temperature: Creativity (0-1)
            max_tokens: Max output tokens
        """
        # Convert messages format to Gemini format
        contents = []
        system_instruction = None

        for msg in messages:
            if msg["role"] == "system":
                system_instruction = msg["content"]
            elif msg["role"] == "user":
                contents.append({"role": "user", "parts": [{"text": msg["content"]}]})
            elif msg["role"] == "assistant" or msg["role"] == "model":
                contents.append({"role": "model", "parts": [{"text": msg["content"]}]})

        payload = {
            "contents": contents,
            "generationConfig": {
                "temperature": temperature,
                "maxOutputTokens": max_tokens,
            }
        }

        if system_instruction:
            payload["systemInstruction"] = {
                "parts": [{"text": system_instruction}]
            }

        url = f"{self.base_url}/models/{self.model}:generateContent?key={self.api_key}"

        with httpx.Client(timeout=self.timeout) as client:
            response = client.post(url, json=payload)
            response.raise_for_status()
            data = response.json()

        # Extract text from response
        try:
            content = data["candidates"][0]["content"]["parts"][0]["text"]
            return content
        except (KeyError, IndexError) as e:
            logger.error(f"Failed to parse Gemini response: {data}")
            raise RuntimeError(f"Gemini response parse error: {e}")

    async def async_chat_completion(self, messages: list[dict],
                                     temperature: float = 0.3,
                                     max_tokens: int = 4096) -> str:
        """Async version."""
        contents = []
        system_instruction = None

        for msg in messages:
            if msg["role"] == "system":
                system_instruction = msg["content"]
            elif msg["role"] == "user":
                contents.append({"role": "user", "parts": [{"text": msg["content"]}]})
            elif msg["role"] == "assistant" or msg["role"] == "model":
                contents.append({"role": "model", "parts": [{"text": msg["content"]}]})

        payload = {
            "contents": contents,
            "generationConfig": {
                "temperature": temperature,
                "maxOutputTokens": max_tokens,
            }
        }

        if system_instruction:
            payload["systemInstruction"] = {
                "parts": [{"text": system_instruction}]
            }

        url = f"{self.base_url}/models/{self.model}:generateContent?key={self.api_key}"

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(url, json=payload)
            response.raise_for_status()
            data = response.json()

        return data["candidates"][0]["content"]["parts"][0]["text"]


gemini_client = GeminiClient()
