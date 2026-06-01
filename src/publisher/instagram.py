"""
Instagram Auto Upload Module
Uses Playwright with saved cookies to upload Reels to Instagram.
"""
import json
from pathlib import Path
from loguru import logger
from config.settings import settings


class InstagramUploader:
    """Auto uploads Reels to Instagram using Playwright."""

    def __init__(self):
        self.cookies_file = Path(settings.instagram_cookies_file)

    async def _load_cookies(self, context):
        if not self.cookies_file.exists():
            raise FileNotFoundError(f"Instagram cookies not found: {self.cookies_file}")
        cookies = json.loads(self.cookies_file.read_text(encoding="utf-8"))
        await context.add_cookies(cookies)

    async def upload_reel(self, video_path: str, caption: str,
                          hashtags: list[str] = None,
                          account_name: str = None) -> dict:
        """Upload video as Instagram Reel.

        Args:
            account_name: If provided, load cookies from platform-specific account file.
        """
        from playwright.async_api import async_playwright

        if hashtags:
            caption += f"\n\n{' '.join('#' + h for h in hashtags)}"

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(
                viewport={"width": 390, "height": 844},  # Mobile viewport
                user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X)"
            )
            if account_name:
                from src.publisher.account_manager import account_manager
                cookie_path = account_manager.get_cookie_path("instagram", account_name)
                cookies = json.loads(Path(cookie_path).read_text(encoding="utf-8"))
                await context.add_cookies(cookies)
            else:
                await self._load_cookies(context)
            page = await context.new_page()

            try:
                await page.goto("https://www.instagram.com/", wait_until="networkidle")
                await page.wait_for_timeout(3000)

                # Click create/new post button
                create_btn = page.locator('[aria-label*="New post"], [aria-label*="Create"]').first
                if await create_btn.count() > 0:
                    await create_btn.click()
                    await page.wait_for_timeout(2000)

                # Upload file
                file_input = await page.query_selector('input[type="file"]')
                if file_input:
                    await file_input.set_input_files(video_path)

                await page.wait_for_timeout(5000)

                # Next
                next_btn = page.locator('button:has-text("Next")').first
                if await next_btn.count() > 0:
                    await next_btn.click()
                    await page.wait_for_timeout(2000)
                    await next_btn.click()
                    await page.wait_for_timeout(2000)

                # Caption
                caption_input = page.locator('[aria-label*="caption"], textarea').first
                if await caption_input.count() > 0:
                    await caption_input.fill(caption)

                # Share
                share_btn = page.locator('button:has-text("Share")').first
                if await share_btn.count() > 0:
                    await share_btn.click()
                    await page.wait_for_timeout(5000)

                logger.info(f"Instagram Reel uploaded")
                return {"platform": "instagram", "status": "uploaded"}

            except Exception as e:
                logger.error(f"Instagram upload failed: {e}")
                raise
            finally:
                await browser.close()


instagram_uploader = InstagramUploader()
