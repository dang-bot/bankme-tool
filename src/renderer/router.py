from fastapi import APIRouter
from pydantic import BaseModel
router = APIRouter()


class RenderRequest(BaseModel):
    video_id: int
    video_path: str
    audio_path: str
    srt_path: str | None = None
    burn_subtitles: bool = True


@router.post("/video")
async def render_video(request: RenderRequest):
    """Render final video with new voice + BGM + translated SRT."""
    from src.renderer.tasks import render_video_task
    task = render_video_task.delay(
        request.video_id, request.video_path, request.audio_path,
        request.srt_path, request.burn_subtitles
    )
    return {"task_id": task.id, "status": "queued"}
