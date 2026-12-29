from __future__ import annotations

import re

from retro_app.services.evidence import is_real_asr_backend, transcript_sources


_IMPROVEMENT_CUES = re.compile(
    r'不够|不清|不明|不完|不充分|不准确|不足|不佳|未能|未说明|没有|缺少|缺乏|欠缺|模糊|遗漏|'
    r'有待|需要补|建议|应当|可改进|不扎实|不到位|不流畅|不严谨|不合理|回答错误|理解错误|混乱|未提及|需补充|偏弱'
)


def practice_report(qa_pairs: list[dict]) -> dict:
    if qa_pairs:
        digest = f'已整理 {len(qa_pairs)} 组问答。以下是自查练习，不对本次表现作判断。'
        actions = [
            '选一道项目题，按「当时的限制、做过的选择、验证结果」重新回答。',
            '对照原话，检查能否给出一个具体例子或可核实的数据。没有记录时不要猜数字。',
        ]
    else:
        digest = '未提取到可供复盘的问答。请检查录屏音轨和转写结果。'
        actions = []
    return dict(experience_digest=digest, feedback=[], missing_points=[], improvement_actions=actions)


def _category(item: dict, missing: bool) -> str:
    if missing or item.get('kind') == 'improvement':
        return 'improvement'
    if _IMPROVEMENT_CUES.search(f"{item.get('title', '')} {item.get('detail', '')}"):
        return 'improvement'
    if item.get('kind') == 'strength':
        return 'strength'
    return 'observation'


def _review_items(report: dict, pairs: dict) -> list[dict]:
    rows = []
    seen = set()
    for key in ('missing_points', 'feedback'):
        items = report.get(key)
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict):
                continue
            title = str(item.get('title') or '').strip()
            detail = str(item.get('detail') or '').strip()
            if not title and not detail:
                continue
            index = item.get('question_index')
            pair = pairs.get(index) if type(index) is int else None
            row = dict(title=title, detail=detail, category='pending')
            evidence = item.get('evidence')
            if pair and isinstance(evidence, list) and len(evidence) == 1:
                source = evidence[0]
                if (isinstance(source, dict) and source.get('speaker') == 'candidate'
                        and source in pair['evidence']):
                    row.update(category=_category(item, key == 'missing_points'), question_index=index,
                               time_range=source['time_range'], start_sec=source['start_sec'])
            signature = (row.get('question_index'), row.get('start_sec'),
                         re.sub(r'\s+', '', title), re.sub(r'\s+', '', detail))
            if signature not in seen:
                seen.add(signature)
                rows.append(row)
    return rows


def _display_pairs(rows: list[dict], recording_id: str) -> list[dict]:
    pairs = []
    seen = set()
    for pair in rows:
        if not isinstance(pair, dict):
            continue
        index = pair.get('question_index')
        if type(index) is not int or index < 1 or index in seen:
            continue
        seen.add(index)
        pairs.append({**pair, 'evidence': transcript_sources(pair, recording_id)})
    return pairs


def report_for_display(report: dict) -> dict:
    providers = (report.get('pipeline_meta') or {}).get('provider_backends') or {}
    asr = str(providers.get('asr') or '')
    real_asr = is_real_asr_backend(asr)
    recording_id = report.get('recording_id') if real_asr else ''
    pairs = _display_pairs(report.get('qa_pairs') or [], recording_id)
    raw_pairs = _display_pairs(report.get('qa_pairs_raw') or [], recording_id)
    rule = providers.get('report_synthesizer') in ('rule', 'rule-fallback')
    if not pairs or rule or (asr and not real_asr):
        practice = practice_report(pairs)
        review = dict(mode='practice', summary=practice['experience_digest'], items=[], actions=practice['improvement_actions'])
    else:
        actions = report.get('improvement_actions')
        if not isinstance(actions, list):
            actions = []
        review = {
            'mode': 'review' if real_asr else 'legacy',
            'summary': str(report.get('experience_digest') or '').strip(),
            'items': _review_items(report, {pair['question_index']: pair for pair in pairs}),
            'actions': [text for action in actions if (text := _format_action_item(action))],
        }
    return {**report, 'qa_pairs': pairs, 'qa_pairs_raw': raw_pairs, 'review': review}


def _citation(item: dict) -> str:
    if item['category'] == 'pending':
        return ' · 待核对'
    index = item['question_index']
    return f" · [Q{index}](#qa-{index}) {item['time_range']}"


def _format_action_item(action: object) -> str:
    if action is None:
        return ''
    if isinstance(action, str):
        return action.strip()
    if isinstance(action, dict):
        title = str(action.get('title') or '').strip()
        detail = str(action.get('detail') or '').strip()
        if title and detail:
            return f'{title}：{detail}'
        return title or detail
    return str(action).strip()


def render_report_notes_markdown(report: dict) -> str:
    report = report_for_display(report)
    review = report['review']
    pipeline_meta = report.get('pipeline_meta', {}) or {}
    provider_backends = pipeline_meta.get('provider_backends', {}) or {}
    asr_backend = str(provider_backends.get('asr') or '')
    qa_source = '录屏转写' if is_real_asr_backend(asr_backend) else '回退转写或来源不明，待核对'

    lines = [
        '# 面经整理（基于录屏）',
        '',
        f"- recording_id: `{report.get('recording_id', '')}`",
        f'- qa_source: `{qa_source}`',
        f"- asr_backend: `{asr_backend or 'unknown'}`",
        '',
        '## 面经摘要',
        '',
        review['summary'],
        '',
        '时间段用于回查转写，不代表评价已经证实。角色由程序推断。',
        '',
        '## 提取问答',
        '',
    ]

    qa_pairs = report.get('qa_pairs', [])
    if qa_pairs:
        for qa in qa_pairs:
            question = str(qa.get('question', '')).strip()
            answer = str(qa.get('answer', '')).strip()

            index = qa.get('question_index', '')
            lines.append(f'<a id="qa-{index}"></a>')
            lines.append('')
            lines.append(f"### Q{index} ({qa.get('topic_tag', 'general')})")
            lines.append(question)
            lines.append('')
            lines.append('**回答**')
            lines.append(answer)
            lines.append('')
            sources = qa['evidence']
            if sources:
                lines.append('**转写片段（角色由程序推断）**')
                lines.append('')
                for row in sources:
                    role = '问' if row['speaker'] == 'interviewer' else '答'
                    text = ' '.join(row['excerpt'].splitlines())
                    lines.append(f"> {row['time_range']} · {role}：{text}")
                    lines.append('')
            else:
                lines.extend(['转写片段：待核对', ''])
    else:
        lines.extend(['- 暂无问答。', ''])

    sections = [
        ('strength', '表现亮点'),
        ('improvement', '待改进点（去重）'),
        ('observation', '其他观察'),
        ('pending', '待核对'),
    ]
    if review['mode'] != 'practice':
        for category, heading in sections:
            lines.extend([f'## {heading}', ''])
            rows = [item for item in review['items'] if item['category'] == category]
            for item in rows:
                description = '：'.join(filter(None, [item['title'], item['detail']]))
                lines.append(f"- {description}{_citation(item)}")
            if not rows:
                lines.append('- 暂无。')
            lines.append('')

    lines.extend(['## 改进动作' if review['mode'] != 'practice' else '## 自查练习', ''])
    lines.extend([f'- {action}' for action in review['actions']] or ['- 暂无。'])
    lines.append('')
    return '\n'.join(lines)
