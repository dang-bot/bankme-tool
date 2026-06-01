"""
Bankme Tool - Comprehensive Test Script
Tests all modules without requiring external services (Redis, APIs, etc.)
"""
import sys
import os
import asyncio
import json
from pathlib import Path
from datetime import timedelta

# Setup path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

PASS = "\033[92m[PASS]\033[0m"
FAIL = "\033[91m[FAIL]\033[0m"
SKIP = "\033[93m[SKIP]\033[0m"
results = {"pass": 0, "fail": 0, "skip": 0}


def test(name, func):
    try:
        func()
        print(f"  {PASS} {name}")
        results["pass"] += 1
    except Exception as e:
        print(f"  {FAIL} {name}: {e}")
        results["fail"] += 1


def skip(name, reason=""):
    print(f"  {SKIP} {name} ({reason})")
    results["skip"] += 1


# ============================================================
print("\n" + "=" * 60)
print("  BANKME ALL-IN-ONE VIDEO TOOL - TEST SUITE")
print("=" * 60)

# ============================================================
print("\n[1/8] CONFIG & SETTINGS")
print("-" * 40)

def test_settings():
    from config.settings import settings
    assert settings.database_url, "database_url is empty"
    assert settings.download_dir, "download_dir is empty"
    assert settings.whisper_model in ["tiny", "base", "small", "medium", "large"]

test("Load settings from .env", test_settings)

def test_settings_values():
    from config.settings import settings
    assert settings.download_dir == "data/downloads"
    assert settings.processed_dir == "data/processed"
    assert settings.output_dir == "data/output"

test("Settings default values correct", test_settings_values)

# ============================================================
print("\n[2/8] DATABASE MODELS")
print("-" * 40)

def test_models_import():
    from src.models.video import Video, VideoStatus, VideoSource
    from src.models.task import Task, TaskStatus, TaskType
    from src.models.channel import Channel
    assert VideoStatus.PENDING == "pending"
    assert VideoSource.DOUYIN == "douyin"
    assert TaskType.DOWNLOAD == "download"

test("Import all models", test_models_import)

def test_video_model():
    from src.models.video import Video, VideoStatus, VideoSource
    v = Video()
    v.source = VideoSource.BILIBILI
    v.source_url = "https://bilibili.com/test"
    v.source_id = "test123"
    v.status = VideoStatus.PENDING
    assert v.source == "bilibili"
    assert v.status == "pending"

test("Create Video model instance", test_video_model)

def test_task_model():
    from src.models.task import Task, TaskStatus, TaskType
    t = Task()
    t.video_id = 1
    t.task_type = TaskType.TRANSLATE
    t.status = TaskStatus.PENDING
    assert t.task_type == "translate"

test("Create Task model instance", test_task_model)

def test_db_engine():
    from src.models.database import engine
    assert engine is not None
    assert "sqlite" in str(engine.url) or "postgresql" in str(engine.url)

test("Database engine initialized", test_db_engine)

def test_create_tables():
    from src.models.database import engine, Base
    from src.models.video import Video
    from src.models.task import Task
    from src.models.channel import Channel

    async def _create():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        return True

    result = asyncio.run(_create())
    assert result

test("Create database tables (SQLite)", test_create_tables)

def test_insert_and_query():
    from src.models.database import engine, async_session
    from src.models.video import Video, VideoStatus, VideoSource
    from sqlalchemy import select

    async def _test():
        async with async_session() as session:
            v = Video(
                source=VideoSource.BILIBILI,
                source_url="https://bilibili.com/video/BV1test",
                source_id="test_001",
                title="Test Video",
                status=VideoStatus.PENDING,
            )
            session.add(v)
            await session.commit()

            result = await session.execute(
                select(Video).where(Video.source_id == "test_001")
            )
            video = result.scalar_one()
            assert video.title == "Test Video"
            assert video.status == VideoStatus.PENDING

            # Cleanup
            await session.delete(video)
            await session.commit()
        return True

    assert asyncio.run(_test())

test("Insert & query Video in database", test_insert_and_query)

# ============================================================
print("\n[3/8] DOWNLOADER MODULE")
print("-" * 40)

def test_downloader_import():
    from src.downloader.manager import DownloadManager, download_manager
    assert download_manager is not None

test("Import DownloadManager", test_downloader_import)

def test_detect_source():
    from src.downloader.manager import download_manager
    assert download_manager.detect_source("https://www.douyin.com/video/123") == "douyin"
    assert download_manager.detect_source("https://www.bilibili.com/video/BV1") == "bilibili"
    assert download_manager.detect_source("https://www.kuaishou.com/short/abc") == "kuaishou"
    assert download_manager.detect_source("https://youtube.com/watch?v=abc") == "unknown"

test("Detect video source from URL", test_detect_source)

def test_download_dir_exists():
    from src.downloader.manager import download_manager
    assert download_manager.download_dir.exists()

test("Download directory exists", test_download_dir_exists)

# ============================================================
print("\n[4/8] AUDIO PROCESSING MODULE")
print("-" * 40)

def test_audio_imports():
    from src.audio.vocal_separator import VocalSeparator, vocal_separator
    from src.audio.stt import SpeechToText, speech_to_text
    from src.audio.hardsub_remover import HardSubRemover, hardsub_remover
    assert vocal_separator is not None
    assert speech_to_text is not None
    assert hardsub_remover is not None

test("Import all audio modules", test_audio_imports)

def test_srt_creation():
    """Test SRT file creation without Whisper model."""
    import srt
    from datetime import timedelta

    subtitles = [
        srt.Subtitle(index=1, start=timedelta(seconds=0), end=timedelta(seconds=2),
                      content="Xin chào các bạn"),
        srt.Subtitle(index=2, start=timedelta(seconds=2.5), end=timedelta(seconds=5),
                      content="Hôm nay tôi sẽ hướng dẫn"),
        srt.Subtitle(index=3, start=timedelta(seconds=5.5), end=timedelta(seconds=8),
                      content="Cách sử dụng Bankme Tool"),
    ]
    srt_content = srt.compose(subtitles)
    assert "Xin chào" in srt_content
    assert "00:00:02,500" in srt_content

    # Parse it back
    parsed = list(srt.parse(srt_content))
    assert len(parsed) == 3
    assert parsed[0].content == "Xin chào các bạn"

test("Create & parse SRT subtitles", test_srt_creation)

def test_srt_file_write():
    """Test writing SRT to file."""
    import srt
    test_dir = Path("data/processed/test_0")
    test_dir.mkdir(parents=True, exist_ok=True)

    subtitles = [
        srt.Subtitle(index=1, start=timedelta(seconds=0), end=timedelta(seconds=3),
                      content="你好朋友们"),
        srt.Subtitle(index=2, start=timedelta(seconds=3.5), end=timedelta(seconds=7),
                      content="今天我要教你们"),
    ]
    srt_path = test_dir / "test_original.srt"
    srt_path.write_text(srt.compose(subtitles), encoding="utf-8")
    assert srt_path.exists()
    assert srt_path.stat().st_size > 0

    # Read back
    content = srt_path.read_text(encoding="utf-8")
    parsed = list(srt.parse(content))
    assert len(parsed) == 2

test("Write & read SRT file", test_srt_file_write)

# ============================================================
print("\n[5/8] TRANSLATION MODULE")
print("-" * 40)

def test_translation_imports():
    from src.translation.ninerouter import NineRouterClient, ninerouter_client
    from src.translation.srt_translator import SRTTranslator, srt_translator
    assert ninerouter_client is not None
    assert srt_translator is not None

test("Import translation modules", test_translation_imports)

def test_translation_prompt():
    from src.translation.srt_translator import srt_translator
    messages = srt_translator._build_translation_prompt("1. 你好\n2. 再见", "vi")
    assert len(messages) == 2
    assert messages[0]["role"] == "system"
    assert "Vietnamese" in messages[0]["content"]
    assert "你好" in messages[1]["content"]

test("Build translation prompt", test_translation_prompt)

def test_9router_client_config():
    from src.translation.ninerouter import ninerouter_client
    # base_url comes from .env (could be local or production)
    assert ninerouter_client.base_url, "base_url should not be empty"
    headers = ninerouter_client._get_headers(ninerouter_client._get_next_key())
    assert "Authorization" in headers
    assert "Content-Type" in headers

test("9Router client config", test_9router_client_config)

# ============================================================
print("\n[6/8] VOICE CLONE MODULE")
print("-" * 40)

def test_voice_imports():
    from src.voice.cloner import VoiceCloner, voice_cloner
    from src.voice.mixer import AudioMixer, audio_mixer
    assert voice_cloner is not None
    assert audio_mixer is not None

test("Import voice modules", test_voice_imports)

def test_voice_cloner_config():
    from src.voice.cloner import voice_cloner
    assert voice_cloner.model_type in ["gtts", "edge_tts", "xtts_v2", "elevenlabs"]
    assert voice_cloner.reference_duration == 10

test("Voice cloner config", test_voice_cloner_config)

# ============================================================
print("\n[7/8] RENDERER & PUBLISHER")
print("-" * 40)

def test_renderer_import():
    from src.renderer.ffmpeg_render import VideoRenderer, video_renderer
    assert video_renderer is not None
    assert video_renderer.output_dir.exists()

test("Import renderer module", test_renderer_import)

def test_publisher_imports():
    from src.publisher.tiktok import TikTokUploader, tiktok_uploader
    from src.publisher.facebook import FacebookUploader, facebook_uploader
    from src.publisher.youtube import YouTubeUploader, youtube_uploader
    from src.publisher.instagram import InstagramUploader, instagram_uploader
    from src.publisher.content_generator import ContentGenerator, content_generator

test("Import all publisher modules", test_publisher_imports)

# ============================================================
print("\n[8/8] PIPELINE & VIP PRO")
print("-" * 40)

def test_pipeline_import():
    from src.pipeline import run_full_pipeline, run_bulk_pipeline, PipelineStep
    assert PipelineStep.DOWNLOAD == "download"
    assert PipelineStep.RENDER == "render"
    assert PipelineStep.UPLOAD == "upload"
    assert PipelineStep.LIP_SYNC == "lip_sync"
    assert PipelineStep.FRAME_INTERPOLATION == "frame_interpolation"
    assert PipelineStep.VIRAL_CLIP == "viral_clip"

test("Import pipeline orchestrator", test_pipeline_import)

def test_vip_imports():
    from src.vip.viral_clipper import ViralClipper, viral_clipper
    from src.vip.lip_sync import LipSyncer, lip_syncer
    from src.vip.anti_copyright import AntiCopyright, anti_copyright
    from src.vip.ocr_replace import OCRReplacer, ocr_replacer

test("Import VIP Pro modules", test_vip_imports)

def test_viral_clipper_config():
    from src.vip.viral_clipper import viral_clipper
    assert viral_clipper.min_clip_duration == 15
    assert viral_clipper.max_clip_duration == 60
    # Check new methods exist
    assert hasattr(viral_clipper, '_detect_audio_peaks')
    assert hasattr(viral_clipper, '_detect_motion')

test("Viral clipper config", test_viral_clipper_config)

def test_frame_interpolation():
    from src.vip.frame_interpolation import FrameInterpolator, frame_interpolator
    assert frame_interpolator is not None
    assert hasattr(frame_interpolator, 'interpolate')

test("Frame interpolation import", test_frame_interpolation)

def test_account_manager():
    from src.publisher.account_manager import AccountManager, account_manager
    assert account_manager is not None
    assert hasattr(account_manager, 'get_account')
    assert hasattr(account_manager, 'get_account_summary')
    summary = account_manager.get_account_summary()
    assert "tiktok" in summary

test("Account manager init", test_account_manager)

# ============================================================
print("\n[BONUS] FASTAPI APP")
print("-" * 40)

def test_fastapi_app():
    from src.main import app
    assert app.title == "Bankme All-In-One Video Tool"
    routes = [r.path for r in app.routes]
    assert "/" in routes
    assert "/health" in routes

test("FastAPI app configured", test_fastapi_app)

def test_api_routes():
    from src.main import app
    routes = [r.path for r in app.routes if hasattr(r, 'methods')]
    expected = ["/", "/health",
                "/api/download/single", "/api/download/bulk", "/api/download/status/{task_id}",
                "/api/audio/separate", "/api/audio/transcribe", "/api/audio/remove-hardsub",
                "/api/translate/srt",
                "/api/voice/clone", "/api/voice/mix",
                "/api/render/video",
                "/api/publish/upload",
                "/api/pipeline/run", "/api/pipeline/bulk", "/api/pipeline/status/{task_id}"]
    for route in expected:
        assert route in routes, f"Missing route: {route}"

test("All API routes registered", test_api_routes)

# ============================================================
# UTILS
print("\n[UTILS]")
print("-" * 40)

def test_retry_decorator():
    from src.utils.retry import with_retry
    call_count = 0

    @with_retry(max_attempts=3, min_wait=0, max_wait=0)
    def failing_func():
        nonlocal call_count
        call_count += 1
        if call_count < 3:
            raise ValueError("Not yet")
        return "success"

    result = failing_func()
    assert result == "success"
    assert call_count == 3

test("Retry decorator works", test_retry_decorator)

def test_proxy_manager():
    from src.utils.proxy import proxy_manager
    # Should work even without proxy file
    proxy = proxy_manager.get_proxy()
    assert proxy is None  # No proxies loaded

test("Proxy manager (no proxies)", test_proxy_manager)

def test_logger():
    from src.utils.logger import logger
    logger.info("Test log message from test suite")

test("Logger works", test_logger)

# ============================================================
# CLEANUP
print("\n" + "-" * 40)
import shutil
shutil.rmtree("data/processed/test_0", ignore_errors=True)
Path("data/bankme.db").unlink(missing_ok=True)

# SUMMARY
print("\n" + "=" * 60)
total = results["pass"] + results["fail"] + results["skip"]
print(f"  RESULTS: {results['pass']}/{total} passed, {results['fail']} failed, {results['skip']} skipped")
if results["fail"] == 0:
    print(f"  {PASS} ALL TESTS PASSED!")
else:
    print(f"  {FAIL} Some tests failed")
print("=" * 60 + "\n")

sys.exit(0 if results["fail"] == 0 else 1)
