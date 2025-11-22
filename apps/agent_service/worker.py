import os
from rq import Worker, Queue, Connection
import redis

REDIS_URL = os.environ.get('REDIS_URL', 'redis://localhost:6379/0')
redis_conn = redis.Redis.from_url(REDIS_URL)

if __name__ == '__main__':
    with Connection(redis_conn):
        qs = ['default']
        w = Worker(map(Queue, qs))
        w.work()
