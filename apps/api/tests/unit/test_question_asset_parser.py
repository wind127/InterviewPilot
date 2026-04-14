from retro_app.api.router import _extract_question_lines


def test_extract_question_lines_from_text_file():
    raw = '''
    1. 请介绍一下你做的项目
    2. 为什么选择 Kafka 做削峰填谷？
    - 如何保证接口幂等性
    说明：下面是附注，不是问题
    '''

    rows = _extract_question_lines(raw)

    assert len(rows) >= 3
    assert any('请介绍一下你做的项目' in item for item in rows)
    assert any('Kafka' in item for item in rows)
    assert all(item.endswith(('？', '?', '。', '！', '!')) for item in rows)
