from retro_app.services.analysis_service import _polish_qa_pairs_with_llm, _repair_qa_pairs


class _FakePolishLLM:
    def __init__(self) -> None:
        self.last_backend = 'fake-polish'
        self.last_error = ''
        self._calls = 0

    def _chat_json(self, messages, temperature=0.0, response_format=None):  # noqa: ANN001
        _ = (messages, temperature, response_format)
        self._calls += 1
        if self._calls == 1:
            return (
                '{"qa_pairs":[{"question_index":1,"question":"你这个系统支持每秒 3 万条吗？",'
                '"answer":"是的，我们通过三级缓存和优先级筛选实现了这个吞吐量。"},'
                '{"question_index":2,"question":"为什么要用 Redis？",'
                '"answer":"为了降低查询延迟并缓存热点威胁情报。"}]}'
            )
        self.last_backend = 'fallback-cloud-error'
        self.last_error = 'timeout'
        return None


def test_polisher_uses_batch_and_keeps_partial_success():
    qa_pairs = [
        {
            'question_index': 1,
            'question': '你这个系统支持每秒3万条吗',
            'answer': '是的我们通过三级缓存和优先级筛选实现了这个吞吐量',
            'topic_tag': 'system-design',
        },
        {
            'question_index': 2,
            'question': '为什么要用Redis',
            'answer': '为了降低查询延迟并缓存热点威胁情报',
            'topic_tag': 'backend',
        },
        {
            'question_index': 3,
            'question': '你怎么做并发控制',
            'answer': '使用了lua脚本保证原子性',
            'topic_tag': 'reliability',
        },
    ]

    polished, backend, changed = _polish_qa_pairs_with_llm(
        qa_pairs,
        _FakePolishLLM(),
        resume_payload={'summary': '后端方向', 'topics': ['redis', 'java']},
        batch_size=2,
    )

    assert len(polished) == 3
    assert '每秒 3 万条吗？' in polished[0]['question']
    assert 'Redis？' in polished[1]['question']
    assert polished[2]['question'] == '你怎么做并发控制'
    assert changed >= 2
    assert backend.startswith('llm-polish-batched:')



def test_repair_qa_pairs_moves_leading_question_and_retags_topic():
    rows = [
        {
            'question_index': 1,
            'question': '你这个系统支持每秒3万条吗',
            'answer': '这个是怎么实现的？我们通过三级缓存和优先级筛选来实现。',
            'topic_tag': 'general',
        },
        {
            'question_index': 2,
            'question': '实别吗',
            'answer': '那它同时还有查询。',
            'topic_tag': 'general',
        },
    ]

    repaired, changed = _repair_qa_pairs(rows)

    assert len(repaired) == 1
    assert repaired[0]['question'].endswith('？')
    assert '这个是怎么实现的' in repaired[0]['question']
    assert repaired[0]['answer'].startswith('我们通过三级缓存')
    assert repaired[0]['topic_tag'] in {'backend', 'system-design', 'reliability'}
    assert changed >= 1
