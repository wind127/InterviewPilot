import time

from fastapi.testclient import TestClient
from sqlalchemy import select

from retro_app.core.config import settings
from retro_app.db.session import SessionLocal
from retro_app.main import app
from retro_app.models.entities import AnalysisJob
from retro_app.plugins.registry import registry
from retro_app.services.analysis_service import run_analysis_pipeline


def _find_asset(rows, asset_id):
    for row in rows:
        if row.get('asset_id') == asset_id:
            return row
    return None


def test_upload_report_mock_and_asset_management_flow():
    old_values = {
        'llm_provider': settings.llm_provider,
        'asr_provider': settings.asr_provider,
        'qa_structurer_provider': settings.qa_structurer_provider,
        'report_synthesizer_provider': settings.report_synthesizer_provider,
        'strict_real_qa': settings.strict_real_qa,
    }
    settings.llm_provider = 'dummy'
    settings.asr_provider = 'dummy'
    settings.qa_structurer_provider = 'rule'
    settings.report_synthesizer_provider = 'simple'
    settings.strict_real_qa = False

    try:
        with TestClient(app) as client:
            profile = client.post('/api/v1/profiles', json={'display_name': 'Test Candidate'})
            assert profile.status_code == 200
            profile_id = profile.json()['profile_id']

            context_before = client.get('/api/v1/profiles/current/context')
            assert context_before.status_code == 200
            assert 'professional_background' in context_before.json()

            assets_initial = client.get('/api/v1/assets/current')
            assert assets_initial.status_code == 200
            assets_initial_json = assets_initial.json()
            assert assets_initial_json['profile_id'] == profile_id
            assert assets_initial_json['resumes'] == []
            assert assets_initial_json['recordings'] == []
            assert assets_initial_json['question_assets'] == []
            assert 'context' in assets_initial_json

            resume = client.post(
                '/api/v1/assets/resume',
                files={'file': ('resume.pdf', b'%PDF-1.4 test', 'application/pdf')},
            )
            assert resume.status_code == 200
            resume_asset_id = resume.json()['asset_id']

            question_asset = client.post(
                '/api/v1/assets/questions',
                files={'file': ('questions.txt', '请介绍一下你的项目？\n为什么选择 Kafka？\n如何保证幂等性？'.encode('utf-8'), 'text/plain')},
            )
            assert question_asset.status_code == 200
            question_asset_id = question_asset.json()['asset_id']
            assert question_asset.json()['question_count'] >= 2

            recording = client.post(
                '/api/v1/assets/recordings',
                files={'file': ('recording.mp4', b'\x00\x00\x00\x18ftypisom', 'video/mp4')},
            )
            assert recording.status_code == 200

            job_id = recording.json()['job_id']
            recording_id = recording.json()['asset_id']

            assets_after_upload = client.get('/api/v1/assets/current')
            assert assets_after_upload.status_code == 200
            assets_after_upload_json = assets_after_upload.json()
            assert len(assets_after_upload_json['resumes']) == 1
            assert len(assets_after_upload_json['question_assets']) == 1
            uploaded_recording = _find_asset(assets_after_upload_json['recordings'], recording_id)
            assert uploaded_recording is not None
            assert uploaded_recording['latest_job'] is not None
            assert uploaded_recording['latest_job']['job_id'] == job_id
            assert isinstance(uploaded_recording['latest_job']['progress_percent'], int)
            assert uploaded_recording['latest_job']['eta_seconds'] is None or isinstance(uploaded_recording['latest_job']['eta_seconds'], int)
            assert uploaded_recording['created_at'].endswith('+00:00')

            final = None
            for _ in range(180):
                status = client.get(f'/api/v1/jobs/{job_id}')
                assert status.status_code == 200
                payload = status.json()
                assert isinstance(payload.get('progress_percent'), int)
                assert payload.get('eta_seconds') is None or isinstance(payload.get('eta_seconds'), int)
                if payload['status'] in {'completed', 'failed'}:
                    final = payload
                    break
                time.sleep(0.2)

            assert final is not None, 'job did not reach terminal state within timeout'
            assert final['status'] == 'completed'

            report = client.get(f'/api/v1/reports/{recording_id}')
            assert report.status_code == 200
            report_json = report.json()
            assert 'qa_pairs' in report_json
            assert 'resume_suggestions' in report_json
            assert report_json['qa_pairs']
            assert all(not pair['evidence'] for pair in report_json['qa_pairs'])
            assert all(not item['evidence'] for item in report_json['feedback'])
            assert report_json['review']['mode'] == 'practice'
            assert not report_json['review']['items']
            assert report_json['review']['actions']

            notes = client.get(f'/api/v1/reports/{recording_id}/notes')
            assert notes.status_code == 200
            assert notes.headers['content-type'].startswith('text/markdown')
            assert '##' in notes.text
            assert '待核对' in notes.text
            assert report_json['review']['summary'] in notes.text
            assert '## 自查练习' in notes.text

            assets_after_report = client.get('/api/v1/assets/current')
            assert assets_after_report.status_code == 200
            assets_after_report_json = assets_after_report.json()
            finished_recording = _find_asset(assets_after_report_json['recordings'], recording_id)
            assert finished_recording is not None
            assert finished_recording['has_report'] is True
            assert finished_recording['latest_job']['status'] == 'completed'
            assert finished_recording['latest_job']['progress_percent'] == 100
            assert finished_recording['latest_job']['eta_seconds'] == 0

            mock = client.post('/api/v1/mock-sessions/generate', json={
                'profile_id': profile_id,
                'recording_ids': [recording_id],
                'question_asset_ids': [question_asset_id],
                'options': {
                    'question_focus': ['basic_knowledge', 'project_experience'],
                    'question_count': 6,
                    'difficulty': 'medium',
                    'convergence': 'convergent',
                    'interview_type': 'technical',
                },
            })
            assert mock.status_code == 200
            mock_json = mock.json()
            assert len(mock_json['questions']) >= 1

            mock_cached = client.post('/api/v1/mock-sessions/generate', json={
                'profile_id': profile_id,
                'recording_ids': [recording_id],
                'question_asset_ids': [question_asset_id],
                'options': {
                    'question_focus': ['basic_knowledge', 'project_experience'],
                    'question_count': 6,
                    'difficulty': 'medium',
                    'convergence': 'convergent',
                    'interview_type': 'technical',
                },
            })
            assert mock_cached.status_code == 200
            assert mock_cached.json()['session_id'] == mock_json['session_id']

            qid = mock_json['questions'][0]['question_id']
            followup = client.post(
                f"/api/v1/mock-sessions/{mock_json['session_id']}/followups",
                json={'question_id': qid, 'candidate_answer': 'I used retries and idempotent hashing.'},
            )
            assert followup.status_code == 200
            assert len(followup.json()['followups']) >= 1

            del_resume = client.delete(f'/api/v1/assets/resume/{resume_asset_id}')
            assert del_resume.status_code == 200
            assert del_resume.json()['deleted'] is True

            del_question_asset = client.delete(f'/api/v1/assets/questions/{question_asset_id}')
            assert del_question_asset.status_code == 200
            assert del_question_asset.json()['deleted'] is True

            del_recording = client.delete(f'/api/v1/assets/recordings/{recording_id}')
            assert del_recording.status_code == 200
            assert del_recording.json()['deleted'] is True

            assets_after_delete = client.get('/api/v1/assets/current')
            assert assets_after_delete.status_code == 200
            after_delete_json = assets_after_delete.json()
            assert after_delete_json['resumes'] == []
            assert after_delete_json['recordings'] == []
            assert after_delete_json['question_assets'] == []

            report_after_delete = client.get(f'/api/v1/reports/{recording_id}')
            assert report_after_delete.status_code == 404
    finally:
        settings.llm_provider = old_values['llm_provider']
        settings.asr_provider = old_values['asr_provider']
        settings.qa_structurer_provider = old_values['qa_structurer_provider']
        settings.report_synthesizer_provider = old_values['report_synthesizer_provider']
        settings.strict_real_qa = old_values['strict_real_qa']


def test_strict_real_qa_rejects_dummy_asr_fallback():
    old_values = {
        'llm_provider': settings.llm_provider,
        'asr_provider': settings.asr_provider,
        'qa_structurer_provider': settings.qa_structurer_provider,
        'report_synthesizer_provider': settings.report_synthesizer_provider,
        'strict_real_qa': settings.strict_real_qa,
    }
    settings.llm_provider = 'dummy'
    settings.asr_provider = 'dummy'
    settings.qa_structurer_provider = 'rule'
    settings.report_synthesizer_provider = 'simple'
    settings.strict_real_qa = True

    try:
        with TestClient(app) as client:
            profile = client.post('/api/v1/profiles', json={'display_name': 'Strict QA Candidate'})
            assert profile.status_code == 200

            recording = client.post(
                '/api/v1/assets/recordings',
                files={'file': ('recording.mp4', b'\x00\x00\x00\x18ftypisom', 'video/mp4')},
            )
            assert recording.status_code == 200

            job_id = recording.json()['job_id']
            recording_id = recording.json()['asset_id']

            # 直接执行流水线，避免被全局 worker 队列阻塞导致测试不稳定。
            with SessionLocal() as db:
                job = db.scalar(select(AnalysisJob).where(AnalysisJob.id == job_id))
                assert job is not None
                run_analysis_pipeline(db, job, registry.bundle())

            status = client.get(f'/api/v1/jobs/{job_id}')
            assert status.status_code == 200
            final = status.json()
            assert final['status'] == 'failed'
            assert 'strict_real_qa' in (final.get('error_message') or '')

            transcribe = final.get('stage_details', {}).get('transcribe', {})
            assert transcribe.get('backend') == 'dummy'
            assert transcribe.get('asr_error')

            # 严格模式下不应产出报告
            report = client.get(f'/api/v1/reports/{recording_id}')
            assert report.status_code == 404
    finally:
        settings.llm_provider = old_values['llm_provider']
        settings.asr_provider = old_values['asr_provider']
        settings.qa_structurer_provider = old_values['qa_structurer_provider']
        settings.report_synthesizer_provider = old_values['report_synthesizer_provider']
        settings.strict_real_qa = old_values['strict_real_qa']
