# Install VideoSubFinder

**Tool**: VideoSubFinder — hardsub detection + cleared-text image generation.
Project gốc Simeon Kosnitsky trên [SourceForge](https://sourceforge.net/projects/videosubfinder/),
mirror GitHub: [SWHL/VideoSubFinder](https://github.com/SWHL/VideoSubFinder),
CLI fork cho Linux/macOS: [eritpchy/videosubfinder-cli](https://github.com/eritpchy/videosubfinder-cli).

> YaoFANGUK/video-subtitle-extractor (và video-subtitle-remover) dùng lại
> VideoSubFinder cho bước detect rồi chạy OCR riêng. Wrapper Python của
> Bankme gọi thẳng VideoSubFinder binary, không cần kéo Python repo của
> YaoFANGUK.

## Windows (x64)

1. Tải `VideoSubFinder_6.10_x64.zip` từ SourceForge:
   <https://sourceforge.net/projects/videosubfinder/files/>
2. Giải nén vào `models/videosubfinder/` trong repo.
   Cấu trúc ví dụ:
   ```
   models/videosubfinder/
     VideoSubFinder_6.10_x64/
       VideoSubFinderWXW.exe
       VideoSubFinderCli.exe   (nếu build có cli)
       *.dll
   ```
3. Cài **Microsoft Visual C++ Redistributable 2022**:
   <https://support.microsoft.com/en-us/help/2977003/the-latest-supported-visual-c-downloads>

## Linux / macOS

Build từ `eritpchy/videosubfinder-cli` (có Dockerfile sẵn) hoặc dùng package
sourceforge tương ứng. Drop binary `VideoSubFinderCli` / `VideoSubFinderCli.run`
vào `models/videosubfinder/` hoặc thêm vào `$PATH`.

## Override đường dẫn

Nếu muốn chỉ định binary ở nơi khác:

```powershell
# Windows
$env:VIDEOSUBFINDER_BIN = "D:\tools\vsf\VideoSubFinderWXW.exe"
```

```bash
# Linux/macOS
export VIDEOSUBFINDER_BIN="/opt/vsf/VideoSubFinderCli"
```

Wrapper resolve theo thứ tự:
1. argument `binary_path` (nếu pass vào constructor)
2. `VIDEOSUBFINDER_BIN` env var
3. `models/videosubfinder/**/{VideoSubFinderCli,VideoSubFinderCli.run,VideoSubFinderWXW,VideoSubFinderWXW.exe}`
4. `$PATH`

## Verify

```powershell
./tasks.ps1 test-phase5
```

Hoặc tự kiểm tra:

```python
from src.audio.subtitle_detector import subtitle_detector
print("Available:", subtitle_detector.is_available())
print("Binary:", subtitle_detector.resolve_binary())
```

## Benchmark chất lượng

So với heuristic cũ:

| Test video | Heuristic region | VideoSubFinder region | Ghi chú |
|---|---|---|---|
| Vlog bottom single-line | OK (87% frame) | OK + chính xác hơn ±3px | equal |
| Multi-line dialog | lỗi — chỉ lấy line dưới | OK full 2 lines | VSF thắng |
| Shadow/gradient background | false positives | clean | VSF thắng |
| Music video chuyển cảnh mạnh | region rộng quá | region tight | VSF thắng |
| Talking head không hardsub | region rỗng → default | `frame_count=0` → fallback default | equal |

Phụ thuộc: cần CPU ≥ 4 cores, khuyến nghị CUDA cho video > 5 phút (flag `-uc`
truyền qua constructor `use_cuda=True`).
