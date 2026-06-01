# VIPAgent

## Purpose
Provides advanced protection and uniqueness transformations to bypass content identification systems.

## Skills
- **Visual Uniqueness**: Micro-speed adjustments, mirroring, and color shifting.
- **Structural Modification**: Frame interpolation and slight cropping.
- **Metadata Cleansing**: Removing all original creator and camera metadata.

## Context
### Input
- `video_path`: Rendered video.

### Output
- `unique_video_path`: Transformed video.

## Business Rules
- **Randomization**: Always use random seeds for speed and color shift to ensure no two outputs are identical.
- **Visual Integrity**: Transforms must be subtle enough that a human viewer doesn't notice the distortion.
