"""
Multi-Account Account Manager
Manages multiple publisher accounts per platform with cookie rotation.
Supports:
- Multiple cookie profiles per platform (TikTok, Facebook, YouTube, Instagram)
- Round-robin auto-rotation to avoid spam detection
- Load from config/accounts/ directory
"""
import json
import random
from pathlib import Path
from datetime import datetime
from loguru import logger
from config.settings import settings

ACCOUNTS_DIR = Path("config/accounts")


class PublisherAccount:
    """Represents a single social media publisher account."""

    def __init__(self, platform: str, name: str, cookies: dict,
                  proxy: str = None, user_agent: str = None,
                  daily_limit: int = 10, uploaded_today: int = 0):
        self.platform = platform
        self.name = name
        self.cookies = cookies
        self.proxy = proxy
        self.user_agent = user_agent or "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        self.daily_limit = daily_limit
        self.uploaded_today = uploaded_today
        self.last_used = None
        self.error_count = 0

    @property
    def is_available(self) -> bool:
        """Check if account can still upload today."""
        if self.error_count >= 3:
            return False
        return self.uploaded_today < self.daily_limit

    def record_upload(self):
        """Mark an upload as done."""
        self.uploaded_today += 1
        self.last_used = datetime.now()
        self.error_count = 0

    def record_error(self):
        """Increment error counter."""
        self.error_count += 1

    def to_dict(self) -> dict:
        return {
            "platform": self.platform,
            "name": self.name,
            "daily_limit": self.daily_limit,
            "uploaded_today": self.uploaded_today,
            "error_count": self.error_count,
        }


class AccountManager:
    """
    Manages account pools per platform.
    Loads accounts from config/accounts/<platform>_*.json
    Provides round-robin rotation and availability tracking.
    """

    # Track upload counts across sessions (in-memory)
    _daily_usage: dict[str, int] = {}

    def __init__(self):
        self.accounts: dict[str, list[PublisherAccount]] = {
            "tiktok": [],
            "facebook": [],
            "youtube": [],
            "instagram": [],
        }
        self._indices: dict[str, int] = {}
        self._load_accounts()

    def _load_accounts(self):
        """Load all accounts from config/accounts/ directory."""
        if not ACCOUNTS_DIR.exists():
            ACCOUNTS_DIR.mkdir(parents=True, exist_ok=True)
            self._create_template()
            return

        platform_map = {
            "tiktok": self.accounts["tiktok"],
            "facebook": self.accounts["facebook"],
            "youtube": self.accounts["youtube"],
            "instagram": self.accounts["instagram"],
        }

        for pattern, account_list in platform_map.items():
            for file_path in ACCOUNTS_DIR.glob(f"{pattern}_*.json"):
                try:
                    data = json.loads(file_path.read_text(encoding="utf-8"))
                    # If it's a list, treat each as separate account
                    if isinstance(data, list):
                        for i, entry in enumerate(data):
                            account_list.append(PublisherAccount(
                                platform=pattern,
                                name=f"{file_path.stem}_{i}",
                                cookies=entry.get("cookies", entry),
                                proxy=entry.get("proxy"),
                                user_agent=entry.get("user_agent"),
                                daily_limit=entry.get("daily_limit", 10),
                            ))
                    else:
                        account_list.append(PublisherAccount(
                            platform=pattern,
                            name=file_path.stem,
                            cookies=data.get("cookies", data),
                            proxy=data.get("proxy"),
                            user_agent=data.get("user_agent"),
                            daily_limit=data.get("daily_limit", 10),
                        ))
                    logger.info(f"Loaded account: {file_path.name}")
                except Exception as e:
                    logger.warning(f"Failed to load account {file_path}: {e}")

        # Also load from single account files (existing cookies)
        self._load_single_cookies(platform_map)

        for platform, accounts in self.accounts.items():
            logger.info(f"{platform}: {len(accounts)} accounts loaded")
            self._indices[platform] = 0

    def _load_single_cookies(self, platform_map: dict):
        """Load legacy single cookie files as fallback accounts."""
        legacy_map = {
            "tiktok": settings.tiktok_cookies_file,
            "facebook": settings.facebook_cookies_file,
            "youtube": settings.youtube_cookies_file,
            "instagram": settings.instagram_cookies_file,
        }
        for platform, cookie_path_str in legacy_map.items():
            cookie_path = Path(cookie_path_str)
            if cookie_path.exists() and not self.accounts[platform]:
                try:
                    cookies = json.loads(cookie_path.read_text(encoding="utf-8"))
                    self.accounts[platform].append(PublisherAccount(
                        platform=platform,
                        name=f"{platform}_default",
                        cookies=cookies,
                    ))
                    logger.info(f"Loaded default {platform} cookies as account")
                except Exception as e:
                    logger.warning(f"Failed to load default {platform} cookies: {e}")

    def _create_template(self):
        """Create template account file for user reference."""
        template = {
            "cookies": [{"name": "sessionid", "value": "your_cookie_value", "domain": ".tiktok.com"}],
            "proxy": "http://user:pass@host:port",
            "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "daily_limit": 10,
        }
        for platform in ["tiktok", "facebook", "youtube", "instagram"]:
            tmpl_path = ACCOUNTS_DIR / f"{platform}_account_1.json"
            if not tmpl_path.exists():
                tmpl_path.write_text(json.dumps(template, indent=2), encoding="utf-8")
                logger.info(f"Created template: {tmpl_path}")

    def get_account(self, platform: str) -> PublisherAccount | None:
        """
        Get next available account for platform (round-robin).
        Skips accounts that have hit daily limit or have errors.
        """
        accounts = self.accounts.get(platform, [])
        if not accounts:
            logger.warning(f"No accounts available for {platform}")
            return None

        # Try to find an available account starting from current index
        for _ in range(len(accounts)):
            idx = self._indices.get(platform, 0)
            self._indices[platform] = (idx + 1) % len(accounts)

            account = accounts[idx]
            if account.is_available:
                logger.info(f"Selected account '{account.name}' for {platform}")
                return account

        # Fallback: none available today
        logger.warning(f"All {platform} accounts have hit daily limit or are in error state")
        return None

    def release_account(self, platform: str, account_name: str, success: bool = True):
        """Update account state after upload attempt."""
        for account in self.accounts.get(platform, []):
            if account.name == account_name:
                if success:
                    account.record_upload()
                else:
                    account.record_error()
                break

    def get_cookie_path(self, platform: str, account_name: str) -> str:
        """Get the cookie file path for a specific platform account."""
        path = ACCOUNTS_DIR / f"{account_name}.json"
        return str(path)

    def get_account_summary(self) -> dict:
        """Get summary of all accounts across platforms."""
        summary = {}
        for platform, accounts in self.accounts.items():
            total = len(accounts)
            available = sum(1 for a in accounts if a.is_available)
            errors = sum(1 for a in accounts if a.error_count >= 3)
            summary[platform] = {
                "total": total,
                "available": available,
                "errored": errors,
                "accounts": [a.to_dict() for a in accounts],
            }
        return summary


account_manager = AccountManager()
