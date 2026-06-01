from src.celery_app import celery_app
from src.downloader.manager import download_manager
from loguru import logger


@celery_app.task(bind=True, max_retries=3)
def download_video_task(self, url: str, source: str = "auto"):
    """Celery task to download a single video."""
    try:
        logger.info(f"Starting download: {url}")
        result = download_manager.download_video(url, source)
        logger.info(f"Download complete: {result['title']}")
        return result
    except Exception as e:
        logger.error(f"Download task failed: {e}")
        self.retry(exc=e, countdown=60 * (self.request.retries + 1))


@celery_app.task(bind=True)
def bulk_download_task(self, urls: list = None, channel_url: str = None,
                       keyword: str = None, source: str = "auto", max_videos: int = 50):
    """Celery task to download multiple videos."""
    video_urls = urls or []

    # Get URLs from channel
    if channel_url:
        channel_videos = download_manager.get_channel_videos(channel_url, max_videos)
        video_urls.extend(channel_videos)
        logger.info(f"Found {len(channel_videos)} videos from channel")

    # Download each video
    results = []
    for i, url in enumerate(video_urls[:max_videos]):
        try:
            logger.info(f"Bulk download [{i+1}/{len(video_urls)}]: {url}")
            result = download_manager.download_video(url, source)
            results.append(result)
        except Exception as e:
            logger.error(f"Failed to download {url}: {e}")
            results.append({"success": False, "url": url, "error": str(e)})

    return {
        "total": len(video_urls),
        "success": sum(1 for r in results if r.get("success")),
        "failed": sum(1 for r in results if not r.get("success")),
        "results": results,
    }
