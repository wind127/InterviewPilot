from __future__ import annotations

import json
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from retro_app.models.entities import (
    CandidateProfile,
    ResumeAsset,
    RecordingAsset,
    AnalysisJob,
    RetroReport,
    ResumeSuggestion,
    MockInterviewSession,
)


def get_current_profile(db: Session) -> CandidateProfile | None:
    return db.scalar(select(CandidateProfile).where(CandidateProfile.is_current.is_(True)))


def set_current_profile(db: Session, profile: CandidateProfile) -> None:
    db.execute(update(CandidateProfile).values(is_current=False))
    profile.is_current = True


def latest_resume_for_profile(db: Session, profile_id: str) -> ResumeAsset | None:
    return db.scalar(
        select(ResumeAsset)
        .where(ResumeAsset.profile_id == profile_id)
        .order_by(ResumeAsset.created_at.desc())
    )


def latest_report_ids(db: Session, profile_id: str, limit: int = 5) -> list[str]:
    rows = db.scalars(
        select(RetroReport.id)
        .where(RetroReport.profile_id == profile_id)
        .order_by(RetroReport.created_at.desc())
        .limit(limit)
    ).all()
    return list(rows)


def tracked_topics(db: Session, profile_id: str) -> list[str]:
    topics: list[str] = []
    reports = db.scalars(select(RetroReport).where(RetroReport.profile_id == profile_id)).all()
    for rep in reports:
        payload = json.loads(rep.report_json)
        for pair in payload.get('qa_pairs', []):
            topic = pair.get('topic_tag')
            if topic and topic not in topics:
                topics.append(topic)
    return topics
