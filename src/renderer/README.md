# RenderAgent

## Purpose
The final assembly engine that combines all assets into a cohesive video file.

## Skills
- **Video Composition**: Merge video stream with the final mixed audio.
- **Subtitle Burn-in**: Hard-burn the translated subtitles into the video.
- **Encoding Optimization**: Optimize for social media platforms (H264, 30fps).

## Context
### Input
- `clean_video_path`: Video without old subs.
- `mixed_audio_path`: Final dubbed/mixed audio.
- `translated_srt_path`: New subtitles to burn in.

### Output
- `output_video_path`: Final processed video.

## Business Rules
- **Encoding**: Use `libx264` with `medium` preset and `crf 18` for high quality.
- **Aspect Ratio**: Maintain original aspect ratio, pad if necessary for vertical/horizontal conversions.
