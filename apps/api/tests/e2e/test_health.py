from fastapi.testclient import TestClient

from retro_app.main import app


def test_root_health():
    client = TestClient(app)
    resp = client.get('/')
    assert resp.status_code == 200
    assert resp.json()['status'] == 'ok'
