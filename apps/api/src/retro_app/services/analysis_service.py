from __future__ import annotations

from datetime import datetime
from difflib import SequenceMatcher
import json
import re
from time import perf_counter
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from retro_app.core.config import settings
from retro_app.models.entities import (
    AnalysisJob,
    RecordingAsset,
    ResumeAsset,
    TranscriptSegment,
    InterviewTurn,
    RetroReport,
    ResumeSuggestion,
)
from retro_app.plugins.base import PluginBundle
from retro_app.services.evidence import make_evidence
from retro_app.services.domain_glossary import glossary_prompt_hint, normalize_domain_terms
from retro_app.services.transcript_postprocess import postprocess_transcript_segments
from retro_app.services.mock_generation import generate_mock_seed
from retro_app.services.structuring import guess_topic


STAGES = ['upload', 'transcribe', 'structure', 'synthesize', 'link', 'mock_seed']



def _set_stage(job: AnalysisJob, stage: str, status: str = 'processing') -> None:
    job.current_stage = stage
    job.status = status


def _read_job_detail(job: AnalysisJob) -> dict:
    try:
        parsed = json.loads(job.detail_json or '{}')
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        return {}


def _write_job_detail(job: AnalysisJob, payload: dict) -> None:
    job.detail_json = json.dumps(payload, ensure_ascii=False)


def _provider_backend(provider: object, fallback: str) -> str:
    backend = getattr(provider, 'last_backend', '')
    return str(backend) if backend else fallback


def _provider_error(provider: object) -> str:
    error = getattr(provider, 'last_error', '')
    return str(error).strip() if error else ''


def _is_real_asr_backend(asr_backend: str) -> bool:
    backend = (asr_backend or '').lower()
    blocked = ['dummy', 'fallback', 'unavailable', 'error', 'empty', 'no-key']
    return not any(token in backend for token in blocked)


class StrictRealQAError(RuntimeError):
    """Raised when strict_real_qa is enabled but ASR falls back to non-real backend."""


# 记录每个阶段的耗时与后端来源，供前端进度/回归分析使用。
def _record_stage(
    job: AnalysisJob,
    stage: str,
    started_at: float,
    backend: str,
    **extra: object,
) -> None:
    detail = _read_job_detail(job)
    stage_details = detail.setdefault('stage_details', {})
    stage_details[stage] = {
        'backend': backend,
        'duration_ms': int((perf_counter() - started_at) * 1000),
        **extra,
    }

    key_map = {
        'transcribe': 'asr',
        'synthesize': 'report_synthesizer',
        'structure': 'qa_structurer',
    }
    mapped_key = key_map.get(stage)
    if mapped_key:
        provider_backends = detail.setdefault('provider_backends', {})
        provider_backends[mapped_key] = backend

    detail['updated_at'] = datetime.utcnow().isoformat()
    _write_job_detail(job, detail)


def _set_provider_backend(job: AnalysisJob, provider_key: str, backend: str) -> None:
    detail = _read_job_detail(job)
    provider_backends = detail.setdefault('provider_backends', {})
    provider_backends[provider_key] = backend
    detail['updated_at'] = datetime.utcnow().isoformat()
    _write_job_detail(job, detail)


def _extract_json_object(raw_text: str) -> dict | None:
    text = (raw_text or '').strip()
    if not text:
        return None

    fenced = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text, re.I)
    if fenced:
        text = fenced.group(1).strip()

    payloads = [text]
    if '{' in text and '}' in text:
        payloads.append(text[text.find('{') : text.rfind('}') + 1])

    for payload in payloads:
        if not payload:
            continue
        try:
            parsed = json.loads(payload)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            continue
    return None


def _compact_text_for_match(text: str) -> str:
    return re.sub(r'[^0-9a-zA-Z一-鿿]+', '', (text or '')).lower()


def _is_grounded_edit(original: str, edited: str) -> bool:
    source = _compact_text_for_match(original)
    target = _compact_text_for_match(edited)
    if len(source) < 4 or len(target) < 4:
        return False

    ratio = SequenceMatcher(None, source, target).ratio()
    if ratio >= 0.45:
        return True

    return source in target or target in source


# 对结构化后的问答做“保守润色”：只修标点/明显错词，不改事实。
def _polish_qa_pairs_with_llm(
    qa_pairs: list[dict],
    llm_provider: object,
    resume_payload: dict | None = None,
    batch_size: int = 8,
) -> tuple[list[dict], str, int]:
    if not qa_pairs:
        return qa_pairs, 'disabled-empty', 0

    chat_fn = getattr(llm_provider, '_chat_json', None)
    if not callable(chat_fn):
        return qa_pairs, 'disabled-no-llm', 0

    if batch_size <= 0:
        batch_size = 8

    resume_payload = resume_payload or {}
    resume_summary = str(resume_payload.get('summary', '')).strip()
    resume_topics = resume_payload.get('topics', [])
    if not isinstance(resume_topics, list):
        resume_topics = []

    polished: list[dict] = []
    changed_count = 0
    batch_backends: list[str] = []
    success_batches = 0

    for start_idx in range(0, len(qa_pairs), batch_size):
        batch = qa_pairs[start_idx : start_idx + batch_size]
        payload = [
            {
                'question_index': row.get('question_index', start_idx + idx + 1),
                'question': str(row.get('question', '')),
                'answer': str(row.get('answer', '')),
                'topic_tag': str(row.get('topic_tag', 'general')),
            }
            for idx, row in enumerate(batch)
        ]

        prompt = (
            '请对下面的面试问答做“保守纠错”。\n'
            '目标：修复标点、断句、明显同音错字/术语误写；不要改变事实。\n'
            '约束：\n'
            '1) 禁止新增、删除或臆造技术细节。\n'
            '2) 仅在“非常确定”时，才能基于候选人背景做术语纠错。\n'
            '3) 输出严格 JSON：{"qa_pairs":[{"question_index":1,"question":"...","answer":"..."}]}.\n'
            '4) 输出简体中文。\n\n'
            f'candidate_profile_summary={resume_summary[:280]}\n'
            f'candidate_topics={json.dumps(resume_topics[:20], ensure_ascii=False)}\n'
            f'domain_glossary={glossary_prompt_hint(120)}\n'
            f'input={json.dumps(payload, ensure_ascii=False)}'
        )

        raw = chat_fn(
            [
                {'role': 'system', 'content': '你是中文面试转写纠错器，只输出 JSON。'},
                {'role': 'user', 'content': prompt},
            ],
            temperature=0.0,
            response_format={'type': 'json_object'},
        )

        llm_backend = str(getattr(llm_provider, 'last_backend', 'unknown') or 'unknown')
        if not raw:
            batch_backends.append(f'no-response:{llm_backend}')
            polished.extend(batch)
            continue

        parsed = _extract_json_object(raw)
        if not parsed:
            batch_backends.append(f'invalid-json:{llm_backend}')
            polished.extend(batch)
            continue

        rows = parsed.get('qa_pairs')
        if not isinstance(rows, list) or len(rows) != len(batch):
            batch_backends.append(f'length-mismatch:{llm_backend}')
            polished.extend(batch)
            continue

        success_batches += 1
        batch_backends.append(f'ok:{llm_backend}')
        for original, candidate in zip(batch, rows):
            if not isinstance(candidate, dict):
                polished.append(original)
                continue

            q_new = normalize_domain_terms(str(candidate.get('question', '')).strip())
            a_new = normalize_domain_terms(str(candidate.get('answer', '')).strip())
            q_old = str(original.get('question', '')).strip()
            a_old = str(original.get('answer', '')).strip()

            if not q_new or not a_new:
                polished.append(original)
                continue

            if len(q_new) > max(len(q_old) * 2, len(q_old) + 48):
                polished.append(original)
                continue
            if len(a_new) > max(len(a_old) * 2, len(a_old) + 220):
                polished.append(original)
                continue

            if not _is_grounded_edit(q_old, q_new) or not _is_grounded_edit(a_old, a_new):
                polished.append(original)
                continue

            row = original.copy()
            row['question'] = q_new
            row['answer'] = a_new
            polished.append(row)
            if q_new != q_old or a_new != a_old:
                changed_count += 1

    backend_summary = '|'.join(batch_backends[:12])
    if success_batches == 0:
        return qa_pairs, f'fallback-no-success:{backend_summary}', 0

    return polished, f'llm-polish-batched:{backend_summary}', changed_count


_ALLOWED_TOPICS = {'general', 'backend', 'database', 'system-design', 'reliability', 'rag'}
_QUESTION_TOKENS = ('吗', '？', '?', '为什么', '怎么', '如何', '是不是', '能不能', '请问', '介绍一下')


def _normalize_sentence(text: str) -> str:
    return re.sub(r'\s+', ' ', str(text or '')).strip()


def _looks_like_question(text: str) -> bool:
    cleaned = _normalize_sentence(text)
    if not cleaned:
        return False
    if '？' in cleaned or '?' in cleaned:
        return True
    return any(token in cleaned for token in _QUESTION_TOKENS)


def _split_leading_sentence(text: str) -> tuple[str, str]:
    cleaned = _normalize_sentence(text)
    if not cleaned:
        return '', ''
    match = re.match(r'^(.{1,80}?[。！？\?])\s*(.*)$', cleaned)
    if not match:
        return '', cleaned
    return match.group(1).strip(), match.group(2).strip()


def _ensure_terminal_punctuation(text: str, is_question: bool) -> str:
    cleaned = _normalize_sentence(text)
    if not cleaned:
        return cleaned
    if cleaned.endswith(('。', '！', '？', '!', '?')):
        return cleaned
    return f"{cleaned}{'？' if is_question else '。'}"


def _repair_qa_pairs(qa_pairs: list[dict]) -> tuple[list[dict], int]:
    repaired: list[dict] = []
    seen: set[str] = set()
    changed = 0

    for row in qa_pairs:
        original_q = _normalize_sentence(row.get('question', ''))
        original_a = _normalize_sentence(row.get('answer', ''))
        if not original_q or not original_a:
            continue

        question = original_q
        answer = original_a

        # 如果回答开头仍像一个提问，说明切分边界偏移，将这句并回问题。
        lead, tail = _split_leading_sentence(answer)
        if lead and tail and _looks_like_question(lead) and len(tail) >= 8:
            question = _normalize_sentence(f'{question} {lead}')
            answer = tail

        question = normalize_domain_terms(_ensure_terminal_punctuation(question, is_question=True))
        answer = normalize_domain_terms(_ensure_terminal_punctuation(answer, is_question=False))

        if len(question) < 5 or len(answer) < 8:
            continue

        topic_tag = str(row.get('topic_tag', 'general')).strip() or 'general'
        if topic_tag not in _ALLOWED_TOPICS:
            topic_tag = 'general'
        if topic_tag == 'general':
            topic_tag = guess_topic(question, answer)

        signature = _compact_text_for_match(f'{question[:64]}::{answer[:128]}')
        if not signature or signature in seen:
            continue
        seen.add(signature)

        new_row = row.copy()
        new_row['question'] = question
        new_row['answer'] = answer
        new_row['topic_tag'] = topic_tag
        repaired.append(new_row)

        if question != original_q or answer != original_a or topic_tag != str(row.get('topic_tag', 'general')):
            changed += 1

    return repaired, changed


def _resume_payload(db: Session, profile_id: str) -> dict:
    resume = db.scalar(
        select(ResumeAsset)
        .where(ResumeAsset.profile_id == profile_id)
        .order_by(ResumeAsset.created_at.desc())
    )
    if not resume:
        return {'summary': '', 'sections': [], 'topics': []}
    try:
        return json.loads(resume.extracted_json)
    except json.JSONDecodeError:
        return {'summary': '', 'sections': [], 'topics': []}


def _save_segments(db: Session, job: AnalysisJob, recording: RecordingAsset, segments: list[dict]) -> None:
    db.execute(delete(TranscriptSegment).where(TranscriptSegment.analysis_job_id == job.id))
    for seg in segments:
        db.add(
            TranscriptSegment(
                profile_id=job.profile_id,
                recording_asset_id=recording.id,
                analysis_job_id=job.id,
                speaker=seg.get('speaker', 'candidate'),
                start_sec=int(seg.get('start_sec', 0)),
                end_sec=int(seg.get('end_sec', 0)),
                text=seg.get('text', ''),
            )
        )


def _save_turns(db: Session, profile_id: str, recording_id: str, turns: list[dict]) -> list[dict]:
    db.execute(delete(InterviewTurn).where(InterviewTurn.recording_asset_id == recording_id))
    stored = []
    for idx, turn in enumerate(turns, start=1):
        start_sec = int(turn.get('start_sec', 0) or 0)
        end_sec = int(turn.get('end_sec', start_sec + 1) or (start_sec + 1))
        if end_sec <= start_sec:
            end_sec = start_sec + 1
        evidence_anchor = f't={start_sec}-{end_sec}'
        evidence = [
            make_evidence('recording', recording_id, evidence_anchor, turn.get('question', '')[:180]),
        ]
        row = InterviewTurn(
            profile_id=profile_id,
            recording_asset_id=recording_id,
            turn_index=idx,
            question=turn.get('question', ''),
            answer=turn.get('answer', ''),
            topic_tag=turn.get('topic_tag', 'general'),
            evidence_json=json.dumps(evidence, ensure_ascii=False),
        )
        db.add(row)
        stored.append(
            {
                'question_index': idx,
                'question': row.question,
                'answer': row.answer,
                'topic_tag': row.topic_tag,
                'evidence': evidence,
            }
        )
    return stored


def _build_resume_suggestions(report_id: str, profile_id: str, recording_id: str, resume_payload: dict, qa_pairs: list[dict]) -> list[dict]:
    sections = resume_payload.get('sections', [])
    picks = []
    for idx, sec in enumerate(sections[:3], start=1):
        topic = qa_pairs[idx - 1]['topic_tag'] if len(qa_pairs) >= idx else 'backend'
        suggestion = {
            'resume_section_id': sec.get('resume_section_id', f'section-{idx}'),
            'issue_source': f'问题#{idx}（主题：{topic}）',
            'linked_experience': sec.get('title', '项目经历'),
            'suggested_rewrite': f'本段建议补充至少1个量化指标，并说明1个与{topic}相关的技术取舍。',
            'evidence': [make_evidence('recording', recording_id, f'question-{idx}', qa_pairs[idx - 1]['question'] if len(qa_pairs) >= idx else '')],
        }
        picks.append(suggestion)
    return picks


# 录屏分析主流程：上传记录 -> 转写 -> 问答切分 -> 报告合成 -> 关联 -> 模拟题。
def run_analysis_pipeline(db: Session, job: AnalysisJob, plugins: PluginBundle) -> None:
    recording = db.scalar(select(RecordingAsset).where(RecordingAsset.id == job.recording_asset_id))
    if not recording:
        job.status = 'failed'
        job.error_message = 'recording asset not found'
        db.commit()
        return

    try:
        started_total = perf_counter()

        _set_stage(job, 'upload', 'processing')
        stage_start = perf_counter()
        _record_stage(job, 'upload', stage_start, 'local-fs', size_bytes=recording.size_bytes)
        db.commit()

        # 1) 转写阶段：输出标准化 transcript 片段。
        _set_stage(job, 'transcribe', 'processing')
        stage_start = perf_counter()
        raw_segments = plugins.asr.transcribe(recording.file_path)
        asr_backend = _provider_backend(plugins.asr, 'asr-unknown')
        asr_error = _provider_error(plugins.asr)
        segments = postprocess_transcript_segments(raw_segments, asr_backend)

        _save_segments(db, job, recording, segments)
        transcribe_meta: dict[str, object] = {
            'raw_segment_count': len(raw_segments),
            'segment_count': len(segments),
        }
        if asr_error:
            transcribe_meta['asr_error'] = asr_error

        _record_stage(
            job,
            'transcribe',
            stage_start,
            asr_backend,
            **transcribe_meta,
        )

        detail = _read_job_detail(job)
        detail['asr_backend'] = asr_backend
        if asr_error:
            detail['asr_error'] = asr_error
        detail['updated_at'] = datetime.utcnow().isoformat()
        _write_job_detail(job, detail)
        db.commit()

        if settings.strict_real_qa and not _is_real_asr_backend(asr_backend):
            reason = asr_error or f'ASR backend fallback detected: {asr_backend}'
            detail = _read_job_detail(job)
            detail['asr_backend'] = asr_backend
            detail['asr_error'] = reason
            detail['failed_stage'] = 'transcribe'
            detail['updated_at'] = datetime.utcnow().isoformat()
            _write_job_detail(job, detail)
            db.commit()
            raise StrictRealQAError(f'strict_real_qa enabled and ASR fallback detected: {reason}')
        resume_payload = _resume_payload(db, job.profile_id)
        # 2) 问答切分阶段：先切分，再用 LLM 做保守润色。
        _set_stage(job, 'structure', 'processing')
        stage_start = perf_counter()
        qa_raw = plugins.qa_structurer.structure(
            segments,
            {'recording_id': recording.id, 'profile_id': job.profile_id},
        )
        qa_pairs_raw = _save_turns(db, job.profile_id, recording.id, qa_raw)
        qa_pairs, qa_polisher_backend, qa_polished_count = _polish_qa_pairs_with_llm(
            qa_pairs_raw,
            plugins.llm,
            resume_payload=resume_payload,
        )
        qa_pairs, qa_repaired_count = _repair_qa_pairs(qa_pairs)
        _set_provider_backend(job, 'qa_polisher', qa_polisher_backend)
        qa_polisher_error = _provider_error(plugins.llm)
        _record_stage(
            job,
            'structure',
            stage_start,
            _provider_backend(plugins.qa_structurer, 'qa-unknown'),
            qa_count=len(qa_pairs),
            qa_raw_count=len(qa_pairs_raw),
            qa_polished_count=qa_polished_count,
            qa_repaired_count=qa_repaired_count,
            qa_polisher_backend=qa_polisher_backend,
            qa_polisher_error=qa_polisher_error,
        )
        db.commit()

        # 3) 报告合成阶段：生成反馈、缺失点、改进建议。
        _set_stage(job, 'synthesize', 'processing')
        stage_start = perf_counter()
        synthesized = plugins.report_synthesizer.synthesize({'qa_pairs': qa_pairs, 'resume': resume_payload})
        _record_stage(
            job,
            'synthesize',
            stage_start,
            _provider_backend(plugins.report_synthesizer, 'synthesizer-unknown'),
        )
        db.commit()

        # 4) 关联阶段：把问答与简历 section 建立证据关联。
        _set_stage(job, 'link', 'processing')
        stage_start = perf_counter()
        report_payload = {
            'recording_id': recording.id,
            'transcript_segments': segments,
            'qa_pairs_raw': qa_pairs_raw,
            'qa_pairs': qa_pairs,
            'experience_digest': synthesized.get('experience_digest', ''),
            'feedback': synthesized.get('feedback', []),
            'missing_points': synthesized.get('missing_points', []),
            'improvement_actions': synthesized.get('improvement_actions', []),
            'resume_suggestions': [],
            'mock_seed': [],
            'pipeline_meta': _read_job_detail(job),
        }

        report = db.scalar(select(RetroReport).where(RetroReport.recording_asset_id == recording.id))
        if report is None:
            report = RetroReport(profile_id=job.profile_id, recording_asset_id=recording.id, report_json='{}')
            db.add(report)
            db.flush()

        suggestions = _build_resume_suggestions(report.id, job.profile_id, recording.id, resume_payload, qa_pairs)
        report_payload['resume_suggestions'] = suggestions
        _record_stage(job, 'link', stage_start, 'rule-linker', suggestion_count=len(suggestions))
        report_payload['pipeline_meta'] = _read_job_detail(job)
        db.commit()

        # 5) 模拟题阶段：基于问答与主题生成训练题种子。
        _set_stage(job, 'mock_seed', 'processing')
        stage_start = perf_counter()
        mock_seed = generate_mock_seed(job.profile_id, recording.id, qa_pairs, resume_payload.get('topics', []))
        report_payload['mock_seed'] = mock_seed
        _record_stage(job, 'mock_seed', stage_start, 'rule-mock-seed', mock_question_count=len(mock_seed))
        report_payload['pipeline_meta'] = _read_job_detail(job)
        report.report_json = json.dumps(report_payload, ensure_ascii=False)

        db.execute(delete(ResumeSuggestion).where(ResumeSuggestion.report_id == report.id))
        for item in suggestions:
            db.add(
                ResumeSuggestion(
                    profile_id=job.profile_id,
                    report_id=report.id,
                    resume_asset_id='',
                    suggestion_json=json.dumps(item, ensure_ascii=False),
                )
            )
        db.commit()

        job.status = 'completed'
        job.current_stage = 'mock_seed'
        job.error_message = ''
        detail = _read_job_detail(job)
        detail['timing_ms_total'] = int((perf_counter() - started_total) * 1000)
        detail['completed_at'] = datetime.utcnow().isoformat()
        _write_job_detail(job, detail)
        db.commit()
    except Exception as exc:  # pragma: no cover - failure branch is integration-tested.
        job.error_message = str(exc)
        if isinstance(exc, StrictRealQAError):
            # 严格真实问答模式下，一旦检测到 ASR 回退，直接失败，不做重试。
            job.status = 'failed'
            job.retry_count = job.max_retries
        else:
            job.retry_count += 1
            if job.retry_count <= job.max_retries:
                job.status = 'needs_retry'
            else:
                job.status = 'failed'

        detail = _read_job_detail(job)
        detail['last_error'] = str(exc)
        detail['failed_stage'] = job.current_stage

        asr_backend = _provider_backend(plugins.asr, 'asr-unknown')
        asr_error = _provider_error(plugins.asr)
        if asr_backend:
            detail['asr_backend'] = asr_backend
        if asr_error:
            detail['asr_error'] = asr_error

        detail['updated_at'] = datetime.utcnow().isoformat()
        _write_job_detail(job, detail)
        db.commit()
