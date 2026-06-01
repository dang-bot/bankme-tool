"""Unit tests for src/translation/typo_fixer.py.

Covers all 4 layers: exact, regex, phonetic, fuzzy.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.translation.typo_fixer import (
    FuzzyConfig,
    TypoFixer,
    TypoFixerStats,
    _pure_python_levenshtein,
)


# ─── Helpers ─────────────────────────────────────────────────────────────────

def _make_map(tmp_path: Path, content: dict) -> Path:
    path = tmp_path / "typoMap.json"
    path.write_text(json.dumps(content, ensure_ascii=False), encoding="utf-8")
    return path


def _fixer(tmp_path: Path, content: dict) -> TypoFixer:
    return TypoFixer(typo_map_path=_make_map(tmp_path, content))


# ─── Levenshtein fallback ────────────────────────────────────────────────────

class TestPureLevenshtein:
    def test_identical(self):
        assert _pure_python_levenshtein("abc", "abc") == 0

    def test_empty(self):
        assert _pure_python_levenshtein("", "") == 0
        assert _pure_python_levenshtein("", "abc") == 3
        assert _pure_python_levenshtein("abc", "") == 3

    def test_substitution(self):
        assert _pure_python_levenshtein("abc", "abd") == 1

    def test_insertion_deletion(self):
        assert _pure_python_levenshtein("kitten", "sitting") == 3


# ─── Loading & empty cases ───────────────────────────────────────────────────

class TestLoading:
    def test_missing_file_is_noop(self, tmp_path: Path):
        fixer = TypoFixer(typo_map_path=tmp_path / "does_not_exist.json")
        result, stats = fixer.fix("hello world")
        assert result == "hello world"
        assert stats.total == 0

    def test_invalid_json_is_tolerated(self, tmp_path: Path):
        path = tmp_path / "broken.json"
        path.write_text("{ not valid json", encoding="utf-8")
        fixer = TypoFixer(typo_map_path=path)
        result, stats = fixer.fix("hello")
        assert result == "hello"
        assert stats.total == 0

    def test_top_level_non_object_tolerated(self, tmp_path: Path):
        path = tmp_path / "arr.json"
        path.write_text("[1, 2, 3]", encoding="utf-8")
        fixer = TypoFixer(typo_map_path=path)
        assert fixer.fix_text("a") == "a"

    def test_stats_summary_counts_rules(self, tmp_path: Path):
        fixer = _fixer(tmp_path, {
            "foo": "bar",             # exact
            "Iife": "life",           # exact
            "\\bh[ao]llo\\b": "hello",  # auto-regex (has meta char)
            "patterns": {"\\bx\\b": "y"},
            "phonetic": {"gonna": "going to"},
            "fuzzy": {"max_distance": 2, "min_length": 4,
                      "words": ["Vietnam"]},
        })
        s = fixer.stats_summary
        assert s["exact_rules"] == 2
        assert s["regex_rules"] == 2    # top-level auto + patterns section
        assert s["phonetic_rules"] == 1
        assert s["fuzzy_words"] == 1
        assert s["fuzzy_max_distance"] == 2

    def test_reload_picks_up_changes(self, tmp_path: Path):
        path = _make_map(tmp_path, {"foo": "bar"})
        fixer = TypoFixer(typo_map_path=path)
        assert fixer.fix_text("foo") == "bar"

        # Modify on disk and reload
        path.write_text(json.dumps({"foo": "baz"}), encoding="utf-8")
        fixer.reload()
        assert fixer.fix_text("foo") == "baz"


# ─── Exact layer ─────────────────────────────────────────────────────────────

class TestExactLayer:
    def test_plain_exact_replacement(self, tmp_path: Path):
        fixer = _fixer(tmp_path, {"Iife": "life"})
        result, stats = fixer.fix("This is my Iife motto")
        assert result == "This is my life motto"
        assert stats.exact == 1

    def test_word_boundary_respected(self, tmp_path: Path):
        """'life' in 'lifetime' should NOT be replaced when exact is 'life' -> 'LIFE'."""
        fixer = _fixer(tmp_path, {"life": "LIFE"})
        # Standalone "life" matches; inside "lifetime" should not match
        result, _ = fixer.fix("I love life and lifetime")
        assert "LIFE" in result
        assert "lifetime" in result  # unchanged
        assert result == "I love LIFE and lifetime"

    def test_case_insensitive_word_match(self, tmp_path: Path):
        fixer = _fixer(tmp_path, {"iife": "life"})
        result, _ = fixer.fix("my IIfe is great")
        assert "life" in result

    def test_cjk_exact_no_word_boundary(self, tmp_path: Path):
        fixer = _fixer(tmp_path, {"威筋": "威胁"})
        result, stats = fixer.fix("这是一个威筋")
        assert result == "这是一个威胁"
        assert stats.exact == 1

    def test_empty_replacement_removes(self, tmp_path: Path):
        fixer = _fixer(tmp_path, {"性感荷官在线发牌": ""})
        result, stats = fixer.fix("广告：性感荷官在线发牌")
        assert result == "广告："
        assert stats.exact == 1

    def test_apostrophe_typo(self, tmp_path: Path):
        """l'm -> I'm (common OCR confusion)."""
        fixer = _fixer(tmp_path, {"l'm": "I'm"})
        result, stats = fixer.fix("l'm happy today")
        assert result.startswith("I'm")
        assert stats.exact == 1


# ─── Regex layer ─────────────────────────────────────────────────────────────

class TestRegexLayer:
    def test_patterns_section_applied(self, tmp_path: Path):
        fixer = _fixer(tmp_path, {
            "patterns": {"\\bWha+t\\b": "What"},
        })
        result, stats = fixer.fix("Whaaat is happening")
        assert result == "What is happening"
        assert stats.regex == 1

    def test_invalid_regex_logged_not_crashed(self, tmp_path: Path):
        fixer = _fixer(tmp_path, {
            "patterns": {"[invalid(": "x"},
        })
        # Should load without crashing
        result, _ = fixer.fix("anything")
        assert result == "anything"

    def test_top_level_regex_auto_detected(self, tmp_path: Path):
        """Key with regex meta chars in top-level map auto-parsed as regex."""
        fixer = _fixer(tmp_path, {
            "\\bHmm+\\b": "Hmm",   # has \\b and +
        })
        result, stats = fixer.fix("Hmmmmmm that's odd")
        assert result.startswith("Hmm ")
        assert stats.regex == 1

    def test_case_insensitive(self, tmp_path: Path):
        fixer = _fixer(tmp_path, {
            "patterns": {"\\bOkay\\b": "OK"},
        })
        result, _ = fixer.fix("OKAY, okay, Okay")
        # All three match case-insensitively
        assert result == "OK, OK, OK"


# ─── Phonetic layer ──────────────────────────────────────────────────────────

class TestPhoneticLayer:
    def test_common_contractions(self, tmp_path: Path):
        fixer = _fixer(tmp_path, {
            "phonetic": {
                "gonna": "going to",
                "wanna": "want to",
            },
        })
        result, stats = fixer.fix("I gonna go, wanna see you")
        assert result == "I going to go, want to see you"
        assert stats.phonetic == 2

    def test_word_boundary(self, tmp_path: Path):
        """'gonna' should not match inside 'gonnabe' etc."""
        fixer = _fixer(tmp_path, {
            "phonetic": {"gonna": "going to"},
        })
        result, stats = fixer.fix("gonnabe something")
        assert result == "gonnabe something"
        assert stats.phonetic == 0

    def test_applied_after_exact(self, tmp_path: Path):
        """Phonetic runs AFTER exact — phonetic pattern can operate on corrected text."""
        fixer = _fixer(tmp_path, {
            "u": "you",              # exact, word-boundary
            "phonetic": {"gonna": "going to"},
        })
        result, _ = fixer.fix("u gonna go")
        assert result == "you going to go"

    def test_case_insensitive(self, tmp_path: Path):
        fixer = _fixer(tmp_path, {"phonetic": {"gonna": "going to"}})
        result, stats = fixer.fix("I'M GONNA WIN")
        assert "going to" in result
        assert stats.phonetic == 1


# ─── Fuzzy layer ─────────────────────────────────────────────────────────────

class TestFuzzyLayer:
    def test_close_typo_corrected(self, tmp_path: Path):
        fixer = _fixer(tmp_path, {
            "fuzzy": {
                "max_distance": 2, "min_length": 6,
                "words": ["Vietnam", "technology"],
            },
        })
        # "Vietnaam" is distance 1 from "Vietnam"
        result, stats = fixer.fix("I love Vietnaam and tecnology")
        assert "Vietnam" in result
        assert "technology" in result
        assert stats.fuzzy == 2

    def test_skips_short_tokens(self, tmp_path: Path):
        fixer = _fixer(tmp_path, {
            "fuzzy": {"max_distance": 2, "min_length": 6, "words": ["cat"]},
        })
        # "cat" has length 3 < min_length 6 → never try to replace short tokens
        result, stats = fixer.fix("a car and a cat")
        assert stats.fuzzy == 0
        assert result == "a car and a cat"

    def test_distance_too_large_skipped(self, tmp_path: Path):
        fixer = _fixer(tmp_path, {
            "fuzzy": {
                "max_distance": 1, "min_length": 4,
                "words": ["Vietnam"],
            },
        })
        # "Vietnsm" vs "Vietnam": distance 1 → replace
        result1, _ = fixer.fix("hello Vietnsm")
        assert "Vietnam" in result1

        # "Viatnsm" vs "Vietnam": distance 2 → skip (max=1)
        result2, stats2 = fixer.fix("hello Viatnsm")
        assert "Viatnsm" in result2
        assert stats2.fuzzy == 0

    def test_exact_match_skipped(self, tmp_path: Path):
        """Already-correct word must not be 'replaced' (no stats increment)."""
        fixer = _fixer(tmp_path, {
            "fuzzy": {
                "max_distance": 2, "min_length": 4,
                "words": ["Vietnam"],
            },
        })
        result, stats = fixer.fix("I love Vietnam")
        assert result == "I love Vietnam"
        assert stats.fuzzy == 0

    def test_preserves_capitalization(self, tmp_path: Path):
        fixer = _fixer(tmp_path, {
            "fuzzy": {
                "max_distance": 2, "min_length": 4,
                "words": ["technology"],
            },
        })
        # "Tecnology" → canonical "technology" → keep initial capital
        result, stats = fixer.fix("Tecnology rules")
        assert result.startswith("Technology")
        assert stats.fuzzy == 1

    def test_empty_words_is_noop(self, tmp_path: Path):
        fixer = _fixer(tmp_path, {"fuzzy": {"words": []}})
        result, stats = fixer.fix("anything goes")
        assert result == "anything goes"
        assert stats.fuzzy == 0

    def test_preserves_whitespace_punctuation(self, tmp_path: Path):
        fixer = _fixer(tmp_path, {
            "fuzzy": {
                "max_distance": 2, "min_length": 4,
                "words": ["Vietnam"],
            },
        })
        result, _ = fixer.fix("Hello, Vietnaam! Welcome.")
        assert result == "Hello, Vietnam! Welcome."


# ─── Batch + empty input ─────────────────────────────────────────────────────

class TestBatchAndEdge:
    def test_empty_input(self, tmp_path: Path):
        fixer = _fixer(tmp_path, {"foo": "bar"})
        assert fixer.fix_text("") == ""
        assert fixer.fix_text("   ") == "   "
        _, stats = fixer.fix("")
        assert stats.total == 0

    def test_fix_batch_aggregates_stats(self, tmp_path: Path):
        fixer = _fixer(tmp_path, {
            "l'm": "I'm",
            "phonetic": {"gonna": "going to"},
        })
        outs, stats = fixer.fix_batch([
            "l'm happy",
            "gonna go",
            "l'm gonna dance",
            "nothing here",
        ])
        assert outs[0] == "I'm happy"
        assert outs[1] == "going to go"
        assert outs[2] == "I'm going to dance"
        assert outs[3] == "nothing here"
        assert stats.exact == 2          # l'm occurs twice
        assert stats.phonetic == 2       # gonna occurs twice

    def test_stats_total_is_sum(self):
        s = TypoFixerStats(exact=1, regex=2, phonetic=3, fuzzy=4)
        assert s.total == 10
        d = s.to_dict()
        assert d == {"exact": 1, "regex": 2, "phonetic": 3, "fuzzy": 4, "total": 10}


# ─── Combined layers integration ─────────────────────────────────────────────

class TestCombined:
    def test_all_layers_together(self, tmp_path: Path):
        fixer = _fixer(tmp_path, {
            "l'm": "I'm",
            "patterns": {"\\bWha+t\\b": "What"},
            "phonetic": {"gonna": "going to"},
            "fuzzy": {
                "max_distance": 2, "min_length": 6,
                "words": ["Vietnam"],
            },
        })
        result, stats = fixer.fix(
            "l'm gonna visit Vietnaam and say Whaaat!"
        )
        assert "I'm" in result
        assert "going to" in result
        assert "Vietnam" in result
        assert "What" in result
        assert stats.exact >= 1
        assert stats.regex >= 1
        assert stats.phonetic >= 1
        assert stats.fuzzy >= 1


# ─── Real config/typoMap.json smoke test ─────────────────────────────────────

def test_ships_with_valid_default_typo_map():
    """The bundled config/typoMap.json must load without errors."""
    from src.translation.typo_fixer import typo_fixer
    typo_fixer.reload()
    summary = typo_fixer.stats_summary
    # File currently ships with known entries; at minimum, should parse.
    assert summary["exact_rules"] + summary["regex_rules"] + summary["phonetic_rules"] > 0
