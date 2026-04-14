from retro_app.services.evidence import make_evidence


def test_evidence_shape():
    evidence = make_evidence('recording', 'rec-1', '00:00:10', 'example')
    assert evidence['source_type'] == 'recording'
    assert evidence['source_id'] == 'rec-1'
