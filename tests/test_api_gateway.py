import json
from unittest.mock import patch, MagicMock
from api_gateway.app import app

def make_mock_response(text):
    m = MagicMock()
    m.status_code = 200
    m.json.return_value = {'text': text}
    m.raise_for_status.return_value = None
    return m

def test_chat_endpoint(monkeypatch):
    client = app.test_client()
    # patch requests.post used by api_gateway to call dialog-svc
    with patch('api_gateway.app.requests.post') as mock_post:
        mock_post.return_value = make_mock_response('Mocked LLM response')
        res = client.post('/api/chat', json={'text': 'Hi', 'session_id': 'test'})
        assert res.status_code == 200
        data = res.get_json()
        assert 'text' in data
        assert data['text'] == 'Mocked LLM response'
