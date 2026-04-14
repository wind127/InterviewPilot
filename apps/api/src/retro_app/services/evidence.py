from __future__ import annotations


def make_evidence(source_type: str, source_id: str, anchor: str, excerpt: str) -> dict:
    return {
        'source_type': source_type,
        'source_id': source_id,
        'anchor': anchor,
        'excerpt': excerpt,
    }
