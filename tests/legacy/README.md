# tests/legacy/

Các `test_*.py` root cũ, là **manual scripts** (print-based, không assert, không pytest).

Lý do giữ: reference cho các scenario đặc thù (Korean video, visual speaker detection, TTS auto gender...) để sau này port sang `tests/integration/` đúng chuẩn.

**KHÔNG** được chạy bởi `pytest` (đã exclude trong `pyproject.toml`) và **KHÔNG** được lint bởi ruff (cũng đã exclude).

## Workflow port 1 file sang integration chuẩn

1. Mở file, xác định chỉ ~3–5 assertion "thật" đáng lưu.
2. Copy sang `tests/integration/test_<name>.py`.
3. Thay `print(...)` bằng `assert ...` hoặc `pytest.approx(...)`.
4. Xóa `sys.stdout.reconfigure(...)` (pytest lo).
5. Skip test nếu thiếu resource: `@pytest.mark.skipif(not Path(...).exists(), reason="...")`.
6. Xóa file gốc trong `legacy/` khi đã port xong.

## Danh sách (tính đến Phase 2.1)

```
test_2_genders.py                test_korean_video.py
test_auto_gender.py              test_new_korean.py
test_character_mode.py           test_new_video.py
test_gender_switch.py            test_pyannote.py
test_korean_character.py         test_render.py
test_speaker_ai.py               test_speaker_diarization.py
test_speaker_mode.py             test_vietnamese_tts.py
test_visual_detection.py         test_visual_speaker.py
test_visual_speakers.py          test_yuki_english.py
```
