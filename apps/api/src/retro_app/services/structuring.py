from __future__ import annotations

import re
from typing import Any


QUESTION_HINTS = (
    '请介绍',
    '请讲',
    '你能',
    '可以讲',
    '为什么',
    '怎么',
    '如何',
    '谈谈',
    '介绍一下',
    '你做了什么',
    '我想问',
    '能不能',
    '方便说',
    'what',
    'why',
    'how',
    'can you',
)

QUESTION_TOKENS = (
    '吗',
    '呢',
    '为什么',
    '怎么',
    '如何',
    '是不是',
    '能不能',
    '请介绍',
    '介绍一下',
    '方便说',
    'what',
    'why',
    'how',
)

FILLER_PATTERNS = [
    re.compile(r'^(你好|您好|喲|在吗|听得到吗|可以听到吗|好的|恩|啊|呃|谢谢)[，。！？!?]*$'),
    re.compile(r'^(我们开始吧|先做个自我介绍|先自我介绍一下)[，。！？!?]*$'),
]


def _normalize_text(text: str) -> str:
    return re.sub(r'\s+', ' ', (text or '').strip())


def _compact_text(text: str) -> str:
    return re.sub(r'[^0-9a-zA-Z一-鿿]+', '', _normalize_text(text)).lower()


def _is_filler(text: str) -> bool:
    cleaned = _normalize_text(text)
    if not cleaned:
        return True
    if len(cleaned) <= 2 and cleaned in {'恩', '啊', '哦', '好'}:
        return True
    return any(pattern.match(cleaned) for pattern in FILLER_PATTERNS)


def guess_topic(question: str, answer: str) -> str:
    text = f"{question} {answer}".lower()
    mapping = {
        'rag': ['rag', 'retrieval', 'embedding', '向量', 'chroma', '检索增强'],
        'backend': ['api', 'backend', 'service', '后端', '接口', 'java', 'redis', 'kafka', 'zeek', '缓存'],
        'database': ['sql', 'db', 'database', 'index', '数据库', 'mysql', 'clickhouse', '宽表'],
        'system-design': ['scale', 'throughput', 'design', '架构', '高并发', '吞吐', 'qps', '削峰填谷'],
        'reliability': ['retry', 'idempot', 'failure', 'queue', '重试', '幂等', '队列', '一致性', '原子', '击穿', '锁'],
    }
    for topic, keys in mapping.items():
        if any(key in text for key in keys):
            return topic
    return 'general'


def _is_question_segment(text: str, speaker: str) -> bool:
    cleaned = _normalize_text(text)
    if not cleaned:
        return False
    lower = cleaned.lower()
    if '?' in cleaned or '？' in cleaned:
        return True
    if any(lower.startswith(prefix) for prefix in QUESTION_HINTS):
        return True
    if any(token in lower for token in QUESTION_TOKENS) and len(cleaned) <= 180:
        return True
    # 兜底：面试官的追问口头语通常无问号，按疑问词识别。
    if speaker == 'interviewer' and any(token in lower for token in ('那你', '然后呢', '再问', '说一下')):
        return True
    return False


def _normalize_speaker(raw_speaker: str, text: str, is_question: bool) -> str:
    speaker = str(raw_speaker or 'candidate').strip().lower()
    if speaker not in {'interviewer', 'candidate'}:
        speaker = 'candidate'
    # ASR 无说话人分离时，候选人/面试官会被混淆；疑问句优先判为面试官。
    if speaker == 'candidate' and is_question and any(token in text for token in ('吗', '？', '?', '为什么', '怎么', '如何', '介绍一下', '能不能')):
        return 'interviewer'
    return speaker


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(float(value))
    except Exception:
        return default


def _make_pair(question_item: dict[str, Any], answers: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not question_item or not answers:
        return None

    question = _normalize_text(str(question_item.get('text', '')))
    answer = _normalize_text(' '.join(_normalize_text(str(item.get('text', ''))) for item in answers))

    if len(question) < 3 or len(answer) < 6:
        return None

    start_sec = _safe_int(question_item.get('start_sec'), 0)
    end_sec = _safe_int(answers[-1].get('end_sec'), start_sec + 1)
    if end_sec <= start_sec:
        end_sec = start_sec + 1

    return {
        'question': question,
        'answer': answer,
        'topic_tag': guess_topic(question, answer),
        'start_sec': start_sec,
        'end_sec': end_sec,
    }


def _merge_low_quality_pairs(turns: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not turns:
        return []

    cleaned: list[dict[str, Any]] = []
    seen: set[str] = set()
    for turn in turns:
        question = str(turn.get('question', '')).strip()
        answer = str(turn.get('answer', '')).strip()
        if len(question) < 3 or len(answer) < 6:
            continue
        key = _compact_text(question[:48] + answer[:96])
        if not key or key in seen:
            continue
        seen.add(key)
        cleaned.append(turn.copy())

    return cleaned[:60]


def build_qa_pairs(segments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    turns: list[dict[str, Any]] = []
    pending_question: dict[str, Any] | None = None
    pending_answers: list[dict[str, Any]] = []
    intro_buffer: list[dict[str, Any]] = []

    for seg in segments:
        raw_speaker = str(seg.get('speaker', 'unknown')).strip().lower()
        text = _normalize_text(str(seg.get('text', '')))
        if not text or _is_filler(text):
            continue

        is_question = _is_question_segment(text, raw_speaker)
        speaker = _normalize_speaker(raw_speaker, text, is_question)

        item = {
            'speaker': speaker,
            'start_sec': _safe_int(seg.get('start_sec', seg.get('start', 0))),
            'end_sec': _safe_int(seg.get('end_sec', seg.get('end', 0))),
            'text': text,
        }

        if speaker == 'interviewer' and is_question:
            if pending_question and not pending_answers:
                pending_question['text'] = _normalize_text(f"{pending_question['text']} {text}")
                pending_question['end_sec'] = max(_safe_int(pending_question.get('end_sec')), item['end_sec'])
                continue
            if pending_question and pending_answers:
                pair = _make_pair(pending_question, pending_answers)
                if pair:
                    turns.append(pair)
            pending_question = item
            pending_answers = []
            continue

        if speaker == 'interviewer' and pending_question and not pending_answers:
            pending_question['text'] = _normalize_text(f"{pending_question['text']} {text}")
            pending_question['end_sec'] = max(_safe_int(pending_question.get('end_sec')), item['end_sec'])
            continue

        if pending_question:
            if speaker == 'candidate':
                pending_answers.append(item)
            elif speaker == 'interviewer' and pending_answers:
                pair = _make_pair(pending_question, pending_answers)
                if pair:
                    turns.append(pair)
                pending_question = item if is_question else None
                pending_answers = []
            continue

        if speaker == 'candidate':
            intro_buffer.append(item)

    if pending_question and pending_answers:
        pair = _make_pair(pending_question, pending_answers)
        if pair:
            turns.append(pair)

    if not turns and intro_buffer:
        question = '请介绍一个你在面试中提到的项目。'
        answer = _normalize_text(' '.join(item['text'] for item in intro_buffer))
        turns.append(
            {
                'question': question,
                'answer': answer,
                'topic_tag': guess_topic(question, answer),
                'start_sec': _safe_int(intro_buffer[0].get('start_sec'), 0),
                'end_sec': _safe_int(intro_buffer[-1].get('end_sec'), 20),
            }
        )

    return _merge_low_quality_pairs(turns)
