from __future__ import annotations

import uuid

from retro_app.services.evidence import make_evidence


def generate_mock_seed(profile_id: str, recording_id: str, qa_pairs: list[dict], resume_topics: list[str]) -> list[dict]:
    topics = []
    topics.extend([pair.get('topic_tag', 'general') for pair in qa_pairs])
    topics.extend(resume_topics)

    deduped = []
    for topic in topics:
        if topic and topic not in deduped:
            deduped.append(topic)

    prompts = []
    for idx, topic in enumerate(deduped[:6], start=1):
        prompts.append(
            {
                'question_id': str(uuid.uuid4()),
                'prompt': f'请结合真实项目，说明你在{topic}上的一次关键决策，并给出技术取舍。',
                'intent': 'deep-dive',
                'topic_tag': topic,
                'evidence': [
                    make_evidence('recording', recording_id, f'question-{idx}', f'基于主题 {topic} 生成')
                ],
            }
        )

    if not prompts:
        prompts = [
            {
                'question_id': str(uuid.uuid4()),
                'prompt': '请描述你最有价值的一次后端优化，并说明你如何验证效果。',
                'intent': '行为技术综合',
                'topic_tag': 'backend',
                'evidence': [make_evidence('recording', recording_id, 'fallback', '未提取到明确主题')],
            }
        ]

    return prompts


def filter_questions_by_resources(questions: list[dict], recording_ids: set[str]) -> list[dict]:
    if not recording_ids:
        return questions

    filtered = []
    for item in questions:
        evidence = item.get('evidence', [])
        keep = any(ev.get('source_id') in recording_ids for ev in evidence)
        if keep:
            filtered.append(item)
    return filtered
