# Phase 5 — Subtitle & Text Processing (Accuracy Boost)

**Goal**: Thay heuristic bottom-15% edge-density detector bằng AI-based
subtitle region detection cho hardsub phức tạp (multi-line, shadow,
gradient background, video chuyển động mạnh).

## Task 1 — VideoSubFinder Integration (done)

### Tool selected: **VideoSubFinder**
- **Author**: Simeon Kosnitsky — [SourceForge](https://sourceforge.net/projects/videosubfinder/)
- **GitHub mirror**: [SWHL/VideoSubFinder](https://github.com/SWHL/VideoSubFinder) (auto-synced)
- **CLI fork (Linux/macOS)**: [eritpchy/videosubfinder-cli](https://github.com/eritpchy/videosubfinder-cli)

> Note: user ban đầu đề cập "YaoFANGUK repo" — YaoFANGUK có
> `video-subtitle-extractor` và `video-subtitle-remover` (Python),
> nhưng cả 2 dùng VideoSubFinder binary làm backend detect. Mình
> wrap thẳng VideoSubFinder để không phải kéo Python stack nặng của
> YaoFANGUK.

### Deliverables

1. **`src/audio/subtitle_detector.py`** — `VideoSubtitleDetector` wrapper:
   - Binary resolution theo thứ tự: arg `binary_path` → env `VIDEOSUBFINDER_BIN`
     → `models/videosubfinder/**/` → PATH.
   - `detect()` chạy binary với `-c -r -i ... -o ...` flags, parse
     `RGBImages/*.jpeg` filenames dạng `h_m_s_ms__h_m_s_ms_yb_yt_RGBImage.jpeg`.
   - Region aggregation dùng 10/90 percentile của y_top / y_bottom để loại outliers.
   - Fallback default bottom-20% khi `frame_count = 0`.
   - Return `SubtitleDetectionResult(region, subtitle_timings, frame_count, elapsed)`.

2. **`HardSubRemover.detect_subtitle_region()` refactor**:
   - Tách `_detect_region_heuristic()` (logic cũ giữ nguyên) khỏi entry point.
   - Entry point giờ prefer AI detector, tự fallback heuristic khi:
     - Binary chưa cài
     - `detect()` raise exception
     - Region trả về rỗng
   - Thêm `force_heuristic=True` flag để bench / test.
   - Region dict giờ có key `source` (`videosubfinder` / `heuristic` / `videosubfinder_fallback_defaults`).

3. **Install guide**: `scripts/install_videosubfinder.md`
   - Windows: tải zip từ SourceForge, extract vào `models/videosubfinder/`.
   - Linux/macOS: build từ `eritpchy/videosubfinder-cli`.
   - Env var override: `VIDEOSUBFINDER_BIN`.

4. **Unit tests** (21 tests):
   - `tests/unit/test_subtitle_detector.py` (16 tests)
     - Filename parser: 5 tests (RGB format, hours/min, multi-ext, garbage, wrong count)
     - Binary resolution: 5 tests (no binary, env override, models_dir, nested folder, explicit path)
     - Region aggregation: 3 tests (empty → default, tight cluster, outlier trim)
     - Detect dispatch: 3 tests (missing binary, missing video, parses mock output)
   - `tests/unit/test_hardsub_region_integration.py` (5 tests)
     - AI used when available, heuristic fallback, exception fallback,
       force_heuristic skip, empty-region fallback

5. **Accuracy benchmark**: `tests/integration/test_phase5_subtitle_detection.py`
   - Chạy cả heuristic + VSF trên `data/downloads/*.mp4` (lấy 3 file nhỏ nhất).
   - Print table so sánh region size + thời gian chạy.
   - Pass khi region nằm trong frame bounds (sanity-check only; accuracy
     thực sự cần ground-truth annotation, nằm ngoài scope task này).
   - Chạy: `./tasks.ps1 test-phase5`.

## Expected accuracy improvement (qualitative)

Từ [install guide](../../scripts/install_videosubfinder.md):

| Test case | Heuristic | VideoSubFinder |
|---|---|---|
| Bottom single-line, clean background | OK | OK + tight box |
| Multi-line dialog (2 lines) | Thường chỉ lấy dòng dưới | Full 2 lines |
| Shadow / gradient background | False positives | Clean |
| Fast-moving camera | Region quá rộng | Tight |
| No hardsub video | Region rỗng → default bottom | `frame_count=0` → default fallback |

## Files thêm

```
src/audio/subtitle_detector.py              # Wrapper + parser
tests/unit/test_subtitle_detector.py         # 16 tests
tests/unit/test_hardsub_region_integration.py  # 5 tests (routing)
tests/integration/test_phase5_subtitle_detection.py  # accuracy benchmark
scripts/install_videosubfinder.md            # install guide
```

## Files sửa

```
src/audio/hardsub_remover.py    # detect_subtitle_region → AI+fallback
tasks.ps1                       # + test-phase5 task
```

## Quick start

```powershell
# Cài binary (optional — sẽ fallback heuristic nếu bỏ qua)
# Xem scripts\install_videosubfinder.md

# Chạy test
./tasks.ps1 test           # 79 unit tests, ~5s
./tasks.ps1 test-phase5    # accuracy benchmark on existing downloads
```

## Programmatic use

```python
from src.audio.hardsub_remover import hardsub_remover

# Auto: prefer AI, fall back
region = hardsub_remover.detect_subtitle_region("video.mp4", video_id=123)
print(region["source"])   # "videosubfinder" or "heuristic"

# Force heuristic (for benchmarking)
region = hardsub_remover.detect_subtitle_region(
    "video.mp4", force_heuristic=True
)
```

Hoặc dùng detector trực tiếp nếu muốn timings:

```python
from src.audio.subtitle_detector import subtitle_detector

if subtitle_detector.is_available():
    result = subtitle_detector.detect("video.mp4", video_id=1)
    for t in result.subtitle_timings:
        print(f"{t.start_seconds:.2f}s - {t.end_seconds:.2f}s "
              f"y=[{t.y_top}:{t.y_bottom}]")
```

## Next tasks of Phase 5

Tasks còn lại trong Phase 5 (chưa làm trong turn này):
- (nếu có) OCR integration để extract text từ VSF output
- (nếu có) Subtitle sync với Whisper STT
- (nếu có) Gemini/LLM post-processing để fix OCR errors

Khi bắt đầu làm, dùng `result.subtitle_timings` + `result.output_dir/RGBImages/`
làm input cho OCR layer.


---

## Task 2 — Cross-check SRT với OCR (done)

**Problem**: Audio kém (nhạc nền to, nhiều giọng, noise mạnh) → Whisper
transcript rất sai. Video thường có hardsub đúng → OCR hardsub là ground-truth.

**Design**:
1. Whisper emit sidecar `original_meta.json` chứa `avg_logprob` per segment.
2. VideoSubFinder extract `RGBImages/*.jpeg` với timing trong filename (Task 1).
3. OCR adapter (RapidOCR/Paddle/EasyOCR/Tesseract, auto-picked) run trên mỗi
   image → `OCRResult(text, confidence)`.
4. Match OCR ↔ Whisper segment bằng time-overlap (IoU, threshold 0.3s).
5. Override Whisper text bằng OCR khi:
   - Whisper `avg_logprob < -0.7` (tunable), AND
   - OCR `confidence >= 0.6`, AND
   - OCR text hợp lệ (không rỗng, không toàn symbol), AND
   - OCR length ≥ 30% Whisper length (OCR không quá ngắn).
6. Xuất SRT mới + sidecar `crosschecked.json` ghi `source` per segment
   (`whisper` / `ocr` / `whisper_unchecked`).

**Files mới**:

```
src/audio/ocr.py                            # OCR adapter (Rapid/Paddle/Easy/Tesseract/Null)
src/audio/subtitle_cross_check.py           # SubtitleCrossChecker + config + data classes
tests/unit/test_ocr.py                       # 10 tests
tests/unit/test_subtitle_cross_check.py      # 20 tests
tests/integration/test_phase5_cross_check.py # E2E with fake OCR
```

**Files sửa**:

```
src/audio/stt.py              # emit original_meta.json (avg_logprob, no_speech_prob)
tasks.ps1                     # + test-phase5-ocr
```

### OCR priority order

| Engine | Install | Pros | Cons |
|---|---|---|---|
| RapidOCR (default) | `pip install rapidocr-onnxruntime` ~100 MB | CPU fast, ONNX, multi-lang | Chất lượng TQ/Jp thua Paddle |
| PaddleOCR | `pip install paddleocr paddle` ~4 GB | Best quality TQ/Jp/Ko | Heavy, conflict với torch |
| EasyOCR | `pip install easyocr` ~600 MB | Đơn giản | PyTorch-based, chậm CPU |
| Tesseract | `apt/choco install tesseract` | Rất nhẹ | Quality kém cho Việt/CJK |
| Null | Luôn có | Cho CI / tests | Không OCR thật |

Pick engine qua `get_ocr_adapter(prefer="rapidocr")` hoặc để auto-pick.

### Thresholds mặc định (`CrossCheckConfig`)

| Field | Default | Giải thích |
|---|---|---|
| `whisper_logprob_threshold` | `-0.7` | avg_logprob < threshold = "kém tin cậy" |
| `ocr_confidence_threshold` | `0.60` | OCR conf tối thiểu để override |
| `min_time_overlap_seconds` | `0.3` | IoU tối thiểu để match |
| `min_ocr_length_ratio` | `0.3` | OCR length ≥ 30% Whisper length |
| `replace_multiple_on_overlap` | `False` | Chưa split 1 OCR thành nhiều Whisper |

### API

```python
from src.audio.subtitle_cross_check import get_cross_checker

checker = get_cross_checker()      # auto-pick OCR
result = checker.run(
    whisper_srt="data/processed/123/original.srt",
    whisper_meta_json="data/processed/123/original_meta.json",
    vsf_output_dir="data/processed/123/videosubfinder_out",
    output_srt="data/processed/123/crosschecked.srt",
    language="vi",
)
print(result.stats)
# → {'total': 50, 'by_source': {'whisper': 47, 'ocr': 3}, 'ocr_overrides': 3, ...}
```

Sidecar `crosschecked.crosscheck.json` chứa:
```json
{
  "segments": [
    {
      "index": 7,
      "source": "ocr",
      "whisper_confidence": -1.12,
      "ocr_confidence": 0.93,
      "whisper_text": "hem nay tjung ta",
      "ocr_text": "Hôm nay chúng ta",
      "text": "Hôm nay chúng ta",
      "start": 12.5,
      "end": 15.0
    }
  ]
}
```

### STT changes

`SpeechToText.transcribe()` giờ cũng:
- Capture `avg_logprob` + `no_speech_prob` per segment
- Khi Levenshtein dedup merge 2 segment → giữ `min(avg_logprob)` (pessimistic)
- Xuất `original_meta.json` cạnh `original.srt`
- Return dict có thêm `"meta_path"` key

### Test coverage

- 30 unit tests bao phủ:
  - Time overlap primitive (4)
  - Valid-OCR filter (3)
  - Best-match algorithm (2)
  - Decision logic với 9 scenarios khác nhau (high/low conf, length ratio, boundary, etc.)
  - File I/O end-to-end (3)
  - OCR adapter factory + fallback (10)
  - Whisper/OCR loaders (2)

- 1 integration test: `./tasks.ps1 test-phase5-ocr`

### Next (Task 3+)

Nếu muốn tiến xa hơn Phase 5:
- Subtitle sync fine-tuning với word-level Whisper timestamps
- Gemini post-processing SRT (correct OCR mistakes)
- Cross-language: OCR tiếng Trung → dịch sang Việt thay vì chạy Whisper ASR

Khi bắt đầu làm, dùng `result.segments` + `result.stats["ocr_overrides"]` làm
feedback signal — nếu overrides quá nhiều có thể audio/OCR có vấn đề.


---

## Task 3 — typoMap.json Integration (done)

**Problem**: Whisper và OCR đều hay sinh lỗi lặp (`"l'm"` thay vì `"I'm"`,
`"Iife"` thay vì `"life"`, slang không chuẩn như `"gonna"`). Áp dụng bảng
sửa trước khi gửi đi dịch → tiết kiệm token, cải thiện accuracy.

**Design**: 4-layer pipeline trong `src/translation/typo_fixer.py`:

| Layer | Source | Scope | Example |
|---|---|---|---|
| 1. Exact | top-level key-value (old format) | Word-boundary literal replace, case-insensitive | `"l'm" → "I'm"` |
| 2. Regex | `"patterns": {}` | `re.sub` với IGNORECASE | `"\\bWha+t\\b" → "What"` |
| 3. Fuzzy | `"fuzzy": {words: [...]}` | Levenshtein distance ≤ `max_distance` trên token ≥ `min_length` | `"Vietnaam" → "Vietnam"` |
| 4. Phonetic | `"phonetic": {}` | Word-boundary literal, applied LAST | `"gonna" → "going to"` |

Key đặc biệt (`patterns`, `phonetic`, `fuzzy`) reserved. Key bình thường
tự phân loại:
- Không có regex metachars → exact layer
- Có regex metachars → regex layer (auto-detected)

**Levenshtein backend**: tự chọn rapidfuzz (C, nhanh nhất) → python-Levenshtein
→ pure-Python stdlib fallback. Pipeline không break nếu thiếu dep.

### Format file

Backward-compatible với `typoMap.json` cũ:

```json
{
  "l'm": "I'm",
  "Iife": "life",
  "威筋": "威胁",
  "性感荷官在线发牌": "",

  "patterns": {
    "\\bWha+t\\b": "What",
    "\\bHmm+\\b": "Hmm"
  },

  "phonetic": {
    "gonna": "going to",
    "wanna": "want to",
    "gotta": "got to",
    "lemme": "let me",
    "gimme": "give me",
    "kinda": "kind of",
    "sorta": "sort of"
  },

  "fuzzy": {
    "max_distance": 2,
    "min_length": 6,
    "words": ["Vietnam", "Vietnamese", "technology", "subscribe",
              "YouTube", "Facebook", "TikTok", "Instagram"]
  }
}
```

### Integration với SRTTranslator

`translate_srt()` giờ dùng `self._typo_fixer.fix()` thay cho inline regex
cũ. Aggregated stats được log:

```
[typo] Applied 4 fixes: {'exact': 2, 'regex': 1, 'phonetic': 1, 'fuzzy': 0, 'total': 4}
```

Return dict có thêm field:

```python
{
  "video_id": 123,
  "srt_path": "...",
  "target_lang": "vi",
  "total_subtitles": 50,
  "typo_fixes": {"exact": 2, "regex": 1, "phonetic": 1, "fuzzy": 0, "total": 4},
}
```

### Files

```
# New
src/translation/typo_fixer.py                   # TypoFixer class
tests/unit/test_typo_fixer.py                    # 35 tests
tests/integration/test_phase5_typo_fix.py        # E2E with translator stub

# Modified
config/typoMap.json                              # extended with patterns/phonetic/fuzzy
src/translation/srt_translator.py                # delegate to TypoFixer
src/audio/stt.py                                 # rapidfuzz/difflib fallback for dedup
requirements.txt                                 # + rapidfuzz==3.10.1
tasks.ps1 + README.md + docs/phases/PHASE5.md
```

### Test coverage (35 unit tests)

- 4 Levenshtein pure-python fallback tests
- 5 Loading/reload tests (missing file, bad JSON, non-object, stats summary, hot reload)
- 6 Exact layer tests (word-boundary, case, CJK, empty replace, apostrophe)
- 4 Regex layer tests (patterns section, invalid regex, auto-detect, case)
- 4 Phonetic layer tests (common contractions, boundary, order, case)
- 7 Fuzzy layer tests (close typo, short tokens, distance too large, exact skip, capitalization, empty words, punctuation)
- 3 Batch + edge cases (empty input, batch stats aggregate, stats arithmetic)
- 1 Combined all-layers-together test
- 1 Smoke test against shipped `config/typoMap.json`

### Programmatic API

```python
from src.translation.typo_fixer import typo_fixer

# Simple
clean = typo_fixer.fix_text("l'm gonna visit Vietnaam")
# → "I'm going to visit Vietnam"

# With stats
clean, stats = typo_fixer.fix("l'm gonna visit Vietnaam")
print(stats.to_dict())  # {'exact': 1, 'regex': 0, 'phonetic': 1, 'fuzzy': 1, 'total': 3}

# Batch
texts = ["l'm here", "gonna go", "clean text"]
fixed_list, agg_stats = typo_fixer.fix_batch(texts)

# After editing typoMap.json:
typo_fixer.reload()

# Introspection
print(typo_fixer.stats_summary)
# {'exact_rules': 6, 'regex_rules': 2, 'phonetic_rules': 7, 'fuzzy_words': 8, ...}
```

### Bonus fix

Vì `src/audio/stt.py` đang `import Levenshtein` (không còn trong
requirements), mình thay bằng helper `_similarity_ratio()` với fallback
chain: rapidfuzz → python-Levenshtein → stdlib `difflib`. Pipeline không
break nếu dep tùy chọn thiếu.


---

## Task 4 — Levenshtein Deduplication (done)

**Problem**: Whisper hay sinh segment lặp lại 1 câu (hallucination khi audio
ồn hoặc silent). LLM translate lại có thể nhân bản lặp. Cả 2 đều xuất
hiện trong SRT cuối → TTS đọc đi đọc lại → user thấy giả tạo.

**Design**: `SRTDeduplicator` class trong `src/translation/deduplicator.py`:

- **Similarity**: Levenshtein-based, backend auto-pick
  `rapidfuzz` → `python-Levenshtein` → stdlib `difflib`.
- **Window-based scan**: adjacent (window=1, mặc định) hoặc lookback N
  segment để bắt lặp xen kẽ.
- **Timing guards**: `max_gap_seconds` (3s) chặn merge 2 câu cách xa;
  `max_merged_duration_seconds` (30s) chặn tạo subtitle không đọc kịp.
- **Content strategies**: `longest` (mặc định), `first`, `last`,
  `concat_unique` — chọn cách giữ text khi cluster ≥ 2 segment.
- **Preserve timing**: start = earliest của cluster, end = latest →
  segment merged trùm toàn bộ thời gian gốc.
- **3 I/O forms**: `deduplicate_file()` (SRT file), `deduplicate_subtitles()`
  (`list[srt.Subtitle]`), `deduplicate_dicts()` (list of dicts — dùng cho
  Whisper output với extra fields như `avg_logprob`).

### Integration points

1. **Whisper STT** (`src/audio/stt.py`):
   - Thay inline adjacent-only dedup bằng `SRTDeduplicator(0.85, window=1)`.
   - Thêm `_aggregate_confidence_over_clusters()` để ghi MIN `avg_logprob`
     + MAX `no_speech_prob` của cả cluster (pessimistic) → cross-checker
     thấy đúng confidence.
2. **Translator** (`src/translation/srt_translator.py`):
   - Post-translation dedup với threshold 0.9 (LLM ít nhiễu hơn STT).
   - Return dict có key `"dedup"` với full stats.

### Files

```
# New
src/translation/deduplicator.py             # SRTDeduplicator class
tests/unit/test_deduplicator.py              # 34 tests
tests/integration/test_phase5_dedup.py       # E2E with translator stub

# Modified
src/audio/stt.py                              # use SRTDeduplicator + cluster confidence
src/translation/srt_translator.py             # post-translation dedup + "dedup" in result
requirements.txt                              # + python-Levenshtein==0.27.3
tasks.ps1 + README.md + docs/phases/PHASE5.md
```

### API

```python
from src.translation.deduplicator import SRTDeduplicator

# Simple file → file (overwrite if output_path omitted)
d = SRTDeduplicator(similarity_threshold=0.9)
stats = d.deduplicate_file("in.srt", "out.srt")
# → DedupStats(input_count=50, output_count=42, segments_removed=8, ...)

# From list[srt.Subtitle]
out_subs, stats = d.deduplicate_subtitles(subs)

# From dict list (preserves extra fields like avg_logprob)
out_dicts, stats = d.deduplicate_dicts([
    {"start": 0, "end": 2, "text": "hi", "avg_logprob": -0.3},
    ...
])
```

### Config knobs

| Field | Default | Effect |
|---|---|---|
| `similarity_threshold` | `0.90` | 90% Levenshtein similarity → merge |
| `max_gap_seconds` | `3.0` | Segment cách xa hơn → không merge |
| `max_merged_duration_seconds` | `30.0` | Cluster kết quả không quá 30s |
| `window_size` | `1` | 1 = chỉ adjacent; ≥2 = lookback |
| `content_strategy` | `"longest"` | `"first"` / `"last"` / `"concat_unique"` |
| `case_sensitive` | `False` | Compare lower-cased |

### Test coverage (34 unit tests)

- 3 similarity backend tests
- 2 constructor validation tests
- 5 adjacent dedup tests (exact, similar, below threshold, case)
- 5 content strategy tests (longest, first, last, concat_unique × 2)
- 4 timing tests (span, max_gap, max_merged_duration, reindexing)
- 3 window tests (window=1, window=3 alternating, gap limit)
- 3 dict interface tests (preserves extras, first-wins-meta, empty)
- 3 file I/O tests (new file, missing, in-place overwrite)
- 2 stats tests (shape, zero-input safe)
- 4 edge cases (empty text, whitespace, single seg, triple merge)

### Quick start

```powershell
./tasks.ps1 test                 # 181 unit tests (~5s)
./tasks.ps1 test-phase5-dedup    # E2E translator + dedup
```

### Sample log

```
Transcribing audio: vocal.wav
Detected language: vi (probability: 0.98)
Levenshtein dedup: 120 -> 87 segments (33 merged)
[typo] Applied 5 fixes: {'exact': 3, 'regex': 0, 'phonetic': 2, 'fuzzy': 0, 'total': 5}
[dedup] Post-translation: 87 -> 82 (5 merged)
Translation complete: translated_vi.srt
```

### Phase 5 roll-up

| Task | Status | Unit tests | Integration test |
|---|---|---|---|
| 1. VideoSubFinder Integration | ✅ | 21 | `test-phase5` |
| 2. Cross-check SRT với OCR | ✅ | 30 | `test-phase5-ocr` |
| 3. typoMap.json Integration | ✅ | 35 | `test-phase5-typo` |
| 4. Levenshtein Deduplication | ✅ | 34 | `test-phase5-dedup` |

**Total Phase 5**: 120 unit tests, 4 integration tests, all green.


---

## Task 5 — Pipeline Integration (done)

**Goal**: Wire Tasks 1–4 vào 3 chỗ chính (translator chain, STT OCR fallback,
hardsub AI detection) để mọi tính năng Phase 5 hoạt động chung trong
`run_full_pipeline()`.

### 5.1 Translator: explicit preprocessing chain

`src/translation/srt_translator.py::translate_srt()` giờ có 4 stage được
đánh dấu rõ ràng:

```
┌────────────────────────────────────────────────────────────┐
│  STAGE 1: Pre-translation deduplication                    │
│   SRTDeduplicator(threshold=0.90, window=1, longest)       │
│   → drops Whisper hallucinations BEFORE spending tokens    │
└────────────────────────────────────────────────────────────┘
                         ↓
┌────────────────────────────────────────────────────────────┐
│  STAGE 2: Typo fixing + garbage filter                     │
│   TypoFixer.fix() (exact/regex/fuzzy/phonetic)             │
│   + skip ≤2 chars, symbols-only, music (♪/♫)               │
└────────────────────────────────────────────────────────────┘
                         ↓
┌────────────────────────────────────────────────────────────┐
│  STAGE 3: LLM translation (9Router → Gemini fallback)      │
│   Batches of 20, retries 3x                                │
└────────────────────────────────────────────────────────────┘
                         ↓
┌────────────────────────────────────────────────────────────┐
│  STAGE 4: Post-translation deduplication                   │
│   Catches LLM-produced near-duplicates                     │
└────────────────────────────────────────────────────────────┘
```

Return dict mới có field `pipeline_stages` với stats per stage:

```json
{
  "video_id": 12345,
  "srt_path": "…/translated_vi.srt",
  "total_subtitles": 42,
  "pipeline_stages": {
    "pre_dedup": {"input_count": 50, "output_count": 48, "segments_removed": 2, …},
    "typo_fixes": {"exact": 3, "regex": 1, "phonetic": 2, "fuzzy": 0, "total": 6},
    "skipped": 1,
    "llm_batches": 3,
    "post_dedup": {"input_count": 47, "output_count": 42, "segments_removed": 5, …}
  },
  "typo_fixes": {…},    // backward-compat with Task 3 consumers
  "dedup": {…}          // backward-compat with Task 4 consumers
}
```

Backward-compat: old top-level keys `typo_fixes` và `dedup` vẫn tồn tại.

### 5.2 STT: OCR fallback hook

`src/audio/stt.py::transcribe()` thêm 3 param (default safe):

```python
def transcribe(
    audio_path, video_id, language=None,
    video_path: str | None = None,           # NEW
    enable_ocr_fallback: bool = True,         # NEW
    low_confidence_threshold: float = -0.7,   # NEW
) -> dict
```

Khi `video_path` được truyền vào và `VideoSubFinder` binary có sẵn:
1. Chạy VSF trên video → RGBImages với timings.
2. Pick OCR engine qua `get_ocr_adapter(allow_null=True)`.
3. Chạy `SubtitleCrossChecker.run()` với Whisper SRT + meta JSON.
4. Nếu có override → copy crosschecked SRT đè lên primary `original.srt`.
5. Return dict có thêm field `ocr_fallback` với stats.

**Safe no-op** khi:
- VSF binary chưa cài → `VideoSubtitleDetector.is_available() == False`
- OCR engine nào cũng chưa cài → `get_ocr_adapter` trả Null adapter → skip
- VSF chạy nhưng không detect frame nào → skip
- Bất kỳ exception nào trong chain → log warning, skip (không fail pipeline)

Ví dụ return khi có override:

```json
{
  "srt_path": "…/original.srt",
  "meta_path": "…/original_meta.json",
  "language": "en",
  "segments_count": 50,
  "ocr_fallback": {
    "detector": "videosubfinder",
    "ocr_engine": "rapidocr",
    "frames_detected": 47,
    "total": 50,
    "ocr_overrides": 4,
    "whisper_kept": 46,
    "crosschecked_srt": "…/original_crosschecked.srt",
    …
  }
}
```

### 5.3 Hardsub Remover: VideoSubFinder detection

Đã làm trong Task 1, verify lại ở đây. `HardSubRemover.detect_subtitle_region()`
prefer VSF, fallback heuristic tự động. Region dict có field `source`
(`"videosubfinder"` / `"heuristic"` / `"videosubfinder_fallback_defaults"`)
để caller quan sát.

### 5.4 Pipeline.py update

`src/pipeline.py::run_full_pipeline()`:
- **Step 3 (transcribe)** nhận thêm `video_path=video_path` + log OCR override count.
- **Step 4 (hardsub)** log rõ detector đã dùng (`source` từ region).
- **Step 5 (translate)** log per-stage stats (pre-dedup / typo fixes / post-dedup).

### Files sửa

```
src/translation/srt_translator.py     # explicit 4-stage chain + pipeline_stages return
src/audio/stt.py                      # + video_path / enable_ocr_fallback + _apply_ocr_fallback()
src/pipeline.py                       # wire video_path into transcribe, log stages
tasks.ps1 + README.md
```

### Files mới

```
tests/integration/test_phase5_pipeline.py   # Task 5 E2E (3 sections)
```

### Test coverage

E2E test (`./tasks.ps1 test-phase5-all`) verify cả 3 integration point:

1. **Translator chain**: 6-segment input với 1 typo, 1 pre-dedup dup, 1 LLM-dedup case
   - Pre-dedup xoá dup → LLM không thấy input trùng
   - Typo fix áp dụng TRƯỚC LLM (verify input đã sạch)
   - Post-dedup xoá LLM-output trùng
   - Return dict có `pipeline_stages` với stats

2. **STT OCR fallback**:
   - `transcribe()` signature có đủ 3 param mới
   - `_apply_ocr_fallback()` trả None gracefully khi VSF binary thiếu

3. **Hardsub VSF routing**:
   - `_get_ai_detector()` trả `VideoSubtitleDetector` instance
   - `detect_subtitle_region()` nhận `force_heuristic` + `video_id` kwargs
   - Heuristic path vẫn work + stamp `source="heuristic"`

### Quick start

```powershell
./tasks.ps1 test-phase5-all   # Task 5 integration E2E
./tasks.ps1 test              # 181 unit tests vẫn pass
```

### Sample full-pipeline log

```
[Pipeline] Step 3: Transcribing with Whisper + OCR fallback
Levenshtein dedup: 120 -> 87 segments (33 merged)
[stt/ocr] Running VideoSubFinder...
[vsf] Detected 45 text frames in 3.2s
[stt/ocr] Applied 6 OCR overrides (out of 87 segments). Primary SRT updated.
[Pipeline] Transcribed: 87 segments, lang=en, OCR overrides=6

[Pipeline] Step 4: Removing hard subtitles (VideoSubFinder + blur fill)
[vsf] Detected 45 text frames in 3.1s
[hardsub] VideoSubFinder region: y=[920:1020], x=[96:1824] (frames=45)
[Pipeline] Hardsub region detector=videosubfinder y=[920:1020]

[Pipeline] Step 5: Translating en to vi (dedup -> typo-fix -> LLM -> dedup)
[dedup/pre] 87 -> 82 (5 merged)
[typo] Applied 4 fixes: {'exact': 3, 'regex': 0, 'phonetic': 1, 'fuzzy': 0, 'total': 4}
Translating batch 1/5
…
[dedup/post] 82 -> 79 (3 merged)
[Pipeline] Translate stages: pre-dedup removed=5, typo fixes=4, post-dedup removed=3
```

### Phase 5 final roll-up (updated)

| Task | Status | Unit tests | Integration |
|---|---|---|---|
| 1. VideoSubFinder Integration | ✅ | 21 | `test-phase5` |
| 2. Cross-check SRT với OCR | ✅ | 30 | `test-phase5-ocr` |
| 3. typoMap.json Integration | ✅ | 35 | `test-phase5-typo` |
| 4. Levenshtein Deduplication | ✅ | 34 | `test-phase5-dedup` |
| 5. Pipeline Integration | ✅ | (reuse 120) | `test-phase5-all` |

**Phase 5 total**: 120 unit tests + 5 integration tests, all green.
Grand total: **181 unit tests + 5 Phase-5 integration + 1 Phase-4 integration = all green**.
