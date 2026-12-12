from retro_app.plugins.defaults import _normalize_segments, _segments_from_text_blob
from retro_app.services.evidence import link_report_items, make_evidence, turn_evidence


def test_evidence_shape():
    evidence = make_evidence('recording', 'rec-1', '00:00:10', 'example')
    assert evidence['source_type'] == 'recording'
    assert evidence['source_id'] == 'rec-1'


def test_link_only_the_matching_answer_segment_even_after_filtering_questions():
    segments = [
        dict(speaker='interviewer', start_sec=3595, end_sec=3599, text='如何验证？'),
        dict(speaker='candidate', start_sec=3599, end_sec=3600, text='先回放。'),
        dict(speaker='candidate', start_sec=3600, end_sec=3605, text='再统计每轮错误率。'),
    ]
    pair = dict(question_index=4, start_sec=3595, end_sec=3605, question='如何验证？', answer='先回放。再统计每轮错误率。')
    pair['evidence'] = turn_evidence('rec', pair, segments)
    feedback = [dict(question_index=4, quote='再统计每轮错误率')]
    item = link_report_items(feedback, [pair])[0]
    assert item['question_index'] == 4
    assert item['evidence'][0]['time_range'] == '01:00:00–01:00:05'
    assert item['evidence'][0]['excerpt'] == segments[-1]['text']
    assert not link_report_items(feedback, [dict(pair, answer='润色后内容已变化')])[0]['evidence']


def test_reject_estimated_times_and_missing_asr_endpoints():
    rows = _segments_from_text_blob('如何验证结果？我使用离线样本回放。')
    turn = dict(question=rows[0]['text'], answer=rows[1]['text'], start_sec=0, end_sec=rows[-1]['end_sec'])
    assert not turn_evidence('rec', turn, rows)
    normalized = _normalize_segments([
        dict(start=0, end=3, text='如何验证结果？'),
        dict(start=3, end=5, text='我使用'),
        dict(start=5, text='离线样本回放。'),
    ])
    assert normalized[-1]['timing_estimated']
    assert not turn_evidence('rec', dict(turn, end_sec=10), normalized)


def test_reject_ambiguous_or_invalid_model_references():
    quote = '重复执行同一测试。'
    source = dict(speaker='candidate', excerpt=quote)
    pair = dict(question_index=1, answer=quote * 2, evidence=[source, source])
    items = [dict(question_index=index, quote=quote) for index in (1, True, '1', None, [1])]
    assert all(not item['evidence'] for item in link_report_items(items, [pair]))
    assert not link_report_items(None, [pair])
