"""
Pipeline Orchestrator
Manages the full end-to-end video processing pipeline.
Coordinates all modules from download -> upload.
"""
from enum import Enum
from loguru import logger
from src.celery_app import celery_app


class PipelineStep(str, Enum):
    DOWNLOAD = "download"
    SEPARATE_AUDIO = "separate_audio"
    TRANSCRIBE = "transcribe"
    REMOVE_HARDSUB = "remove_hardsub"
    TRANSLATE = "translate"
    VOICE_CLONE = "voice_clone"
    MIX_AUDIO = "mix_audio"
    RENDER = "render"
    ANTI_COPYRIGHT = "anti_copyright"
    LIP_SYNC = "lip_sync"
    FRAME_INTERPOLATION = "frame_interpolation"
    VIRAL_CLIP = "viral_clip"
    UPLOAD = "upload"


@celery_app.task
def run_full_pipeline(url: str, source: str = "auto",
                      target_lang: str = "vi",
                      platforms: list = None,
                      enable_vip: bool = False,
                      hardsub_method: str = "blur"):
    """
    Run the complete video processing pipeline.
    
    Pipeline Flow:
    1. Download video from source
    2. Separate vocal & BGM (Demucs)
    3. Transcribe vocal -> SRT (Whisper)
    4. Remove hard subtitles from video (FFmpeg + OpenCV)
    5. Translate SRT to target language (9Router + Gemini)
    6. Clone voice & generate dubbed audio (XTTSv2)
    7. Mix dubbed voice + BGM
    8. Render final video (new audio + translated SRT)
    9. (VIP) Apply anti-copyright transforms
    10. Upload to platforms
    """
    if platforms is None:
        platforms = ["tiktok", "facebook", "youtube"]

    pipeline_result = {
        "url": url,
        "steps_completed": [],
        "current_step": None,
        "error": None,
    }

    try:
        # ========== STEP 1: DOWNLOAD ==========
        pipeline_result["current_step"] = PipelineStep.DOWNLOAD
        logger.info(f"[Pipeline] Step 1: Downloading {url}")

        from src.downloader.manager import download_manager
        download_result = download_manager.download_video(url, source)
        
        video_id = hash(download_result["source_id"]) % 100000  # Simple ID
        video_path = download_result["file_path"]
        video_title = download_result.get("title", "")
        
        pipeline_result["steps_completed"].append(PipelineStep.DOWNLOAD)
        pipeline_result["video_id"] = video_id
        logger.info(f"[Pipeline] Downloaded: {video_title}")

        # ========== STEP 2: SEPARATE AUDIO ==========
        pipeline_result["current_step"] = PipelineStep.SEPARATE_AUDIO
        logger.info(f"[Pipeline] Step 2: Separating audio")

        from src.audio.vocal_separator import vocal_separator
        separation_result = vocal_separator.separate(video_path, video_id)
        
        vocal_path = separation_result["vocal_path"]
        bgm_path = separation_result["bgm_path"]
        
        # Get full original audio to preserve sound effects (for mixing later)
        from pathlib import Path
        # Save full audio in processed directory before it gets deleted by vocal separator
        processed_video_dir = Path(settings.processed_dir) / str(video_id)
        processed_video_dir.mkdir(parents=True, exist_ok=True)
        full_audio_path = str(processed_video_dir / "full_audio_original.wav")
        if not Path(full_audio_path).exists():
            full_audio_path = vocal_separator.extract_audio_from_video(video_path, full_audio_path)
        
        pipeline_result["steps_completed"].append(PipelineStep.SEPARATE_AUDIO)

        # ========== STEP 3: TRANSCRIBE (with OCR fallback) ==========
        pipeline_result["current_step"] = PipelineStep.TRANSCRIBE
        logger.info(f"[Pipeline] Step 3: Transcribing with Whisper + OCR fallback")

        from src.audio.stt import speech_to_text
        transcribe_result = speech_to_text.transcribe(
            vocal_path,
            video_id,
            video_path=video_path,          # Phase 5 Task 5: enable OCR fallback
            enable_ocr_fallback=True,
        )

        srt_path = transcribe_result["srt_path"]
        detected_lang = transcribe_result["language"]
        ocr_fb = transcribe_result.get("ocr_fallback")

        pipeline_result["steps_completed"].append(PipelineStep.TRANSCRIBE)
        if ocr_fb:
            logger.info(
                f"[Pipeline] Transcribed: {transcribe_result['segments_count']} "
                f"segments, lang={detected_lang}, "
                f"OCR overrides={ocr_fb.get('ocr_overrides', 0)}"
            )
        else:
            logger.info(
                f"[Pipeline] Transcribed: {transcribe_result['segments_count']} "
                f"segments, lang={detected_lang}"
            )

        # ========== STEP 4: REMOVE HARD SUBTITLES ==========
        pipeline_result["current_step"] = PipelineStep.REMOVE_HARDSUB
        logger.info(
            f"[Pipeline] Step 4: Removing hard subtitles "
            f"(VideoSubFinder + {hardsub_method} fill)"
        )

        from src.audio.hardsub_remover import hardsub_remover
        hardsub_result = hardsub_remover.remove_subtitles(
            video_path, video_id, hardsub_method,
        )

        clean_video_path = hardsub_result["output_path"]
        subtitle_region = hardsub_result.get("region")  # Save detected region
        if subtitle_region:
            logger.info(
                f"[Pipeline] Hardsub region detector={subtitle_region.get('source')} "
                f"y=[{subtitle_region.get('y_start')}:{subtitle_region.get('y_end')}]"
            )

        pipeline_result["steps_completed"].append(PipelineStep.REMOVE_HARDSUB)

        # ========== STEP 5: TRANSLATE (skip if already target language) ==========
        pipeline_result["current_step"] = PipelineStep.TRANSLATE

        if detected_lang == target_lang:
            logger.info(f"[Pipeline] Source already {target_lang}, skipping translation")
            translated_srt_path = srt_path
            translate_result = {"srt_path": srt_path}
        else:
            logger.info(
                f"[Pipeline] Step 5: Translating {detected_lang} to {target_lang} "
                f"(dedup -> typo-fix -> LLM -> dedup)"
            )
            from src.translation.srt_translator import srt_translator
            translate_result = srt_translator.translate_srt(srt_path, video_id, target_lang)
            translated_srt_path = translate_result["srt_path"]
            stages = translate_result.get("pipeline_stages", {})
            if stages:
                logger.info(
                    f"[Pipeline] Translate stages: "
                    f"pre-dedup removed={stages.get('pre_dedup', {}).get('segments_removed', 0)}, "
                    f"typo fixes={stages.get('typo_fixes', {}).get('total', 0)}, "
                    f"post-dedup removed={stages.get('post_dedup', {}).get('segments_removed', 0)}"
                )

        pipeline_result["steps_completed"].append(PipelineStep.TRANSLATE)

        # ========== STEP 6: VOICE CLONE ==========
        pipeline_result["current_step"] = PipelineStep.VOICE_CLONE
        logger.info(f"[Pipeline] Step 6: Cloning voice")

        from src.voice.cloner import voice_cloner
        reference_path = voice_cloner.extract_reference_audio(vocal_path, video_id)
        voice_result = voice_cloner.generate_dubbed_audio(
            translated_srt_path, reference_path, video_id, target_lang,
            voice_style="speaker",  # Diarize + consistent voice per speaker
            original_vocal_path=vocal_path  # Required for diarization
        )
        
        dubbed_voice_path = voice_result["dubbed_audio_path"]
        
        pipeline_result["steps_completed"].append(PipelineStep.VOICE_CLONE)

        # ========== STEP 7: MIX AUDIO ==========
        pipeline_result["current_step"] = PipelineStep.MIX_AUDIO
        logger.info(f"[Pipeline] Step 7: Mixing audio (keeping original sound effects)")

        from src.voice.mixer import audio_mixer
        mix_result = audio_mixer.mix(dubbed_voice_path, bgm_path, video_id, full_audio_path=full_audio_path)
        
        mixed_audio_path = mix_result["mixed_audio_path"]
        
        pipeline_result["steps_completed"].append(PipelineStep.MIX_AUDIO)

        # ========== STEP 8: RENDER ==========
        pipeline_result["current_step"] = PipelineStep.RENDER
        logger.info(f"[Pipeline] Step 8: Rendering final video")

        from src.renderer.ffmpeg_render import video_renderer
        render_result = video_renderer.render(
            video_id, clean_video_path, mixed_audio_path, translated_srt_path,
            subtitle_region=subtitle_region  # Use same position as original subs
        )
        
        output_video_path = render_result["output_path"]
        
        pipeline_result["steps_completed"].append(PipelineStep.RENDER)

        # ========== STEP 9: ANTI-COPYRIGHT (VIP) ==========
        if enable_vip:
            pipeline_result["current_step"] = PipelineStep.ANTI_COPYRIGHT
            logger.info(f"[Pipeline] Step 9 (VIP): Applying anti-copyright")

            from src.vip.anti_copyright import anti_copyright
            ac_result = anti_copyright.apply_transforms(output_video_path, video_id)
            output_video_path = ac_result["output_path"]
            
            pipeline_result["steps_completed"].append(PipelineStep.ANTI_COPYRIGHT)

        # ========== STEP 10: LIP-SYNC (VIP) ==========
        if enable_vip:
            pipeline_result["current_step"] = PipelineStep.LIP_SYNC
            logger.info(f"[Pipeline] Step 10 (VIP): Applying Wav2Lip lip-sync")

            from src.vip.lip_sync import lip_syncer
            try:
                ls_result = lip_syncer.sync_lips(
                    output_video_path, dubbed_voice_path, video_id
                )
                output_video_path = ls_result["output_path"]
                pipeline_result["steps_completed"].append(PipelineStep.LIP_SYNC)
            except Exception as e:
                logger.warning(f"[Pipeline] Lip-sync failed (non-fatal): {e}")

        # ========== STEP 11: FRAME INTERPOLATION (VIP) ==========
        if enable_vip:
            pipeline_result["current_step"] = PipelineStep.FRAME_INTERPOLATION
            logger.info(f"[Pipeline] Step 11 (VIP): Frame interpolation 30→60fps")

            from src.vip.frame_interpolation import frame_interpolator
            try:
                interp_result = frame_interpolator.interpolate(
                    output_video_path, video_id, target_fps=60
                )
                output_video_path = interp_result["output_path"]
                pipeline_result["steps_completed"].append(PipelineStep.FRAME_INTERPOLATION)
                pipeline_result["frame_interpolation"] = interp_result
            except Exception as e:
                logger.warning(f"[Pipeline] Frame interpolation failed (non-fatal): {e}")

        # ========== STEP 12: VIRAL CLIP (VIP) ==========
        if enable_vip:
            pipeline_result["current_step"] = PipelineStep.VIRAL_CLIP
            logger.info(f"[Pipeline] Step 12 (VIP): Creating viral clips")

            from src.vip.viral_clipper import viral_clipper
            try:
                srt_path_for_clips = translate_result.get("srt_path")
                clip_result = viral_clipper.create_viral_clips(
                    output_video_path, srt_path=srt_path_for_clips, video_id=video_id, max_clips=3
                )
                pipeline_result["steps_completed"].append(PipelineStep.VIRAL_CLIP)
                pipeline_result["viral_clips"] = clip_result
            except Exception as e:
                logger.warning(f"[Pipeline] Viral clipping failed (non-fatal): {e}")

        # ========== STEP 13: UPLOAD ==========
        pipeline_result["current_step"] = PipelineStep.UPLOAD
        logger.info(f"[Pipeline] Step 13: Uploading to {platforms}")

        from src.publisher.tasks import publish_video_task
        publish_result = publish_video_task(
            video_id, output_video_path, video_title, platforms
        )
        
        pipeline_result["steps_completed"].append(PipelineStep.UPLOAD)
        pipeline_result["upload_results"] = publish_result

        # ========== DONE ==========
        pipeline_result["current_step"] = None
        pipeline_result["status"] = "completed"
        pipeline_result["output_path"] = output_video_path
        logger.info(f"[Pipeline] COMPLETE! Output: {output_video_path}")

        return pipeline_result

    except Exception as e:
        pipeline_result["status"] = "failed"
        pipeline_result["error"] = str(e)
        logger.error(f"[Pipeline] FAILED at step {pipeline_result['current_step']}: {e}")
        raise


@celery_app.task
def run_bulk_pipeline(urls: list[str], source: str = "auto",
                      target_lang: str = "vi", platforms: list = None,
                      enable_vip: bool = False,
                      hardsub_method: str = "blur"):
    """Run full pipeline for multiple videos."""
    results = []
    for i, url in enumerate(urls):
        logger.info(f"[Bulk Pipeline] Processing {i+1}/{len(urls)}: {url}")
        try:
            result = run_full_pipeline(
                url, source, target_lang, platforms, enable_vip, hardsub_method
            )
            results.append(result)
        except Exception as e:
            results.append({"url": url, "status": "failed", "error": str(e)})

    return {
        "total": len(urls),
        "success": sum(1 for r in results if r.get("status") == "completed"),
        "failed": sum(1 for r in results if r.get("status") == "failed"),
        "results": results,
    }
