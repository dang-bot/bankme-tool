from fastapi import APIRouter
from pydantic import BaseModel
router = APIRouter()


class SeparateRequest(BaseModel):
    video_id: int
    video_path: str


class TranscribeRequest(BaseModel):
    video_id: int
    vocal_path: str
    language: str | None = None


class HardsubRequest(BaseModel):
    video_id: int
    video_path: str
    method: str = "blur"  # blur, black, gradient


@router.post("/separate")
async def separate_audio(request: SeparateRequest):
    """Separate vocal and BGM from video using Demucs."""
    from src.audio.tasks import separate_audio_task
    task = separate_audio_task.delay(request.video_id, request.video_path)
    return {"task_id": task.id, "status": "queued"}


@router.post("/transcribe")
async def transcribe(request: TranscribeRequest):
    """Transcribe vocal to SRT using Whisper."""
    from src.audio.tasks import transcribe_task
    task = transcribe_task.delay(request.video_id, request.vocal_path, request.language)
    return {"task_id": task.id, "status": "queued"}


@router.post("/remove-hardsub")
async def remove_hardsub(request: HardsubRequest):
    """Remove hard subtitles from video."""
    from src.audio.tasks import remove_hardsub_task
    task = remove_hardsub_task.delay(request.video_id, request.video_path, request.method)
    return {"task_id": task.id, "status": "queued"}
