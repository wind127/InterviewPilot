from retro_app.services.transcript_postprocess import postprocess_transcript_segments


def test_postprocess_adds_punctuation_and_merges_adjacent_segments():
    segments = [
        {'speaker': 'interviewer', 'start_sec': 0, 'end_sec': 3, 'text': '请介绍一下你的项目'},
        {'speaker': 'candidate', 'start_sec': 4, 'end_sec': 6, 'text': '我做了一个后端服务'},
        {'speaker': 'candidate', 'start_sec': 6, 'end_sec': 9, 'text': '用队列和重试提升稳定性'},
    ]

    cleaned = postprocess_transcript_segments(segments)

    assert len(cleaned) == 2
    assert cleaned[0]['text'].endswith('？')
    assert cleaned[1]['text'].endswith('。')
    assert '队列' in cleaned[1]['text']


def test_postprocess_collapses_repeated_noise_tokens():
    segments = [
        {'speaker': 'candidate', 'start_sec': 0, 'end_sec': 2, 'text': '啊 啊 啊 我们 我们 我们 开始'}
    ]

    cleaned = postprocess_transcript_segments(segments)

    assert len(cleaned) == 1
    assert '我们' in cleaned[0]['text']
    assert cleaned[0]['text'].count('我们') <= 2


def test_postprocess_normalizes_traditional_and_technical_terms():
    segments = [
        {
            'speaker': 'candidate',
            'start_sec': 0,
            'end_sec': 5,
            'text': '我們用 release 做緩存，配合布农棍女区和书记留查詢。',
        }
    ]

    cleaned = postprocess_transcript_segments(segments)

    assert len(cleaned) == 1
    text = cleaned[0]['text']
    assert '我们' in text
    assert 'Redis' in text
    assert '布隆过滤器' in text
    assert '数据流' in text
    assert '查询' in text


def test_postprocess_uses_domain_glossary_for_backend_ai_terms():
    segments = [
        {
            'speaker': 'candidate',
            'start_sec': 0,
            'end_sec': 6,
            'text': '我们用my sql和kafaka，核心并发控制用cas和reentrantlock，模型是transformer。',
        }
    ]

    cleaned = postprocess_transcript_segments(segments)

    assert len(cleaned) == 1
    text = cleaned[0]['text']
    assert 'MySQL' in text
    assert 'Kafka' in text
    assert 'CAS' in text
    assert '可重入锁' in text
    assert 'Transformer' in text
