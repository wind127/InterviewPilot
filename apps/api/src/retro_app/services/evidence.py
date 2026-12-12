from __future__ import annotations

import re


def is_real_asr_backend(asr_backend: str) -> bool:
    backend = (asr_backend or '').strip().lower()
    blocked = ('dummy', 'fallback', 'unavailable', 'error', 'empty', 'no-key', 'unknown', 'not-run')
    return bool(backend) and not any(token in backend for token in blocked)


def make_evidence(source_type: str, source_id: str, anchor: str, excerpt: str) -> dict:
    return {
        'source_type': source_type,
        'source_id': source_id,
        'anchor': anchor,
        'excerpt': excerpt,
    }


def _comparable(text: str) -> str:
    return re.sub(r'[\s，。！？,!?]+', '', text)


def _timestamp(seconds: int) -> str:
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    prefix = f'{hours:02d}:' if hours else ''
    return f'{prefix}{minutes:02d}:{seconds:02d}'


def turn_evidence(recording_id: str, turn: dict, segments: list[dict]) -> list[dict]:
    start, end = turn.get('start_sec'), turn.get('end_sec')
    if type(start) is not int or type(end) is not int or not 0 <= start < end:
        return []

    evidence = []
    for segment in segments:
        left, right = segment.get('start_sec'), segment.get('end_sec')
        if type(left) is not int or type(right) is not int or right <= start or left >= end:
            continue
        if segment.get('timing_estimated') or not start <= left < right <= end:
            return []
        speaker = segment.get('speaker')
        text = str(segment.get('text') or '').strip()
        if speaker not in ('interviewer', 'candidate') or not text:
            return []
        if re.search(r'听不清|无法辨认|未获取到有效转写|inaudible|unintelligible', text, re.I):
            return []
        if evidence and left < evidence[-1]['end_sec']:
            return []
        if evidence and evidence[-1]['speaker'] == 'candidate' and speaker == 'interviewer':
            return []
        evidence.append({
            **make_evidence('recording', recording_id, f't={left}-{right}', text),
            'time_range': f'{_timestamp(left)}–{_timestamp(right)}',
            'speaker': speaker, 'start_sec': left, 'end_sec': right,
        })

    if not evidence or evidence[0]['start_sec'] != start or evidence[-1]['end_sec'] != end:
        return []
    for speaker, field in [('interviewer', 'question'), ('candidate', 'answer')]:
        source = ''.join(row['excerpt'] for row in evidence if row['speaker'] == speaker)
        if not source or _comparable(source) != _comparable(turn.get(field) or ''):
            return []
    return evidence


def transcript_sources(pair: dict, recording_id: str) -> list[dict]:
    evidence = pair.get('evidence')
    if not recording_id or not isinstance(evidence, list):
        return []
    sources = []
    for row in evidence:
        if not isinstance(row, dict) or row.get('source_type') != 'recording' or row.get('source_id') != recording_id:
            continue
        start, end = row.get('start_sec'), row.get('end_sec')
        if type(start) is not int or type(end) is not int or not 0 <= start < end:
            continue
        if row.get('speaker') not in ('interviewer', 'candidate') or not row.get('excerpt'):
            continue
        if row.get('anchor') == f't={start}-{end}' and row.get('time_range') == f'{_timestamp(start)}–{_timestamp(end)}':
            sources.append(row)
    return sources


def link_report_items(items: list[dict], qa_pairs: list[dict]) -> list[dict]:
    if not isinstance(items, list):
        return []
    by_index = {pair['question_index']: pair for pair in qa_pairs}
    linked = []
    for item in items:
        if not isinstance(item, dict):
            continue
        result = {key: str(item.get(key) or '') for key in ('title', 'detail', 'topic_tag')}
        result['kind'] = item.get('kind') if item.get('kind') in ('strength', 'improvement') else 'observation'
        result['evidence'] = []
        index, quote = item.get('question_index'), item.get('quote')
        pair = by_index.get(index) if type(index) is int else None
        quote = quote.strip() if isinstance(quote, str) else ''
        if pair and len(quote) >= 6 and quote in pair['answer']:
            matches = [
                row for row in pair['evidence']
                if row['speaker'] == 'candidate' and quote in row['excerpt']
            ]
            if len(matches) == 1:
                result.update(question_index=index, evidence=matches)
        linked.append(result)
    return linked
