# PublishAgent

## Purpose
Automates the distribution of the final video to various social media platforms.

## Skills
- **Multi-Platform Upload**: Upload to TikTok, Facebook Reels, and YouTube Shorts.
- **Auto-Captioning**: Generate platform-specific descriptions and hashtags.
- **Scheduling**: Queue videos for optimal posting times.

## Context
### Input
- `video_path`: Final processed video.
- `title`: Extracted or generated title.
- `platforms`: List of platforms to target.

### Output
- `publish_status`: Success/Failure report for each platform.

## Business Rules
- **Platform Constraints**: Check file size and duration against platform limits before uploading.
- **Security**: Use encrypted session tokens for platform authentication.
