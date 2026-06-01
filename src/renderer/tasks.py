from src.celery_app import celery_app
from loguru import logger


@celery_app.task(bind=True, max_retries=2)
def render_video_task(self, video_id: int, video_path: str, audio_path: str,
                      srt_path: str = None, burn_subtitles: bool = True):
    """Render final video with new audio and translated subtitles."""
    try:
        from src.renderer.ffmpeg_render import video_renderer
        result = video_renderer.render(
            video_id, video_path, audio_path, srt_path, burn_subtitles
        )
        return result
    except Exception as e:
        logger.error(f"Render failed for video {video_id}: {e}")
        self.retry(exc=e, countdown=120)
