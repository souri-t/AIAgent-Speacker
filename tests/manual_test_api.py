import requests

BASE = 'http://localhost:5000'

def test_chat():
    r = requests.post(BASE + '/api/chat', json={'text': 'Hello', 'session_id': 'web'})
    print('chat', r.status_code, r.text)

def test_agent():
    r = requests.post(BASE + '/api/agent/task', json={'prompt': 'Create a CSV parser', 'session_id': 'web'})
    print('agent create', r.status_code, r.text)

if __name__ == '__main__':
    test_chat()
    test_agent()
