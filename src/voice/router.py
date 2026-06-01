from fastapi import APIRouter
from pydantic import BaseModel
router = APIRouter()


class VoiceCloneRequest(BaseModel):
    video_id: int
    srt_path: str
    vocal_path: str
    language: str = "vi"


class MixAudioRequest(BaseModel):
    video_id: int
    voice_path: str
    bgm_path: str


@router.post("/clone")
async def clone_voice(request: VoiceCloneRequest):
    """Clone voice and generate dubbed audio."""
    from src.voice.tasks import voice_clone_task
    task = voice_clone_task.delay(
        request.video_id, request.srt_path, request.vocal_path, request.language
    )
    return {"task_id": task.id, "status": "queued"}


@router.post("/mix")
async def mix_audio(request: MixAudioRequest):
    """Mix dubbed voice with BGM."""
    from src.voice.tasks import mix_audio_task
    task = mix_audio_task.delay(request.video_id, request.voice_path, request.bgm_path)
    return {"task_id": task.id, "status": "queued"}
