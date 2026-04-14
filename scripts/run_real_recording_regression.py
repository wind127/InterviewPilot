from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

# 默认使用匿名化资源名，避免在仓库脚本中暴露个人信息。
TARGET_RECORDING_REL = 'resource/recording.mp4'
TARGET_RESUME_REL = 'resource/resume.pdf'


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def resolve_resource(repo_dir: Path, preferred_rel: str, glob_pattern: str) -> Path | None:
    preferred = repo_dir / preferred_rel
    if preferred.exists():
        return preferred
    candidates = sorted((repo_dir / 'resource').glob(glob_pattern))
    return candidates[0] if candidates else None


def is_real_asr_backend(name: str) -> bool:
    lowered = (name or '').lower()
    blocked_tokens = ('dummy', 'fallback', 'unavailable', 'error', 'empty', 'no-key', 'unknown', 'not-run')
    return not any(token in lowered for token in blocked_tokens)


def render_markdown(summary: dict) -> str:
    lines = [
        '# 真实录屏回归报告',
        '',
        f"- generated_at: {summary.get('generated_at')}",
        f"- recording_file: `{summary.get('recording_file')}`",
        f"- status: `{summary.get('job_status')}`",
        f"- final_stage: `{summary.get('current_stage')}`",
        f"- timing_ms_total: `{summary.get('timing_ms_total')}`",
        f"- asr_backend: `{summary.get('asr_backend')}`",
        f"- real_qa: `{summary.get('real_qa')}`",
        '',
        '## 统计信息',
        '',
        f"- transcript_segments: {summary.get('transcript_count')}",
        f"- qa_pairs: {summary.get('qa_count')}",
        f"- resume_suggestions: {summary.get('resume_suggestion_count')}",
        f"- mock_seed_questions: {summary.get('mock_seed_count')}",
        '',
        '## Provider 后端来源',
        '',
    ]

    providers = summary.get('provider_backends', {})
    if providers:
        for key, value in providers.items():
            lines.append(f"- {key}: `{value}`")
    else:
        lines.append('- (empty)')

    lines.extend(['', '## 阶段明细', ''])
    stage_details = summary.get('stage_details', {})
    if stage_details:
        for stage, detail in stage_details.items():
            backend = detail.get('backend', '-')
            duration = detail.get('duration_ms', '-')
            lines.append(f"- {stage}: backend=`{backend}` duration_ms=`{duration}` detail={json.dumps(detail, ensure_ascii=False)}")
    else:
        lines.append('- (empty)')

    lines.extend(
        [
            '',
            '## 输出文件',
            '',
            f"- summary_json: `{summary.get('summary_json_output')}`",
            f"- summary_markdown: `{summary.get('summary_markdown_output')}`",
            f"- full_report_json: `{summary.get('full_report_json_output')}`",
            f"- notes_markdown: `{summary.get('notes_markdown_output')}`",
            '',
        ]
    )
    return '\n'.join(lines)


def render_interview_notes(report: dict, summary: dict) -> str:
    lines = [
        '# 面经整理（基于录屏）',
        '',
        f"- recording_file: `{summary.get('recording_file')}`",
        f"- recording_id: `{summary.get('recording_id')}`",
        f"- job_id: `{summary.get('job_id')}`",
        f"- status: `{summary.get('job_status')}`",
        f"- asr_backend: `{summary.get('asr_backend')}`",
        f"- real_qa: `{summary.get('real_qa')}`",
        '',
    ]

    if not summary.get('real_qa'):
        lines.extend(
            [
                '## 警告',
                '',
                '当前问答来自回退 ASR，不是基于录屏的真实转写结果。',
                '请配置真实 ASR（`openai_compatible` 配置 key 或本地 `local_faster_whisper` / `local_whisper_cli`）后重跑。',
                '',
            ]
        )

    lines.extend(['## 面经摘要', '', f"{report.get('experience_digest', '')}", '', '## 提取问答', ''])

    qa_pairs = report.get('qa_pairs', [])
    if qa_pairs:
        for qa in qa_pairs:
            lines.append(f"### Q{qa.get('question_index')} ({qa.get('topic_tag', 'general')})")
            lines.append(qa.get('question', ''))
            lines.append('')
            lines.append('**回答**')
            lines.append(qa.get('answer', ''))
            lines.append('')
    else:
        lines.extend(['- (empty)', ''])

    lines.extend(['## 不足与风险', ''])
    for item in report.get('feedback', []):
        lines.append(f"- {item.get('title', '')}: {item.get('detail', '')}")

    lines.extend(['', '## 缺失点', ''])
    for item in report.get('missing_points', []):
        lines.append(f"- {item.get('title', '')}: {item.get('detail', '')}")

    lines.extend(['', '## 改进动作', ''])
    for action in report.get('improvement_actions', []):
        lines.append(f"- {action}")

    lines.extend(['', '## 简历修改建议', ''])
    for suggestion in report.get('resume_suggestions', []):
        lines.append(
            f"- [{suggestion.get('resume_section_id', '')}] {suggestion.get('issue_source', '')} -> {suggestion.get('suggested_rewrite', '')}"
        )

    lines.extend(['', '## 模拟面试种子题', ''])
    for question in report.get('mock_seed', []):
        lines.append(f"- ({question.get('topic_tag', 'general')}) {question.get('prompt', '')}")

    lines.append('')
    return '\n'.join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description='Run regression with real local recording and dump artifacts.')
    parser.add_argument('--require-real-qa', action='store_true', help='Exit non-zero when ASR backend is fallback/dummy.')
    parser.add_argument('--asr-mode', choices=['local', 'cloud', 'auto'], default='local', help='ASR strategy: local/local_faster_whisper, cloud/openai_compatible, or auto(openai_compatible).')
    parser.add_argument('--output-prefix', default='real_recording', help='Prefix for generated artifact filenames under docs/regression.')
    parser.add_argument(
        '--recording',
        default=TARGET_RECORDING_REL,
        help='Recording file path (absolute or repo-relative). Default: resource/recording.mp4',
    )
    parser.add_argument(
        '--resume',
        default=TARGET_RESUME_REL,
        help='Resume file path (absolute or repo-relative). Default: resource/resume.pdf',
    )
    args = parser.parse_args()

    if args.asr_mode == 'local':
        os.environ['RETRO_ASR_PROVIDER'] = 'local_faster_whisper'
    elif args.asr_mode == 'cloud':
        os.environ['RETRO_ASR_PROVIDER'] = 'openai_compatible'
    else:
        os.environ.setdefault('RETRO_ASR_PROVIDER', 'openai_compatible')

    repo_dir = Path(__file__).resolve().parents[1]
    hf_home = (repo_dir / 'apps' / 'api' / 'data' / 'models' / 'hf_home').resolve()
    hf_home.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault('HF_HOME', str(hf_home))
    os.environ.setdefault('HF_HUB_DISABLE_XET', '1')
    os.environ.setdefault('HF_HUB_DISABLE_SYMLINKS_WARNING', '1')

    api_dir = repo_dir / 'apps' / 'api'
    os.chdir(api_dir)
    sys.path.insert(0, str(api_dir / 'src'))

    preferred_recording = Path(args.recording)
    preferred_recording_rel = str(
        preferred_recording
        if preferred_recording.is_absolute()
        else preferred_recording.as_posix()
    )
    preferred_resume = Path(args.resume)
    preferred_resume_rel = str(
        preferred_resume
        if preferred_resume.is_absolute()
        else preferred_resume.as_posix()
    )

    recording_path = resolve_resource(repo_dir, preferred_recording_rel, '*.mp4')
    resume_path = resolve_resource(repo_dir, preferred_resume_rel, '*.pdf')

    if recording_path is None:
        raise FileNotFoundError('No MP4 recording file found under resource/.')

    output_dir = repo_dir / 'docs' / 'regression'
    output_dir.mkdir(parents=True, exist_ok=True)

    from sqlalchemy import select

    from retro_app.core.config import settings
    from retro_app.core.fs import ensure_dirs
    from retro_app.db.init_db import init_db
    from retro_app.db.session import ENGINE, SessionLocal
    from retro_app.models.entities import AnalysisJob, CandidateProfile, RecordingAsset, ResumeAsset, RetroReport
    from retro_app.plugins.registry import registry
    from retro_app.services.analysis_service import run_analysis_pipeline

    ensure_dirs(settings.data_dir)
    init_db(ENGINE)

    db = SessionLocal()
    try:
        profile = CandidateProfile(display_name=f'Regression-{datetime.now().strftime("%Y%m%d-%H%M%S")}', is_current=False)
        db.add(profile)
        db.flush()

        if resume_path and resume_path.exists():
            parsed_resume = registry.bundle().resume_parser.parse(str(resume_path))
            db.add(
                ResumeAsset(
                    profile_id=profile.id,
                    file_name=resume_path.name,
                    file_path=str(resume_path),
                    file_hash=sha256_file(resume_path),
                    parse_status='parsed',
                    extracted_json=json.dumps(parsed_resume, ensure_ascii=False),
                )
            )

        recording = RecordingAsset(
            profile_id=profile.id,
            file_name=recording_path.name,
            file_path=str(recording_path),
            file_hash=sha256_file(recording_path),
            size_bytes=recording_path.stat().st_size,
        )
        db.add(recording)
        db.flush()

        job = AnalysisJob(
            profile_id=profile.id,
            recording_asset_id=recording.id,
            status='queued',
            current_stage='upload',
        )
        db.add(job)
        db.commit()
        db.refresh(job)

        run_analysis_pipeline(db, job, registry.bundle())
        db.refresh(job)

        report_row = db.scalar(select(RetroReport).where(RetroReport.recording_asset_id == recording.id))
        report = json.loads(report_row.report_json) if report_row and report_row.report_json else {}
        detail = json.loads(job.detail_json or '{}')
        asr_backend = detail.get('provider_backends', {}).get('asr', 'unknown')
        real_qa = job.status == 'completed' and is_real_asr_backend(asr_backend)

        artifact_prefix = args.output_prefix.strip() or 'real_recording'
        summary_json_output = output_dir / f'{artifact_prefix}_regression.json'
        summary_markdown_output = output_dir / f'{artifact_prefix}_regression.md'
        full_report_json_output = output_dir / f'{artifact_prefix}_report_full.json'
        notes_markdown_output = output_dir / f'{artifact_prefix}_notes.md'

        summary = {
            'generated_at': datetime.now(timezone.utc).isoformat(),
            'recording_file': recording_path.relative_to(repo_dir).as_posix(),
            'recording_file_abs': str(recording_path),
            'recording_hash': recording.file_hash,
            'job_id': job.id,
            'recording_id': recording.id,
            'profile_id': profile.id,
            'job_status': job.status,
            'current_stage': job.current_stage,
            'error_message': job.error_message,
            'requested_asr_mode': args.asr_mode,
            'asr_provider': os.environ.get('RETRO_ASR_PROVIDER', ''),
            'asr_backend': asr_backend,
            'real_qa': real_qa,
            'timing_ms_total': detail.get('timing_ms_total'),
            'provider_backends': detail.get('provider_backends', {}),
            'stage_details': detail.get('stage_details', {}),
            'transcript_count': len(report.get('transcript_segments', [])),
            'qa_count': len(report.get('qa_pairs', [])),
            'resume_suggestion_count': len(report.get('resume_suggestions', [])),
            'mock_seed_count': len(report.get('mock_seed', [])),
            'report_keys': sorted(report.keys()),
            'summary_json_output': str(summary_json_output),
            'summary_markdown_output': str(summary_markdown_output),
            'full_report_json_output': str(full_report_json_output),
            'notes_markdown_output': str(notes_markdown_output),
        }

        summary_json_output.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8', newline='\n')
        summary_markdown_output.write_text(render_markdown(summary), encoding='utf-8', newline='\n')
        full_report_json_output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8', newline='\n')
        notes_markdown_output.write_text(render_interview_notes(report, summary), encoding='utf-8', newline='\n')

        print(f'Job status: {job.status}')
        print(f'ASR backend: {asr_backend}')
        print(f'Real QA: {real_qa}')
        print(f'Summary JSON: {summary_json_output}')
        print(f'Summary Markdown: {summary_markdown_output}')
        print(f'Full Report JSON: {full_report_json_output}')
        print(f'Interview Notes Markdown: {notes_markdown_output}')

        if job.status != 'completed':
            return 1
        if args.require_real_qa and not real_qa:
            return 2
        return 0
    finally:
        db.close()


if __name__ == '__main__':
    raise SystemExit(main())
