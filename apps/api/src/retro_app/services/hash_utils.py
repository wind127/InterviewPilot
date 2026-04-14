from __future__ import annotations

import hashlib
from pathlib import Path


def sha256_file(path: str) -> str:
    hasher = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            hasher.update(chunk)
    return hasher.hexdigest()
