from src.celery_app import celery_app
from loguru import logger


@celery_app.task(bind=True, max_retries=2)
def voice_clone_task(self, video_id: int, srt_path: str, vocal_path: str,
                     language: str = "vi"):
    """Clone voice and generate dubbed audio."""
    try:
        from src.voice.cloner import voice_cloner
        
        # Extract reference audio
        reference_path = voice_cloner.extract_reference_audio(vocal_path, video_id)
        
        # Generate dubbed audio
        result = voice_cloner.generate_dubbed_audio(srt_path, reference_path, video_id, language)
        return result
    except Exception as e:
        logger.error(f"Voice cloning failed for video {video_id}: {e}")
        self.retry(exc=e, countdown=120)


@celery_app.task(bind=True, max_retries=2)
def mix_audio_task(self, video_id: int, voice_path: str, bgm_path: str):
    """Mix dubbed voice with BGM."""
    try:
        from src.voice.mixer import audio_mixer
        result = audio_mixer.mix(voice_path, bgm_path, video_id)
        return result
    except Exception as e:
        logger.error(f"Audio mixing failed for video {video_id}: {e}")
        self.retry(exc=e, countdown=60)
