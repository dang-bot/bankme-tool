from fastapi import APIRouter
from pydantic import BaseModel
router = APIRouter()


class PublishRequest(BaseModel):
    video_id: int
    video_path: str
    video_title: str = ""
    platforms: list[str] = ["tiktok", "facebook", "youtube"]
    schedule_time: str | None = None


@router.post("/upload")
async def publish_video(request: PublishRequest):
    """Upload video to social media platforms."""
    from src.publisher.tasks import publish_video_task
    task = publish_video_task.delay(
        request.video_id, request.video_path, request.video_title,
        request.platforms, request.schedule_time
    )
    return {"task_id": task.id, "status": "queued"}
