# TranslateAgent (GPT-5.5 Powered)

## Purpose
High-accuracy linguistic processing using **GPT-5.5** to ensure subtitles and content are natural, viral, and culturally adapted.

## Skills
- **GPT-5.5 Translation**: Utilize the most advanced reasoning model for multi-line subtitle translation.
- **API Key Rotation**: Manage a pool of 9Router keys to maintain high throughput for bulk processing.
- **Contextual Adaptation**: Re-write Chinese slang into trending Vietnamese social media language.
- **Auto-Fallback**: Switch to alternative providers (Gemini 1.5 Pro, GPT-4o) if the primary model is unavailable.

## Context
### Input
- `srt_path`: Source subtitles.
- `target_lang`: ISO code.
- `api_key_pool`: List of active 9Router keys.

### Output
- `translated_srt_path`: Optimized subtitle file.

## Business Rules
- **Model Selection**: Always prefer **GPT-5.5** for its superior nuance handling.
- **Throughput Management**: Distribute requests evenly across the API key pool.
- **Accuracy Check**: If translation length deviates significantly from source, trigger a second pass refinement.
