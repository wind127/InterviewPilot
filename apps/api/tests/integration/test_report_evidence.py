import json
from unittest.mock import Mock

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from retro_app.api.router import get_report, get_report_notes
from retro_app.db.base import Base
from retro_app.models.entities import AnalysisJob, InterviewTurn, RecordingAsset, RetroReport
from retro_app.plugins.defaults import DummyLLMProvider, LLMOrRuleReportSynthesizer, SimpleReportSynthesizer
from retro_app.plugins.registry import registry
from retro_app.services.analysis_service import run_analysis_pipeline
from retro_app.services.report_notes import render_report_notes_markdown, report_for_display


def test_report_evidence_survives_retry_and_rejects_unverified_quotes():
    examples = [
        ('请介绍你的项目？', '我实现了一套订单服务', 'candidate'),
        ('然后呢，怎么防止重复下单？', '每次下单前校验请求编号。', 'candidate'),
        ('缓存如何刷新？', '提交后发送缓存失效通知。', 'candidate'),
        ('为什么做压测？', '我想验证高峰期的响应时间。', 'candidate'),
        ('如何限制并发？', '我用固定数量的工作线程。', 'candidate'),
        ('数据库怎么选？', '主要看事务隔离的要求。', 'unknown'),
        ('查询耗时是多少？', '查询延迟是[听不清]毫秒。', 'candidate'),
        ('告警怎么配置？', '错误率超过阈值就通知值班人。', 'candidate'),
        ('为什么选择队列？', '队列可以缓冲突发流量。', 'candidate'),
        ('具体怎么验证？', '我用离线样本进行回放。', 'candidate'),
    ]
    segments, turns, feedback = [], [], []
    for index, (question, answer, speaker) in enumerate(examples, start=1):
        start = (index - 1) * 10
        segments.extend([
            dict(speaker='interviewer', start_sec=start, end_sec=start + 3, text=question),
            dict(speaker=speaker, start_sec=start + 3, end_sec=start + 10, text=answer),
        ])
        turns.append(dict(question=question, answer=answer, start_sec=start, end_sec=start + 10))
        feedback.append(dict(title=f'建议 {index}', detail='可补充指标', question_index=index, quote=answer))
    turns[7].update(start_sec=60, end_sec=70)
    feedback[1].update(title='幂等步骤清晰', detail='说明了请求编号的作用。', kind='strength')
    feedback[8]['quote'] = examples[1][1]
    feedback[9]['question_index'] = 888
    feedback[9]['evidence'] = [{'excerpt': '虚构证据'}]
    response = dict(experience_digest='练习记录', feedback=feedback[1:], missing_points=feedback[:1], improvement_actions=[])
    model = Mock(last_backend='test')
    model._chat_json.return_value = json.dumps(response, ensure_ascii=False)
    plugins = registry.bundle()
    plugins.llm = DummyLLMProvider()
    plugins.asr = Mock(last_backend='local-faster-whisper:test', last_error='')
    plugins.asr.transcribe.return_value = segments
    plugins.qa_structurer = Mock(last_backend='test')
    plugins.qa_structurer.structure.return_value = turns
    plugins.report_synthesizer = LLMOrRuleReportSynthesizer(model, SimpleReportSynthesizer())

    engine = create_engine('sqlite://')
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        recording = RecordingAsset(id='rec', profile_id='profile', file_path='test', file_name='test', file_hash='test')
        job = AnalysisJob(profile_id='profile', recording_asset_id='rec')
        db.add_all([recording, job])
        db.commit()
        for attempt in range(2):
            run_analysis_pipeline(db, job, plugins)
            assert job.status == 'completed', (attempt, job.error_message)
            report = json.loads(db.scalars(select(RetroReport)).one().report_json)
            assert len(db.scalars(select(InterviewTurn)).all()) == 10
        served = get_report(recording.id, db)
        exported = get_report_notes(recording.id, db).body.decode()

    items = report['missing_points'] + report['feedback']
    assert len(items) == len(report['qa_pairs']) == 10
    for index, item in enumerate(items, start=1):
        pair = report['qa_pairs'][index - 1]
        if index in (6, 7, 8):
            assert pair['evidence'] == [], index
        else:
            assert pair['evidence'][-1]['excerpt'] == examples[index - 1][1], index
        if index <= 5:
            assert item['question_index'] == index
            assert item['evidence'] == [pair['evidence'][-1]]
            assert item['evidence'][0]['anchor'] == f't={index * 10 - 7}-{index * 10}'
        else:
            assert item['evidence'] == [] and not item.get('question_index'), index
        assert 'quote' not in item

    markdown = render_report_notes_markdown(report)
    review = report_for_display(report)['review']
    assert served['review'] == review and exported == markdown
    assert review['items'][1]['category'] == 'strength'
    assert '幂等步骤清晰' in exported.split('## 表现亮点')[1].split('##')[0]
    assert len([item for item in review['items'] if item['category'] == 'pending']) == 5
    assert review['items'][0]['category'] == 'improvement'
    assert review['items'][0]['start_sec'] == 3
    assert '[Q1](#qa-1)' in markdown and '00:03–00:10' in markdown
    assert '待核对' in markdown and '虚构证据' not in markdown
    prompt = model._chat_json.call_args.args[0][-1]['content']
    assert 'question_index' in prompt and 'quote' in prompt and 'source_id' not in prompt
