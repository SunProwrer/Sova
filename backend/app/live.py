"""Redis accelerates reads and distributes invalidations. PostgreSQL is authoritative.
Versioned cache keys avoid stale state after concurrent transactions. Pub/Sub loss
is repaired by clients on reconnect / periodic refresh.
"""
import os, json, logging
URL=os.getenv('REDIS_URL','redis://redis:6379/0')
client=None
if URL:
    import redis
    client=redis.Redis.from_url(URL,decode_responses=True,socket_timeout=1,socket_connect_timeout=1)
TTL=86400
log=logging.getLogger(__name__)
def read(game_id,version):
    if client:
        try:
            raw=client.get(f'quiz:state:{game_id}:{version}')
            if raw: return json.loads(raw)
        except Exception: log.warning('Redis cache unavailable')
    return None
def write(game_id,version,state):
    if client:
        try:
            key=f'quiz:state:{game_id}:{version}'
            rank=f'quiz:rank:{game_id}:{version}'
            with client.pipeline() as p:
                p.setex(key,TTL,json.dumps(state,ensure_ascii=False))
                scores={str(x['id']):x['score'] for x in state['leaders']}
                if scores: p.zadd(rank,scores); p.expire(rank,TTL)
                p.execute()
        except Exception: log.warning('Redis write unavailable')
def ranking(game_id,version,leaders):
    if client and leaders:
        try:
            ids=client.zrevrange(f'quiz:rank:{game_id}:{version}',0,-1)
            if len(ids)==len(leaders):
                by_id={str(x['id']):x for x in leaders}
                return sorted([by_id[i] for i in ids],key=lambda x:(-x['score'],x['id']))
        except Exception: log.warning('Redis ranking unavailable')
    return leaders
def notify(game_id=None):
    if client:
        try:
            with client.pipeline() as p:
                if game_id is not None: p.publish(f'quiz:game:{game_id}','changed')
                p.publish('quiz:catalog','changed'); p.execute()
        except Exception: log.warning('Redis pubsub unavailable')
