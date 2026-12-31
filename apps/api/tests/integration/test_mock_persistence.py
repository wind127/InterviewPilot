import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from retro_app.api import router
from retro_app.db.base import Base
from retro_app.models.entities import CandidateProfile, MockGenerationTask, MockInterviewSession
from retro_app.schemas.api import FollowupRequest, MockGenerateRequest


@pytest.fixture
def mock_db(monkeypatch):
    # 本地内存数据库和规则题目，不访问模型服务。
    engine = create_engine('sqlite://')
    Base.metadata.create_all(engine)
    monkeypatch.setattr(router, '_generate_mock_questions_with_llm', lambda *args: [])
    with Session(engine) as db:
        db.add(CandidateProfile(id='candidate', display_name='Synthetic'))
        db.commit()
    try:
        yield engine
    finally:
        engine.dispose()


def generate(engine):
    with Session(engine, autoflush=False) as db:
        return router.generate_mock(MockGenerateRequest(profile_id='candidate'), db)


def test_store_and_cache_hit_share_a_single_completed_session(mock_db):
    fresh = generate(mock_db)
    assert generate(mock_db) == fresh
    with Session(mock_db) as db:
        assert db.scalars(select(MockInterviewSession)).one().id == fresh.session_id
        tasks = db.scalars(select(MockGenerationTask)).all()
        assert len(tasks) == 2
        assert {t.current_stage for t in tasks} == {'mock_store', 'mock_cache_hit'}
        for task in tasks:
            detail = json.loads(task.detail_json)
            assert task.status == 'completed'
            assert task.result_session_id == detail['result_session_id'] == fresh.session_id
            if task.current_stage == 'mock_store':
                assert detail['stage_details']['mock_store']['session_id'] == fresh.session_id


@pytest.mark.parametrize('cached', [False, True])
def test_failed_status_update_rolls_back_only_the_new_session(mock_db, cached):
    previous = generate(mock_db) if cached else None
    # 在最终状态更新时模拟数据库拒绝写入，验证实际事务边界。
    with mock_db.begin() as conn:
        conn.exec_driver_sql("""
            CREATE TRIGGER reject_completion BEFORE UPDATE OF status ON mock_generation_tasks
            WHEN NEW.status = 'completed'
            BEGIN SELECT RAISE(ABORT, 'synthetic database failure'); END
        """)
    with pytest.raises(IntegrityError):
        generate(mock_db)
    with Session(mock_db) as db:
        failed = db.scalars(select(MockGenerationTask).where(MockGenerationTask.status == 'failed')).one()
        assert not failed.result_session_id
        assert 'synthetic database failure' not in failed.error_message
        assert json.loads(failed.detail_json)['last_error'] == failed.error_message
        ids = db.scalars(select(MockInterviewSession.id)).all()
        assert ids == ([previous.session_id] if previous else [])


def test_invalid_generated_data_never_enters_the_cache(mock_db, monkeypatch):
    monkeypatch.setattr(router, '_generate_mock_questions_with_llm', lambda *args: [{'invalid': 'synthetic question'}])
    with pytest.raises(ValidationError):
        generate(mock_db)
    with Session(mock_db) as db:
        assert db.scalar(select(MockInterviewSession)) is None
        task = db.scalars(select(MockGenerationTask)).one()
        assert task.status == 'failed' and not task.result_session_id
        assert 'synthetic question' not in task.error_message


def test_invalid_cached_questions_are_regenerated_without_overwriting_old_sessions(mock_db):
    old = generate(mock_db)
    with Session(mock_db) as db:
        db.get(MockInterviewSession, old.session_id).questions_json = '[{"invalid": true}]'
        db.commit()
    recovered = generate(mock_db)
    assert recovered.session_id != old.session_id
    assert generate(mock_db) == recovered
    with Session(mock_db) as db:
        assert db.get(MockInterviewSession, old.session_id).questions_json == '[{"invalid": true}]'
        assert len(db.scalars(select(MockInterviewSession)).all()) == 2


def test_incomplete_cache_never_returns_questions_missing_from_the_session(mock_db, monkeypatch):
    old = generate(mock_db)
    with Session(mock_db) as db:
        row = db.get(MockInterviewSession, old.session_id)
        row.questions_json = json.dumps(json.loads(row.questions_json)[:1])
        db.commit()
    generator = Mock(side_effect=AssertionError('Valid existing questions should be reused'))
    monkeypatch.setattr(router, '_generate_mock_questions_with_llm', generator)
    recovered = generate(mock_db)
    assert recovered.questions[0] == old.questions[0]
    assert len(recovered.questions) == len(old.questions)
    selected = recovered.questions[-1]
    provider = Mock(return_value=['A follow-up'])
    monkeypatch.setattr(router.registry, 'bundle', lambda: SimpleNamespace(
        llm=SimpleNamespace(generate_followups=provider)
    ))
    with Session(mock_db) as db:
        answer = FollowupRequest(question_id=selected.question_id, candidate_answer='Synthetic answer')
        result = router.generate_followups(recovered.session_id, answer, db)
        provider.assert_called_once_with(selected.prompt, answer.candidate_answer, {'session_id': recovered.session_id})
        assert result.session_id == recovered.session_id
        assert result.question_id == selected.question_id
        assert result.followups == ['A follow-up']
        assert len(json.loads(db.get(MockInterviewSession, old.session_id).questions_json)) == 1
    assert generate(mock_db) == recovered


@pytest.mark.parametrize('question_id', ['missing-question', ''])
def test_unknown_question_does_not_forward_an_answer_to_the_model(mock_db, monkeypatch, question_id):
    session = generate(mock_db)
    provider = Mock(return_value=[])
    monkeypatch.setattr(router.registry, 'bundle', lambda: SimpleNamespace(
        llm=SimpleNamespace(generate_followups=provider)
    ))
    with Session(mock_db) as db, pytest.raises(HTTPException) as error:
        answer = FollowupRequest(question_id=question_id, candidate_answer='Synthetic answer')
        router.generate_followups(session.session_id, answer, db)
    assert error.value.status_code == 404
    provider.assert_not_called()


def test_missing_prompt_never_sends_the_question_id_as_the_prompt(mock_db, monkeypatch):
    session = generate(mock_db)
    with Session(mock_db) as db:
        row = db.get(MockInterviewSession, session.session_id)
        row.questions_json = '[{"question_id": "existing", "prompt": "  "}]'
        db.commit()
        bundle = Mock(side_effect=AssertionError('No prompt available'))
        monkeypatch.setattr(router.registry, 'bundle', bundle)
        with pytest.raises(HTTPException) as error:
            answer = FollowupRequest(question_id='existing', candidate_answer='Synthetic answer')
            router.generate_followups(session.session_id, answer, db)
        assert error.value.status_code == 422
        bundle.assert_not_called()
