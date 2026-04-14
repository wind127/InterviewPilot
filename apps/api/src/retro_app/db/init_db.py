from retro_app.db.base import Base
from retro_app.models import entities  # noqa: F401


def init_db(engine) -> None:
    Base.metadata.create_all(bind=engine)
