import os,tempfile,hashlib,hmac,json,time
from pathlib import Path
os.environ.update(PYTHON_DOTENV_DISABLED='1', TELEGRAM_DEMO_ENABLED='false', SULPAK_CATALOG='false', OPERATOR_PASSWORD='')
os.environ['MODE']='demo'; os.environ['DB_PATH']=str(Path(tempfile.mkdtemp())/'test.sqlite3'); os.environ['ALLOW_EXTERNAL_LLM']='false'
import app as a
from fastapi.testclient import TestClient
from agent import draft,redact
c=TestClient(a.app)
def make(text='Как вернуть товар?',channel='telegram'):
    r=c.post('/api/demo',json={'message':text,'channel':channel});assert r.status_code==200;return r.json()['id']
def get(tid):return next(x for x in c.get('/api/tickets').json() if x['id']==tid)

def test_failed_draft_goes_to_manual_review_once(monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError("private detail")
    monkeypatch.setattr(a, 'draft', fail)
    monkeypatch.setattr(a, 'MODE', 'live')
    args = ('telegram', 'failed-1', '123', 'test')
    tid = a.receive(*args)
    assert a.receive(*args) == tid
    ticket = get(tid)
    assert ticket['status'] == 'review' and ticket['draft'] == ''
    assert ticket['metrics']['error'] == 'RuntimeError'
    assert [row['event'] for row in a.audit(tid)] == ['received', 'draft_failed']

def test_recover_after_restart(monkeypatch, tmp_path):
    monkeypatch.setattr(a, 'DB', tmp_path / 'isolated.sqlite3')
    a.init()
    with a.db() as conn:
        for status in ('processing', 'sending'):
            conn.execute("""INSERT INTO tickets(channel,external_id,recipient,message,status,created_at)
                            VALUES('whatsapp',?,'123','test',?,?)""", (status, status, a.now()))
    with TestClient(a.app):
        pass
    a.recover_interrupted()
    assert get(1)['status'] == 'review'
    assert get(2)['status'] == 'send_uncertain'
    assert len(a.audit(1)) == len(a.audit(2)) == 1

def test_urgent_requests_are_not_auto_sent(monkeypatch):
    notices = []
    monkeypatch.setattr(a.tg, 'auto_enabled', lambda: True)
    def send(recipient, text):
        notices.append(text)
        return 'provider_accepted'
    monkeypatch.setattr(a.tg, 'send', send)
    monkeypatch.setattr(a, 'dialogue_handle', lambda text, state: dict(
        mode='catalog', category='availability', priority='normal', draft='product',
        sources=[{'url':'https://www.sulpak.kz/g/test'}], retrieval_reason='structured_lookup'))
    for i, text in enumerate(('Хочу вернуть товар', 'Курьер опоздал', 'Тапсырыс келмеді', 'Not delivered')):
        tid = a.receive(a.tg.CHANNEL, f'urgent-{i}', 'tg:demo:123', text)
        ticket = get(tid)
        assert ticket['priority'] == 'high' and ticket['status'] == 'review'
        assert notices[-1] == a.tg.with_disclaimer(a.autopilot.pending_notice(text))
    assert len(notices) == 4
    normal = a.receive(a.tg.CHANNEL, 'ordinary', 'tg:demo:123', 'Подскажи модель')
    assert get(normal)['priority'] == 'normal'
    assert get(normal)['status'] == 'provider_accepted'
    assert notices[-1] == a.tg.with_disclaimer('product')
    assert a.tickets()[0]['id'] == tid

def test_local_revokes_consent_during_rate_limit(monkeypatch):
    import threading
    from types import SimpleNamespace
    tg = a.tg
    stop = threading.Event()
    seen = []
    times = iter([1000] * 31 + [1061])
    batches = iter([['/agree'] + ['/other'] * 29 + ['/local'], ['hello'], []])
    def api(method, *args, **kwargs):
        if method != 'getUpdates':
            return {'id': 1}
        batch = next(batches)
        if not batch:
            stop.set()
        return [dict(update_id=i, message=dict(date=1, message_id=i, text=text,
                    chat=dict(id=1, type='private'))) for i, text in enumerate(batch)]
    monkeypatch.setattr(tg, 'api', api)
    monkeypatch.setattr(tg, 'time', SimpleNamespace(monotonic=lambda: next(times)))
    monkeypatch.setattr(tg, 'public_mode', lambda: True)
    monkeypatch.setattr(tg, 'public_llm_enabled', lambda: True)
    monkeypatch.setattr(tg, 'permitted', lambda chat: True)
    monkeypatch.setattr(tg, 'STATUS', {})
    monkeypatch.setattr(stop, 'wait', lambda seconds: stop.set())
    tg.worker(lambda *args, **kw: seen.append(kw['telegram_llm_consent']), stop)
    assert seen == [False]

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
