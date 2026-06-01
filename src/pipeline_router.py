"""
Pipeline API Router
Provides endpoints to trigger the full automated pipeline.
"""
from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter()


class PipelineRequest(BaseModel):
    url: str
    source: str = "auto"
    target_lang: str = "vi"
    platforms: list[str] = ["tiktok", "facebook", "youtube"]
    enable_vip: bool = False
    hardsub_method: str = "blur"


class BulkPipelineRequest(BaseModel):
    urls: list[str]
    channel_url: str | None = None
    source: str = "auto"
    target_lang: str = "vi"
    platforms: list[str] = ["tiktok", "facebook", "youtube"]
    enable_vip: bool = False
    hardsub_method: str = "blur"
    max_videos: int = 50


@router.post("/run")
async def run_pipeline(request: PipelineRequest):
    """
    Run the full automated pipeline for a single video.
    
    Flow: Download -> Separate Audio -> Transcribe -> Remove Hardsub -> 
          Translate -> Voice Clone -> Mix -> Render -> Upload
    """
    from src.pipeline import run_full_pipeline
    task = run_full_pipeline.delay(
        url=request.url,
        source=request.source,
        target_lang=request.target_lang,
        platforms=request.platforms,
        enable_vip=request.enable_vip,
        hardsub_method=request.hardsub_method,
    )
    return {"task_id": task.id, "status": "pipeline_started"}


@router.post("/bulk")
async def run_bulk_pipeline(request: BulkPipelineRequest):
    """Run the full pipeline for multiple videos."""
    urls = request.urls

    # If channel URL provided, fetch video URLs first
    if request.channel_url:
        from src.downloader.manager import download_manager
        channel_urls = download_manager.get_channel_videos(
            request.channel_url, request.max_videos
        )
        urls.extend(channel_urls)

    from src.pipeline import run_bulk_pipeline
    task = run_bulk_pipeline.delay(
        urls=urls[:request.max_videos],
        source=request.source,
        target_lang=request.target_lang,
        platforms=request.platforms,
        enable_vip=request.enable_vip,
        hardsub_method=request.hardsub_method,
    )
    return {
        "task_id": task.id,
        "status": "bulk_pipeline_started",
        "total_videos": len(urls[:request.max_videos]),
    }


@router.get("/status/{task_id}")
async def get_pipeline_status(task_id: str):
    """Get pipeline task status and progress."""
    from src.celery_app import celery_app
    result = celery_app.AsyncResult(task_id)
    
    response = {
        "task_id": task_id,
        "status": result.status,
    }
    
    if result.ready():
        response["result"] = result.result
    elif result.info:
        response["progress"] = result.info
    
    return response
