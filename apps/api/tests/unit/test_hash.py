from pathlib import Path

from retro_app.services.hash_utils import sha256_file


def test_sha256_file_is_idempotent(tmp_path: Path):
    p = tmp_path / 'sample.bin'
    p.write_bytes(b'abc123')

    h1 = sha256_file(str(p))
    h2 = sha256_file(str(p))
    assert h1 == h2
