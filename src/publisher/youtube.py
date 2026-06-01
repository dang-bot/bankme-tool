"""
YouTube Auto Upload Module
Uses Playwright with saved cookies to upload Shorts/videos to YouTube.
"""
import json
from pathlib import Path
from loguru import logger
from config.settings import settings


class YouTubeUploader:
    """Auto uploads videos/Shorts to YouTube using Playwright."""

    def __init__(self):
        self.cookies_file = Path(settings.youtube_cookies_file)

    async def _load_cookies(self, context):
        if not self.cookies_file.exists():
            raise FileNotFoundError(f"YouTube cookies not found: {self.cookies_file}")
        cookies = json.loads(self.cookies_file.read_text(encoding="utf-8"))
        await context.add_cookies(cookies)

    async def upload(self, video_path: str, title: str, description: str = "",
                     hashtags: list[str] = None, is_short: bool = True,
                     account_name: str = None) -> dict:
        """Upload video to YouTube (Shorts or regular).

        Args:
            account_name: If provided, load cookies from platform-specific account file.
        """
        from playwright.async_api import async_playwright

        if hashtags:
            description += f"\n\n{' '.join('#' + h for h in hashtags)}"

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context()
            if account_name:
                from src.publisher.account_manager import account_manager
                cookie_path = account_manager.get_cookie_path("youtube", account_name)
                cookies = json.loads(Path(cookie_path).read_text(encoding="utf-8"))
                await context.add_cookies(cookies)
            else:
                await self._load_cookies(context)
            page = await context.new_page()

            try:
                # Go to YouTube Studio upload
                await page.goto("https://studio.youtube.com/channel/", wait_until="networkidle")
                await page.wait_for_timeout(3000)

                # Click upload button
                upload_btn = page.locator('#upload-icon, [aria-label*="Upload"]').first
                if await upload_btn.count() > 0:
                    await upload_btn.click()
                    await page.wait_for_timeout(2000)

                # Upload file
                file_input = await page.query_selector('input[type="file"]')
                if file_input:
                    await file_input.set_input_files(video_path)

                await page.wait_for_timeout(5000)

                # Title
                title_input = page.locator('#textbox[aria-label*="title"], [aria-label*="Title"]').first
                if await title_input.count() > 0:
                    await title_input.fill("")
                    await title_input.type(title, delay=30)

                # Description
                desc_input = page.locator('#textbox[aria-label*="description"], [aria-label*="Description"]').first
                if await desc_input.count() > 0:
                    await desc_input.fill(description)

                await page.wait_for_timeout(3000)

                # Set as "Not made for kids"
                not_for_kids = page.locator('[name="VIDEO_MADE_FOR_KIDS_NOT_MFK"]').first
                if await not_for_kids.count() > 0:
                    await not_for_kids.click()

                # Click Next through steps
                for _ in range(3):
                    next_btn = page.locator('#next-button, button:has-text("Next")').first
                    if await next_btn.count() > 0:
                        await next_btn.click()
                        await page.wait_for_timeout(2000)

                # Set visibility to Public
                public_radio = page.locator('[name="PUBLIC"]').first
                if await public_radio.count() > 0:
                    await public_radio.click()

                # Publish
                done_btn = page.locator('#done-button, button:has-text("Publish")').first
                if await done_btn.count() > 0:
                    await done_btn.click()
                    await page.wait_for_timeout(5000)

                logger.info(f"YouTube upload success: {title}")
                return {"platform": "youtube", "status": "uploaded", "title": title}

            except Exception as e:
                logger.error(f"YouTube upload failed: {e}")
                raise
            finally:
                await browser.close()


youtube_uploader = YouTubeUploader()
