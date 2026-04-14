from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from retro_app.core.config import settings


def _prepare_sqlite_dir(db_url: str) -> None:
    if not db_url.startswith('sqlite:///'):
        return

    raw = db_url.replace('sqlite:///', '', 1)
    db_path = Path(raw)
    if not db_path.is_absolute():
        db_path = Path.cwd() / db_path

    db_path.parent.mkdir(parents=True, exist_ok=True)


def _build_engine_url(db_url: str) -> str:
    _prepare_sqlite_dir(db_url)
    return db_url


ENGINE = create_engine(_build_engine_url(settings.db_url), echo=False, future=True)
SessionLocal = sessionmaker(bind=ENGINE, autoflush=False, autocommit=False, future=True)


def get_db_session():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
