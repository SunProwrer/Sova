import time, secrets, hmac
from sqlalchemy import select
from fastapi import HTTPException
from .db import Game, Participant, Answer, Quiz, Question, Option, User
from . import live
from .security import decrypt_room, encrypt_room, new_room_password
ACTIVE=('lobby','running','paused')
def fail(message,status=409): raise HTTPException(status,message)
def quiz_questions(db,qid):
    qs=db.scalars(select(Question).where(Question.quiz_id==qid).order_by(Question.position)).all()
    return [{'text':q.text,'image':q.image,'answer_type':q.answer_type,'points':q.points,
             'options':[{'text':o.text,'image':o.image,'correct':o.correct} for o in db.scalars(select(Option).where(Option.question_id==q.id).order_by(Option.position))]} for q in qs]
def active_game(db,qid): return db.scalar(select(Game).where(Game.quiz_id==qid,Game.status.in_(ACTIVE)).order_by(Game.id.desc()).limit(1))
def room_code(db,preferred=None):
    if preferred:
        if db.scalar(select(Game.id).where(Game.room_code==preferred)): fail('Код комнаты уже занят')
        return preferred
    for _ in range(50):
        code=f'{secrets.randbelow(900000)+100000}'
        if not db.scalar(select(Game.id).where(Game.room_code==code)): return code
    fail('Не удалось подобрать код, повторите запрос',503)
def current_question(g): return g.snapshot['questions'][g.current]
def set_question(g,now):
    g.revealed=False; g.remaining=None
    g.deadline=now+g.snapshot['seconds'] if g.snapshot['seconds'] is not None else None

def points_for(base,seconds,remaining,correct):
    if not correct: return 0
    if seconds is None: return base
    ratio=max(0,min(1,(remaining or 0)/seconds))
    return min(base,max((base+1)//2,round(base*(0.5+0.5*ratio))))
def transition(g,action,now):
    if action=='start' and g.status=='lobby':
        g.status='running'; g.started_at=now; set_question(g,now)
    elif action=='pause' and g.status=='running':
        g.remaining=max(0,g.deadline-now) if g.deadline is not None else None
        g.deadline=None; g.status='paused'
    elif action=='resume' and g.status=='paused':
        g.status='running'; g.deadline=now+g.remaining if g.remaining is not None else None; g.remaining=None
    elif action=='reveal' and g.status=='running' and not g.revealed:
        g.revealed=True
    elif action=='next' and g.status=='running':
        if g.current+1>=len(g.snapshot['questions']): finish(g,now,'finished')
        else: g.current+=1; set_question(g,now)
    elif action in ('finish','cancel') and g.status in ACTIVE:
        finish(g,now,'cancelled' if action=='cancel' or g.status=='lobby' else 'finished')
    else: fail('Действие недоступно в текущем состоянии')
def finish(g,now,status):
    g.status=status; g.ended_at=now; g.room_code=None; g.deadline=None; g.remaining=None

def raw_state(db,g):
    cached=live.read(g.id,g.version)
    if cached is not None: return cached
    ps=db.scalars(select(Participant).where(Participant.session_id==g.id).order_by(Participant.score.desc(),Participant.id)).all()
    ans=db.scalars(select(Answer).where(Answer.session_id==g.id,Answer.question_index==g.current)).all()
    counts=[0]*len(current_question(g)['options'])
    for a in ans:
        for i in a.selected: counts[i]+=1
    result={'leaders':[{'id':p.id,'name':p.name,'score':p.score} for p in ps],
            'answers':{str(a.participant_id):{'selected':a.selected,'points':a.points,'correct':a.correct} for a in ans},'counts':counts}
    live.write(g.id,g.version,result)
    return result

def state(db,g,host=False,pid=None):
    raw=raw_state(db,g); leaders=live.ranking(g.id,g.version,raw['leaders'])
    q=current_question(g); show=g.status in ('running','paused')
    question=None
    if show:
        question={k:v for k,v in q.items() if k!='options'}
        question['options']=[{k:v for k,v in o.items() if k!='correct' or host or g.revealed} for o in q['options']]
    result={'id':g.id,'quiz_id':g.quiz_id,'title':g.snapshot['title'],'status':g.status,'access':g.access,'code':g.original_code,
      'question_index':g.current,'question_count':len(g.snapshot['questions']),'seconds':g.snapshot['seconds'], 'deadline':g.deadline,
      'remaining':g.remaining,'server_time':time.time(),'revealed':g.revealed,'question':question,'participant_count':len(leaders),
      'answered_count':len(raw['answers']),'leaders':leaders if host or g.revealed or g.status in ('finished','cancelled','lobby') else [],'version':g.version}
    if host: result.update(counts=raw['counts'],password=decrypt_room(g.room_secret))
    else:
        a=raw['answers'].get(str(pid)); result['my_answer']=({'selected':a['selected'],**({'points':a['points'],'correct':a['correct']} if g.revealed else {})} if a else None)
        result['my_score']=next((p['score'] for p in leaders if p['id']==pid),0) if g.revealed or g.status in ('finished','cancelled') else None
    return result
