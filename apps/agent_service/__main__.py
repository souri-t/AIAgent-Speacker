"""agent_service ワーカーのエントリポイント。"""
import os
import redis
from rq import Worker, Queue

if __name__ == '__main__':
    redis_url = os.environ.get('REDIS_URL', 'redis://localhost:6379/0')
    redis_conn = redis.Redis.from_url(redis_url)
    queue = Queue('default', connection=redis_conn)
    worker = Worker([queue], connection=redis_conn)
    worker.work()
