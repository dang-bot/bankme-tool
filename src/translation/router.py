from fastapi import APIRouter
from pydantic import BaseModel
router = APIRouter()


class TranslateRequest(BaseModel):
    video_id: int
    srt_path: str
    target_lang: str = "vi"


@router.post("/srt")
async def translate_srt(request: TranslateRequest):
    """Translate SRT file using 9Router + Gemini."""
    from src.translation.tasks import translate_srt_task
    task = translate_srt_task.delay(request.video_id, request.srt_path, request.target_lang)
    return {"task_id": task.id, "status": "queued"}
