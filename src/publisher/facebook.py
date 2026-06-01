"""
Facebook Auto Upload Module
Uses Playwright with saved cookies to upload Reels to Facebook.
"""
import json
import asyncio
from pathlib import Path
from loguru import logger
from config.settings import settings


class FacebookUploader:
    """Auto uploads videos/Reels to Facebook using Playwright."""

    def __init__(self):
        self.cookies_file = Path(settings.facebook_cookies_file)

    async def _load_cookies(self, context):
        if not self.cookies_file.exists():
            raise FileNotFoundError(f"Facebook cookies not found: {self.cookies_file}")
        cookies = json.loads(self.cookies_file.read_text(encoding="utf-8"))
        await context.add_cookies(cookies)

    async def upload_reel(self, video_path: str, title: str,
                          description: str = "", hashtags: list[str] = None,
                          account_name: str = None) -> dict:
        """Upload video as Facebook Reel.

        Args:
            account_name: If provided, load cookies from platform-specific account file.
        """
        from playwright.async_api import async_playwright

        caption = title
        if description:
            caption += f"\n{description}"
        if hashtags:
            caption += f"\n{' '.join('#' + h for h in hashtags)}"

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context()
            if account_name:
                from src.publisher.account_manager import account_manager
                cookie_path = account_manager.get_cookie_path("facebook", account_name)
                cookies = json.loads(Path(cookie_path).read_text(encoding="utf-8"))
                await context.add_cookies(cookies)
            else:
                await self._load_cookies(context)
            page = await context.new_page()

            try:
                # Go to Facebook Reels creator
                await page.goto("https://www.facebook.com/reels/create", wait_until="networkidle")
                await page.wait_for_timeout(3000)

                # Upload file
                file_input = await page.query_selector('input[type="file"][accept*="video"]')
                if file_input:
                    await file_input.set_input_files(video_path)

                await page.wait_for_timeout(8000)

                # Add description
                desc_input = page.locator('[aria-label*="description"], [aria-label*="Description"]').first
                if await desc_input.count() > 0:
                    await desc_input.fill(caption)

                await page.wait_for_timeout(3000)

                # Publish
                publish_btn = page.locator('div[aria-label="Publish"], button:has-text("Publish")').first
                if await publish_btn.count() > 0:
                    await publish_btn.click()
                    await page.wait_for_timeout(5000)

                logger.info(f"Facebook Reel uploaded: {title}")
                return {"platform": "facebook", "status": "uploaded", "title": title}

            except Exception as e:
                logger.error(f"Facebook upload failed: {e}")
                raise
            finally:
                await browser.close()


facebook_uploader = FacebookUploader()
