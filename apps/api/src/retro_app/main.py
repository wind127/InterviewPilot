from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from retro_app.api.router import router
from retro_app.core.config import settings
from retro_app.core.fs import ensure_dirs
from retro_app.db.init_db import init_db
from retro_app.db.session import ENGINE
from retro_app.workers.analysis_worker import AnalysisWorker


worker = AnalysisWorker(polling_interval_seconds=settings.polling_interval_seconds)


@asynccontextmanager
async def lifespan(_: FastAPI):
    ensure_dirs(settings.data_dir)
    init_db(ENGINE)
    worker.start()
    try:
        yield
    finally:
        worker.stop()


app = FastAPI(title=settings.app_name, version='0.1.0', lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=['*'],
    allow_headers=['*'],
)
app.include_router(router)


@app.get('/')
def root() -> dict:
    return {
        'service': settings.app_name,
        'version': '0.1.0',
        'status': 'ok',
    }
