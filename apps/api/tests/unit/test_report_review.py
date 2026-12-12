import json
from unittest.mock import Mock

import pytest

from retro_app.plugins.defaults import LLMOrRuleReportSynthesizer, SimpleReportSynthesizer
from retro_app.services.evidence import link_report_items, turn_evidence
from retro_app.services.report_notes import render_report_notes_markdown, report_for_display


def sample_report():
    question = '怎么处理重复请求？'
    answer = '先按请求编号查询，再决定是否执行。'
    pair = dict(question_index=3, question=question, answer=answer, start_sec=20, end_sec=40)
    pair['evidence'] = turn_evidence('recording', pair, [
        dict(speaker='interviewer', start_sec=20, end_sec=24, text=question),
        dict(speaker='candidate', start_sec=24, end_sec=40, text=answer),
    ])
    return dict(recording_id='recording', qa_pairs=[pair], pipeline_meta={
        'provider_backends': dict(asr='local-whisper-cli', report_synthesizer='llm-cloud')
    })


def test_only_explicit_sourced_strengths_are_highlights():
    report = sample_report()
    cited = dict(quote='先按请求编号查询', question_index=3, kind='strength')
    report['feedback'] = link_report_items([
        dict(cited, title='先查再执行', detail='顺序明确。'),
        dict(cited, title='系统设计不够清晰', detail='缺少失败处理。'),
        dict(cited, title='系统设计', kind=None),
        dict(cited, title='回答优秀', quote='完全没有说过的话'),
    ], report['qa_pairs'])
    report['missing_points'] = link_report_items([
        dict(cited, title='说明完整流程', detail='应举一个反例。'),
        dict(cited, title='系统设计不够清晰', detail='缺少失败处理。'),
    ], report['qa_pairs'])
    items = report_for_display(report)['review']['items']
    assert {row['title']: row['category'] for row in items} == {
        '先查再执行': 'strength', '系统设计不够清晰': 'improvement', '系统设计': 'observation',
        '回答优秀': 'pending', '说明完整流程': 'improvement',
    }
    assert len(items) == 5
    markdown = render_report_notes_markdown(report)
    highlights = markdown.split('## 表现亮点')[1].split('##')[0]
    assert '先查再执行' in highlights and '系统设计' not in highlights and '回答优秀' not in highlights
    assert markdown.count('系统设计不够清晰') == 1
    assert '回答优秀' in markdown.split('## 待核对')[1]


@pytest.mark.parametrize('change', [
    {'source_id': 'another'}, {'excerpt': '错引'}, {'speaker': 'interviewer'},
    {'start_sec': -1}, {'time_range': None},
])
def test_mismatched_citation_cannot_support_feedback(change):
    report = sample_report()
    excerpt = dict(report['qa_pairs'][0]['evidence'][1], **change)
    report['feedback'] = [dict(title='回答扎实', kind='strength', question_index=3, evidence=[excerpt])]
    assert report_for_display(report)['review']['items'][0]['category'] == 'pending'
    assert '[Q3]' not in render_report_notes_markdown(report)


@pytest.mark.parametrize('raw', [None, 'not JSON', '{"feedback":true}', json.dumps({
    'experience_digest': [], 'feedback': {}, 'missing_points': [], 'improvement_actions': [],
})])
def test_model_failure_offers_practice_not_judgment(raw):
    model = Mock()
    model._chat_json.return_value = raw
    synthesizer = LLMOrRuleReportSynthesizer(model, SimpleReportSynthesizer())
    result = synthesizer.synthesize(sample_report())
    assert synthesizer.last_backend == 'rule-fallback'
    assert result['feedback'] == result['missing_points'] == []
    assert '1 组' in result['experience_digest']
    assert result['improvement_actions']


def test_empty_input_never_requests_or_invents_an_assessment():
    model = Mock()
    result = LLMOrRuleReportSynthesizer(model, SimpleReportSynthesizer()).synthesize({'qa_pairs': []})
    model._chat_json.assert_not_called()
    assert result['feedback'] == result['missing_points'] == result['improvement_actions'] == []
    assert '未提取' in result['experience_digest']


def test_old_rule_assessments_are_not_presented_as_facts():
    report = sample_report()
    report['pipeline_meta']['provider_backends']['report_synthesizer'] = 'rule-fallback'
    report.update(experience_digest='套用模板', feedback=[dict(title='缺少可量化结果')])
    review = report_for_display(report)['review']
    assert review['mode'] == 'practice' and not review['items'] and review['actions']
    markdown = render_report_notes_markdown(report)
    assert '套用模板' not in markdown and '缺少可量化结果' not in markdown
    assert report['experience_digest'] == '套用模板'


def test_display_and_export_hide_misplaced_or_demo_transcripts():
    report = sample_report()
    pair = report['qa_pairs'][0]
    report['qa_pairs_raw'] = [pair]
    report['feedback'] = [dict(title='有实例', kind='strength', question_index=3, evidence=[pair['evidence'][1]])]
    report['recording_id'] = 'different'
    displayed = report_for_display(report)
    assert not displayed['qa_pairs'][0]['evidence']
    assert not displayed['qa_pairs_raw'][0]['evidence']
    assert displayed['review']['items'][0]['category'] == 'pending'
    assert '00:24–00:40' not in render_report_notes_markdown(report)
    report['recording_id'] = 'recording'
    report['pipeline_meta']['provider_backends']['asr'] = 'dummy'
    assert not report_for_display(report)['qa_pairs'][0]['evidence']
    assert report_for_display(report)['review']['mode'] == 'practice'
    assert len(pair['evidence']) == 2
