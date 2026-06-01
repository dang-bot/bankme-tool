# Bankme Tool - High-Performance Agentic Architecture

## 1. Design Philosophy
Bankme Tool is a **Maximum Throughput Video Factory**. It leverages cutting-edge AI models (**GPT-5.5**, **Faster-Whisper**) and hardware-accelerated processing (**NVENC**) to automate video localization at scale.

## 2. Core High-Performance Pillars

### GPT-5.5 Engine (via 9Router)
- **Super-Intelligence**: Superior context understanding for translation and viral content generation.
- **Key Rotation**: Distributed API key pool to bypass rate limits and ensure 100% uptime.

### Hardware Acceleration
- **GPU-Centric STT**: Utilizing `faster-whisper` for 4x speedup over standard engines.
- **NVENC Rendering**: Hardware-accelerated H.264 encoding to reduce render times from minutes to seconds.

### Parallel Execution
- **Asynchronous I/O**: Multi-threaded downloading and publishing.
- **Granular Checkpointing**: Persistent state management allowing tasks to resume from any step without data loss.

## 3. Agent Map & Skills

| Agent | Domain | Key Performance Skills |
|-------|--------|------------------------|
| **DownloadAgent** | Data Acquisition | Async Batch Fetch, Multi-Proxy Rotation |
| **AudioAgent** | Sound Processing | **Faster-Whisper** STT, Demucs HTDemucs |
| **TranslateAgent** | Linguistics | **GPT-5.5** Batch Translation, **API Key Rotation** |
| **VoiceAgent** | Synthesis | XTTSv2 Cloning, High-Speed Dubbing |
| **RenderAgent** | Composition | **NVENC** Hardware Rendering, Dynamic OCR Replacement |
| **VIPAgent** | Security/Bypass | Deepfake Lip-sync (Proposed), Frame Interpolation |
| **PublishAgent** | Distribution | Multi-Account Concurrent Upload |

## 4. Business Logic (Performance-Driven)
1. **Throughput First**: All agents are designed to process multiple videos concurrently without resource starvation.
2. **Quality at Speed**: High-tier models (GPT-5.5) are used to ensure that speed doesn't compromise the "Viral" potential of the content.
3. **Resilience**: Auto-retry with backoff and automatic provider switching (fallback).
