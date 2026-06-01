import asyncio
from src.celery_app import celery_app
from loguru import logger
from src.publisher.content_generator import content_generator
from src.publisher.account_manager import account_manager


@celery_app.task(max_retries=3)
def publish_video_task(video_id: int, video_path: str, video_title: str = "",
                       platforms: list = None, schedule_time: str = None,
                       use_multi_account: bool = True):
    """
    Upload video to multiple social media platforms.
    Supports multi-account rotation to avoid spam detection.

    Args:
        video_id: Video ID
        video_path: Path to video file
        video_title: Original video title
        platforms: List of target platforms
        schedule_time: Optional ISO format schedule time
        use_multi_account: Enable account rotation
    """
    if platforms is None:
        platforms = ["tiktok", "facebook", "youtube"]

    results = []
    platform_accounts = {}

    # Pre-select accounts for each platform
    if use_multi_account:
        for platform in platforms:
            account = account_manager.get_account(platform)
            if account:
                platform_accounts[platform] = account.name
                logger.info(f"{platform} → account '{account.name}'")

    for platform in platforms:
        try:
            # Generate platform-specific metadata
            metadata = content_generator.generate_metadata(
                video_title, platform=platform
            )
            title = metadata["title"]
            hashtags = metadata["hashtags"]
            account_name = platform_accounts.get(platform)

            logger.info(f"Uploading to {platform}: {title}" +
                       (f" (account: {account_name})" if account_name else ""))

            if platform == "tiktok":
                from src.publisher.tiktok import tiktok_uploader
                result = asyncio.run(
                    tiktok_uploader.upload(video_path, title, hashtags,
                                           account_name=account_name)
                )
            elif platform == "facebook":
                from src.publisher.facebook import facebook_uploader
                result = asyncio.run(
                    facebook_uploader.upload_reel(video_path, title, hashtags=hashtags,
                                                  account_name=account_name)
                )
            elif platform == "youtube":
                from src.publisher.youtube import youtube_uploader
                result = asyncio.run(
                    youtube_uploader.upload(video_path, title, hashtags=hashtags,
                                            account_name=account_name)
                )
            elif platform == "instagram":
                from src.publisher.instagram import instagram_uploader
                result = asyncio.run(
                    instagram_uploader.upload_reel(video_path, title, hashtags=hashtags,
                                                   account_name=account_name)
                )
            else:
                result = {"platform": platform, "status": "unsupported"}

            results.append(result)
        except Exception as e:
            logger.error(f"Upload to {platform} failed: {e}")
            results.append({"platform": platform, "status": "failed", "error": str(e)})

    # Log account usage summary
    if use_multi_account:
        summary = account_manager.get_account_summary()
        for plat, info in summary.items():
            if info["total"] > 0:
                logger.info(f"[Accounts] {plat}: {info['available']}/{info['total']} available")

    return {
        "video_id": video_id,
        "results": results,
        "success_count": sum(1 for r in results if r.get("status") == "uploaded"),
        "account_summary": {
            p: account_manager.get_account_summary().get(p, {})
            for p in platforms
        },
    }
