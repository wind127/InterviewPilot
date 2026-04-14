from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field


JobStatus = Literal['queued', 'processing', 'needs_retry', 'completed', 'failed']
JobStage = Literal['upload', 'transcribe', 'structure', 'synthesize', 'link', 'mock_seed']


class EvidenceLink(BaseModel):
    source_type: str
    source_id: str
    anchor: str
    excerpt: str


class ResumeProfile(BaseModel):
    profile_id: str
    display_name: str
    resume_summary: str = ''
    tracked_topics: list[str] = Field(default_factory=list)
    last_report_ids: list[str] = Field(default_factory=list)


class ProfileContextSummary(BaseModel):
    professional_background: str = ''
    project_background: str = ''
    topic_tags: list[str] = Field(default_factory=list)
    source_resume_asset_id: str | None = None
    source_recording_ids: list[str] = Field(default_factory=list)


class CreateProfileRequest(BaseModel):
    display_name: str = 'Local Candidate'


class ResumeUploadResponse(BaseModel):
    asset_id: str
    profile_id: str
    parse_status: str


class RecordingUploadResponse(BaseModel):
    asset_id: str
    profile_id: str
    job_id: str
    file_hash: str
    size_bytes: int


class QuestionUploadResponse(BaseModel):
    asset_id: str
    profile_id: str
    parse_status: str
    question_count: int


class AssetDeleteResponse(BaseModel):
    deleted: bool
    asset_id: str


class AssetJobSummary(BaseModel):
    job_id: str
    status: JobStatus
    current_stage: JobStage
    created_at: str
    progress_percent: int = 0
    eta_seconds: int | None = None


class ResumeAssetSummary(BaseModel):
    asset_id: str
    file_name: str
    parse_status: str
    created_at: str


class RecordingAssetSummary(BaseModel):
    asset_id: str
    file_name: str
    size_bytes: int
    created_at: str
    has_report: bool = False
    latest_job: AssetJobSummary | None = None


class QuestionAssetSummary(BaseModel):
    asset_id: str
    file_name: str
    parse_status: str
    question_count: int = 0
    created_at: str


class MockTaskSummary(BaseModel):
    task_id: str
    title: str
    status: str
    current_stage: str
    created_at: str
    progress_percent: int = 0
    eta_seconds: int | None = None
    stage_details: dict[str, dict] = Field(default_factory=dict)


class CurrentAssetsResponse(BaseModel):
    profile_id: str
    display_name: str
    context: ProfileContextSummary
    resumes: list[ResumeAssetSummary] = Field(default_factory=list)
    recordings: list[RecordingAssetSummary] = Field(default_factory=list)
    question_assets: list[QuestionAssetSummary] = Field(default_factory=list)
    mock_tasks: list[MockTaskSummary] = Field(default_factory=list)


class JobStatusResponse(BaseModel):
    job_id: str
    status: JobStatus
    current_stage: JobStage
    retry_count: int
    progress_percent: int = 0
    eta_seconds: int | None = None
    error_message: str = ''
    stage_details: dict[str, dict] = Field(default_factory=dict)
    provider_backends: dict[str, str] = Field(default_factory=dict)
    timing_ms_total: int | None = None


class TranscriptSegmentItem(BaseModel):
    speaker: str
    start_sec: int
    end_sec: int
    text: str


class QAPair(BaseModel):
    question_index: int
    question: str
    answer: str
    topic_tag: str
    evidence: list[EvidenceLink] = Field(default_factory=list)


class GapItem(BaseModel):
    title: str
    detail: str
    topic_tag: str
    evidence: list[EvidenceLink] = Field(default_factory=list)


class ResumeSuggestionItem(BaseModel):
    resume_section_id: str
    issue_source: str
    linked_experience: str
    suggested_rewrite: str
    evidence: list[EvidenceLink] = Field(default_factory=list)


class MockQuestion(BaseModel):
    question_id: str
    prompt: str
    intent: str
    topic_tag: str
    evidence: list[EvidenceLink] = Field(default_factory=list)


class RecordingReport(BaseModel):
    recording_id: str
    transcript_segments: list[TranscriptSegmentItem]
    qa_pairs: list[QAPair]
    experience_digest: str
    feedback: list[GapItem]
    missing_points: list[GapItem]
    improvement_actions: list[str]
    resume_suggestions: list[ResumeSuggestionItem]
    mock_seed: list[MockQuestion]


class MockGenerationOptions(BaseModel):
    question_focus: list[Literal['basic_knowledge', 'project_experience', 'internship_experience']] = Field(
        default_factory=lambda: ['basic_knowledge', 'project_experience']
    )
    question_count: int = Field(default=10, ge=5, le=30)
    difficulty: Literal['easy', 'medium', 'hard'] = 'medium'
    convergence: Literal['convergent', 'divergent'] = 'convergent'
    interview_type: Literal['technical', 'hr', 'mixed'] = 'technical'


class MockGenerateRequest(BaseModel):
    profile_id: str
    recording_ids: list[str] = Field(default_factory=list)
    question_asset_ids: list[str] = Field(default_factory=list)
    options: MockGenerationOptions = Field(default_factory=MockGenerationOptions)


class MockGenerateResponse(BaseModel):
    session_id: str
    profile_id: str
    questions: list[MockQuestion]


class FollowupRequest(BaseModel):
    question_id: str
    candidate_answer: str


class FollowupResponse(BaseModel):
    session_id: str
    question_id: str
    followups: list[str]
