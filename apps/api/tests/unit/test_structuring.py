from retro_app.services.structuring import build_qa_pairs


def test_build_qa_pairs_from_interviewer_candidate_segments():
    segments = [
        {'speaker': 'interviewer', 'text': 'What did you build?'},
        {'speaker': 'candidate', 'text': 'A job pipeline with retries.'},
    ]
    pairs = build_qa_pairs(segments)
    assert len(pairs) == 1
    assert pairs[0]['question'].startswith('What')
    assert 'pipeline' in pairs[0]['answer']


def test_build_qa_pairs_merges_split_question_fragments():
    segments = [
        {'speaker': 'interviewer', 'start_sec': 0, 'end_sec': 2, 'text': '那你这个系统'},
        {'speaker': 'interviewer', 'start_sec': 2, 'end_sec': 4, 'text': '为什么要用 Redis 呢'},
        {'speaker': 'candidate', 'start_sec': 4, 'end_sec': 10, 'text': '因为要提高查询速度并缓存热点威胁情报。'},
    ]

    pairs = build_qa_pairs(segments)

    assert len(pairs) == 1
    assert 'Redis' in pairs[0]['question']
    assert '查询速度' in pairs[0]['answer']


def test_build_qa_pairs_can_recover_question_from_wrong_speaker_label():
    segments = [
        {'speaker': 'candidate', 'start_sec': 0, 'end_sec': 2, 'text': '你能介绍一下这个项目的吞吐量吗'},
        {'speaker': 'candidate', 'start_sec': 2, 'end_sec': 8, 'text': '我们在压测下稳定在每秒三万条流记录输入。'},
    ]

    pairs = build_qa_pairs(segments)

    assert len(pairs) == 1
    assert '吞吐量' in pairs[0]['question']
    assert '每秒三万条' in pairs[0]['answer']
