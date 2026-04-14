from retro_app.services.mock_generation import filter_questions_by_resources


def test_filter_questions_by_resource_ids():
    questions = [
        {'question_id': 'q1', 'evidence': [{'source_id': 'r1'}]},
        {'question_id': 'q2', 'evidence': [{'source_id': 'r2'}]},
    ]
    filtered = filter_questions_by_resources(questions, {'r2'})
    assert len(filtered) == 1
    assert filtered[0]['question_id'] == 'q2'
