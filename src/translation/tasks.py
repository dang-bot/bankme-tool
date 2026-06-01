from src.celery_app import celery_app
from loguru import logger


@celery_app.task(bind=True, max_retries=3)
def translate_srt_task(self, video_id: int, srt_path: str, target_lang: str = "vi"):
    """Translate SRT using 9Router + Gemini."""
    try:
        from src.translation.srt_translator import srt_translator
        logger.info(f"Translating SRT for video {video_id} to {target_lang}")
        result = srt_translator.translate_srt(srt_path, video_id, target_lang)
        return result
    except Exception as e:
        logger.error(f"Translation failed for video {video_id}: {e}")
        self.retry(exc=e, countdown=60)
