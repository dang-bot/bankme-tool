"""Unit tests for src/audio/subtitle_cross_check.py.

No real OCR engine needed — inject a fake OCRAdapter returning canned results.
"""
from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path
from typing import Optional

import pytest
import srt

from src.audio.ocr import NullOCRAdapter, OCRAdapter, OCRResult
from src.audio.subtitle_cross_check import (
    CrossCheckConfig,
    OCRSegment,
    SubtitleCrossChecker,
    WhisperSegment,
    _find_best_ocr_match,
    _is_valid_ocr_text,
    _time_overlap,
    load_ocr_segments_from_vsf,
    load_whisper_segments,
)


# ─── Helpers: fake adapter ───────────────────────────────────────────────────

class _FakeOCRAdapter(OCRAdapter):
    """Returns pre-canned results keyed by image filename."""

    name = "fake"

    def __init__(self, canned: dict[str, OCRResult]):
        self._canned = canned

    def is_available(self) -> bool:
        return True

    def _recognize(self, image_path: Path, lang: str = "vi") -> OCRResult:
        return self._canned.get(
            image_path.name, OCRResult(text="", confidence=0.0, engine=self.name)
        )


# ─── Time overlap primitive ──────────────────────────────────────────────────

class TestTimeOverlap:
    def test_full_overlap(self):
        assert _time_overlap(0, 10, 2, 8) == 6

    def test_no_overlap_returns_zero(self):
        assert _time_overlap(0, 5, 6, 10) == 0.0

    def test_partial_overlap(self):
        assert _time_overlap(0, 5, 3, 7) == 2

    def test_touching_returns_zero(self):
        assert _time_overlap(0, 5, 5, 10) == 0


# ─── Valid OCR text filter ───────────────────────────────────────────────────

class TestValidOCR:
    def test_too_short_rejected(self):
        assert not _is_valid_ocr_text("")
        assert not _is_valid_ocr_text("a")

    def test_only_symbols_rejected(self):
        assert not _is_valid_ocr_text("...")
        assert not _is_valid_ocr_text("!!!!")
        assert not _is_valid_ocr_text("... !@#")

    def test_alpha_text_accepted(self):
        assert _is_valid_ocr_text("hello")
        assert _is_valid_ocr_text("Xin chào")
        assert _is_valid_ocr_text("你好")


# ─── Match function ──────────────────────────────────────────────────────────

class TestFindBestMatch:
    def test_picks_highest_overlap(self):
        ws = WhisperSegment(1, 10.0, 15.0, "a", confidence=0.0)
        ocr_list = [
            OCRSegment(8.0, 11.0, "x", 0.9),   # 1s overlap
            OCRSegment(10.5, 14.5, "y", 0.9),  # 4s overlap ← best
            OCRSegment(20.0, 25.0, "z", 0.9),  # no overlap
        ]
        best = _find_best_ocr_match(ws, ocr_list, min_overlap_s=0.5)
        assert best is not None
        assert best.text == "y"

    def test_returns_none_when_no_overlap_meets_threshold(self):
        ws = WhisperSegment(1, 10.0, 15.0, "a", confidence=0.0)
        ocr_list = [OCRSegment(14.9, 15.2, "tiny", 0.9)]   # 0.1s overlap
        assert _find_best_ocr_match(ws, ocr_list, min_overlap_s=0.3) is None


# ─── Core decision logic via merge ───────────────────────────────────────────

class TestMergeDecision:
    def setup_method(self):
        self.checker = SubtitleCrossChecker(
            ocr_adapter=NullOCRAdapter(),
            config=CrossCheckConfig(),
        )

    def _run(self, ws_list, ocr_list):
        return self.checker.merge(ws_list, ocr_list)

    def test_high_confidence_whisper_kept_even_with_ocr_match(self):
        ws = [WhisperSegment(1, 0.0, 3.0, "Xin chao ca nha", confidence=-0.2)]
        ocr = [OCRSegment(0.0, 3.0, "Xin chào các nhà", confidence=0.9)]
        out = self._run(ws, ocr)
        assert out[0].source == "whisper"
        assert out[0].text == "Xin chao ca nha"

    def test_low_confidence_whisper_replaced_by_confident_ocr(self):
        ws = [WhisperSegment(1, 0.0, 3.0, "xen tjao cac nha", confidence=-1.1)]
        ocr = [OCRSegment(0.0, 3.0, "Xin chào các nhà", confidence=0.9)]
        out = self._run(ws, ocr)
        assert out[0].source == "ocr"
        assert out[0].text == "Xin chào các nhà"
        assert out[0].whisper_text == "xen tjao cac nha"

    def test_low_whisper_but_ocr_confidence_below_threshold_keeps_whisper(self):
        ws = [WhisperSegment(1, 0.0, 3.0, "xen tjao", confidence=-1.1)]
        ocr = [OCRSegment(0.0, 3.0, "Xin chào", confidence=0.3)]
        out = self._run(ws, ocr)
        assert out[0].source == "whisper"
        assert out[0].text == "xen tjao"

    def test_no_ocr_match_falls_through(self):
        ws = [WhisperSegment(1, 0.0, 3.0, "xen tjao", confidence=-1.1)]
        ocr = []  # no OCR at all
        out = self._run(ws, ocr)
        assert out[0].source == "whisper"
        assert out[0].text == "xen tjao"

    def test_ocr_match_without_overlap_ignored(self):
        ws = [WhisperSegment(1, 0.0, 3.0, "xen tjao", confidence=-1.1)]
        ocr = [OCRSegment(10.0, 13.0, "Xin chào", confidence=0.9)]
        out = self._run(ws, ocr)
        assert out[0].source == "whisper"

    def test_ocr_too_short_relative_to_whisper_ignored(self):
        ws = [WhisperSegment(
            1, 0.0, 5.0,
            "Đây là một câu rất dài nói về công nghệ trí tuệ nhân tạo.",
            confidence=-1.2,
        )]
        ocr = [OCRSegment(0.0, 5.0, "AI", confidence=0.95)]
        out = self._run(ws, ocr)
        # OCR text is way shorter than Whisper → keep Whisper
        assert out[0].source == "whisper"

    def test_symbols_only_ocr_rejected(self):
        ws = [WhisperSegment(1, 0.0, 3.0, "something", confidence=-1.0)]
        ocr = [OCRSegment(0.0, 3.0, "...!!!", confidence=0.99)]
        out = self._run(ws, ocr)
        assert out[0].source == "whisper"

    def test_threshold_at_boundary(self):
        """Exactly at threshold = not low confidence (strict <)."""
        cfg = CrossCheckConfig(whisper_logprob_threshold=-0.7)
        checker = SubtitleCrossChecker(
            ocr_adapter=NullOCRAdapter(), config=cfg,
        )
        ws = [WhisperSegment(1, 0.0, 3.0, "a", confidence=-0.7)]  # not below
        ocr = [OCRSegment(0.0, 3.0, "abcdef", confidence=0.9)]
        out = checker.merge(ws, ocr)
        assert out[0].source == "whisper"

    def test_mixed_segments(self):
        """2 low-conf + 1 high-conf, only low-conf ones replaced."""
        ws = [
            WhisperSegment(1, 0.0, 2.0, "xen tjao", confidence=-1.1),     # low
            WhisperSegment(2, 2.5, 5.0, "hom nay chung ta", confidence=-0.3),  # high
            WhisperSegment(3, 5.5, 8.0, "cam on ban", confidence=-1.0),   # low
        ]
        ocr = [
            OCRSegment(0.0, 2.0, "Xin chào các bạn", confidence=0.9),
            OCRSegment(2.5, 5.0, "Hôm nay chúng ta", confidence=0.9),
            OCRSegment(5.5, 8.0, "Cảm ơn các bạn", confidence=0.9),
        ]
        out = self.checker.merge(ws, ocr)
        assert [s.source for s in out] == ["ocr", "whisper", "ocr"]
        assert out[0].text == "Xin chào các bạn"
        assert out[1].text == "hom nay chung ta"  # high-conf kept
        assert out[2].text == "Cảm ơn các bạn"


# ─── End-to-end with file I/O ────────────────────────────────────────────────

class TestRunEndToEnd:
    def _write_fake_srt(self, path: Path, items: list[tuple[float, float, str]]):
        subs = [
            srt.Subtitle(
                index=i + 1,
                start=timedelta(seconds=s),
                end=timedelta(seconds=e),
                content=txt,
            )
            for i, (s, e, txt) in enumerate(items)
        ]
        path.write_text(srt.compose(subs), encoding="utf-8")

    def _write_meta(self, path: Path, confidences: list[float]):
        path.write_text(
            json.dumps({
                "segments": [
                    {"index": i + 1, "avg_logprob": c}
                    for i, c in enumerate(confidences)
                ]
            }),
            encoding="utf-8",
        )

    def _make_vsf_tree(
        self, root: Path, timings: list[tuple[float, float, str]]
    ) -> Path:
        rgb = root / "RGBImages"
        rgb.mkdir(parents=True)
        for start, end, _ in timings:
            h = int(start // 3600)
            m = int((start % 3600) // 60)
            s_int = int(start % 60)
            ms = int((start - int(start)) * 1000)
            eh = int(end // 3600)
            em = int((end % 3600) // 60)
            es = int(end % 60)
            ems = int((end - int(end)) * 1000)
            name = (
                f"{h}_{m:02d}_{s_int:02d}_{ms:03d}__"
                f"{eh}_{em:02d}_{es:02d}_{ems:03d}_"
                f"1020_980_RGBImage.jpeg"
            )
            (rgb / name).write_bytes(b"fake")
        return root

    def test_full_pipeline(self, tmp_path: Path):
        # Whisper: 3 segments, middle one is low confidence
        srt_path = tmp_path / "original.srt"
        self._write_fake_srt(srt_path, [
            (0.0, 2.0, "Xin chào các bạn"),
            (2.5, 5.0, "hem nay tjung ta"),          # bad transcription
            (5.5, 8.0, "Cảm ơn rất nhiều"),
        ])
        meta_path = tmp_path / "original_meta.json"
        self._write_meta(meta_path, [-0.3, -1.2, -0.25])

        # VSF output with 3 frames
        vsf_dir = self._make_vsf_tree(tmp_path / "vsf_out", [
            (0.0, 2.0, "frame0"),
            (2.5, 5.0, "frame1"),
            (5.5, 8.0, "frame2"),
        ])

        # Fake OCR: provide high-confidence correct text for the middle frame
        canned = {}
        for fname in (vsf_dir / "RGBImages").iterdir():
            if "0_00_02_500" in fname.name:  # middle segment starts at 2.5s
                canned[fname.name] = OCRResult(
                    text="Hôm nay chúng ta", confidence=0.95, engine="fake",
                )
            else:
                canned[fname.name] = OCRResult(
                    text="some other text", confidence=0.95, engine="fake",
                )

        checker = SubtitleCrossChecker(ocr_adapter=_FakeOCRAdapter(canned))

        out_srt = tmp_path / "crosschecked.srt"
        result = checker.run(
            whisper_srt=srt_path,
            whisper_meta_json=meta_path,
            vsf_output_dir=vsf_dir,
            output_srt=out_srt,
            language="vi",
        )

        assert out_srt.exists()
        assert result.stats["total"] == 3
        assert result.stats["ocr_overrides"] == 1   # only middle was low-conf
        assert result.stats["whisper_kept"] == 2

        # Sidecar JSON written
        sidecar = out_srt.with_suffix(".crosscheck.json")
        assert sidecar.exists()
        data = json.loads(sidecar.read_text(encoding="utf-8"))
        sources = [s["source"] for s in data["segments"]]
        assert sources.count("ocr") == 1
        assert "whisper" in sources or "whisper_unchecked" in sources

        # Final SRT content should contain OCR text for middle
        final = out_srt.read_text(encoding="utf-8")
        assert "Hôm nay chúng ta" in final
        # Untouched segments preserved
        assert "Xin chào các bạn" in final
        assert "Cảm ơn rất nhiều" in final

    def test_no_meta_json_assumes_low_confidence(self, tmp_path: Path):
        """Without meta JSON, confidence defaults to 0 → not below -0.7 threshold."""
        srt_path = tmp_path / "original.srt"
        self._write_fake_srt(srt_path, [(0.0, 2.0, "foo")])

        vsf_dir = self._make_vsf_tree(tmp_path / "vsf", [(0.0, 2.0, "f0")])
        canned = {
            p.name: OCRResult(text="bar baz qux", confidence=0.95, engine="fake")
            for p in (vsf_dir / "RGBImages").iterdir()
        }
        checker = SubtitleCrossChecker(ocr_adapter=_FakeOCRAdapter(canned))

        result = checker.run(
            whisper_srt=srt_path,
            whisper_meta_json=None,
            vsf_output_dir=vsf_dir,
            output_srt=tmp_path / "out.srt",
        )
        # confidence=0 is NOT < -0.7 threshold → whisper kept
        assert result.stats["ocr_overrides"] == 0

    def test_missing_vsf_output_keeps_all_whisper(self, tmp_path: Path):
        srt_path = tmp_path / "original.srt"
        self._write_fake_srt(srt_path, [
            (0.0, 2.0, "foo"), (2.0, 4.0, "bar"),
        ])
        # meta says low confidence but there's no VSF dir
        meta_path = tmp_path / "meta.json"
        self._write_meta(meta_path, [-1.0, -1.0])

        empty_dir = tmp_path / "empty_vsf"
        empty_dir.mkdir()

        checker = SubtitleCrossChecker(ocr_adapter=NullOCRAdapter())
        result = checker.run(
            whisper_srt=srt_path,
            whisper_meta_json=meta_path,
            vsf_output_dir=empty_dir,
            output_srt=tmp_path / "out.srt",
        )
        assert result.stats["ocr_overrides"] == 0


# ─── Loaders ─────────────────────────────────────────────────────────────────

def test_load_whisper_segments_reads_confidence(tmp_path: Path):
    srt_path = tmp_path / "s.srt"
    srt_path.write_text(
        "1\n00:00:00,000 --> 00:00:02,000\nhi\n\n"
        "2\n00:00:02,000 --> 00:00:04,000\nbye\n",
        encoding="utf-8",
    )
    meta_path = tmp_path / "m.json"
    meta_path.write_text(
        json.dumps({"segments": [
            {"index": 1, "avg_logprob": -0.5},
            {"index": 2, "avg_logprob": -1.5},
        ]}),
        encoding="utf-8",
    )
    segs = load_whisper_segments(srt_path, meta_path)
    assert len(segs) == 2
    assert segs[0].confidence == -0.5
    assert segs[1].confidence == -1.5


def test_load_ocr_segments_skips_empty_results(tmp_path: Path):
    vsf = tmp_path / "vsf"
    rgb = vsf / "RGBImages"
    rgb.mkdir(parents=True)
    (rgb / "0_00_01_000__0_00_03_000_1020_980_RGBImage.jpeg").write_bytes(b"x")
    (rgb / "0_00_05_000__0_00_07_000_1020_980_RGBImage.jpeg").write_bytes(b"x")

    canned = {
        "0_00_01_000__0_00_03_000_1020_980_RGBImage.jpeg":
            OCRResult(text="hello", confidence=0.9, engine="fake"),
        "0_00_05_000__0_00_07_000_1020_980_RGBImage.jpeg":
            OCRResult(text="", confidence=0.0, engine="fake"),
    }
    adapter = _FakeOCRAdapter(canned)

    segs = load_ocr_segments_from_vsf(vsf, adapter)
    assert len(segs) == 1   # empty OCR filtered
    assert segs[0].text == "hello"
