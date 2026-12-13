import asyncio, time, os, uuid, io, hmac
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, WebSocket, WebSocketDisconnect
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select, delete
from sqlalchemy.exc import IntegrityError
from PIL import Image, UnidentifiedImageError
from .db import Session, User, Quiz, Question, Option, Game, Participant, Answer
from .schemas import Credentials, QuizIn, LaunchIn, JoinIn, AnswerIn, AccessIn
from .security import hash_password, verify_password, token, claims, new_room_password, encrypt_room, decrypt_room
from .game import ACTIVE, fail, quiz_questions, active_game, room_code, current_question, transition, points_for, state
from . import live

UPLOAD_DIR=Path(os.getenv('UPLOAD_DIR','uploads')); UPLOAD_DIR.mkdir(parents=True,exist_ok=True)
app=FastAPI(title='Quiz API',version='1.0.0')
app.mount('/uploads',StaticFiles(directory=UPLOAD_DIR),name='uploads')
bearer=HTTPBearer(auto_error=False)
def db_dep():
    with Session() as db: yield db
def auth(creds: HTTPAuthorizationCredentials | None=Depends(bearer)):
    if not creds: fail('Требуется авторизация',401)
    return claims(creds.credentials)
def host(c=Depends(auth),db=Depends(db_dep)):
    if c['kind']!='host': fail('Требуется роль ведущего',403)
    user=db.get(User,int(c['sub']))
    if not user: fail('Пользователь не найден',401)
    return user

def commit(db):
    try: db.commit()
    except IntegrityError:
        db.rollback(); fail('Конфликт данных. Повторите операцию')
def own_quiz(db,user,qid,lock=False):
    stmt=select(Quiz).where(Quiz.id==qid,Quiz.owner_id==user.id,Quiz.deleted==False)
    q=db.scalar(stmt.with_for_update() if lock else stmt)
    if not q: fail('Викторина не найдена',404)
    return q
def get_game(db,gid,lock=False):
    stmt=select(Game).where(Game.id==gid)
    g=db.scalar(stmt.with_for_update() if lock else stmt)
    if not g: fail('Сессия не найдена',404)
    return g
def authorize_game(db,g,c):
    if c['kind']=='host' and int(c['sub'])==g.owner_id: return True,None
    if c['kind']=='guest' and c.get('sid')==g.id:
        p=db.get(Participant,int(c['sub']))
        if p and p.session_id==g.id: return False,p.id
    fail('Нет доступа к сессии',403)
def summary(db,q,owner=False):
    g=active_game(db,q.id)
    data={'id':q.id,'title':q.title,'access':q.access,'status':q.status,'seconds':q.seconds,'created_at':q.created_at,
          'author':db.get(User,q.owner_id).login,'question_count':len(quiz_questions(db,q.id)),
          'session':{'id':g.id,'code':g.room_code,'status':g.status} if g else None}
    if owner: data['password']=decrypt_room(q.room_secret)
    return data
def write_questions(db,q,questions):
    ids=select(Question.id).where(Question.quiz_id==q.id)
    db.execute(delete(Option).where(Option.question_id.in_(ids)))
    db.execute(delete(Question).where(Question.quiz_id==q.id))
    for i,question in enumerate(questions):
        row=Question(quiz_id=q.id,position=i,**question.model_dump(exclude={'options'})); db.add(row); db.flush()
        for j,o in enumerate(question.options): db.add(Option(question_id=row.id,position=j,**o.model_dump()))
def set_access(q,access,password):
    q.access=access
    if access=='private':
        if password: q.room_secret=encrypt_room(password)
        elif not q.room_secret: q.room_secret=encrypt_room(new_room_password())
    else: q.room_secret=None

def sync_game_access(db,q):
    g=db.scalar(select(Game).where(Game.quiz_id==q.id,Game.status.in_(ACTIVE)).with_for_update())
    if g:
        g.access=q.access; g.room_secret=q.room_secret; g.version+=1
    return g.id if g else None

@app.get('/api/health')
def health(): return {'status':'ok'}
@app.post('/api/auth/register',status_code=201)
def register(data:Credentials,db=Depends(db_dep)):
    login=data.login.strip().lower()
    if len(login)<3: fail('Логин слишком короткий',422)
    u=User(login=login,password_hash=hash_password(data.password),created_at=time.time()); db.add(u); commit(db)
    return {'token':token('host',u.id),'login':u.login}
@app.post('/api/auth/login')
def login(data:Credentials,db=Depends(db_dep)):
    u=db.scalar(select(User).where(User.login==data.login.strip().lower()))
    if not u or not verify_password(data.password,u.password_hash): fail('Неверный логин или пароль',401)
    return {'token':token('host',u.id),'login':u.login}
@app.get('/api/me')
def me(u=Depends(host)): return {'id':u.id,'login':u.login,'created_at':u.created_at}
@app.get('/api/quizzes')
def quizzes(u=Depends(host),db=Depends(db_dep)):
    return [summary(db,q,True) for q in db.scalars(select(Quiz).where(Quiz.owner_id==u.id,Quiz.deleted==False).order_by(Quiz.id.desc()))]
@app.get('/api/catalog')
def catalog(db=Depends(db_dep)):
    return [summary(db,q) for q in db.scalars(select(Quiz).where(Quiz.access=='public',Quiz.status=='published',Quiz.deleted==False).order_by(Quiz.id.desc()))]
@app.post('/api/quizzes',status_code=201)
def create_quiz(data:QuizIn,u=Depends(host),db=Depends(db_dep)):
    q=Quiz(owner_id=u.id,title=data.title.strip(),access=data.access,status=data.status,seconds=data.seconds,created_at=time.time()); set_access(q,data.access,data.password)
    db.add(q); db.flush(); write_questions(db,q,data.questions); commit(db); live.notify(); return summary(db,q,True)
@app.get('/api/quizzes/{qid}')
def get_quiz(qid:int,u=Depends(host),db=Depends(db_dep)):
    q=own_quiz(db,u,qid); return {**summary(db,q,True),'questions':quiz_questions(db,q.id)}
@app.put('/api/quizzes/{qid}')
def update_quiz(qid:int,data:QuizIn,u=Depends(host),db=Depends(db_dep)):
    q=own_quiz(db,u,qid,True)
    if active_game(db,q.id): fail('Завершите активную игру перед редактированием вопросов. Доступ можно изменить отдельно.')
    q.title=data.title.strip(); q.seconds=data.seconds; q.status=data.status; set_access(q,data.access,data.password)
    write_questions(db,q,data.questions); commit(db); live.notify(); return summary(db,q,True)
@app.patch('/api/quizzes/{qid}/access')
def access(qid:int,data:AccessIn,u=Depends(host),db=Depends(db_dep)):
    q=own_quiz(db,u,qid,True); set_access(q,data.access,data.password); gid=sync_game_access(db,q); commit(db); live.notify(gid); return summary(db,q,True)
@app.delete('/api/quizzes/{qid}')
def remove_quiz(qid:int,u=Depends(host),db=Depends(db_dep)):
    q=own_quiz(db,u,qid,True)
    if active_game(db,q.id): fail('Сначала завершите игру')
    q.deleted=True; commit(db); live.notify(); return {'ok':True}
@app.post('/api/quizzes/{qid}/copy',status_code=201)
def copy_quiz(qid:int,u=Depends(host),db=Depends(db_dep)):
    old=db.scalar(select(Quiz).where(Quiz.id==qid,Quiz.status=='published',Quiz.access=='public',Quiz.deleted==False).with_for_update())
    if not old: fail('Публичная викторина не найдена',404)
    data=QuizIn(title=old.title,access='private',status='draft',seconds=old.seconds,questions=quiz_questions(db,old.id))
    return create_quiz(data,u,db)
@app.post('/api/uploads')
async def upload(file:UploadFile=File(...),u=Depends(host)):
    payload=await file.read(5*1024*1024+1)
    if len(payload)>5*1024*1024: fail('Максимальный размер — 5 МБ',413)
    try:
        with Image.open(io.BytesIO(payload)) as image:
            if image.format not in ('JPEG','PNG','WEBP') or image.width*image.height>20_000_000: fail('Допустимы JPG, PNG, WEBP до 20 мегапикселей',422)
            image.load(); image.thumbnail((2400,2400)); name=uuid.uuid4().hex+'.webp'; image.convert('RGBA' if 'A' in image.getbands() else 'RGB').save(UPLOAD_DIR/name,'WEBP',quality=88)
    except (UnidentifiedImageError,OSError,Image.DecompressionBombError): fail('Неверный формат изображения',422)
    return {'url':'/uploads/'+name}
@app.post('/api/quizzes/{qid}/launch',status_code=201)
def launch(qid:int,data:LaunchIn,u=Depends(host),db=Depends(db_dep)):
    q=own_quiz(db,u,qid,True)
    if active_game(db,q.id): fail('Уже есть активная сессия')
    if q.status!='published': fail('Сначала опубликуйте викторину')
    code=room_code(db,data.code)
    g=Game(quiz_id=q.id,owner_id=u.id,room_code=code,original_code=code,status='lobby',access=q.access,room_secret=q.room_secret,
           snapshot={'title':q.title,'seconds':q.seconds,'questions':quiz_questions(db,q.id)},created_at=time.time())
    db.add(g); commit(db); live.notify(g.id); return state(db,g,True)
@app.post('/api/games/{gid}/regenerate')
def regenerate(gid:int,u=Depends(host),db=Depends(db_dep)):
    g=get_game(db,gid,True); authorize_game(db,g,{'kind':'host','sub':str(u.id)})
    if g.status!='lobby': fail('Код можно менять только в лобби')
    g.room_code=room_code(db); g.original_code=g.room_code; g.version+=1; commit(db); live.notify(g.id); return state(db,g,True)
@app.post('/api/games/join')
def join(data:JoinIn,db=Depends(db_dep)):
    g=db.scalar(select(Game).where(Game.room_code==data.code).with_for_update())
    if not g or g.status not in ('lobby','running'): fail('Комната недоступна',404)
    if g.access=='private' and not hmac.compare_digest(data.password.encode(),decrypt_room(g.room_secret).encode()): fail('Неверный пароль комнаты',403)
    name=data.name.strip()
    if not name: fail('Введите имя',422)
    p=Participant(session_id=g.id,name=name,score=0,joined_at=time.time()); db.add(p); g.version+=1; commit(db); live.notify(g.id)
    return {'token':token('guest',p.id,g.id),'game_id':g.id,'name':p.name}
@app.get('/api/games/{gid}')
def game_state(gid:int,c=Depends(auth),db=Depends(db_dep)):
    g=get_game(db,gid); is_host,pid=authorize_game(db,g,c); return state(db,g,is_host,pid)
@app.post('/api/games/{gid}/action/{action}')
def game_action(gid:int,action:str,u=Depends(host),db=Depends(db_dep)):
    g=get_game(db,gid,True); authorize_game(db,g,{'kind':'host','sub':str(u.id)})
    transition(g,action,time.time()); g.version+=1; commit(db); live.notify(g.id); return state(db,g,True)
@app.post('/api/games/{gid}/answer')
def answer(gid:int,data:AnswerIn,c=Depends(auth),db=Depends(db_dep)):
    g=get_game(db,gid,True); is_host,pid=authorize_game(db,g,c)
    if is_host: fail('Отвечать может только участник',403)
    now=time.time()
    if g.status!='running' or g.revealed or (g.deadline is not None and now>=g.deadline): fail('Приём ответов закрыт')
    if data.question_index!=g.current: fail('Вопрос уже изменился')
    q=current_question(g); selected=sorted(set(data.selected))
    if any(i<0 or i>=len(q['options']) for i in selected): fail('Неверный вариант ответа',422)
    if db.scalar(select(Answer.id).where(Answer.participant_id==pid,Answer.question_index==g.current)): fail('Ответ уже принят')
    correct=set(selected)=={i for i,o in enumerate(q['options']) if o['correct']}
    points=points_for(q['points'],g.snapshot['seconds'],g.deadline-now if g.deadline else None,correct)
    p=db.get(Participant,pid); p.score+=points; db.add(Answer(participant_id=pid,session_id=g.id,question_index=g.current,selected=selected,correct=correct,points=points,answered_at=now)); g.version+=1
    commit(db); live.notify(g.id); return state(db,g,False,pid)
@app.get('/api/history')
def history(period:str='all',u=Depends(host),db=Depends(db_dep)):
    if period not in ('all','week','month'): fail('Неизвестный период',422)
    stmt=select(Game).where(Game.owner_id==u.id,Game.status.in_(('finished','cancelled')))
    if period!='all': stmt=stmt.where(Game.ended_at>=time.time()-(7 if period=='week' else 30)*86400)
    result=[]
    for g in db.scalars(stmt.order_by(Game.ended_at.desc())):
        leaders=state(db,g,True)['leaders']; result.append({'id':g.id,'quiz_id':g.quiz_id,'title':g.snapshot['title'],'status':g.status,'date':g.started_at or g.created_at,'duration':round(g.ended_at-(g.started_at or g.created_at)),'question_count':len(g.snapshot['questions']),'participant_count':len(leaders),'winner':leaders[0] if leaders else None,'can_restart':not db.get(Quiz,g.quiz_id).deleted and db.get(Quiz,g.quiz_id).status=='published'})
    return result
@app.get('/api/history/{gid}')
def report(gid:int,u=Depends(host),db=Depends(db_dep)):
    g=get_game(db,gid); authorize_game(db,g,{'kind':'host','sub':str(u.id)})
    if g.status in ACTIVE: fail('Игра ещё не завершена')
    answers=db.scalars(select(Answer).where(Answer.session_id==gid)).all()
    return {'title':g.snapshot['title'],'status':g.status,'leaders':state(db,g,True)['leaders'],'questions':g.snapshot['questions'],'answers':[{'participant_id':a.participant_id,'question_index':a.question_index,'selected':a.selected,'correct':a.correct,'points':a.points} for a in answers]}

@app.websocket('/ws/{channel}')
async def websocket(ws:WebSocket,channel:str):
    await ws.accept()
    pubsub=None; redis_client=None
    try:
        if channel=='catalog': topic='quiz:catalog'
        elif channel.startswith('game-') and channel[5:].isdigit():
            value=await asyncio.wait_for(ws.receive_text(),timeout=5); c=claims(value); gid=int(channel[5:])
            with Session() as db: authorize_game(db,get_game(db,gid),c)
            topic=f'quiz:game:{gid}'
        else: await ws.close(code=1008); return
        if live.URL:
            import redis.asyncio as redis
            redis_client=redis.from_url(live.URL,decode_responses=True,socket_connect_timeout=1)
            pubsub=redis_client.pubsub(); await pubsub.subscribe(topic)
        await ws.send_json({'event':'changed'})
        while True:
            if pubsub:
                msg=await pubsub.get_message(ignore_subscribe_messages=True,timeout=10)
                if msg: await ws.send_json({'event':'changed'})
                else: await ws.send_json({'event':'refresh'})
            else:
                await asyncio.sleep(3); await ws.send_json({'event':'refresh'})
    except (WebSocketDisconnect,RuntimeError): pass
    except (HTTPException,asyncio.TimeoutError): await ws.close(code=1008)
    except Exception:
        try: await ws.close(code=1011)
        except RuntimeError: pass
    finally:
        if pubsub: await pubsub.aclose()
        if redis_client: await redis_client.aclose()
