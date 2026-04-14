from pathlib import Path


def ensure_dirs(base_data_dir: str) -> None:
    root = Path(base_data_dir)
    for rel in [
        'assets/profiles',
        'db',
        'logs',
    ]:
        (root / rel).mkdir(parents=True, exist_ok=True)
