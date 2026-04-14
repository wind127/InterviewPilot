from __future__ import annotations

import re
from difflib import SequenceMatcher


_POSITIVE_HINTS = ('清晰', '扎实', '到位', '流畅', '明确', '良好', '较强', '优秀', '完整', '系统')


def _is_real_qa(asr_backend: str) -> bool:
    backend = (asr_backend or '').lower()
    blocked = ['dummy', 'fallback', 'unavailable', 'error', 'empty', 'no-key']
    return not any(token in backend for token in blocked)


def _compact_text(text: str) -> str:
    return re.sub(r'\s+', '', str(text or '')).lower()


def _is_positive_item(title: str, detail: str) -> bool:
    merged = f'{title} {detail}'
    return any(token in merged for token in _POSITIVE_HINTS)


def _dedupe_items(rows: list[dict]) -> list[dict]:
    deduped: list[dict] = []
    for row in rows:
        title = str(row.get('title', '')).strip()
        detail = str(row.get('detail', '')).strip()
        if not title and not detail:
            continue

        current = _compact_text(f'{title} {detail}')
        duplicated = False
        for old in deduped:
            old_compact = _compact_text(f"{old.get('title', '')} {old.get('detail', '')}")
            if not old_compact or not current:
                continue
            if SequenceMatcher(None, old_compact, current).ratio() >= 0.72:
                duplicated = True
                break
        if duplicated:
            continue
        deduped.append({'title': title, 'detail': detail, 'tag': row.get('tag', '问题')})
    return deduped


def _split_highlights_and_issues(feedback: list[dict], missing_points: list[dict]) -> tuple[list[dict], list[dict]]:
    highlights: list[dict] = []
    issues: list[dict] = []

    for item in feedback:
        if not isinstance(item, dict):
            continue
        title = str(item.get('title', '')).strip()
        detail = str(item.get('detail', '')).strip()
        target = highlights if _is_positive_item(title, detail) else issues
        target.append({'tag': '反馈', 'title': title, 'detail': detail})

    for item in missing_points:
        if not isinstance(item, dict):
            continue
        issues.append(
            {
                'tag': '缺失点',
                'title': str(item.get('title', '')).strip(),
                'detail': str(item.get('detail', '')).strip(),
            }
        )

    return _dedupe_items(highlights), _dedupe_items(issues)


def _format_action_item(action: object) -> str:
    if isinstance(action, str):
        return action.strip()
    if isinstance(action, dict):
        title = str(action.get('title', '')).strip()
        detail = str(action.get('detail', '')).strip()
        if title and detail:
            return f'{title}：{detail}'
        return title or detail
    return str(action).strip()


def render_report_notes_markdown(report: dict) -> str:
    pipeline_meta = report.get('pipeline_meta', {}) or {}
    provider_backends = pipeline_meta.get('provider_backends', {}) or {}
    asr_backend = str(provider_backends.get('asr') or '')
    qa_source = '录屏真实转写' if _is_real_qa(asr_backend) else '回退转写（非真实录屏问答）'

    lines = [
        '# 面经整理（基于录屏）',
        '',
        f"- recording_id: `{report.get('recording_id', '')}`",
        f'- qa_source: `{qa_source}`',
        f"- asr_backend: `{asr_backend or 'unknown'}`",
        '',
        '## 面经摘要',
        '',
        str(report.get('experience_digest', '')).strip(),
        '',
        '## 提取问答',
        '',
    ]

    qa_pairs = report.get('qa_pairs', [])
    if qa_pairs:
        for qa in qa_pairs:
            question = str(qa.get('question', '')).strip()
            answer = str(qa.get('answer', '')).strip()
            if len(question) < 5 or len(answer) < 8:
                continue

            lines.append(f"### Q{qa.get('question_index', '')} ({qa.get('topic_tag', 'general')})")
            lines.append(question)
            lines.append('')
            lines.append('**回答**')
            lines.append(answer)
            lines.append('')
    else:
        lines.extend(['- (empty)', ''])

    highlights, issues = _split_highlights_and_issues(
        report.get('feedback', []) if isinstance(report.get('feedback', []), list) else [],
        report.get('missing_points', []) if isinstance(report.get('missing_points', []), list) else [],
    )

    lines.extend(['## 表现亮点', ''])
    if highlights:
        for item in highlights:
            lines.append(f"- {item.get('title', '')}: {item.get('detail', '')}")
    else:
        lines.append('- 暂无。')

    lines.extend(['', '## 待改进点（去重）', ''])
    if issues:
        for item in issues:
            lines.append(f"- [{item.get('tag', '问题')}] {item.get('title', '')}: {item.get('detail', '')}")
    else:
        lines.append('- 暂无。')

    lines.extend(['', '## 改进动作', ''])
    actions = report.get('improvement_actions', [])
    if isinstance(actions, list) and actions:
        for action in actions:
            formatted = _format_action_item(action)
            if formatted:
                lines.append(f'- {formatted}')
    else:
        lines.append('- 暂无。')

    lines.append('')
    return '\n'.join(lines)
