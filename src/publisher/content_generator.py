"""
Content Generator
Uses Gemini via 9Router to auto-generate titles, descriptions, and hashtags.
"""
from loguru import logger
from src.translation.ninerouter import ninerouter_client


class ContentGenerator:
    """Generates SEO-optimized titles, descriptions, hashtags using AI."""

    def generate_metadata(self, video_title: str, video_description: str = "",
                          platform: str = "tiktok", language: str = "vi") -> dict:
        """
        Generate platform-optimized title, description, and hashtags.
        
        Returns:
            dict with title, description, hashtags
        """
        prompt_map = {
            "tiktok": "TikTok (ngắn gọn, viral, dưới 150 ký tự)",
            "facebook": "Facebook Reels (thu hút click, storytelling)",
            "youtube": "YouTube Shorts (SEO tốt, searchable)",
            "instagram": "Instagram Reels (aesthetic, trendy)",
        }

        platform_hint = prompt_map.get(platform, "social media")

        messages = [
            {
                "role": "system",
                "content": f"""You are a Vietnamese social media content expert.
Generate optimized metadata for {platform_hint}.
Respond in JSON format with keys: title, description, hashtags (array of strings without #).
Language: Vietnamese."""
            },
            {
                "role": "user",
                "content": f"""Video gốc:
Title: {video_title}
Description: {video_description}

Hãy tạo title, description và 10-15 hashtags trending cho platform {platform}."""
            }
        ]

        try:
            response = ninerouter_client.chat_completion(messages, temperature=0.7)
            
            # Parse JSON response
            import json
            # Try to extract JSON from response
            if "```json" in response:
                response = response.split("```json")[1].split("```")[0]
            elif "```" in response:
                response = response.split("```")[1].split("```")[0]
            
            data = json.loads(response.strip())
            return {
                "title": data.get("title", video_title),
                "description": data.get("description", ""),
                "hashtags": data.get("hashtags", []),
            }
        except Exception as e:
            logger.warning(f"Content generation failed, using defaults: {e}")
            return {
                "title": video_title,
                "description": video_description,
                "hashtags": ["viral", "trending", "fyp"],
            }


content_generator = ContentGenerator()
