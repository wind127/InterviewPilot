from __future__ import annotations

import re
from typing import Any

from retro_app.services.domain_glossary import normalize_domain_terms


QUESTION_HINTS = (
    '吗',
    '呢',
    '什么',
    '为什么',
    '怎么',
    '如何',
    '是不是',
    '能不能',
    '可以介绍',
    '请介绍',
)

ENDING_PUNCTUATION = ('。', '！', '？', '!', '?')

FILLER_WORDS = (
    '嗯',
    '啊',
    '哦',
    '那个',
    '然后',
    '就是',
    '这个',
)

TRADITIONAL_TO_SIMPLE = str.maketrans(
    {
        '說': '说',
        '這': '这',
        '個': '个',
        '為': '为',
        '後': '后',
        '標': '标',
        '準': '准',
        '進': '进',
        '獨': '独',
        '來': '来',
        '會': '会',
        '時': '时',
        '間': '间',
        '與': '与',
        '應': '应',
        '對': '对',
        '內': '内',
        '網': '网',
        '數': '数',
        '據': '据',
        '庫': '库',
        '寫': '写',
        '聽': '听',
        '嗎': '吗',
        '關': '关',
        '謝': '谢',
        '業': '业',
        '實': '实',
        '習': '习',
        '開': '开',
        '發': '发',
        '請': '请',
        '報': '报',
        '資': '资',
        '訊': '讯',
        '題': '题',
        '價': '价',
        '輸': '输',
        '維': '维',
        '護': '护',
        '並': '并',
        '從': '从',
        '機': '机',
        '過': '过',
        '設': '设',
        '體': '体',
        '統': '统',
        '產': '产',
        '幫': '帮',
        '級': '级',
    }
)

TECH_TERM_RULES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r'\b(release|redis|reids|rediss)\b', re.I), 'Redis'),
    (re.compile(r'\b(kafaka|kafak|kafka)\b', re.I), 'Kafka'),
    (re.compile(r'\b(mcp|MCP)\b'), 'MCP'),
    (re.compile(r'布农棍女区|不能过女气|布隆过虑器|布隆过滤其|布隆过滤器'), '布隆过滤器'),
    (re.compile(r'书记留|书记牛|数据牛|数据扭|数据留|牛量'), '数据流'),
    (re.compile(r'类传|内臣|类层|内层'), '内存'),
    (re.compile(r'财心|查心|查詢|查训|查浔'), '查询'),
    (re.compile(r'使编|试编|10边|10别|识编'), '识别'),
]


def _normalize_whitespace(text: str) -> str:
    return re.sub(r'\s+', ' ', (text or '').strip())


def _drop_invalid_chars(text: str) -> str:
    return ''.join(ch for ch in text if ch == '\n' or ch >= ' ')


def _collapse_repeated_tokens(text: str) -> str:
    collapsed = re.sub(r'([一-鿿A-Za-z0-9]{1,6})(?:\s*\1){2,}', r'\1\1', text)
    collapsed = re.sub(r'([一-鿿A-Za-z0-9])\1{3,}', r'\1\1', collapsed)
    return collapsed


def _clean_fillers(text: str) -> str:
    cleaned = text
    for filler in FILLER_WORDS:
        cleaned = re.sub(rf'(^|\s){re.escape(filler)}(?=\s|$)', ' ', cleaned)
    return _normalize_whitespace(cleaned)


def _normalize_chinese_form(text: str) -> str:
    normalized = text.translate(TRADITIONAL_TO_SIMPLE)
    normalized = normalized.replace('我們', '我们').replace('緩', '缓')
    return normalized

def _normalize_technical_terms(text: str) -> str:
    normalized = text
    for pattern, target in TECH_TERM_RULES:
        normalized = pattern.sub(target, normalized)
    # 统一走领域词表，修复更多后端/AI 术语误写。
    normalized = normalize_domain_terms(normalized)
    return normalized


def _looks_question(text: str, speaker: str) -> bool:
    if '?' in text or '？' in text:
        return True
    if speaker == 'interviewer' and any(hint in text for hint in QUESTION_HINTS):
        return True
    return False


def _finalize_punctuation(text: str, speaker: str) -> str:
    if not text:
        return text
    if text.endswith(ENDING_PUNCTUATION):
        return text
    if _looks_question(text, speaker):
        return text + '？'
    return text + '。'


def _normalize_speaker(speaker: str) -> str:
    lowered = (speaker or '').strip().lower()
    if lowered in {'interviewer', 'candidate'}:
        return lowered
    if lowered in {'host', 'panel'}:
        return 'interviewer'
    return 'candidate'


def _merge_adjacent_segments(rows: list[dict[str, Any]], max_gap_sec: int = 1) -> list[dict[str, Any]]:
    if not rows:
        return []

    merged: list[dict[str, Any]] = [rows[0].copy()]
    for row in rows[1:]:
        last = merged[-1]
        if row['speaker'] == last['speaker'] and int(row['start_sec']) <= int(last['end_sec']) + max_gap_sec:
            last['end_sec'] = max(int(last['end_sec']), int(row['end_sec']))
            last['text'] = _normalize_whitespace(f"{last['text']} {row['text']}")
        else:
            merged.append(row.copy())
    return merged


def postprocess_transcript_segments(segments: list[dict[str, Any]], asr_backend: str = '') -> list[dict[str, Any]]:
    """Normalize ASR transcript before QA structuring."""
    normalized: list[dict[str, Any]] = []

    for idx, seg in enumerate(segments):
        raw = _normalize_whitespace(str(seg.get('text', '')))
        if not raw:
            continue

        speaker = _normalize_speaker(str(seg.get('speaker', 'candidate')))
        text = _drop_invalid_chars(raw)
        text = _normalize_chinese_form(text)
        text = _collapse_repeated_tokens(text)
        text = _clean_fillers(text)
        text = _normalize_technical_terms(text)
        text = _normalize_whitespace(text)
        if not text:
            continue
        text = _finalize_punctuation(text, speaker)

        start_sec = int(float(seg.get('start_sec', seg.get('start', idx * 5)) or (idx * 5)))
        end_sec = int(float(seg.get('end_sec', seg.get('end', start_sec + 5)) or (start_sec + 5)))
        if end_sec <= start_sec:
            end_sec = start_sec + 1

        normalized.append(
            {
                'speaker': speaker,
                'start_sec': start_sec,
                'end_sec': end_sec,
                'text': text,
            }
        )

    merged = _merge_adjacent_segments(normalized)

    if not merged and segments:
        fallback_text = _finalize_punctuation(_normalize_whitespace(str(segments[0].get('text', ''))), 'candidate')
        return [
            {
                'speaker': 'candidate',
                'start_sec': 0,
                'end_sec': 8,
                'text': fallback_text or '未获取到有效转写。',
            }
        ]

    return merged
