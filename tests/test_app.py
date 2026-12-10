import os,tempfile,hashlib,hmac,json,time
from pathlib import Path
os.environ['MODE']='demo'; os.environ['DB_PATH']=str(Path(tempfile.mkdtemp())/'test.sqlite3'); os.environ['ALLOW_EXTERNAL_LLM']='false'; os.environ.pop('OPERATOR_PASSWORD',None)
import app as a
from fastapi.testclient import TestClient
from agent import draft,redact
c=TestClient(a.app)
def make(text='Как вернуть товар?',channel='telegram'):
    r=c.post('/api/demo',json={'message':text,'channel':channel});assert r.status_code==200;return r.json()['id']
def get(tid):return next(x for x in c.get('/api/tickets').json() if x['id']==tid)
def test_demo_approval():
    tid=make(); t=get(tid); assert t['status']=='review' and t['category']=='returns' and t['sources']; assert t['sent_at'] is None
    assert c.post(f'/api/tickets/{tid}/approve',json={'reply':'Edited reply'}).json()['status']=='simulated'; assert get(tid)['final_reply']=='Edited reply'; assert c.post(f'/api/tickets/{tid}/approve',json={'reply':'Duplicate'}).status_code==409
    assert [x['event'] for x in c.get(f'/api/tickets/{tid}/audit').json()]==['received','draft_ready','operator_approved','simulated']
def test_reject():
    tid=make('Тапсырысым қайда?','whatsapp'); assert c.post(f'/api/tickets/{tid}/reject').status_code==200; assert c.post(f'/api/tickets/{tid}/approve',json={'reply':'x'}).status_code==409
    assert get(tid)['sent_at'] is None
def test_missing_knowledge():
    tid=make('Кто выиграл шахматный турнир?'); t=get(tid); assert t['category']=='other' and t['sources']==[] and t['status']=='review'
def test_payment():
    tid=make('С карты списали деньги дважды'); assert get(tid)['priority']=='high'; assert 'CVV' in get(tid)['draft']
def test_document_upload():
    r=c.post('/api/docs/upload',files={'file':('custom.txt','Правила ремонта кофемолки'.encode(),'text/plain')},data={'category':'warranty'}); assert r.status_code==200; did=r.json()['id']; assert any(x['id']==did for x in c.get('/api/docs').json()); assert c.delete(f'/api/docs/{did}').status_code==200
    assert c.post('/api/docs/upload',files={'file':('x.exe',b'bad')}).status_code==400
def test_duplicate_receive():
    one=a.receive('demo-telegram','same','test','Гарантия?'); two=a.receive('demo-telegram','same','test','Гарантия?'); assert one==two
def test_demo_webhooks_blocked():
    assert c.post('/webhooks/telegram',json={}).status_code==403; assert c.post('/webhooks/whatsapp',json={}).status_code==403
def test_live_telegram(monkeypatch):
    monkeypatch.setattr(a,'MODE','live');monkeypatch.setenv('TELEGRAM_WEBHOOK_SECRET','test-secret'); monkeypatch.setenv('TELEGRAM_BOT_TOKEN','test-token')
    p={'update_id':123,'message':{'chat':{'type':'private','id':123},'text':'Гарантия?'}}
    assert c.post('/webhooks/telegram',json=p).status_code==403
    h={'X-Telegram-Bot-Api-Secret-Token':'test-secret'};assert c.post('/webhooks/telegram',json=p,headers=h).status_code==200;assert c.post('/webhooks/telegram',json=p,headers=h).status_code==200
    t=next(t for t in c.get('/api/tickets').json() if t['channel']=='telegram'); assert t['status']=='review'
    class Fake:
        def raise_for_status(self):pass
        def json(self):return {'ok':True}
    def fake(url,**kw): assert url.endswith('/sendMessage');assert kw['json']['chat_id']=='123'; return Fake()
    monkeypatch.setattr(a.httpx,'post',fake); assert c.post(f"/api/tickets/{t['id']}/approve",json={'reply':'Test'}).json()['status']=='provider_accepted'
def test_live_whatsapp(monkeypatch):
    monkeypatch.setattr(a,'MODE','live');monkeypatch.setenv('META_APP_SECRET','abc');monkeypatch.setenv('WHATSAPP_VERIFY_TOKEN','verify');monkeypatch.setenv('WHATSAPP_PHONE_ID','42');monkeypatch.setenv('WHATSAPP_TOKEN','token');monkeypatch.setenv('META_GRAPH_VERSION','vTEST')
    assert c.get('/webhooks/whatsapp?hub.mode=subscribe&hub.verify_token=verify&hub.challenge=xyz').text=='xyz'
    p={'entry':[{'changes':[{'value':{'metadata':{'phone_number_id':'42'},'messages':[{'type':'text','id':'wamid.1','from':'123','timestamp':str(int(time.time())),'text':{'body':'Оплата?'}}]}}]}]};raw=json.dumps(p).encode(); sig='sha256='+hmac.new(b'abc',raw,hashlib.sha256).hexdigest();assert c.post('/webhooks/whatsapp',content=raw).status_code==403;assert c.post('/webhooks/whatsapp',content=raw,headers={'X-Hub-Signature-256':sig}).status_code==200
    t=next(t for t in c.get('/api/tickets').json() if t['channel']=='whatsapp');assert t['status']=='review'
    class Fake:
        def raise_for_status(self):pass
        def json(self):return {'messages':[{'id':'out'}]}
    monkeypatch.setattr(a.httpx,'post',lambda url,**kw:Fake());assert c.post(f"/api/tickets/{t['id']}/approve",json={'reply':'Test'}).json()['status']=='provider_accepted'
def test_redact():assert 'foo@example.com' not in redact('email foo@example.com')
def test_auth(monkeypatch):
    monkeypatch.setattr(a,'PASSWORD','sample-password');assert c.get('/api/tickets').status_code==401;assert c.get('/api/tickets',auth=('operator','sample-password')).status_code==200
