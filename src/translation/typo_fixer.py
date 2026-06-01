"""
TypoFixer (Phase 5, Task 3)

Sửa lỗi đánh máy / OCR / ASR trước khi translate bằng `config/typoMap.json`.

Hỗ trợ 4 lớp fix theo thứ tự:
  1. **Exact replacements** (plain string): tìm chính xác (optional word-boundary)
     rồi thay. Ví dụ `"Iife" -> "life"`.
  2. **Regex patterns** (`"patterns"` key): `re.sub` với `IGNORECASE`.
     Dùng cho các case phức tạp hơn, ví dụ `"Wha+t"` → `"What"`.
  3. **Phonetic replacements** (`"phonetic"` key): áp dụng CUỐI cùng để
     chuyển slang/contraction về form chuẩn trước translate, ví dụ
     `"gonna"` → `"going to"`, `"u"` → `"you"`.
  4. **Fuzzy match** (`"fuzzy"` key): Levenshtein distance ≤ `max_distance`
     match với list canonical words. Chỉ áp dụng cho token dài ≥ `min_length`
     để tránh false positive với từ ngắn. Dùng `rapidfuzz` nếu có, fallback
     `difflib.SequenceMatcher` (stdlib).

Format mở rộng (backward-compatible với typoMap.json cũ):

    {
      "l'm": "I'm",                              # exact (old format)
      "Iife": "life",

      "patterns": {                               # regex (new)
        "\\\\bWha+t\\\\b": "What"
      },

      "phonetic": {                               # phonetic (new)
        "gonna": "going to",
        "wanna": "want to",
        "u": "you"
      },

      "fuzzy": {                                  # fuzzy match (new)
        "max_distance": 2,
        "min_length": 4,
        "words": ["Vietnam", "technology", "subscribe"]
      }
    }

File format cũ vẫn work — các key phổ thông được coi là exact mapping. Keys
đặc biệt (`patterns`, `phonetic`, `fuzzy`) là reserved và tách ra xử lý riêng.

Usage:

    from src.translation.typo_fixer import typo_fixer
    clean = typo_fixer.fix("l'm gonna go")       # "I'm going to go"

    # Apply to 1 list of subtitles
    fixed_texts, stats = typo_fixer.fix_batch(texts)

    # Stats ví dụ:
    #   {"exact": 3, "regex": 1, "phonetic": 2, "fuzzy": 0, "total": 6}
"""
from __future__ import annotations

import json
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Optional

from loguru import logger

from config.settings import settings


# ─── Constants ───────────────────────────────────────────────────────────────

_RESERVED_KEYS = frozenset({"patterns", "phonetic", "fuzzy"})
# Regex meta chars — if key contains any, treat as regex (unless already a
# reserved key). Ensures old plain-string entries stay literal.
_REGEX_META_CHARS = set(r".^$*+?()[]{}|\\")


# ─── Levenshtein backend selection ───────────────────────────────────────────

def _get_distance_fn():
    """
    Return a callable (a: str, b: str) -> int = Levenshtein distance.
    Prefer rapidfuzz (faster, C-backed), fallback to a pure-Python impl.
    """
    try:
        from rapidfuzz.distance import Levenshtein as _RFLev
        return _RFLev.distance
    except ImportError:
        pass

    try:
        import Levenshtein as _Lev  # python-Levenshtein
        return _Lev.distance
    except ImportError:
        pass

    return _pure_python_levenshtein


def _pure_python_levenshtein(a: str, b: str) -> int:
    """Stdlib fallback — O(len(a) * len(b)) time, O(min) space."""
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    if len(a) > len(b):
        a, b = b, a
    prev = list(range(len(a) + 1))
    for j, cb in enumerate(b, start=1):
        cur = [j] + [0] * len(a)
        for i, ca in enumerate(a, start=1):
            cost = 0 if ca == cb else 1
            cur[i] = min(cur[i - 1] + 1, prev[i] + 1, prev[i - 1] + cost)
        prev = cur
    return prev[-1]


# ─── Config ──────────────────────────────────────────────────────────────────

@dataclass
class FuzzyConfig:
    """Config cho fuzzy match layer."""
    max_distance: int = 2
    min_length: int = 4
    words: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict) -> "FuzzyConfig":
        return cls(
            max_distance=int(d.get("max_distance", 2)),
            min_length=int(d.get("min_length", 4)),
            words=[w for w in (d.get("words") or []) if isinstance(w, str) and w],
        )


@dataclass
class TypoFixerStats:
    exact: int = 0
    regex: int = 0
    phonetic: int = 0
    fuzzy: int = 0

    @property
    def total(self) -> int:
        return self.exact + self.regex + self.phonetic + self.fuzzy

    def to_dict(self) -> dict:
        return {
            "exact": self.exact,
            "regex": self.regex,
            "phonetic": self.phonetic,
            "fuzzy": self.fuzzy,
            "total": self.total,
        }

    def merge(self, other: "TypoFixerStats") -> None:
        self.exact += other.exact
        self.regex += other.regex
        self.phonetic += other.phonetic
        self.fuzzy += other.fuzzy


# ─── Core ────────────────────────────────────────────────────────────────────

class TypoFixer:
    """
    Stateful typo fixer loaded from typoMap.json.

    Thread-safe: internal caches guarded; `fix()` pure function of input+config.
    Reload: call `reload()` after editing typoMap.json.
    """

    def __init__(self, typo_map_path: Optional[str | Path] = None):
        if typo_map_path is None:
            # Default: <repo root>/config/typoMap.json
            typo_map_path = Path(__file__).resolve().parents[2] / "config" / "typoMap.json"
        self._typo_map_path = Path(typo_map_path)

        # Normalized buckets
        self._exact: dict[str, str] = {}
        self._regex: list[tuple[re.Pattern, str]] = []
        self._phonetic: dict[str, str] = {}
        self._fuzzy: FuzzyConfig = FuzzyConfig()

        self._loaded = False
        self._lock = threading.Lock()
        self._distance = _get_distance_fn()

    # ─── Loading ─────────────────────────────────────────────────────────────

    def _ensure_loaded(self) -> None:
        if self._loaded:
            return
        with self._lock:
            if self._loaded:
                return
            self._load()
            self._loaded = True

    def reload(self) -> None:
        """Force reload from disk."""
        with self._lock:
            self._loaded = False
            self._load()
            self._loaded = True

    def _load(self) -> None:
        """Parse typoMap.json into buckets."""
        self._exact.clear()
        self._regex.clear()
        self._phonetic.clear()
        self._fuzzy = FuzzyConfig()

        if not self._typo_map_path.exists():
            logger.info(f"[typo] No typoMap.json at {self._typo_map_path}")
            return

        try:
            raw = json.loads(self._typo_map_path.read_text(encoding="utf-8"))
        except Exception as e:  # noqa: BLE001
            logger.warning(f"[typo] Failed to parse {self._typo_map_path}: {e}")
            return

        if not isinstance(raw, dict):
            logger.warning("[typo] typoMap.json must be a JSON object at top level")
            return

        # Parse reserved sections
        patterns_raw = raw.get("patterns") if isinstance(raw.get("patterns"), dict) else {}
        phonetic_raw = raw.get("phonetic") if isinstance(raw.get("phonetic"), dict) else {}
        fuzzy_raw = raw.get("fuzzy") if isinstance(raw.get("fuzzy"), dict) else {}

        # Explicit regex patterns
        for pat, repl in patterns_raw.items():
            self._add_regex(pat, repl)

        # Phonetic (word-boundary literals, applied last)
        for word, repl in phonetic_raw.items():
            if not isinstance(word, str) or not isinstance(repl, str):
                continue
            self._phonetic[word] = repl

        # Fuzzy
        if fuzzy_raw:
            self._fuzzy = FuzzyConfig.from_dict(fuzzy_raw)

        # Remaining top-level keys = exact/regex auto-detected (old format)
        for pat, repl in raw.items():
            if pat in _RESERVED_KEYS:
                continue
            if not isinstance(pat, str) or not isinstance(repl, str):
                continue
            if self._looks_like_regex(pat):
                self._add_regex(pat, repl)
            else:
                self._exact[pat] = repl

        logger.info(
            f"[typo] Loaded {self._typo_map_path.name}: "
            f"exact={len(self._exact)} regex={len(self._regex)} "
            f"phonetic={len(self._phonetic)} fuzzy_words={len(self._fuzzy.words)}"
        )

    def _add_regex(self, pattern: str, replacement: str) -> None:
        try:
            compiled = re.compile(pattern, flags=re.IGNORECASE)
            self._regex.append((compiled, replacement))
        except re.error as e:
            logger.warning(f"[typo] Invalid regex '{pattern}': {e}")

    @staticmethod
    def _looks_like_regex(s: str) -> bool:
        """Heuristic: has regex metacharacter → treat as regex."""
        return any(c in _REGEX_META_CHARS for c in s)

    # ─── Public API ──────────────────────────────────────────────────────────

    def fix(self, text: str) -> tuple[str, TypoFixerStats]:
        """
        Apply all 4 layers of fixes to `text`.
        Returns (fixed_text, stats).
        """
        if not text or not text.strip():
            return text, TypoFixerStats()

        self._ensure_loaded()
        stats = TypoFixerStats()

        # 1. Exact replacements (word-boundary literal, case-insensitive)
        for needle, repl in self._exact.items():
            if not needle:
                continue
            if self._contains_word_boundary(text, needle):
                new_text = self._word_boundary_replace(
                    text, needle, repl, ignore_case=True,
                )
                if new_text != text:
                    stats.exact += self._count_occurrences(text, needle)
                    text = new_text
            elif needle in text:
                # Non-word-boundary case (chinese / symbols): plain replace
                count = text.count(needle)
                if count > 0:
                    text = text.replace(needle, repl)
                    stats.exact += count

        # 2. Regex patterns (case-insensitive)
        for compiled, repl in self._regex:
            new_text, n = compiled.subn(repl, text)
            if n > 0:
                stats.regex += n
                text = new_text

        # 3. Fuzzy match on tokens (BEFORE phonetic so phonetic works on corrected form)
        text, fuzzy_count = self._apply_fuzzy(text)
        stats.fuzzy += fuzzy_count

        # 4. Phonetic (literal word-boundary replacement, case-insensitive)
        for word, repl in self._phonetic.items():
            if self._contains_word_boundary(text, word, ignore_case=True):
                new_text = self._word_boundary_replace(
                    text, word, repl, ignore_case=True,
                )
                if new_text != text:
                    # Count occurrences before replace
                    count = len(re.findall(
                        rf"\b{re.escape(word)}\b",
                        text, flags=re.IGNORECASE,
                    ))
                    stats.phonetic += count
                    text = new_text

        return text, stats

    def fix_text(self, text: str) -> str:
        """Convenience: just return fixed text (no stats)."""
        return self.fix(text)[0]

    def fix_batch(
        self, texts: Iterable[str]
    ) -> tuple[list[str], TypoFixerStats]:
        """Apply `fix` to each element; aggregate stats."""
        out: list[str] = []
        agg = TypoFixerStats()
        for t in texts:
            fixed, stats = self.fix(t)
            out.append(fixed)
            agg.merge(stats)
        return out, agg

    @property
    def stats_summary(self) -> dict:
        """Public view of loaded rule counts."""
        self._ensure_loaded()
        return {
            "exact_rules": len(self._exact),
            "regex_rules": len(self._regex),
            "phonetic_rules": len(self._phonetic),
            "fuzzy_words": len(self._fuzzy.words),
            "fuzzy_max_distance": self._fuzzy.max_distance,
            "fuzzy_min_length": self._fuzzy.min_length,
        }

    # ─── Fuzzy impl ──────────────────────────────────────────────────────────

    def _apply_fuzzy(self, text: str) -> tuple[str, int]:
        """
        Token-level fuzzy replacement. Preserves non-word runs (whitespace,
        punctuation). A token is replaced only if:
          - length >= cfg.min_length
          - distance to a canonical word <= cfg.max_distance
          - distance > 0 (skip exact matches; already correct)
        """
        cfg = self._fuzzy
        if not cfg.words or cfg.max_distance <= 0:
            return text, 0

        # Split on word/non-word to preserve original spacing/punctuation.
        tokens = re.split(r"(\W+)", text)
        replaced = 0
        for i, tok in enumerate(tokens):
            if not tok or not tok.isalnum():
                continue
            if len(tok) < cfg.min_length:
                continue

            best_word = None
            best_dist = cfg.max_distance + 1
            lower_tok = tok.lower()

            for canonical in cfg.words:
                if abs(len(canonical) - len(tok)) > cfg.max_distance:
                    continue
                # Case-insensitive compare
                d = self._distance(lower_tok, canonical.lower())
                if d == 0:
                    # Already equal (ignoring case); skip
                    best_word = None
                    best_dist = 0
                    break
                if d < best_dist:
                    best_dist = d
                    best_word = canonical

            if best_word is not None and best_dist <= cfg.max_distance:
                # Preserve leading capitalization if original was capitalized
                if tok[0].isupper():
                    best_word = best_word[:1].upper() + best_word[1:]
                tokens[i] = best_word
                replaced += 1

        if replaced == 0:
            return text, 0
        return "".join(tokens), replaced

    # ─── Helpers ─────────────────────────────────────────────────────────────

    @staticmethod
    def _has_word_chars(s: str) -> bool:
        """True if the needle starts/ends with alphanumeric (useful for word-boundary)."""
        return bool(s) and (s[0].isalnum() or s[0] == "_") and (s[-1].isalnum() or s[-1] == "_")

    def _contains_word_boundary(
        self, text: str, needle: str, ignore_case: bool = True
    ) -> bool:
        """Check if needle appears in text with word boundaries (if applicable)."""
        if not self._has_word_chars(needle):
            # No word chars (e.g., punctuation, CJK) → plain containment
            return needle in text
        flags = re.IGNORECASE if ignore_case else 0
        return bool(re.search(rf"\b{re.escape(needle)}\b", text, flags=flags))

    def _word_boundary_replace(
        self, text: str, needle: str, repl: str, ignore_case: bool = False
    ) -> str:
        """Replace with word boundaries if needle has word chars, else plain."""
        if not self._has_word_chars(needle):
            return text.replace(needle, repl)
        flags = re.IGNORECASE if ignore_case else 0
        return re.sub(
            rf"\b{re.escape(needle)}\b", repl, text, flags=flags,
        )

    def _count_occurrences(self, text: str, needle: str) -> int:
        """Count word-boundary occurrences (for stats)."""
        if not self._has_word_chars(needle):
            return text.count(needle)
        return len(re.findall(rf"\b{re.escape(needle)}\b", text))


# ─── Module-level singleton ──────────────────────────────────────────────────

typo_fixer = TypoFixer()
