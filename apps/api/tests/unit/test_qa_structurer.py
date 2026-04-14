from retro_app.core.config import settings
from retro_app.plugins.defaults import (
    LLMOrRuleQAStructurer,
    OpenAICompatibleLLMProvider,
    DummyLLMProvider,
    RuleQAStructurer,
)


class _FakeChunkLLM:
    def __init__(self) -> None:
        self.last_backend = 'fake-llm'

    def _chat_json(self, messages, temperature=0.0, response_format=None):  # noqa: ANN001
        # 仅返回第一个问答，验证 structurer 能和规则兜底结果做合并补全。
        _ = (messages, temperature, response_format)
        return (
            '{"qa_pairs":[{"question":"请介绍你的项目。","answer":"我做了一个高吞吐流量识别系统。",'
            '"topic_tag":"backend","start_sec":0,"end_sec":10}]}'
        )


def test_llm_or_rule_qa_structurer_falls_back_without_api_key():
    old_api_key = settings.api_key
    old_api_base = settings.api_base
    settings.api_key = ''
    settings.api_base = 'https://api.deepseek.com/v1'

    try:
        llm = OpenAICompatibleLLMProvider(fallback=DummyLLMProvider())
        fallback = RuleQAStructurer()
        structurer = LLMOrRuleQAStructurer(llm_provider=llm, fallback=fallback)

        pairs = structurer.structure(
            [
                {'speaker': 'interviewer', 'start_sec': 0, 'end_sec': 3, 'text': 'What did you build?'},
                {'speaker': 'candidate', 'start_sec': 4, 'end_sec': 9, 'text': 'I built a pipeline with retries and idempotency.'},
            ],
            {'recording_id': 'r1', 'profile_id': 'p1'},
        )

        assert pairs
        assert 'fallback' in structurer.last_backend
    finally:
        settings.api_key = old_api_key
        settings.api_base = old_api_base


def test_llm_or_rule_qa_structurer_merges_llm_and_rule_pairs():
    structurer = LLMOrRuleQAStructurer(llm_provider=_FakeChunkLLM(), fallback=RuleQAStructurer())

    pairs = structurer.structure(
        [
            {'speaker': 'interviewer', 'start_sec': 0, 'end_sec': 4, 'text': '请介绍你的项目。'},
            {'speaker': 'candidate', 'start_sec': 4, 'end_sec': 10, 'text': '我做了一个高吞吐流量识别系统。'},
            {'speaker': 'interviewer', 'start_sec': 11, 'end_sec': 15, 'text': '为什么选 Redis？'},
            {'speaker': 'candidate', 'start_sec': 15, 'end_sec': 21, 'text': '为了降低查询延迟并缓存热点数据。'},
        ],
        {'recording_id': 'r2', 'profile_id': 'p2'},
    )

    assert len(pairs) >= 2
    questions = '\n'.join(pair.get('question', '') for pair in pairs)
    assert '请介绍你的项目' in questions
    assert 'Redis' in questions
