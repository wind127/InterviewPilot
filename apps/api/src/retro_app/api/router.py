from __future__ import annotations

import json
import hashlib
import re
import stat
import uuid
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from time import perf_counter

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from pydantic import ValidationError
from sqlalchemy import delete, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from retro_app.core.config import settings
from retro_app.db.session import get_db_session
from retro_app.models.entities import (
    AnalysisJob,
    CandidateProfile,
    InterviewQuestionAsset,
    InterviewTurn,
    MockGenerationTask,
    MockInterviewSession,
    RecordingAsset,
    ResumeAsset,
    ResumeSuggestion,
    RetroReport,
    TranscriptSegment,
)
from retro_app.plugins.registry import registry
from retro_app.repositories.queries import (
    get_current_profile,
    latest_report_ids,
    latest_resume_for_profile,
    set_current_profile,
    tracked_topics,
)
from retro_app.schemas.api import (
    AssetDeleteResponse,
    CreateProfileRequest,
    CurrentAssetsResponse,
    FollowupRequest,
    FollowupResponse,
    JobStatusResponse,
    MockGenerateRequest,
    MockGenerateResponse,
    ProfileContextSummary,
    QuestionUploadResponse,
    RecordingUploadResponse,
    ResumeProfile,
    ResumeUploadResponse,
)
from retro_app.services.hash_utils import sha256_file
from retro_app.services.mock_generation import filter_questions_by_resources
from retro_app.services.evidence import make_evidence
from retro_app.services.report_notes import render_report_notes_markdown, report_for_display
from retro_app.services.structuring import guess_topic


router = APIRouter(prefix='/api/v1', tags=['v1'])
_API_STARTED_AT = datetime.now(timezone.utc)

# 前端进度条使用的阶段顺序（与分析流水线保持一致）。
STAGE_ORDER = ['upload', 'transcribe', 'structure', 'synthesize', 'link', 'mock_seed']
# ETA 估算的冷启动默认值：在缺少历史样本时使用。
DEFAULT_STAGE_DURATION_SECONDS = {
    'upload': 3.0,
    'transcribe': 240.0,
    'structure': 90.0,
    'synthesize': 45.0,
    'link': 8.0,
    'mock_seed': 8.0,
}


def _profile_dir(profile_id: str) -> Path:
    return settings.data_path / 'assets' / 'profiles' / profile_id


def _build_asset_storage_name(original_filename: str, default_suffix: str) -> str:
    suffix = (Path(original_filename or '').suffix or default_suffix).lower()
    return f'{uuid.uuid4().hex}{suffix}'


def _as_utc_iso(value: datetime) -> str:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc).isoformat()
    return value.astimezone(timezone.utc).isoformat()


# 根据任务状态与当前阶段给出近似进度百分比。
def _progress_percent(status: str, stage: str) -> int:
    if status == 'completed':
        return 100
    if status == 'queued':
        return 0

    chunk = 100 / max(len(STAGE_ORDER), 1)
    try:
        idx = STAGE_ORDER.index(stage)
    except ValueError:
        idx = 0

    base = int(idx * chunk)
    if status == 'processing':
        return min(99, base + int(chunk * 0.65))
    if status == 'needs_retry':
        return min(99, base + int(chunk * 0.3))
    return min(99, base)


def _as_utc_datetime(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _elapsed_seconds_since(created_at: datetime) -> float:
    delta = datetime.now(timezone.utc) - _as_utc_datetime(created_at)
    return max(0.0, delta.total_seconds())


# 使用最近已完成任务的阶段耗时中位数，作为 ETA 的个性化基线。
def _build_stage_duration_baseline(db: Session, profile_id: str) -> dict[str, float]:
    baseline = {
        stage: float(DEFAULT_STAGE_DURATION_SECONDS.get(stage, 30.0))
        for stage in STAGE_ORDER
    }

    completed_jobs = db.scalars(
        select(AnalysisJob)
        .where(AnalysisJob.profile_id == profile_id, AnalysisJob.status == 'completed')
        .order_by(AnalysisJob.created_at.desc())
        .limit(20)
    ).all()

    samples: dict[str, list[float]] = {stage: [] for stage in STAGE_ORDER}
    for row in completed_jobs:
        parsed = _json_loads(row.detail_json, {})
        if not isinstance(parsed, dict):
            continue
        stage_details = parsed.get('stage_details', {})
        if not isinstance(stage_details, dict):
            continue

        for stage in STAGE_ORDER:
            detail = stage_details.get(stage)
            if not isinstance(detail, dict):
                continue
            duration_ms = detail.get('duration_ms')
            if isinstance(duration_ms, (int, float)) and 0 < float(duration_ms) < 86_400_000:
                samples[stage].append(float(duration_ms) / 1000.0)

    for stage, values in samples.items():
        if values:
            baseline[stage] = max(1.0, float(median(values)))

    return baseline


# 估算剩余秒数：融合阶段基线、已耗时和当前进度，结果用于前端“预计剩余”。
def _estimate_eta_seconds(job: AnalysisJob, stage_baseline: dict[str, float], progress_percent: int) -> int | None:
    if job.status == 'completed':
        return 0
    if job.status == 'failed':
        return None

    expected_total = sum(stage_baseline.get(stage, DEFAULT_STAGE_DURATION_SECONDS.get(stage, 30.0)) for stage in STAGE_ORDER)
    if job.status == 'queued':
        return int(max(1, round(expected_total)))

    parsed = _json_loads(job.detail_json, {})
    stage_details: dict[str, dict] = {}
    if isinstance(parsed, dict):
        raw_stage_details = parsed.get('stage_details', {})
        if isinstance(raw_stage_details, dict):
            stage_details = raw_stage_details

    completed_seconds = 0.0
    for stage in STAGE_ORDER:
        detail = stage_details.get(stage)
        if not isinstance(detail, dict):
            continue
        duration_ms = detail.get('duration_ms')
        if isinstance(duration_ms, (int, float)) and duration_ms > 0:
            completed_seconds += float(duration_ms) / 1000.0

    try:
        stage_idx = STAGE_ORDER.index(job.current_stage)
    except ValueError:
        stage_idx = 0

    current_expected = float(stage_baseline.get(job.current_stage, DEFAULT_STAGE_DURATION_SECONDS.get(job.current_stage, 30.0)))
    future_expected = sum(
        float(stage_baseline.get(stage, DEFAULT_STAGE_DURATION_SECONDS.get(stage, 30.0)))
        for stage in STAGE_ORDER[stage_idx + 1 :]
    )

    elapsed = _elapsed_seconds_since(job.created_at)
    current_elapsed = max(0.0, elapsed - completed_seconds)
    remaining_current = max(0.0, current_expected - min(current_elapsed, current_expected))
    eta_stage = remaining_current + future_expected

    eta_progress: float | None = None
    if 0 < progress_percent < 100:
        eta_progress = elapsed * (100 - progress_percent) / progress_percent

    eta = eta_stage
    if eta_progress is not None:
        eta = eta_stage * 0.7 + eta_progress * 0.3

    if job.status == 'needs_retry':
        eta *= 1.2

    return int(max(1, min(round(eta), 24 * 60 * 60)))


# 组装任务摘要，统一返回进度与 ETA 字段。
def _job_summary_payload(job: AnalysisJob, stage_baseline: dict[str, float]) -> dict[str, object]:
    progress = _progress_percent(job.status, job.current_stage)
    return {
        'job_id': job.id,
        'status': job.status,
        'current_stage': job.current_stage,
        'created_at': _as_utc_iso(job.created_at),
        'progress_percent': progress,
        'eta_seconds': _estimate_eta_seconds(job, stage_baseline, progress),
    }


def _json_loads(text: str, fallback: object) -> object:
    try:
        data = json.loads(text or '{}')
        return data
    except json.JSONDecodeError:
        return fallback


_RESUME_STATUS_LABEL = {
    'pending': '待解析',
    'parsed': '已解析',
    'completed': '已解析',
    'failed': '解析失败',
    '待解析': '待解析',
    '已解析': '已解析',
    '解析失败': '解析失败',
}


def _resume_status_label(status: str) -> str:
    value = str(status or '').strip()
    return _RESUME_STATUS_LABEL.get(value, value or '待解析')


_QUESTION_ASSET_STATUS_LABEL = {
    'pending': '待解析',
    'parsed': '已解析',
    'completed': '已解析',
    'failed': '解析失败',
    '待解析': '待解析',
    '已解析': '已解析',
    '解析失败': '解析失败',
}


def _question_asset_status_label(status: str) -> str:
    value = str(status or '').strip()
    return _QUESTION_ASSET_STATUS_LABEL.get(value, value or '待解析')


def _decode_text_payload(raw: bytes) -> str:
    for encoding in ('utf-8-sig', 'utf-8', 'gb18030'):
        try:
            return raw.decode(encoding)
        except Exception:
            continue
    return raw.decode('utf-8', errors='ignore')


def _extract_question_lines(raw_text: str, max_count: int = 400) -> list[str]:
    # 知识库抽取：不再强依赖“面试官问题”形态，普通知识要点/陈述句也可入库。
    text = str(raw_text or '').replace('\r', '\n')
    lines = [line.strip() for line in text.split('\n') if line.strip()]

    candidates: list[str] = []
    for line in lines:
        line = re.sub(r'^[-*•●]\s*', '', line)
        line = re.sub(r'^\d+[.)、．]\s*', '', line)
        line = re.sub(r'^Q\d+[:：]\s*', '', line, flags=re.I)
        line = re.sub(r'\s+', ' ', line).strip('；;，,。 ')
        if len(line) < 4:
            continue
        candidates.append(line)

    if not candidates:
        pieces = [seg.strip() for seg in re.split(r'(?<=[。！？?!])\s*', text) if seg.strip()]
        for seg in pieces:
            seg = re.sub(r'\s+', ' ', seg).strip('；;，,。 ')
            if len(seg) >= 4:
                candidates.append(seg)

    deduped: list[str] = []
    seen: set[str] = set()
    for row in candidates:
        normalized = re.sub(r'[^0-9a-zA-Z一-鿿]+', '', row).lower()
        if len(normalized) < 4 or normalized in seen:
            continue
        seen.add(normalized)
        if row.endswith(('？', '?', '。', '！', '!')):
            deduped.append(row)
        else:
            deduped.append(f'{row}。')
        if len(deduped) >= max_count:
            break

    return deduped



def _extract_json_object(raw_text: str) -> dict | None:
    text = str(raw_text or '').strip()
    if not text:
        return None

    candidates = [text]
    if '```' in text:
        try:
            fenced = text.split('```')
            if len(fenced) >= 3:
                candidates.append(fenced[1].replace('json', '').strip())
        except Exception:
            pass

    if '{' in text and '}' in text:
        candidates.append(text[text.find('{') : text.rfind('}') + 1])

    for payload in candidates:
        if not payload:
            continue
        try:
            parsed = json.loads(payload)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            continue
    return None


def _normalize_brief_text(text: str, max_len: int) -> str:
    value = ' '.join(str(text or '').split()).strip('；;，,。 ')
    if not value:
        return ''
    if len(value) <= max_len:
        return value

    cut = value[:max_len]
    for token in ('。', '；', '，', ';', ','):
        idx = cut.rfind(token)
        if idx >= max_len // 2:
            cut = cut[:idx]
            break
    return cut.rstrip('；;，,. ')


_TOPIC_TAG_ALIAS = {
    'backend': '后端开发',
    'database': '数据库',
    'reliability': '可靠性',
    'system-design': '系统设计',
    'rag': 'RAG',
    'llm': 'LLM',
    'general': '综合表达',
    'java': 'Java',
    'redis': 'Redis',
}

_DEFAULT_COMPETENCY_TAGS = [
    '后端开发',
    '系统设计',
    '数据库',
    '工程实现',
    '问题排查',
    '性能优化',
    '沟通表达',
    '学习能力',
    '项目推进',
    '业务理解',
]


def _normalize_topic_tags(
    primary: list[object],
    backup: list[object] | None = None,
    min_count: int = 7,
    max_count: int = 10,
) -> list[str]:
    tags: list[str] = []

    def _push(raw: object) -> None:
        value = str(raw or '').strip()
        if not value:
            return
        value = _TOPIC_TAG_ALIAS.get(value.lower(), value)
        value = value.replace('，', '/').replace('、', '/').replace(';', '/').replace('；', '/')
        for part in [seg.strip() for seg in value.split('/') if seg.strip()]:
            if part and part not in tags:
                tags.append(part)

    for item in primary:
        _push(item)
    for item in backup or []:
        _push(item)

    for item in _DEFAULT_COMPETENCY_TAGS:
        if len(tags) >= min_count:
            break
        _push(item)

    return tags[:max_count]


def _build_resume_context_fallback(parsed: dict) -> dict:
    professional_background = _normalize_brief_text(parsed.get('summary', ''), 90)

    project_background = ''
    sections = parsed.get('sections', [])
    section_titles: list[str] = []
    if isinstance(sections, list):
        project_chunks: list[str] = []
        for section in sections:
            if not isinstance(section, dict):
                continue
            title = str(section.get('title', '')).strip()
            body = str(section.get('text', '')).strip()
            if title:
                section_titles.append(title)
            if not body:
                continue
            title_lc = title.lower()
            if any(token in title_lc for token in ('项目', 'project', '实习', 'experience')):
                project_chunks.append(body)
        if not project_chunks:
            project_chunks = [
                str(section.get('text', '')).strip()
                for section in sections[:2]
                if isinstance(section, dict) and str(section.get('text', '')).strip()
            ]
        project_background = _normalize_brief_text('；'.join(project_chunks), 120)

    topics = parsed.get('topics', [])
    if not isinstance(topics, list):
        topics = []
    competency_tags = _normalize_topic_tags(topics, backup=section_titles, min_count=7, max_count=10)

    return {
        'professional_background': professional_background,
        'project_background': project_background,
        'competency_tags': competency_tags,
    }


def _summarize_resume_context_with_llm(parsed: dict) -> dict | None:
    llm = registry.bundle().llm
    chat_fn = getattr(llm, '_chat_json', None)
    if not callable(chat_fn):
        return None

    summary = str(parsed.get('summary', '')).strip()
    sections = parsed.get('sections', [])
    section_rows: list[dict[str, str]] = []
    section_titles: list[str] = []
    if isinstance(sections, list):
        for section in sections[:8]:
            if not isinstance(section, dict):
                continue
            title = str(section.get('title', '')).strip()
            content = str(section.get('text', '')).strip()
            if title:
                section_titles.append(title)
            if content:
                section_rows.append({'title': title, 'text': content[:220]})

    topics = parsed.get('topics', [])
    if not isinstance(topics, list):
        topics = []

    prompt = (
        '请基于简历内容生成用户背景，返回严格 JSON。\n'
        'JSON schema: {"professional_background":"...","project_background":"...","competency_tags":["..."]}\n'
        '要求：\n'
        '1) 使用简体中文，内容简洁且可读。\n'
        '2) professional_background 聚焦专业能力与技术方向（30~80字）。\n'
        '3) project_background 聚焦项目类型、职责与成果（40~100字）。\n'
        '4) competency_tags 输出 7~10 个关键词，每个关键词尽量不超过10字，不重复。\n'
        '5) 不要虚构简历中不存在的信息。\n\n'
        f'resume_summary={summary}\n'
        f'resume_sections={json.dumps(section_rows, ensure_ascii=False)}\n'
        f'resume_topics={json.dumps(topics[:20], ensure_ascii=False)}'
    )

    raw = chat_fn(
        [
            {'role': 'system', 'content': '你是简历信息提炼助手，只输出 JSON。'},
            {'role': 'user', 'content': prompt},
        ],
        temperature=0.0,
        response_format={'type': 'json_object'},
    )
    if not raw:
        return None

    result = _extract_json_object(raw)
    if not isinstance(result, dict):
        return None

    professional_background = _normalize_brief_text(result.get('professional_background', ''), 90)
    project_background = _normalize_brief_text(result.get('project_background', ''), 120)
    tags = result.get('competency_tags', [])
    if not isinstance(tags, list):
        tags = []

    competency_tags = _normalize_topic_tags(tags, backup=(topics + section_titles), min_count=7, max_count=10)

    if not professional_background and not project_background and not competency_tags:
        return None

    return {
        'professional_background': professional_background,
        'project_background': project_background,
        'competency_tags': competency_tags,
    }


def _latest_resume_payload(db: Session, profile_id: str) -> dict:
    resume = db.scalar(
        select(ResumeAsset)
        .where(ResumeAsset.profile_id == profile_id)
        .order_by(ResumeAsset.created_at.desc())
    )
    if not resume:
        return {}

    payload = _json_loads(resume.extracted_json, {})
    return payload if isinstance(payload, dict) else {}


def _knowledge_item_to_prompt(text: str) -> str:
    value = str(text or '').strip()
    if not value:
        return ''
    if value.endswith(('？', '?')):
        return value
    if any(token in value for token in ('为什么', '如何', '怎么', '请介绍', '能否', '是否')):
        return f'{value}？'
    return f'请结合你的经历展开说明：{value}'


def _question_bank_payloads(db: Session, profile_id: str, question_asset_ids: list[str]) -> list[dict[str, str]]:
    query = (
        select(InterviewQuestionAsset)
        .where(InterviewQuestionAsset.profile_id == profile_id)
        .order_by(InterviewQuestionAsset.created_at.desc())
    )
    rows = db.scalars(query).all()

    allowed_ids = {str(item) for item in question_asset_ids if str(item).strip()}
    payloads: list[dict[str, str]] = []
    seen: set[str] = set()
    for row in rows:
        if allowed_ids and row.id not in allowed_ids:
            continue
        parsed = _json_loads(row.extracted_json, {})
        if not isinstance(parsed, dict):
            continue
        questions = parsed.get('questions', [])
        if not isinstance(questions, list):
            continue
        for item in questions:
            question = str(item or '').strip()
            compact = re.sub(r'[^0-9a-zA-Z一-鿿]+', '', question).lower()
            if len(compact) < 4 or compact in seen:
                continue
            seen.add(compact)
            payloads.append({'question': question, 'source_id': row.id})
            if len(payloads) >= 120:
                return payloads
    return payloads


def _ensure_current_profile(db: Session) -> CandidateProfile:
    current = get_current_profile(db)
    if current:
        return current
    profile = CandidateProfile(display_name='Local Candidate', is_current=True)
    db.add(profile)
    db.commit()
    db.refresh(profile)
    return profile


def _to_profile_response(db: Session, profile: CandidateProfile) -> ResumeProfile:
    resume = latest_resume_for_profile(db, profile.id)
    resume_summary = ''
    if resume:
        parsed = _json_loads(resume.extracted_json, {})
        if isinstance(parsed, dict):
            resume_summary = str(parsed.get('summary', ''))

    return ResumeProfile(
        profile_id=profile.id,
        display_name=profile.display_name,
        resume_summary=resume_summary,
        tracked_topics=tracked_topics(db, profile.id),
        last_report_ids=latest_report_ids(db, profile.id),
    )


def _build_profile_context(db: Session, profile_id: str) -> ProfileContextSummary:
    professional_background = ''
    project_background = ''
    topic_tags: list[str] = []
    report_topics: list[str] = []
    source_resume_asset_id: str | None = None
    source_recording_ids: list[str] = []

    resume = db.scalar(
        select(ResumeAsset)
        .where(ResumeAsset.profile_id == profile_id)
        .order_by(ResumeAsset.created_at.desc())
    )
    if resume:
        source_resume_asset_id = resume.id
        parsed = _json_loads(resume.extracted_json, {})
        if isinstance(parsed, dict):
            context_summary = parsed.get('context_summary')
            if not isinstance(context_summary, dict):
                context_summary = _summarize_resume_context_with_llm(parsed) or _build_resume_context_fallback(parsed)
                parsed['context_summary'] = context_summary
                resume.extracted_json = json.dumps(parsed, ensure_ascii=False)
                db.add(resume)
                db.commit()

            professional_background = _normalize_brief_text(context_summary.get('professional_background', ''), 90)
            project_background = _normalize_brief_text(context_summary.get('project_background', ''), 120)
            context_tags = context_summary.get('competency_tags', [])
            if isinstance(context_tags, list):
                topic_tags.extend(context_tags)

    reports = db.scalars(
        select(RetroReport)
        .where(RetroReport.profile_id == profile_id)
        .order_by(RetroReport.created_at.desc())
        .limit(5)
    ).all()
    for rep in reports:
        source_recording_ids.append(rep.recording_asset_id)
        payload = _json_loads(rep.report_json, {})
        if not isinstance(payload, dict):
            continue
        qa_pairs = payload.get('qa_pairs')
        if isinstance(qa_pairs, list):
            for qa in qa_pairs[:10]:
                if not isinstance(qa, dict):
                    continue
                topic = str(qa.get('topic_tag', '')).strip().lower()
                if topic:
                    report_topics.append(topic)

    if not project_background and reports:
        payload = _json_loads(reports[0].report_json, {})
        if isinstance(payload, dict):
            qa_pairs = payload.get('qa_pairs', [])
            if isinstance(qa_pairs, list) and qa_pairs:
                first = qa_pairs[0] if isinstance(qa_pairs[0], dict) else {}
                question = str(first.get('question', '')).strip()
                if question:
                    project_background = _normalize_brief_text(f'近期录屏关注问题：{question}', 120)

    if not professional_background:
        professional_background = '暂无专业背景信息，请先上传简历。'
    if not project_background:
        project_background = '暂无项目背景信息，可上传简历或录屏后自动生成。'

    topic_tags = _normalize_topic_tags(topic_tags, backup=report_topics, min_count=7, max_count=10)

    return ProfileContextSummary(
        professional_background=professional_background,
        project_background=project_background,
        topic_tags=topic_tags,
        source_resume_asset_id=source_resume_asset_id,
        source_recording_ids=source_recording_ids,
    )


def _remove_file_safely(path: str) -> None:
    target = Path(path)
    if target.exists() and target.is_file():
        target.unlink(missing_ok=True)


def _remove_recording_side_dirs(file_path: str) -> None:
    target = Path(file_path)
    for suffix in ('_audio', '_frames'):
        folder = target.parent / f'{target.stem}{suffix}'
        if folder.exists() and folder.is_dir():
            for child in folder.rglob('*'):
                if child.is_file():
                    child.unlink(missing_ok=True)
            for child in sorted(folder.rglob('*'), reverse=True):
                if child.is_dir():
                    child.rmdir()
            folder.rmdir()


@router.post('/profiles', response_model=ResumeProfile)
def create_profile(payload: CreateProfileRequest, db: Session = Depends(get_db_session)):
    profile = CandidateProfile(display_name=payload.display_name)
    set_current_profile(db, profile)
    db.add(profile)
    db.commit()
    db.refresh(profile)
    return _to_profile_response(db, profile)


@router.get('/profiles/current', response_model=ResumeProfile)
def get_profile_current(db: Session = Depends(get_db_session)):
    profile = _ensure_current_profile(db)
    return _to_profile_response(db, profile)


@router.get('/profiles/current/context', response_model=ProfileContextSummary)
def get_profile_context(db: Session = Depends(get_db_session)):
    profile = _ensure_current_profile(db)
    return _build_profile_context(db, profile.id)


@router.get('/assets/current', response_model=CurrentAssetsResponse)
def get_current_assets(db: Session = Depends(get_db_session)):
    # 资源页主接口：返回当前用户简历、录屏、上下文和任务进度。
    profile = _ensure_current_profile(db)

    resumes = db.scalars(
        select(ResumeAsset)
        .where(ResumeAsset.profile_id == profile.id)
        .order_by(ResumeAsset.created_at.desc())
    ).all()

    recordings = db.scalars(
        select(RecordingAsset)
        .where(RecordingAsset.profile_id == profile.id)
        .order_by(RecordingAsset.created_at.desc())
    ).all()

    question_assets = db.scalars(
        select(InterviewQuestionAsset)
        .where(InterviewQuestionAsset.profile_id == profile.id)
        .order_by(InterviewQuestionAsset.created_at.desc())
    ).all()

    jobs = db.scalars(
        select(AnalysisJob)
        .where(AnalysisJob.profile_id == profile.id)
        .order_by(AnalysisJob.created_at.desc())
    ).all()

    mock_tasks = db.scalars(
        select(MockGenerationTask)
        .where(MockGenerationTask.profile_id == profile.id)
        .order_by(MockGenerationTask.created_at.desc())
        .limit(50)
    ).all()

    latest_job_by_recording: dict[str, AnalysisJob] = {}
    for job in jobs:
        if job.recording_asset_id not in latest_job_by_recording:
            latest_job_by_recording[job.recording_asset_id] = job

    stage_baseline = _build_stage_duration_baseline(db, profile.id)

    report_recording_ids = set(
        db.scalars(
            select(RetroReport.recording_asset_id).where(RetroReport.profile_id == profile.id)
        ).all()
    )

    return {
        'profile_id': profile.id,
        'display_name': profile.display_name,
        'context': _build_profile_context(db, profile.id).model_dump(),
        'resumes': [
            {
                'asset_id': row.id,
                'file_name': row.file_name,
                'parse_status': _resume_status_label(row.parse_status),
                'created_at': _as_utc_iso(row.created_at),
            }
            for row in resumes
        ],
        'recordings': [
            {
                'asset_id': row.id,
                'file_name': row.file_name,
                'size_bytes': row.size_bytes,
                'created_at': _as_utc_iso(row.created_at),
                'has_report': row.id in report_recording_ids,
                'latest_job': (
                    _job_summary_payload(latest_job_by_recording[row.id], stage_baseline)
                    if row.id in latest_job_by_recording
                    else None
                ),
            }
            for row in recordings
        ],
        'question_assets': [
            {
                'asset_id': row.id,
                'file_name': row.file_name,
                'parse_status': _question_asset_status_label(row.parse_status),
                'question_count': int(row.question_count or 0),
                'created_at': _as_utc_iso(row.created_at),
            }
            for row in question_assets
        ],
        'mock_tasks': [
            {
                'task_id': row.id,
                'title': row.title,
                'status': row.status,
                'current_stage': row.current_stage,
                'created_at': _as_utc_iso(row.created_at),
                'progress_percent': 100 if row.status == 'completed' else (65 if row.status == 'processing' else 0),
                'eta_seconds': 0 if row.status == 'completed' else (20 if row.status == 'processing' else None),
                'stage_details': (_json_loads(row.detail_json, {}).get('stage_details', {}) if isinstance(_json_loads(row.detail_json, {}), dict) else {}),
            }
            for row in mock_tasks
        ],
    }


@router.post('/assets/resume', response_model=ResumeUploadResponse)
async def upload_resume(file: UploadFile = File(...), db: Session = Depends(get_db_session)):
    profile = _ensure_current_profile(db)
    if not file.filename.lower().endswith('.pdf'):
        raise HTTPException(status_code=400, detail='Only PDF resume is supported')

    profile_dir = _profile_dir(profile.id) / 'resumes'
    profile_dir.mkdir(parents=True, exist_ok=True)

    dest = profile_dir / _build_asset_storage_name(file.filename, '.pdf')
    with dest.open('wb') as out:
        out.write(await file.read())

    file_hash = sha256_file(str(dest))
    existing = db.scalar(
        select(ResumeAsset).where(ResumeAsset.profile_id == profile.id, ResumeAsset.file_hash == file_hash)
    )
    if existing:
        _remove_file_safely(str(dest))
        return ResumeUploadResponse(asset_id=existing.id, profile_id=profile.id, parse_status=_resume_status_label(existing.parse_status))

    parsed = registry.bundle().resume_parser.parse(str(dest))
    asset = ResumeAsset(
        profile_id=profile.id,
        file_name=file.filename,
        file_path=str(dest),
        file_hash=file_hash,
        parse_status='parsed',
        extracted_json=json.dumps(parsed, ensure_ascii=False),
    )
    db.add(asset)
    db.commit()
    db.refresh(asset)

    return ResumeUploadResponse(asset_id=asset.id, profile_id=profile.id, parse_status=_resume_status_label(asset.parse_status))


@router.delete('/assets/resume/{asset_id}', response_model=AssetDeleteResponse)
def delete_resume(asset_id: str, db: Session = Depends(get_db_session)):
    profile = _ensure_current_profile(db)
    asset = db.scalar(
        select(ResumeAsset).where(ResumeAsset.id == asset_id, ResumeAsset.profile_id == profile.id)
    )
    if not asset:
        raise HTTPException(status_code=404, detail='resume asset not found')

    db.execute(delete(ResumeSuggestion).where(ResumeSuggestion.resume_asset_id == asset.id))
    _remove_file_safely(asset.file_path)
    db.delete(asset)
    db.commit()
    return AssetDeleteResponse(deleted=True, asset_id=asset_id)


@router.post('/assets/questions', response_model=QuestionUploadResponse)
async def upload_question_asset(file: UploadFile = File(...), db: Session = Depends(get_db_session)):
    profile = _ensure_current_profile(db)
    file_name = str(file.filename or '').strip()
    suffix = Path(file_name).suffix.lower()
    if suffix not in {'.txt', '.md'}:
        raise HTTPException(status_code=400, detail='仅支持上传 TXT/MD 格式的知识库文件')

    profile_dir = _profile_dir(profile.id) / 'question_assets'
    profile_dir.mkdir(parents=True, exist_ok=True)

    raw = await file.read()
    text_content = _decode_text_payload(raw)
    questions = _extract_question_lines(text_content)
    if not questions:
        raise HTTPException(status_code=400, detail='未提取到有效文本，请检查文件内容')

    dest = profile_dir / _build_asset_storage_name(file_name, suffix or '.txt')
    dest.write_bytes(raw)
    file_hash = sha256_file(str(dest))

    existing = db.scalar(
        select(InterviewQuestionAsset).where(
            InterviewQuestionAsset.profile_id == profile.id,
            InterviewQuestionAsset.file_hash == file_hash,
        )
    )
    if existing:
        _remove_file_safely(str(dest))
        return QuestionUploadResponse(
            asset_id=existing.id,
            profile_id=profile.id,
            parse_status=_question_asset_status_label(existing.parse_status),
            question_count=int(existing.question_count or 0),
        )

    payload = {'questions': questions}
    asset = InterviewQuestionAsset(
        profile_id=profile.id,
        file_name=file_name or dest.name,
        file_path=str(dest),
        file_hash=file_hash,
        parse_status='parsed',
        question_count=len(questions),
        extracted_json=json.dumps(payload, ensure_ascii=False),
    )
    db.add(asset)
    db.commit()
    db.refresh(asset)

    return QuestionUploadResponse(
        asset_id=asset.id,
        profile_id=profile.id,
        parse_status=_question_asset_status_label(asset.parse_status),
        question_count=int(asset.question_count or 0),
    )


@router.delete('/assets/questions/{asset_id}', response_model=AssetDeleteResponse)
def delete_question_asset(asset_id: str, db: Session = Depends(get_db_session)):
    profile = _ensure_current_profile(db)
    asset = db.scalar(
        select(InterviewQuestionAsset).where(
            InterviewQuestionAsset.id == asset_id,
            InterviewQuestionAsset.profile_id == profile.id,
        )
    )
    if not asset:
        raise HTTPException(status_code=404, detail='question asset not found')

    _remove_file_safely(asset.file_path)
    db.delete(asset)
    db.commit()
    return AssetDeleteResponse(deleted=True, asset_id=asset_id)


def _can_reuse_recording_job(job: AnalysisJob) -> bool:
    if job.status in ('queued', 'needs_retry'):
        return True
    if job.status == 'processing':
        # 单机工作线程不会接手上次进程中断的任务，允许用户通过补传重试。
        return _as_utc_datetime(job.updated_at) >= _API_STARTED_AT
    return job.status == 'completed' and not settings.strict_real_qa


def _recording_has_expected_size(path: Path, size: int) -> bool:
    # 一次读取文件元数据，避免先判断存在、再取大小时文件已被移走。
    try:
        info = path.stat()
    except (FileNotFoundError, NotADirectoryError):
        return False
    return stat.S_ISREG(info.st_mode) and info.st_size == size


@router.post('/assets/recordings', response_model=RecordingUploadResponse)
async def upload_recording(file: UploadFile = File(...), db: Session = Depends(get_db_session)):
    profile = _ensure_current_profile(db)
    if not file.filename or not file.filename.lower().endswith('.mp4'):
        raise HTTPException(status_code=400, detail='Only MP4 recording is supported in v1')

    profile_dir = _profile_dir(profile.id) / 'recordings'
    profile_dir.mkdir(parents=True, exist_ok=True)
    dest = profile_dir / _build_asset_storage_name(file.filename, '.mp4')

    size_bytes = 0
    digest = hashlib.sha256()
    max_bytes = max(int(settings.upload_max_mb), 10) * 1024 * 1024
    chunk_size = 8 * 1024 * 1024

    try:
        with dest.open('wb') as out:
            while True:
                chunk = await file.read(chunk_size)
                if not chunk:
                    break
                size_bytes += len(chunk)
                if size_bytes > max_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail=f'录屏超过上传上限（{settings.upload_max_mb}MB），请提高 RETRO_UPLOAD_MAX_MB 后重试',
                    )
                out.write(chunk)
                digest.update(chunk)
            if not size_bytes:
                raise HTTPException(status_code=400, detail='录屏文件为空，请检查文件后重新上传')
    except Exception:
        _remove_file_safely(str(dest))
        raise
    finally:
        await file.close()

    file_hash = digest.hexdigest()

    existing_asset = db.scalar(
        select(RecordingAsset).where(RecordingAsset.profile_id == profile.id, RecordingAsset.file_hash == file_hash)
    )
    if existing_asset:
        existing_job = db.scalar(
            select(AnalysisJob)
            .where(AnalysisJob.recording_asset_id == existing_asset.id, AnalysisJob.profile_id == profile.id)
            .order_by(AnalysisJob.created_at.desc())
            .limit(1)
        )
        # 旧文件丢失或截断时，保留这次完整上传的副本，不覆盖旧路径。
        if _recording_has_expected_size(Path(existing_asset.file_path), size_bytes):
            _remove_file_safely(str(dest))
        else:
            existing_asset.file_path = str(dest)
        existing_asset.size_bytes = size_bytes
        if existing_job and _can_reuse_recording_job(existing_job):
            if db.is_modified(existing_asset):
                db.commit()
            return RecordingUploadResponse(
                asset_id=existing_asset.id,
                profile_id=profile.id,
                job_id=existing_job.id,
                file_hash=file_hash,
                size_bytes=existing_asset.size_bytes,
            )
        asset = existing_asset
    else:
        asset = RecordingAsset(
            profile_id=profile.id,
            file_name=file.filename,
            file_path=str(dest),
            file_hash=file_hash,
            size_bytes=size_bytes,
        )
        db.add(asset)
        db.flush()

    job = AnalysisJob(
        profile_id=profile.id,
        recording_asset_id=asset.id,
        status='queued',
        current_stage='upload',
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    return RecordingUploadResponse(
        asset_id=asset.id,
        profile_id=profile.id,
        job_id=job.id,
        file_hash=file_hash,
        size_bytes=asset.size_bytes,
    )


@router.delete('/assets/recordings/{asset_id}', response_model=AssetDeleteResponse)
def delete_recording(asset_id: str, db: Session = Depends(get_db_session)):
    profile = _ensure_current_profile(db)
    asset = db.scalar(
        select(RecordingAsset).where(RecordingAsset.id == asset_id, RecordingAsset.profile_id == profile.id)
    )
    if not asset:
        raise HTTPException(status_code=404, detail='recording asset not found')

    report_ids = db.scalars(
        select(RetroReport.id).where(RetroReport.recording_asset_id == asset.id)
    ).all()

    if report_ids:
        db.execute(delete(ResumeSuggestion).where(ResumeSuggestion.report_id.in_(report_ids)))

    db.execute(delete(TranscriptSegment).where(TranscriptSegment.recording_asset_id == asset.id))
    db.execute(delete(InterviewTurn).where(InterviewTurn.recording_asset_id == asset.id))
    db.execute(delete(AnalysisJob).where(AnalysisJob.recording_asset_id == asset.id))
    db.execute(delete(RetroReport).where(RetroReport.recording_asset_id == asset.id))
    db.execute(delete(MockInterviewSession).where(MockInterviewSession.source_recording_id == asset.id))

    _remove_file_safely(asset.file_path)
    _remove_recording_side_dirs(asset.file_path)
    db.delete(asset)
    db.commit()
    return AssetDeleteResponse(deleted=True, asset_id=asset_id)


@router.get('/jobs/{job_id}', response_model=JobStatusResponse)
def get_job(job_id: str, db: Session = Depends(get_db_session)):
    # 任务轮询接口：前端通过它刷新状态、阶段、ETA。
    job = db.scalar(select(AnalysisJob).where(AnalysisJob.id == job_id))
    if not job:
        raise HTTPException(status_code=404, detail='job not found')

    parsed = _json_loads(job.detail_json, {})
    detail = parsed if isinstance(parsed, dict) else {}

    progress = _progress_percent(job.status, job.current_stage)
    stage_baseline = _build_stage_duration_baseline(db, job.profile_id)

    return JobStatusResponse(
        job_id=job.id,
        status=job.status,
        current_stage=job.current_stage,
        retry_count=job.retry_count,
        progress_percent=progress,
        eta_seconds=_estimate_eta_seconds(job, stage_baseline, progress),
        error_message=job.error_message or '',
        stage_details=detail.get('stage_details', {}),
        provider_backends=detail.get('provider_backends', {}),
        timing_ms_total=detail.get('timing_ms_total'),
    )


@router.get('/reports/{recording_id}')
def get_report(recording_id: str, db: Session = Depends(get_db_session)):
    report = db.scalar(select(RetroReport).where(RetroReport.recording_asset_id == recording_id))
    if not report:
        raise HTTPException(status_code=404, detail='report not found')
    payload = _json_loads(report.report_json, {})
    return report_for_display(payload if isinstance(payload, dict) else {})


@router.get('/reports/{recording_id}/notes')
def get_report_notes(recording_id: str, db: Session = Depends(get_db_session)):
    report = db.scalar(select(RetroReport).where(RetroReport.recording_asset_id == recording_id))
    if not report:
        raise HTTPException(status_code=404, detail='report not found')
    payload = _json_loads(report.report_json, {})
    markdown = render_report_notes_markdown(payload if isinstance(payload, dict) else {})
    return Response(content=markdown, media_type='text/markdown; charset=utf-8')


_MOCK_ALLOWED_TOPICS = {'general', 'backend', 'database', 'system-design', 'reliability', 'rag'}

_MOCK_FOCUS_LABEL = {
    'basic_knowledge': '基础知识',
    'project_experience': '项目经历',
    'internship_experience': '实习经历',
}

_MOCK_DIFFICULTY_LABEL = {
    'easy': '简单',
    'medium': '中等',
    'hard': '困难',
}

_MOCK_CONVERGENCE_LABEL = {
    'convergent': '收敛',
    'divergent': '发散',
}

_MOCK_INTERVIEW_TYPE_LABEL = {
    'technical': '技术面',
    'hr': 'HR面',
    'mixed': '综合面',
}


def _mock_fallback_pool(interview_type: str) -> list[tuple[str, str]]:
    pools = {
        'technical': [
            ('请结合一个真实项目，说明你如何做技术选型，并给出最终权衡。', 'backend'),
            ('如果线上出现性能瓶颈，你会如何定位并验证优化效果？', 'system-design'),
            ('请举例说明你在数据一致性或幂等性上的一次处理方案。', 'reliability'),
        ],
        'hr': [
            ('请介绍一次你在团队协作中处理分歧的经历，以及你的反思。', 'general'),
            ('面对高压和不确定需求时，你通常如何安排优先级？', 'general'),
            ('请分享一次你主动推动问题闭环的经历。', 'general'),
        ],
        'mixed': [
            ('请结合真实项目，说明一次关键技术决策及权衡。', 'backend'),
            ('请讲一次你在跨团队协作中遇到的挑战及解决方式。', 'general'),
            ('如果需要在短时间内上线新功能，你会如何控制质量风险？', 'reliability'),
        ],
    }
    pool = pools.get(interview_type, [])
    if pool:
        return pool
    return [('请结合你的真实项目，说明一次关键技术决策及权衡。', 'backend')]


def _expand_questions_with_fallback(questions: list[dict], desired_count: int, interview_type: str, source_id: str) -> list[dict]:
    rows = list(questions)
    if desired_count <= 0:
        return rows
    if len(rows) >= desired_count:
        return rows[:desired_count]

    pool = _mock_fallback_pool(interview_type)
    for idx in range(len(rows), desired_count):
        prompt_text, topic_tag = pool[idx % len(pool)]
        rows.append(
            {
                'question_id': str(uuid.uuid4()),
                'prompt': prompt_text,
                'intent': 'deep-dive',
                'topic_tag': topic_tag,
                'evidence': [make_evidence('recording', source_id, f'fallback-{idx + 1}', '兜底补齐题目')],
            }
        )

    return rows


def _mock_cache_key(payload: dict[str, object]) -> str:
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(raw.encode('utf-8')).hexdigest()[:32]


def _mock_task_record_stage(detail: dict[str, object], stage: str, started_at: float, backend: str, **extra: object) -> None:
    stage_details = detail.setdefault('stage_details', {})
    if not isinstance(stage_details, dict):
        stage_details = {}
        detail['stage_details'] = stage_details
    stage_details[stage] = {
        'backend': backend,
        'duration_ms': int((perf_counter() - started_at) * 1000),
        **extra,
    }


def _normalize_mock_options(raw_options: object) -> dict[str, object]:
    options = raw_options if isinstance(raw_options, dict) else {}

    focus_raw = options.get('question_focus', [])
    focus_values: list[str] = []
    if isinstance(focus_raw, list):
        for item in focus_raw:
            value = str(item or '').strip()
            if value in _MOCK_FOCUS_LABEL and value not in focus_values:
                focus_values.append(value)
    if not focus_values:
        focus_values = ['basic_knowledge', 'project_experience']

    count_raw = options.get('question_count', 10)
    try:
        question_count = int(count_raw)
    except Exception:
        question_count = 10
    question_count = max(5, min(question_count, 30))

    difficulty = str(options.get('difficulty', 'medium') or 'medium').strip()
    if difficulty not in _MOCK_DIFFICULTY_LABEL:
        difficulty = 'medium'

    convergence = str(options.get('convergence', 'convergent') or 'convergent').strip()
    if convergence not in _MOCK_CONVERGENCE_LABEL:
        convergence = 'convergent'

    interview_type = str(options.get('interview_type', 'technical') or 'technical').strip()
    if interview_type not in _MOCK_INTERVIEW_TYPE_LABEL:
        interview_type = 'technical'

    return {
        'question_focus': focus_values,
        'question_count': question_count,
        'difficulty': difficulty,
        'convergence': convergence,
        'interview_type': interview_type,
    }


def _normalize_mock_topic(value: str) -> str:
    topic = str(value or '').strip().lower()
    if topic in _MOCK_ALLOWED_TOPICS:
        return topic
    if any(token in topic for token in ('数据库', 'sql', 'mysql', 'clickhouse')):
        return 'database'
    if any(token in topic for token in ('可靠', '幂等', '重试', '稳定')):
        return 'reliability'
    if any(token in topic for token in ('架构', '并发', '吞吐')):
        return 'system-design'
    if any(token in topic for token in ('rag', '检索增强', '向量')):
        return 'rag'
    if any(token in topic for token in ('后端', 'api', 'redis', 'kafka', 'java')):
        return 'backend'
    return 'general'


def _generate_mock_questions_with_llm(
    profile_id: str,
    recording_ids: list[str],
    resume_payload: dict,
    report_payloads: list[dict],
    options: dict[str, object],
    question_bank: list[dict[str, str]],
) -> list[dict]:
    llm = registry.bundle().llm
    chat_fn = getattr(llm, '_chat_json', None)
    if not callable(chat_fn):
        return []

    qa_samples: list[dict[str, str]] = []
    for report in report_payloads:
        rec_id = str(report.get('recording_id', ''))
        if recording_ids and rec_id not in recording_ids:
            continue
        pairs = report.get('qa_pairs', [])
        if not isinstance(pairs, list):
            continue
        for qa in pairs[:10]:
            if not isinstance(qa, dict):
                continue
            qa_samples.append(
                {
                    'recording_id': rec_id,
                    'question': str(qa.get('question', '')).strip(),
                    'answer': str(qa.get('answer', '')).strip()[:220],
                    'topic_tag': str(qa.get('topic_tag', 'general')).strip(),
                }
            )

    if not qa_samples and not question_bank:
        return []

    resume_summary = str(resume_payload.get('summary', '')).strip()
    resume_topics = resume_payload.get('topics', [])
    if not isinstance(resume_topics, list):
        resume_topics = []

    focus_values = options.get('question_focus', ['basic_knowledge', 'project_experience'])
    if not isinstance(focus_values, list):
        focus_values = ['basic_knowledge', 'project_experience']
    focus_values = [str(item) for item in focus_values if str(item) in _MOCK_FOCUS_LABEL]
    if not focus_values:
        focus_values = ['basic_knowledge', 'project_experience']
    focus_labels = [_MOCK_FOCUS_LABEL[item] for item in focus_values]

    question_count_raw = options.get('question_count', 10)
    try:
        question_count = int(question_count_raw)
    except Exception:
        question_count = 10
    question_count = max(5, min(question_count, 30))

    difficulty = str(options.get('difficulty', 'medium') or 'medium')
    if difficulty not in _MOCK_DIFFICULTY_LABEL:
        difficulty = 'medium'

    convergence = str(options.get('convergence', 'convergent') or 'convergent')
    if convergence not in _MOCK_CONVERGENCE_LABEL:
        convergence = 'convergent'

    interview_type = str(options.get('interview_type', 'technical') or 'technical')
    if interview_type not in _MOCK_INTERVIEW_TYPE_LABEL:
        interview_type = 'technical'

    convergence_hint = (
        '优先围绕候选人的核心项目深入追问同一条技术主线，题目之间保持强连续性。'
        if convergence == 'convergent'
        else '题目尽量覆盖不同主题与场景，增加横向广度，不要集中在单一技术点。'
    )
    interview_hint = {
        'technical': '以技术细节与系统设计为主，保留少量沟通表达类问题。',
        'hr': '以行为面、协作沟通、职业动机为主，避免过深技术细节。',
        'mixed': '技术问题与行为问题均衡分布，兼顾深度与表达。',
    }.get(interview_type, '以技术细节与系统设计为主，保留少量沟通表达类问题。')

    prompt = (
        f'你是模拟面试出题助手。请结合候选人简历与真实面经问答，生成 {question_count} 道模拟面试题。\n'
        '返回严格 JSON：{"questions":[{"prompt":"...","topic_tag":"backend","intent":"deep-dive"}]}\n'
        '要求：\n'
        '1) 题目必须贴合候选人真实经历，避免空泛。\n'
        '2) 结合以下出题参数，保证题目方向、难度与风格一致。\n'
        '3) topic_tag 仅允许 general/backend/database/system-design/reliability/rag。\n'
        '4) 输出简体中文，不要解释过程。\n\n'
        f'profile_id={profile_id}\n'
        f'question_count={question_count}\n'
        f'question_focus={json.dumps(focus_values, ensure_ascii=False)}\n'
        f'question_focus_labels={json.dumps(focus_labels, ensure_ascii=False)}\n'
        f'difficulty={difficulty} ({_MOCK_DIFFICULTY_LABEL[difficulty]})\n'
        f'convergence={convergence} ({_MOCK_CONVERGENCE_LABEL[convergence]})\n'
        f'convergence_hint={convergence_hint}\n'
        f'interview_type={interview_type} ({_MOCK_INTERVIEW_TYPE_LABEL[interview_type]})\n'
        f'interview_hint={interview_hint}\n'
        f'resume_summary={resume_summary[:320]}\n'
        f'resume_topics={json.dumps(resume_topics[:20], ensure_ascii=False)}\n'
        f'qa_samples={json.dumps(qa_samples[:30], ensure_ascii=False)}\n'
        f'reference_questions={json.dumps(question_bank[:40], ensure_ascii=False)}'
    )

    raw = chat_fn(
        [
            {'role': 'system', 'content': '你是面试题生成器，只输出 JSON。'},
            {'role': 'user', 'content': prompt},
        ],
        temperature=0.2,
        response_format={'type': 'json_object'},
    )
    parsed = _extract_json_object(raw or '')
    if not isinstance(parsed, dict):
        return []

    rows = parsed.get('questions', [])
    if not isinstance(rows, list):
        return []

    source_id = recording_ids[0] if recording_ids else (qa_samples[0].get('recording_id') if qa_samples else '')
    source_type = 'recording'
    if not source_id and question_bank:
        source_id = str(question_bank[0].get('source_id', ''))
        source_type = 'question_asset'
    questions: list[dict] = []
    for idx, row in enumerate(rows[:question_count], start=1):
        if not isinstance(row, dict):
            continue
        prompt_text = str(row.get('prompt', '')).strip()
        if len(prompt_text) < 8:
            continue
        topic = _normalize_mock_topic(str(row.get('topic_tag', 'general')))
        intent = str(row.get('intent', 'deep-dive')).strip() or 'deep-dive'
        questions.append(
            {
                'question_id': str(uuid.uuid4()),
                'prompt': prompt_text,
                'intent': intent,
                'topic_tag': topic,
                'evidence': [make_evidence(source_type, source_id, f'llm-mock-{idx}', '基于简历、真实问答与知识库生成')],
            }
        )
    return questions


def _complete_mock_task(
    db: Session,
    task: MockGenerationTask,
    response: MockGenerateResponse,
    detail: dict,
    started_at: float,
    stage: str,
) -> MockGenerateResponse:
    # 新会话与任务的完成标记共用同一事务，缓存命中也走相同的完成流程。
    detail['result_session_id'] = response.session_id
    detail['timing_ms_total'] = int((perf_counter() - started_at) * 1000)
    task.detail_json = json.dumps(detail, ensure_ascii=False)
    task.status = 'completed'
    task.current_stage = stage
    task.result_session_id = response.session_id
    task.error_message = ''
    db.commit()
    return response


def _store_mock_session(
    db: Session,
    task: MockGenerationTask,
    detail: dict,
    started_at: float,
    *,
    title: str,
    source_recording_id: str,
    questions: list[dict],
) -> MockGenerateResponse:
    store_stage_started = perf_counter()
    session = MockInterviewSession(
        profile_id=task.profile_id,
        source_recording_id=source_recording_id,
        title=title,
        questions_json=json.dumps(questions, ensure_ascii=False),
    )
    db.add(session)
    db.flush()
    response = MockGenerateResponse(session_id=session.id, profile_id=task.profile_id, questions=questions)
    _mock_task_record_stage(
        detail, 'mock_store', store_stage_started, 'local-db',
        session_id=response.session_id,
    )
    return _complete_mock_task(db, task, response, detail, started_at, 'mock_store')


@router.post('/mock-sessions/generate', response_model=MockGenerateResponse)
def generate_mock(payload: MockGenerateRequest, db: Session = Depends(get_db_session)):
    options = _normalize_mock_options(payload.options.model_dump())
    desired_count = int(options.get('question_count', 10))
    interview_type = str(options.get('interview_type', 'technical'))

    cache_payload = {
        'profile_id': payload.profile_id,
        'recording_ids': sorted({str(item) for item in payload.recording_ids if str(item).strip()}),
        'question_asset_ids': sorted({str(item) for item in payload.question_asset_ids if str(item).strip()}),
        'options': options,
    }
    cache_key = _mock_cache_key(cache_payload)

    task = MockGenerationTask(
        profile_id=payload.profile_id,
        status='processing',
        current_stage='mock_prepare',
        cache_key=cache_key,
        title='模拟题生成任务',
        request_json=json.dumps(cache_payload, ensure_ascii=False),
        detail_json=json.dumps({'stage_details': {}}, ensure_ascii=False),
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    try:
        cache_stage_started = perf_counter()
        cache_title = f'cache:{cache_key}'
        cached_session = db.scalar(
            select(MockInterviewSession)
            .where(MockInterviewSession.profile_id == payload.profile_id, MockInterviewSession.title == cache_title)
            .order_by(MockInterviewSession.created_at.desc())
        )

        detail = _json_loads(task.detail_json, {})
        if not isinstance(detail, dict):
            detail = {'stage_details': {}}

        if cached_session:
            cached_questions = _json_loads(cached_session.questions_json, [])
            if isinstance(cached_questions, list) and cached_questions:
                questions = _expand_questions_with_fallback(
                    cached_questions,
                    desired_count,
                    interview_type,
                    payload.recording_ids[0] if payload.recording_ids else '',
                )[:desired_count]
                try:
                    response = MockGenerateResponse(
                        session_id=cached_session.id, profile_id=payload.profile_id, questions=questions
                    )
                except ValidationError:
                    # 旧缓存不满足当前结构时重新生成，保留用户原始记录。
                    pass
                else:
                    _mock_task_record_stage(
                        detail, 'mock_cache_lookup', cache_stage_started, 'session-cache',
                        cache_hit=True, question_count=min(len(cached_questions), desired_count),
                    )
                    if len(cached_questions) < desired_count:
                        # 补题会产生新题号。保存为新会话，追问时才能按题号读到原文。
                        return _store_mock_session(
                            db, task, detail, cache_stage_started, title=cache_title,
                            source_recording_id=cached_session.source_recording_id, questions=questions,
                        )
                    return _complete_mock_task(db, task, response, detail, cache_stage_started, 'mock_cache_hit')

        _mock_task_record_stage(detail, 'mock_cache_lookup', cache_stage_started, 'session-cache', cache_hit=False)
        task.detail_json = json.dumps(detail, ensure_ascii=False)
        task.current_stage = 'mock_generate'
        db.add(task)
        db.commit()

        reports = db.scalars(
            select(RetroReport)
            .where(RetroReport.profile_id == payload.profile_id)
            .order_by(RetroReport.created_at.desc())
            .limit(8)
        ).all()

        report_payloads: list[dict] = []
        for rep in reports:
            data = _json_loads(rep.report_json, {})
            if isinstance(data, dict):
                report_payloads.append(data)

        resume_payload = _latest_resume_payload(db, payload.profile_id)
        question_bank = _question_bank_payloads(db, payload.profile_id, payload.question_asset_ids)

        generate_stage_started = perf_counter()
        questions = _generate_mock_questions_with_llm(
            payload.profile_id,
            payload.recording_ids,
            resume_payload,
            report_payloads,
            options,
            question_bank,
        )

        source_recording_id = payload.recording_ids[0] if payload.recording_ids else ''
        if not questions:
            seed_questions: list[dict] = []
            for data in report_payloads:
                source_recording_id = str(data.get('recording_id', source_recording_id))
                seeds = data.get('mock_seed', [])
                if isinstance(seeds, list):
                    seed_questions.extend(seeds)

            questions = filter_questions_by_resources(seed_questions, set(payload.recording_ids))

        if not questions and question_bank:
            usable_bank = [item for item in question_bank if str(item.get('question', '')).strip()]
            questions = []
            for idx in range(desired_count):
                if not usable_bank:
                    break
                item = usable_bank[idx % len(usable_bank)]
                prompt_text = _knowledge_item_to_prompt(str(item.get('question', '')).strip())
                topic_tag = _normalize_mock_topic(guess_topic(prompt_text, prompt_text))
                source_id = str(item.get('source_id', ''))
                questions.append(
                    {
                        'question_id': str(uuid.uuid4()),
                        'prompt': prompt_text,
                        'intent': 'deep-dive',
                        'topic_tag': topic_tag,
                        'evidence': [make_evidence('question_asset', source_id, f'question-bank-{idx + 1}', '基于知识库条目生成')],
                    }
                )

        questions = _expand_questions_with_fallback(questions, desired_count, interview_type, source_recording_id)[:desired_count]

        _mock_task_record_stage(
            detail,
            'mock_generate',
            generate_stage_started,
            'llm-or-fallback',
            question_count=len(questions),
            question_bank_count=len(question_bank),
        )

        return _store_mock_session(
            db, task, detail, cache_stage_started, title=cache_title,
            source_recording_id=source_recording_id, questions=questions,
        )
    except Exception as exc:
        # 数据库失败后需要回滚才能写入错误状态，避免在任务详情中保存 SQL 参数或原始题目。
        db.rollback()
        if isinstance(exc, SQLAlchemyError):
            message = '模拟面试数据读写失败，请稍后重试'
        elif isinstance(exc, ValidationError):
            message = '模拟题格式无效，请重新生成'
        else:
            message = str(exc)
        failed_detail = _json_loads(task.detail_json, {})
        if not isinstance(failed_detail, dict):
            failed_detail = {'stage_details': {}}
        failed_detail['last_error'] = message
        task.detail_json = json.dumps(failed_detail, ensure_ascii=False)
        task.status = 'failed'
        task.current_stage = 'mock_generate'
        task.error_message = message
        db.add(task)
        db.commit()
        raise



@router.post('/mock-sessions/{session_id}/followups', response_model=FollowupResponse)
def generate_followups(session_id: str, payload: FollowupRequest, db: Session = Depends(get_db_session)):
    session_row = db.scalar(select(MockInterviewSession).where(MockInterviewSession.id == session_id))
    if not session_row:
        raise HTTPException(status_code=404, detail='mock session not found')

    questions = _json_loads(session_row.questions_json, [])
    if isinstance(questions, list) and payload.question_id.strip():
        for question in questions:
            if not isinstance(question, dict) or question.get('question_id') != payload.question_id:
                continue
            prompt = question.get('prompt')
            if not isinstance(prompt, str) or not prompt.strip():
                raise HTTPException(status_code=422, detail='mock question has no prompt')
            followups = registry.bundle().llm.generate_followups(
                prompt, payload.candidate_answer, {'session_id': session_row.id}
            )
            return FollowupResponse(
                session_id=session_row.id, question_id=question['question_id'], followups=followups
            )
    raise HTTPException(status_code=404, detail='mock question not found')


@router.get('/dashboard/current')
def dashboard_current(db: Session = Depends(get_db_session)):
    profile = _ensure_current_profile(db)

    jobs = db.scalars(
        select(AnalysisJob)
        .where(AnalysisJob.profile_id == profile.id)
        .order_by(AnalysisJob.created_at.desc())
        .limit(5)
    ).all()

    latest_report = db.scalar(
        select(RetroReport)
        .where(RetroReport.profile_id == profile.id)
        .order_by(RetroReport.created_at.desc())
    )

    weak_points = []
    if latest_report:
        payload = _json_loads(latest_report.report_json, {})
        if isinstance(payload, dict):
            for item in report_for_display(payload)['review']['items']:
                if item['category'] == 'improvement':
                    weak_points.append(item.get('title', ''))

    return {
        'profile': _to_profile_response(db, profile).model_dump(),
        'recent_jobs': [
            {
                'job_id': row.id,
                'status': row.status,
                'stage': row.current_stage,
                'created_at': _as_utc_iso(row.created_at),
            }
            for row in jobs
        ],
        'recent_weak_points': weak_points[:5],
    }
