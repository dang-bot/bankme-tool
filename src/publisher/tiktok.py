"""
TikTok Auto Upload Module
Uses Playwright with saved cookies to upload videos to TikTok.
Supports multi-account via AccountManager.
"""
import json
import asyncio
from pathlib import Path
from loguru import logger
from config.settings import settings
from src.utils.retry import with_retry
from src.publisher.account_manager import account_manager


class TikTokUploader:
    """Auto uploads videos to TikTok using Playwright."""

    def __init__(self):
        self.cookies_file = Path(settings.tiktok_cookies_file)

    async def _load_cookies(self, context, account=None):
        """Load saved cookies into browser context from account or default file."""
        if account:
            cookies = account.cookies
            if isinstance(cookies, list):
                await context.add_cookies(cookies)
            elif isinstance(cookies, dict):
                await context.add_cookies([cookies])
            return

        if not self.cookies_file.exists():
            raise FileNotFoundError(f"TikTok cookies not found: {self.cookies_file}")
        cookies = json.loads(self.cookies_file.read_text(encoding="utf-8"))
        await context.add_cookies(cookies)

    async def upload(self, video_path: str, title: str, hashtags: list[str] = None,
                     schedule_time: str = None, account_name: str = None) -> dict:
        """
        Upload video to TikTok.
        
        Args:
            video_path: Path to video file
            title: Video title/caption
            hashtags: List of hashtags
            schedule_time: ISO format schedule time (optional)
        """
        from playwright.async_api import async_playwright

        if hashtags:
            caption = f"{title} {' '.join('#' + h for h in hashtags)}"
        else:
            caption = title

        # Get account from manager if not specified
        account = None
        if account_name:
            for acc in account_manager.accounts.get("tiktok", []):
                if acc.name == account_name:
                    account = acc
                    break
        else:
            account = account_manager.get_account("tiktok")

        user_agent = account.user_agent if account else "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        proxy = account.proxy if account and account.proxy else None

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True, proxy={"server": proxy} if proxy else None)
            context = await browser.new_context(user_agent=user_agent)
            await self._load_cookies(context, account=account)
            page = await context.new_page()

            try:
                # Navigate to TikTok upload page
                logger.info("Navigating to TikTok upload page...")
                await page.goto("https://www.tiktok.com/upload", wait_until="domcontentloaded", timeout=120000)

                # Check for login redirect
                current_url = page.url
                logger.info(f"Current URL: {current_url}")
                if "login" in current_url or "auth" in current_url:
                    logger.error(f"TikTok redirected to login page - cookies may be expired")
                    await page.screenshot(path="data/tiktok_login_debug.png")
                    return {"platform": "tiktok", "status": "failed", "error": "Cookies expired, redirected to login"}

                # Wait for page to settle
                await page.wait_for_timeout(10000)
                await page.screenshot(path="data/tiktok_upload_debug.png")

                # Try to find file input or upload button
                file_input = await page.query_selector('input[type="file"]')
                if file_input:
                    logger.info("Found file input directly")
                    await file_input.set_input_files(video_path)
                else:
                    # Look for upload button/area to click
                    upload_btn = None
                    for selector in ['button:has-text("Select"), button:has-text("Upload"), [data-upload], .upload-btn, [class*="upload"]']:
                        parts = selector.split(",")
                        for s in parts:
                            s = s.strip()
                            try:
                                el = await page.query_selector(s)
                                if el:
                                    upload_btn = el
                                    logger.info(f"Found upload trigger: {s}")
                                    break
                            except:
                                continue
                        if upload_btn:
                            break

                    if upload_btn:
                        async with page.expect_file_chooser() as fc_info:
                            await upload_btn.click()
                        file_chooser = await fc_info.value
                        await file_chooser.set_files(video_path)
                        logger.info("File set via upload button click")
                    else:
                        # Try iframe approach
                        logger.info("No upload button found, trying iframe...")
                        for frame in page.frames:
                            fi = await frame.query_selector('input[type="file"]')
                            if fi:
                                await fi.set_input_files(video_path)
                                logger.info("File set via iframe input")
                                break
                        else:
                            # Last resort: try to inject file input
                            logger.warning("No file input found anywhere, trying JS injection")
                            await page.evaluate('''() => {
                                const inp = document.createElement('input');
                                inp.type = 'file';
                                inp.id = '__injected_file_input__';
                                inp.style.display = 'none';
                                document.body.appendChild(inp);
                            }''')
                            await page.fill('#__injected_file_input__', video_path)

                await page.wait_for_timeout(10000)

                # Enter caption
                caption_editor = page.locator('[data-text="true"]').first
                if await caption_editor.count() > 0:
                    await caption_editor.click()
                    await page.keyboard.type(caption, delay=50)

                # Wait for upload to process
                await page.wait_for_timeout(15000)

                # Click post button
                post_button = page.locator('button:has-text("Post")').first
                if await post_button.count() > 0:
                    await post_button.click()
                    await page.wait_for_timeout(5000)

                logger.info(f"TikTok upload success: {title}")
                if account:
                    account_manager.release_account("tiktok", account.name, success=True)
                return {
                    "platform": "tiktok",
                    "status": "uploaded",
                    "title": title,
                    "account": account.name if account else "default",
                }

            except Exception as e:
                logger.error(f"TikTok upload failed: {e}")
                if account:
                    account_manager.release_account("tiktok", account.name, success=False)
                raise
            finally:
                await browser.close()


tiktok_uploader = TikTokUploader()
