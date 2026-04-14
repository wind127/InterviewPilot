from __future__ import annotations

from datetime import datetime
import uuid
from sqlalchemy import (
    String,
    DateTime,
    Integer,
    Text,
    ForeignKey,
    Boolean,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from retro_app.db.base import Base


def _uuid() -> str:
    return str(uuid.uuid4())


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class CandidateProfile(TimestampMixin, Base):
    __tablename__ = 'candidate_profiles'

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    display_name: Mapped[str] = mapped_column(String(120), default='Local Candidate')
    is_current: Mapped[bool] = mapped_column(Boolean, default=False)


class ResumeAsset(TimestampMixin, Base):
    __tablename__ = 'resume_assets'

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    profile_id: Mapped[str] = mapped_column(ForeignKey('candidate_profiles.id'), index=True)
    file_name: Mapped[str] = mapped_column(String(255))
    file_path: Mapped[str] = mapped_column(String(512))
    file_hash: Mapped[str] = mapped_column(String(64), index=True)
    parse_status: Mapped[str] = mapped_column(String(32), default='pending')
    extracted_json: Mapped[str] = mapped_column(Text, default='{}')


class InterviewQuestionAsset(TimestampMixin, Base):
    __tablename__ = 'interview_question_assets'

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    profile_id: Mapped[str] = mapped_column(ForeignKey('candidate_profiles.id'), index=True)
    file_name: Mapped[str] = mapped_column(String(255))
    file_path: Mapped[str] = mapped_column(String(512))
    file_hash: Mapped[str] = mapped_column(String(64), index=True)
    parse_status: Mapped[str] = mapped_column(String(32), default='pending')
    question_count: Mapped[int] = mapped_column(Integer, default=0)
    extracted_json: Mapped[str] = mapped_column(Text, default='{}')


class RecordingAsset(TimestampMixin, Base):
    __tablename__ = 'recording_assets'

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    profile_id: Mapped[str] = mapped_column(ForeignKey('candidate_profiles.id'), index=True)
    file_name: Mapped[str] = mapped_column(String(255))
    file_path: Mapped[str] = mapped_column(String(512))
    file_hash: Mapped[str] = mapped_column(String(64), index=True)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)


class AnalysisJob(TimestampMixin, Base):
    __tablename__ = 'analysis_jobs'

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    profile_id: Mapped[str] = mapped_column(ForeignKey('candidate_profiles.id'), index=True)
    recording_asset_id: Mapped[str] = mapped_column(ForeignKey('recording_assets.id'), index=True)
    status: Mapped[str] = mapped_column(String(32), default='queued', index=True)
    current_stage: Mapped[str] = mapped_column(String(32), default='upload')
    error_message: Mapped[str] = mapped_column(Text, default='')
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    max_retries: Mapped[int] = mapped_column(Integer, default=2)
    detail_json: Mapped[str] = mapped_column(Text, default='{}')

    recording: Mapped[RecordingAsset] = relationship()


class TranscriptSegment(TimestampMixin, Base):
    __tablename__ = 'transcript_segments'

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    profile_id: Mapped[str] = mapped_column(String(36), index=True)
    recording_asset_id: Mapped[str] = mapped_column(String(36), index=True)
    analysis_job_id: Mapped[str] = mapped_column(String(36), index=True)
    speaker: Mapped[str] = mapped_column(String(32), default='candidate')
    start_sec: Mapped[int] = mapped_column(Integer, default=0)
    end_sec: Mapped[int] = mapped_column(Integer, default=0)
    text: Mapped[str] = mapped_column(Text, default='')


class InterviewTurn(TimestampMixin, Base):
    __tablename__ = 'interview_turns'
    __table_args__ = (UniqueConstraint('recording_asset_id', 'turn_index', name='uq_turn_per_recording'),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    profile_id: Mapped[str] = mapped_column(String(36), index=True)
    recording_asset_id: Mapped[str] = mapped_column(String(36), index=True)
    turn_index: Mapped[int] = mapped_column(Integer, default=0)
    question: Mapped[str] = mapped_column(Text, default='')
    answer: Mapped[str] = mapped_column(Text, default='')
    topic_tag: Mapped[str] = mapped_column(String(64), default='general')
    evidence_json: Mapped[str] = mapped_column(Text, default='[]')


class RetroReport(TimestampMixin, Base):
    __tablename__ = 'retro_reports'

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    profile_id: Mapped[str] = mapped_column(String(36), index=True)
    recording_asset_id: Mapped[str] = mapped_column(String(36), index=True, unique=True)
    report_json: Mapped[str] = mapped_column(Text, default='{}')


class ResumeSuggestion(TimestampMixin, Base):
    __tablename__ = 'resume_suggestions'

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    profile_id: Mapped[str] = mapped_column(String(36), index=True)
    report_id: Mapped[str] = mapped_column(String(36), index=True)
    resume_asset_id: Mapped[str] = mapped_column(String(36), index=True)
    suggestion_json: Mapped[str] = mapped_column(Text, default='{}')


class MockInterviewSession(TimestampMixin, Base):
    __tablename__ = 'mock_interview_sessions'

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    profile_id: Mapped[str] = mapped_column(String(36), index=True)
    source_recording_id: Mapped[str] = mapped_column(String(36), index=True)
    title: Mapped[str] = mapped_column(String(200), default='Mock Session')
    questions_json: Mapped[str] = mapped_column(Text, default='[]')


class MockGenerationTask(TimestampMixin, Base):
    __tablename__ = 'mock_generation_tasks'

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    profile_id: Mapped[str] = mapped_column(String(36), index=True)
    status: Mapped[str] = mapped_column(String(32), default='processing', index=True)
    current_stage: Mapped[str] = mapped_column(String(32), default='mock_prepare')
    cache_key: Mapped[str] = mapped_column(String(64), index=True)
    title: Mapped[str] = mapped_column(String(200), default='模拟题生成任务')
    request_json: Mapped[str] = mapped_column(Text, default='{}')
    detail_json: Mapped[str] = mapped_column(Text, default='{}')
    error_message: Mapped[str] = mapped_column(Text, default='')
    result_session_id: Mapped[str] = mapped_column(String(36), default='')
