from datetime import datetime
from pathlib import Path
from queue import Queue

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from retro_app.api.router import router
from retro_app.core.config import settings
from retro_app.db.base import Base
from retro_app.db.session import get_db_session
from retro_app.models.entities import AnalysisJob, RecordingAsset
from retro_app.workers import analysis_worker


SAMPLE = b'\x00\x00\x00\x18ftypisom'


@pytest.fixture
def uploads(tmp_path, monkeypatch):
    # 使用独立数据库和本地路由，不启动转写线程或外部服务。
    monkeypatch.setattr(settings, 'data_dir', str(tmp_path))
    engine = create_engine(f'sqlite:///{tmp_path / "test.db"}')
    Base.metadata.create_all(engine)

    def session():
        with Session(engine) as db:
            yield db

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db_session] = session
    try:
        with TestClient(app) as client:
            yield client, engine
    finally:
        engine.dispose()


def upload(client, name='sample.mp4', content=SAMPLE):
    return client.post('/api/v1/assets/recordings', files={'file': (name, content, 'video/mp4')})


@pytest.mark.parametrize('status,strict,reuse', [
    ('queued', True, True), ('processing', True, True), ('needs_retry', False, True),
    ('completed', True, False), ('completed', False, True), ('failed', False, False),
])
def test_reupload_reuses_only_active_or_eligible_completed_jobs(uploads, monkeypatch, status, strict, reuse):
    client, engine = uploads
    monkeypatch.setattr(settings, 'strict_real_qa', strict)
    first = upload(client).json()
    with Session(engine) as db:
        db.get(AnalysisJob, first['job_id']).status = status
        db.commit()
    second = upload(client, '副本.mp4').json()
    assert second['asset_id'] == first['asset_id']
    assert (second['job_id'] == first['job_id']) is reuse
    with Session(engine) as db:
        assert len(db.scalars(select(AnalysisJob)).all()) == (1 if reuse else 2)
        path = Path(db.scalars(select(RecordingAsset)).one().file_path)
        assert list(path.parent.glob('*.mp4')) == [path]
        assert path.read_bytes() == SAMPLE


def test_reupload_can_retry_processing_interrupted_before_service_start(uploads):
    client, engine = uploads
    first = upload(client).json()
    with Session(engine) as db:
        job = db.get(AnalysisJob, first['job_id'])
        job.status = 'processing'
        job.updated_at = datetime(2000, 1, 1)
        db.commit()
    assert upload(client).json()['job_id'] != first['job_id']


def test_reupload_restores_a_missing_file_while_reusing_job(uploads):
    client, engine = uploads
    first = upload(client).json()
    with Session(engine) as db:
        path = Path(db.get(RecordingAsset, first['asset_id']).file_path)
    backup = path.with_suffix('.bak')
    path.rename(backup)
    assert upload(client).json() == first
    with Session(engine) as db:
        restored = Path(db.get(RecordingAsset, first['asset_id']).file_path)
        assert restored.read_bytes() == backup.read_bytes() == SAMPLE


def test_reupload_repairs_a_truncated_recording_without_overwriting_the_old_file(uploads):
    client, engine = uploads
    first = upload(client).json()
    with Session(engine) as db:
        path = Path(db.get(RecordingAsset, first['asset_id']).file_path)
    path.write_bytes(SAMPLE[:4])
    assert upload(client).json() == first
    with Session(engine) as db:
        restored = Path(db.get(RecordingAsset, first['asset_id']).file_path)
        assert restored.read_bytes() == SAMPLE
        assert path.read_bytes() == SAMPLE[:4]


def test_empty_file_never_creates_a_recording_or_job(uploads, tmp_path):
    client, engine = uploads
    assert upload(client, content=b'').status_code == 400
    assert not list(tmp_path.rglob('*.mp4'))
    with Session(engine) as db:
        assert not db.scalars(select(RecordingAsset)).all()
        assert not db.scalars(select(AnalysisJob)).all()


def test_deduplication_is_scoped_to_profile_and_content(uploads):
    client, _ = uploads
    first = upload(client).json()
    changed = upload(client, content=SAMPLE + b'2').json()
    assert client.post('/api/v1/profiles', json={'display_name': 'Another profile'}).status_code == 200
    other = upload(client).json()
    assert len({item['asset_id'] for item in (first, changed, other)}) == 3
    assert len({item['job_id'] for item in (first, changed, other)}) == 3


@pytest.mark.parametrize('interval', [0.02, 60])
def test_restarting_the_worker_processes_the_next_upload(uploads, monkeypatch, interval):
    client, engine = uploads
    finished = Queue()

    # 实际读写队列和任务状态，仅替换耗时的转写与分析。
    def complete(db, job, plugins):
        job.status = 'completed'
        db.commit()
        finished.put(job.id)

    monkeypatch.setattr(analysis_worker, 'SessionLocal', sessionmaker(bind=engine))
    monkeypatch.setattr(analysis_worker.registry, 'bundle', lambda: None)
    monkeypatch.setattr(analysis_worker, 'run_analysis_pipeline', complete)
    worker = analysis_worker.AnalysisWorker(polling_interval_seconds=interval)
    for content in [SAMPLE, SAMPLE + b'2']:
        expected = upload(client, content=content).json()['job_id']
        worker.start()
        try:
            assert finished.get(timeout=3) == expected
        finally:
            worker.stop()
        assert not worker._thread.is_alive()
