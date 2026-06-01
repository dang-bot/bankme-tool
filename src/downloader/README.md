# DownloadAgent

## Purpose
Responsible for acquiring video assets and metadata from various online sources (TikTok, Douyin, YouTube, etc.).

## Skills
- **Fetch Video**: Download raw video files using `yt-dlp`.
- **Extract Metadata**: Retrieve title, description, tags, and creator info.
- **Format Conversion**: Ensure the downloaded video is in a compatible format (MP4/H264).

## Context
### Input
- `url`: The source link.
- `source_type`: (Optional) Manual hint for the downloader engine.

### Output
- `video_path`: Path to the downloaded file.
- `title`: Original video title.
- `source_id`: Unique identifier from the platform.

## Business Rules
- **Timeout**: Downloads must fail after 5 minutes to prevent blocking.
- **Quality**: Always prefer the highest available quality up to 1080p.
- **Retry**: Up to 3 attempts with exponential backoff on network errors.
