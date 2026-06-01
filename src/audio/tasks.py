from src.celery_app import celery_app
from loguru import logger


@celery_app.task(bind=True, max_retries=2)
def separate_audio_task(self, video_id: int, video_path: str):
    """Separate vocal and BGM using Demucs."""
    try:
        from src.audio.vocal_separator import vocal_separator
        logger.info(f"Separating audio for video {video_id}")
        result = vocal_separator.separate(video_path, video_id)
        return result
    except Exception as e:
        logger.error(f"Audio separation failed for video {video_id}: {e}")
        self.retry(exc=e, countdown=120)


@celery_app.task(bind=True, max_retries=2)
def transcribe_task(self, video_id: int, vocal_path: str, language: str = None):
    """Transcribe vocal to SRT using Whisper."""
    try:
        from src.audio.stt import speech_to_text
        logger.info(f"Transcribing video {video_id}")
        result = speech_to_text.transcribe(vocal_path, video_id, language)
        return result
    except Exception as e:
        logger.error(f"Transcription failed for video {video_id}: {e}")
        self.retry(exc=e, countdown=120)


@celery_app.task(bind=True, max_retries=2)
def remove_hardsub_task(self, video_id: int, video_path: str,
                        method: str = "blur"):
    """Remove hard subtitles from video."""
    try:
        from src.audio.hardsub_remover import hardsub_remover
        logger.info(f"Removing hard subtitles for video {video_id}")
        result = hardsub_remover.remove_subtitles(video_path, video_id, method)
        return result
    except Exception as e:
        logger.error(f"Hardsub removal failed for video {video_id}: {e}")
        self.retry(exc=e, countdown=60)
