from __future__ import annotations

import threading
from sqlalchemy import select

from retro_app.db.session import SessionLocal
from retro_app.models.entities import AnalysisJob
from retro_app.plugins.registry import registry
from retro_app.services.analysis_service import run_analysis_pipeline


class AnalysisWorker:
    def __init__(self, polling_interval_seconds: float) -> None:
        self.polling_interval_seconds = polling_interval_seconds
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        # 同一应用实例可以多次进入生命周期，已退出的线程不能沿用停止信号。
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, name='analysis-worker', daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=2)

    def _loop(self) -> None:
        while not self._stop_event.is_set():
            db = SessionLocal()
            try:
                job = db.scalar(
                    select(AnalysisJob)
                    .where(AnalysisJob.status.in_(['queued', 'needs_retry']))
                    .order_by(AnalysisJob.created_at.asc())
                )
                if job:
                    run_analysis_pipeline(db, job, registry.bundle())
            finally:
                db.close()
            # 等待下一轮轮询时允许 stop() 立即唤醒线程。
            self._stop_event.wait(self.polling_interval_seconds)
