"""Train/test splits for model validation.

Splits are by athlete, never by race, so a fitted model is always scored
on athletes it has never seen. The split is a stable hash of the athlete
key, so it doesn't change between runs or when new data is added.
"""

from __future__ import annotations

import hashlib


def is_test_athlete(athlete_key: str | int, test_fraction: float = 0.2, salt: str = "v1") -> bool:
    if not 0 < test_fraction < 1:
        raise ValueError("test_fraction must be between 0 and 1")
    digest = hashlib.sha256(f"{salt}:{athlete_key}".encode()).digest()
    bucket = int.from_bytes(digest[:8], "big") / 2**64
    return bucket < test_fraction


def athlete_fold(athlete_key: str | int, k: int = 5, salt: str = "v1") -> int:
    """Stable fold number 0..k-1 for k-fold cross-validation by athlete."""
    digest = hashlib.sha256(f"{salt}:{athlete_key}".encode()).digest()
    return int.from_bytes(digest[:8], "big") % k
