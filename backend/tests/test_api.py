import io,time
import pytest
from PIL import Image
from app.game import points_for, transition
from app.db import Game, Session
from app.security import token

def register(c,login='host1'):
    r=c.post('/api/auth/register',json={'login':login,'password':'password123'}); assert r.status_code==201,r.text
    return {'Authorization':'Bearer '+r.json()['token']}
def quiz_data(**kw):
    return {'title':'Тест','access':'public','seconds':30,'status':'published','questions':[{'text':'2+2?','points':1000,'options':[{'text':'4','correct':True},{'text':'5','correct':False},{'text':'четыре','correct':True}]},{'text':'Цвет снега?','points':500,'options':[{'text':'белый','correct':True},{'text':'синий'}]}],**kw}
def create(c,h,**kw):
    r=c.post('/api/quizzes',headers=h,json=quiz_data(**kw)); assert r.status_code==201,r.text; return r.json()['id']
def launch(c,h,qid,code=None):
    r=c.post(f'/api/quizzes/{qid}/launch',headers=h,json={'code':code}); assert r.status_code==201,r.text;return r.json()
def join(c,g,name='Alice',password=''):
    r=c.post('/api/games/join',json={'code':g['code'],'name':name,'password':password}); assert r.status_code==200,r.text; return {'Authorization':'Bearer '+r.json()['token']}
def action(c,h,g,a,expected=200):
    r=c.post(f'/api/games/{g["id"]}/action/{a}',headers=h); assert r.status_code==expected,r.text; return r.json()
def send(c,g,headers,index,selected):return c.post(f'/api/games/{g["id"]}/answer',headers=headers,json={'question_index':index,'selected':selected})
def test_full_game(client):
    c=client; h=register(c); q=create(c,h); g=launch(c,h,q); path=f'/api/games/{g["id"]}'
    a=join(c,g); b=join(c,g,'Bob'); assert c.get(path,headers=h).json()['participant_count']==2
    assert c.get('/api/catalog').json()[0]['session']['status']=='lobby'
    assert send(c,g,a,0,[0,2]).status_code==409
    action(c,h,g,'start'); guest=c.get(path,headers=a).json(); assert 'correct' not in guest['question']['options'][0]
    assert send(c,g,a,0,[0,2]).status_code==200
    assert send(c,g,a,0,[0,2]).status_code==409
    assert send(c,g,b,1,[0]).status_code==409
    assert send(c,g,b,0,[4]).status_code==422
    paused=action(c,h,g,'pause'); assert paused['deadline'] is None and paused['remaining']>0
    assert send(c,g,b,0,[0]).status_code==409
    resumed=action(c,h,g,'resume');assert resumed['deadline']>time.time()
    assert send(c,g,b,0,[0]).status_code==200
    reveal=action(c,h,g,'reveal'); assert reveal['counts']==[2,0,1] and reveal['answered_count']==2
    s=c.get(path,headers=a).json(); assert s['my_answer']['correct'] and s['my_answer']['points']>=500
    assert s['leaders'][0]['name']=='Alice' and s['leaders'][1]['score']==0
    action(c,h,g,'next'); assert send(c,g,a,1,[0]).status_code==200
    action(c,h,g,'reveal'); end=action(c,h,g,'next');assert end['status']=='finished'
    assert c.get('/api/catalog').json()[0]['session'] is None
    history=c.get('/api/history?period=week',headers=h).json(); assert history[0]['winner']['name']=='Alice'
    report=c.get(f'/api/history/{g["id"]}',headers=h).json(); assert len(report['answers'])==3
    assert c.delete(f'/api/quizzes/{q}',headers=h).status_code==200
    assert c.get(f'/api/history/{g["id"]}',headers=h).json()['questions'][0]['text']=='2+2?'

def test_auth_and_permissions(client):
    c=client; h=register(c); other=register(c,'other'); q=create(c,h); g=launch(c,h,q); a=join(c,g)
    assert c.get('/api/quizzes').status_code==401
    assert c.get('/api/quizzes',headers=a).status_code==403
    assert c.get(f'/api/quizzes/{q}',headers=other).status_code==404
    assert c.get(f'/api/games/{g["id"]}',headers=other).status_code==403
    assert c.post(f'/api/games/{g["id"]}/action/start',headers=a).status_code==403
    assert c.post('/api/auth/login',json={'login':'host1','password':'wrongpass'}).status_code==401
    assert c.post('/api/auth/login',json={'login':'host1','password':'password123'}).status_code==200
    assert c.post('/api/auth/register',json={'login':'host1','password':'password123'}).status_code==409
    assert c.get('/api/me',headers=h).json()['login']=='host1'
    assert c.get('/api/me',headers={'Authorization':'Bearer fake'}).status_code==401
    assert c.get('/api/me',headers={'Authorization':'Bearer '+token('host',99999)}).status_code==401

def test_copy_access_draft_and_room(client):
    c=client; h=register(c); other=register(c,'other'); q=create(c,h); g=launch(c,h,q,'123456')
    assert c.post(f'/api/quizzes/{q}/launch',headers=h,json={}).status_code==409
    assert c.put(f'/api/quizzes/{q}',headers=h,json=quiz_data()).status_code==409
    assert c.delete(f'/api/quizzes/{q}',headers=h).status_code==409
    copy=c.post(f'/api/quizzes/{q}/copy',headers=other); assert copy.status_code==201; cp=copy.json(); assert cp['status']=='draft' and cp['access']=='private' and cp['id']!=q
    assert c.post(f'/api/quizzes/{cp["id"]}/launch',headers=other,json={}).status_code==409
    assert c.patch(f'/api/quizzes/{q}/access',headers=h,json={'access':'private','password':'room-pass'}).status_code==200
    assert c.get('/api/catalog').json()==[]
    assert c.post('/api/games/join',json={'code':g['code'],'name':'test'}).status_code==403
    a=join(c,g,password='room-pass')
    g2=c.post(f'/api/games/{g["id"]}/regenerate',headers=h).json(); assert g2['code']!=g['code'];assert c.get(f'/api/games/{g["id"]}',headers=a).status_code==200
    assert c.post('/api/games/join',json={'code':g['code'],'name':'test','password':'room-pass'}).status_code==404
    action(c,h,g,'cancel');assert c.get('/api/history',headers=h).json()[0]['status']=='cancelled'
    g3=launch(c,h,q); assert g3['id']!=g['id']
    assert c.post(f'/api/games/{g3["id"]}/action/next',headers=h).status_code==409

def test_draft_validation_and_edit(client):
    c=client; h=register(c)
    q=create(c,h,status='draft',questions=[{'text':'','options':[{},{}]}])
    assert c.get('/api/catalog').json()==[]
    assert c.put(f'/api/quizzes/{q}',headers=h,json=quiz_data(questions=[{'text':'','options':[{},{}]}])).status_code==422
    assert c.put(f'/api/quizzes/{q}',headers=h,json=quiz_data(title='Новое название')).status_code==200
    assert c.get(f'/api/quizzes/{q}',headers=h).json()['title']=='Новое название'
    assert c.get('/api/quizzes',headers=h).json()[0]['question_count']==2
    assert c.post('/api/quizzes',headers=h,json=quiz_data(questions=[])).status_code==422
    assert c.post('/api/quizzes',headers=h,json=quiz_data(title=' ')).status_code==422

def test_upload_and_photo_question(client):
    c=client; h=register(c); img=io.BytesIO(); Image.new('RGB',(16,16),'pink').save(img,'PNG')
    r=c.post('/api/uploads',headers=h,files={'file':('image.png',img.getvalue(),'image/png')});assert r.status_code==200,r.text; url=r.json()['url']; assert c.get(url).status_code==200
    assert c.post('/api/uploads',headers=h,files={'file':('bad.png',b'no image','image/png')}).status_code==422
    assert c.post('/api/uploads',headers=h,files={'file':('big.png',b'x'*(5*1024*1024+1),'image/png')}).status_code==413
    q=create(c,h,questions=[{'text':'Картинка','answer_type':'image','image':url,'options':[{'image':url,'correct':True},{'image':url}]}]);assert c.get(f'/api/quizzes/{q}',headers=h).json()['questions'][0]['image']==url

def test_timeout_and_untimed(client):
    c=client; h=register(c); q=create(c,h); g=launch(c,h,q); a=join(c,g); action(c,h,g,'start')
    with Session() as db:
        row=db.get(Game,g['id']); row.deadline=time.time()-1; db.commit()
    assert send(c,g,a,0,[0,2]).status_code==409
    action(c,h,g,'finish'); q2=create(c,h,seconds=None); g2=launch(c,h,q2); a2=join(c,g2); assert action(c,h,g2,'start')['deadline'] is None
    assert send(c,g2,a2,0,[0,2]).status_code==200
    action(c,h,g2,'reveal'); assert c.get(f'/api/games/{g2["id"]}',headers=a2).json()['my_answer']['points']==1000

@pytest.mark.parametrize('base,seconds,remaining,correct,expected',[(1000,30,30,True,1000),(1000,30,0,True,500),(1000,30,15,True,750),(1000,None,None,True,1000),(1000,30,10,False,0),(1,30,0,True,1),(1000,30,100,True,1000)])
def test_score(base,seconds,remaining,correct,expected):assert points_for(base,seconds,remaining,correct)==expected

def test_websocket(client):
    c=client; h=register(c); q=create(c,h); g=launch(c,h,q); a=join(c,g)
    with c.websocket_connect('/ws/catalog') as ws: assert ws.receive_json()['event']=='changed'
    with c.websocket_connect(f'/ws/game-{g["id"]}') as ws:
        ws.send_text(a['Authorization'].split()[1]); assert ws.receive_json()['event']=='changed'
