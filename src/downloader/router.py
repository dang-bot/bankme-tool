from fastapi import APIRouter, BackgroundTasks
from pydantic import BaseModel

router = APIRouter()


class DownloadRequest(BaseModel):
    url: str
    source: str = "auto"  # auto, douyin, bilibili, kuaishou


class BulkDownloadRequest(BaseModel):
    urls: list[str] = []
    channel_url: str | None = None
    keyword: str | None = None
    source: str = "auto"
    max_videos: int = 50


@router.post("/single")
async def download_single(request: DownloadRequest):
    """Download a single video from source URL."""
    from src.downloader.tasks import download_video_task
    task = download_video_task.delay(request.url, request.source)
    return {"task_id": task.id, "status": "queued"}


@router.post("/bulk")
async def download_bulk(request: BulkDownloadRequest):
    """Download multiple videos (bulk/channel/keyword)."""
    from src.downloader.tasks import bulk_download_task
    task = bulk_download_task.delay(
        urls=request.urls,
        channel_url=request.channel_url,
        keyword=request.keyword,
        source=request.source,
        max_videos=request.max_videos,
    )
    return {"task_id": task.id, "status": "queued"}


@router.get("/status/{task_id}")
async def get_download_status(task_id: str):
    """Get download task status."""
    from src.celery_app import celery_app
    result = celery_app.AsyncResult(task_id)
    return {
        "task_id": task_id,
        "status": result.status,
        "result": result.result if result.ready() else None,
    }
