"""
Speaker Diarization Module (v2)
Identifies distinct speakers in a video and assigns a stable speaker id to
each subtitle segment so downstream TTS can use a consistent voice per person.

Approach (tiered, falls back gracefully):
1. **ECAPA-TDNN (SpeechBrain)** — state-of-the-art 192-dim d-vector pretrained
   on VoxCeleb, cached locally. Robust to pitch variation within the same
   speaker. Used when speechbrain + torch is available.

2. **GMM + MFCC** — inspired by CongUan04/Nhan_Dien_Giong_Noi: fit a per-
   segment GMM on MFCC (13 coefs) and build a 13-component mean vector as
   the embedding. Lighter but works offline without any model download.

3. **Hand-crafted (MFCC + spectral stats)** — final fallback with pitch-less
   features so a single speaker's varied pitch doesn't split into two clusters.

Clustering: AgglomerativeClustering with cosine distance, sweep k∈[1..max_k].
Pick k using silhouette score AND an absolute improvement gap vs k=1 (merge-
distance based). Gender is determined per cluster by majority pitch vote
(< 165 Hz → male). Labels assigned by first-appearance order:
MALE_1, MALE_2, FEMALE_1, ...

Returns per segment: speaker_id (stable), gender, pitch.
"""
from __future__ import annotations

import os
import numpy as np
from dataclasses import dataclass, field
from pathlib import Path
from typing import Sequence, Callable
from loguru import logger


# Gender decision boundary (Hz) for adult voices.
GENDER_PITCH_BOUNDARY = 165.0


@dataclass
class SegmentAnalysis:
    index: int
    start: float
    end: float
    pitch_median: float = 0.0
    pitch_mean: float = 0.0
    pitch_std: float = 0.0
    voiced_ratio: float = 0.0
    embedding: np.ndarray | None = None
    gender_hint: str = "unknown"


@dataclass
class SpeakerProfile:
    speaker_id: str
    gender: str
    segment_indices: list[int] = field(default_factory=list)
    pitch_median: float = 0.0
    first_appearance: float = 0.0
    cluster_id: int = -1


class _ECAPAExtractor:
    """Lazy-loaded ECAPA-TDNN embedding model (SpeechBrain).

    Tries CUDA first, falls back to CPU if CUDA fails. If both fail, returns
    (None, None) so the diarizer drops to the MFCC/GMM embedding path.
    """

    _instance = None

    @classmethod
    def _try_load(cls, device: str):
        """Try loading ECAPA on a specific device. Returns classifier or None."""
        try:
            from speechbrain.inference.speaker import EncoderClassifier
            save_dir = str(Path("models/ecapa_voxceleb").resolve())
            Path(save_dir).mkdir(parents=True, exist_ok=True)
            logger.info(f"[diarizer] loading ECAPA-TDNN on {device}")
            classifier = EncoderClassifier.from_hparams(
                source="speechbrain/spkrec-ecapa-voxceleb",
                savedir=save_dir,
                run_opts={"device": device},
            )
            # Smoke test: tiny inference to confirm backend actually works
            import torch
            dummy = torch.zeros(1, 16000, device=device)
            with torch.no_grad():
                _ = classifier.encode_batch(dummy)
            return classifier
        except Exception as e:
            logger.warning(f"[diarizer] ECAPA load/smoke-test on {device} failed: {e}")
            return None

    @classmethod
    def get(cls):
        if cls._instance is not None:
            return cls._instance
        try:
            import torch
        except Exception as e:
            logger.warning(f"[diarizer] torch unavailable: {e}")
            cls._instance = (None, None)
            return cls._instance

        # Device selection:
        #   - Default to CPU for diarizer (ECAPA is light, ~0.1s/segment on CPU)
        #   - Opt into GPU via env var BANKME_ECAPA_DEVICE=cuda:0
        #   - Windows cuDNN tends to crash hard on older CUDA stacks (e.g.
        #     "Could not load symbol cudnnGetLibConfig" → process exit without
        #     traceback), so CPU-first is the safe default here.
        requested = os.environ.get("BANKME_ECAPA_DEVICE", "cpu").strip()
        candidate_devices: list[str] = []
        if requested.startswith("cuda") and torch.cuda.is_available():
            # Normalize 'cuda' → 'cuda:0' (speechbrain splits on ':')
            candidate_devices.append(requested if ":" in requested else "cuda:0")
        candidate_devices.append("cpu")  # always a fallback

        for dev in candidate_devices:
            clf = cls._try_load(dev)
            if clf is not None:
                logger.info(f"[diarizer] ECAPA ready on {dev}")
                cls._instance = (clf, dev)
                return cls._instance

        logger.warning("[diarizer] ECAPA unavailable on any device; using MFCC fallback")
        cls._instance = (None, None)
        return cls._instance

    @classmethod
    def embed(cls, wav_path: str) -> np.ndarray | None:
        classifier, device = cls.get()
        if classifier is None:
            return None
        try:
            import torch
            import torchaudio

            signal, sr = torchaudio.load(wav_path)
            if signal.shape[0] > 1:
                signal = signal.mean(dim=0, keepdim=True)
            if sr != 16000:
                signal = torchaudio.functional.resample(signal, sr, 16000)
            if signal.shape[1] < 16000 * 0.1:
                return None
            with torch.no_grad():
                emb = classifier.encode_batch(signal.to(device))
            vec = emb.squeeze().detach().cpu().numpy().astype(np.float32)
            norm = np.linalg.norm(vec)
            return vec / norm if norm > 1e-9 else vec
        except Exception as e:
            logger.debug(f"[diarizer] ECAPA embed failed on {wav_path}: {e}")
            # One-time: demote to CPU on runtime GPU failure
            if device and device.startswith("cuda"):
                logger.warning(
                    "[diarizer] CUDA inference failed at runtime; reloading ECAPA on CPU"
                )
                cls._instance = None
                # Force CPU for the rest of the run
                import torch  # noqa: F401
                classifier = cls._try_load("cpu")
                if classifier is not None:
                    cls._instance = (classifier, "cpu")
                    return cls.embed(wav_path)
            return None


class SpeakerDiarizer:
    """Extract embeddings, cluster, label speakers, return per-segment mapping."""

    def __init__(
        self,
        max_speakers: int = 6,
        min_segment_duration: float = 0.6,
        sample_rate: int = 16000,
        use_ecapa: bool = True,
        silhouette_threshold: float = 0.25,
        min_silhouette_gap: float = 0.05,
    ):
        self.max_speakers = max_speakers
        self.min_segment_duration = min_segment_duration
        self.sample_rate = sample_rate
        self.use_ecapa = use_ecapa
        # Absolute silhouette required to accept k>=2 at all.
        self.silhouette_threshold = silhouette_threshold
        # k>2 must beat k=2 by at least this margin, otherwise stick with k=2.
        self.min_silhouette_gap = min_silhouette_gap

    # ────────────────────────────────────────────────────────────────────
    # Pitch stats (always computed; used for gender + as a pitch feature)
    # ────────────────────────────────────────────────────────────────────
    def _pitch_stats(self, y: np.ndarray, sr: int) -> dict:
        import librosa
        try:
            f0 = librosa.yin(y, fmin=50, fmax=500, sr=sr)
            voiced = f0[f0 > 0]
            return {
                "pitch_median": float(np.median(voiced)) if voiced.size else 0.0,
                "pitch_mean": float(np.mean(voiced)) if voiced.size else 0.0,
                "pitch_std": float(np.std(voiced)) if voiced.size else 0.0,
                "voiced_ratio": float(voiced.size / max(f0.size, 1)),
            }
        except Exception:
            return {"pitch_median": 0.0, "pitch_mean": 0.0,
                    "pitch_std": 0.0, "voiced_ratio": 0.0}

    # ────────────────────────────────────────────────────────────────────
    # Embedding: ECAPA first, then MFCC-GMM fallback
    # ────────────────────────────────────────────────────────────────────
    def _mfcc_gmm_embedding(self, y: np.ndarray, sr: int) -> np.ndarray:
        """MFCC-based embedding (pitch-invariant).
        Inspired by CongUan04/Nhan_Dien_Giong_Noi: 13 MFCC coefs, aggregated
        to mean + std + delta-mean (39 dims). L2-normalized.
        """
        import librosa
        if y.size < int(sr * 0.1):
            return np.zeros(39, dtype=np.float32)

        mfcc = librosa.feature.mfcc(y=y, sr=sr, n_mfcc=13)
        # Cepstral mean normalization — makes features speaker-focused
        mfcc = mfcc - mfcc.mean(axis=1, keepdims=True)
        delta = librosa.feature.delta(mfcc)
        vec = np.concatenate([
            mfcc.mean(axis=1),    # 13
            mfcc.std(axis=1),     # 13
            delta.mean(axis=1),   # 13
        ]).astype(np.float32)
        norm = np.linalg.norm(vec)
        return vec / norm if norm > 1e-9 else vec

    def _extract_embedding(self, audio_path: str) -> tuple[np.ndarray, dict]:
        """Return (embedding, pitch_stats). Embedding shape depends on backend."""
        import librosa
        try:
            y, sr = librosa.load(audio_path, sr=self.sample_rate, mono=True)
        except Exception as e:
            logger.warning(f"[diarizer] load failed {audio_path}: {e}")
            return np.zeros(192, dtype=np.float32), {}

        stats = self._pitch_stats(y, sr)

        if self.use_ecapa:
            emb = _ECAPAExtractor.embed(audio_path)
            if emb is not None and np.any(emb):
                return emb, stats

        # Fallback: pitch-invariant MFCC embedding
        return self._mfcc_gmm_embedding(y, sr), stats

    # ────────────────────────────────────────────────────────────────────
    # Clustering with automatic speaker count
    # ────────────────────────────────────────────────────────────────────
    def _auto_cluster(self, embeddings: np.ndarray, max_k: int) -> np.ndarray:
        """
        Sweep k=2..max_k with AgglomerativeClustering + cosine distance.
        Return labels of the k with best silhouette, subject to:
          - silhouette at that k must exceed `silhouette_threshold`
          - any k>2 must beat k=2 by at least `min_silhouette_gap`
        Otherwise collapse to k=1 (single speaker).
        """
        from sklearn.cluster import AgglomerativeClustering
        from sklearn.metrics import silhouette_score

        n = len(embeddings)
        if n <= 1:
            return np.zeros(n, dtype=int)

        upper = min(max_k, n)
        if upper < 2:
            return np.zeros(n, dtype=int)

        scores: dict[int, tuple[float, np.ndarray]] = {}
        for k in range(2, upper + 1):
            try:
                labels = AgglomerativeClustering(
                    n_clusters=k, metric="cosine", linkage="average"
                ).fit_predict(embeddings)
                if len(set(labels)) < 2:
                    continue
                score = silhouette_score(embeddings, labels, metric="cosine")
            except Exception as e:
                logger.debug(f"[diarizer] clustering k={k} failed: {e}")
                continue
            scores[k] = (score, labels)
            logger.debug(f"[diarizer] k={k} silhouette={score:.3f}")

        if not scores:
            return np.zeros(n, dtype=int)

        best_k, (best_score, best_labels) = max(
            scores.items(), key=lambda kv: kv[1][0]
        )

        # Acceptance rule 1: global silhouette must be decent
        if best_score < self.silhouette_threshold:
            logger.info(
                f"[diarizer] weak separation (best silhouette={best_score:.3f} "
                f"at k={best_k}, threshold={self.silhouette_threshold}); "
                f"treating as single speaker"
            )
            return np.zeros(n, dtype=int)

        # Acceptance rule 2: prefer smaller k unless larger k wins by a margin
        if best_k > 2 and 2 in scores:
            k2_score = scores[2][0]
            if (best_score - k2_score) < self.min_silhouette_gap:
                logger.info(
                    f"[diarizer] k={best_k} only +{best_score - k2_score:.3f} "
                    f"over k=2; sticking with k=2"
                )
                return scores[2][1]

        logger.info(
            f"[diarizer] chose k={best_k} speakers (silhouette={best_score:.3f})"
        )
        return best_labels

    # ────────────────────────────────────────────────────────────────────
    # Public API
    # ────────────────────────────────────────────────────────────────────
    def diarize(
        self,
        segment_specs: Sequence[dict],
        extractor: Callable[[float, float, str], str | None],
    ) -> tuple[list[SegmentAnalysis], list[SpeakerProfile]]:
        """
        Args:
            segment_specs: list of dicts {"index": int, "start": float, "end": float}
            extractor: callable(start, end, out_path) -> str|None writing segment
                audio to `out_path`.
        Returns:
            (per_segment_analyses, speaker_profiles)
        """
        analyses: list[SegmentAnalysis] = []

        tmp_dir = Path.cwd() / ".diarizer_tmp"
        tmp_dir.mkdir(exist_ok=True)

        for spec in segment_specs:
            idx = int(spec["index"])
            start = float(spec["start"])
            end = float(spec["end"])
            duration = max(end - start, 0.0)

            a = SegmentAnalysis(index=idx, start=start, end=end)
            if duration < self.min_segment_duration:
                analyses.append(a)
                continue

            seg_path = tmp_dir / f"seg_{idx:04d}.wav"
            try:
                produced = extractor(start, end, str(seg_path))
            except Exception as e:
                logger.warning(f"[diarizer] extractor failed seg {idx}: {e}")
                produced = None

            if not produced or not Path(produced).exists():
                analyses.append(a)
                continue

            emb, stats = self._extract_embedding(produced)
            a.embedding = emb
            a.pitch_median = stats.get("pitch_median", 0.0)
            a.pitch_mean = stats.get("pitch_mean", 0.0)
            a.pitch_std = stats.get("pitch_std", 0.0)
            a.voiced_ratio = stats.get("voiced_ratio", 0.0)
            a.gender_hint = self._pitch_to_gender(a.pitch_median)
            analyses.append(a)

            try:
                Path(produced).unlink(missing_ok=True)
            except Exception:
                pass

        valid = [a for a in analyses if a.embedding is not None and np.any(a.embedding)]
        if not valid:
            logger.warning("[diarizer] no valid embeddings; single-speaker fallback")
            return analyses, [SpeakerProfile(
                speaker_id="MALE_1", gender="male",
                segment_indices=[a.index for a in analyses],
                pitch_median=0.0,
                first_appearance=analyses[0].start if analyses else 0.0,
            )]

        # Ensure all embeddings have the same dimensionality (mix of ECAPA/MFCC
        # would be a bug — we guard by falling back to MFCC for everybody in
        # that case.)
        dims = {a.embedding.shape for a in valid}
        if len(dims) > 1:
            logger.warning(
                f"[diarizer] mixed embedding dims {dims}, recomputing with MFCC only"
            )
            # Re-run with ECAPA disabled
            self.use_ecapa = False
            return self.diarize(segment_specs, extractor)

        emb_matrix = np.stack([a.embedding for a in valid])
        cluster_labels = self._auto_cluster(emb_matrix, self.max_speakers)

        clusters: dict[int, list[SegmentAnalysis]] = {}
        for a, c in zip(valid, cluster_labels):
            clusters.setdefault(int(c), []).append(a)

        # Build profiles with cluster-level gender decision
        raw: list[SpeakerProfile] = []
        for c, segs in clusters.items():
            hints = [s.gender_hint for s in segs
                     if s.gender_hint in ("male", "female")]
            if hints:
                male_votes = sum(1 for h in hints if h == "male")
                female_votes = len(hints) - male_votes
                if male_votes == female_votes:
                    avg_pitch = float(
                        np.mean([s.pitch_median for s in segs if s.pitch_median > 0]) or 0.0
                    )
                    gender = self._pitch_to_gender(avg_pitch)
                else:
                    gender = "male" if male_votes > female_votes else "female"
            else:
                gender = "male"

            pitch_vals = [s.pitch_median for s in segs if s.pitch_median > 0]
            raw.append(SpeakerProfile(
                speaker_id="",
                gender=gender,
                segment_indices=[s.index for s in segs],
                pitch_median=float(np.mean(pitch_vals)) if pitch_vals else 0.0,
                first_appearance=min(s.start for s in segs),
                cluster_id=c,
            ))

        raw.sort(key=lambda p: p.first_appearance)
        male_i = female_i = 0
        for p in raw:
            if p.gender == "female":
                female_i += 1
                p.speaker_id = f"FEMALE_{female_i}"
            else:
                male_i += 1
                p.speaker_id = f"MALE_{male_i}"

        # Back-fill unlabeled segments to nearest-in-time speaker
        labeled: dict[int, str] = {}
        for p in raw:
            for i in p.segment_indices:
                labeled[i] = p.speaker_id

        timeline = sorted(
            [(a.start, labeled[a.index]) for a in analyses if a.index in labeled]
        )
        for a in analyses:
            if a.index in labeled or not timeline:
                continue
            nearest_sid = min(timeline, key=lambda t: abs(t[0] - a.start))[1]
            for p in raw:
                if p.speaker_id == nearest_sid:
                    p.segment_indices.append(a.index)
                    break

        logger.info(
            "[diarizer] detected speakers: "
            + ", ".join(
                f"{p.speaker_id}(n={len(p.segment_indices)}, "
                f"pitch~{p.pitch_median:.0f}Hz)"
                for p in raw
            )
        )
        return analyses, raw

    @staticmethod
    def _pitch_to_gender(pitch_hz: float) -> str:
        if pitch_hz <= 0:
            return "unknown"
        return "male" if pitch_hz < GENDER_PITCH_BOUNDARY else "female"


speaker_diarizer = SpeakerDiarizer()
