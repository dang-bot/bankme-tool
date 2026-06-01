# examples/

Scratch / demo scripts được giữ từ giai đoạn prototype.

**Không phải production code, không phải test suite.** Có thể stale.

Dùng để:
- Xem nhanh pattern gọi VoiceCloner/downloader/renderer mà không phải đọc toàn bộ pipeline.
- Reference khi cần reproduce bug trên video cũ.

## File | Mục đích (stale)

| File | Chức năng (lúc còn hoạt động) |
|------|------------------------------|
| `final_both.py` | Render video `12360` với 2 giọng nam/nữ |
| `final_pipeline.py` | End-to-end pipeline cho video `12360` |
| `process_new_video.py` | Download + process video mới từ TikTok |
| `render_both.py` | Render lại mixed_audio đã có sẵn |
| `simple_render.py` | Render không cần OpenCV |
| `speaker_demo.py` | Demo speaker diarization (có syntax bug nhỏ) |
| `speaker_demo_working.py` | Bản sửa của `speaker_demo.py` |

**Trước khi chạy**:
1. Đảm bảo file input (`data/processed/<id>/*.wav`) còn tồn tại.
2. Chạy từ project root: `python examples/<file>.py`.
3. Nếu thấy lỗi `voice_cloner = VoiceCloner()` -> mở file sửa `import sys"` thành `import sys`.

Muốn convert 1 example thành integration test chuẩn? → move vào `tests/integration/` + rename thành `test_<scenario>.py`, bỏ print, dùng assert.
