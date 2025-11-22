import json
from dialog_svc.app import app

def test_generate_echo():
    client = app.test_client()
    res = client.post('/generate', json={'prompt': 'Hello'})
    assert res.status_code == 200
    data = res.get_json()
    assert 'Echo:' in data.get('text', '')
