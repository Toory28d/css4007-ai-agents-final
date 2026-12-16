import hashlib
import hmac
import json
import os
import time
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

os.environ.update(MODE='demo', PYTHON_DOTENV_DISABLED='1', ALLOW_EXTERNAL_LLM='false',
                  TELEGRAM_DEMO_ENABLED='false', OPERATOR_PASSWORD='',
                  DB_PATH=str(Path(tempfile.mkdtemp())/'business.sqlite3'))
import app as a

A = {'X-Chat-Key':'a'*64}
B = {'X-Chat-Key':'b'*64}
FAQ = {'name':'Букет', 'channels':['web','telegram','whatsapp'],
       'answers':[{'questions':['Как заказать?', 'Как оформить заказ?'], 'reply':'Выберите букет.'}]}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(a,'DB',tmp_path/'pilot.sqlite3')
    monkeypatch.setattr(a,'MODE','live')
    monkeypatch.setattr(a.business,'_events',{})
    monkeypatch.setattr(a,'PASSWORD','')
    a.init()
    with TestClient(a.app) as c:
        yield c


def send(c, text, key=A, ref='1'):
    return c.post('/chat/messages', headers=key,json={'text':text,'request_id':ref*16})


def test_non_florist_off_topic_guard():
    b = a.business
    p = b.Profile(channels=['web','telegram'], conversational_ai=True)
    for channel in p.channels:
        for text in ('какая снейчас погода?', 'погоду в таразе', 'weather today?', 'ауа райы'):
            assert b.match(p, channel, text) in b.TOPIC_REDIRECT.values()
        for text in ('Доставка в плохую погоду?', 'Заказ отменён из-за погоды', 'Есть футболки?'):
            assert b.match(p, channel, text) is None
    p.answers = [b.Answer(questions=['Погода?'], reply='Наш прогноз')]
    assert b.match(p,'web','Погода?') == 'Наш прогноз'
    p.conversational_ai = False
    assert b.match(p,'web','Какая погода?') is None


def test_public_boundary(client,monkeypatch):
    monkeypatch.setattr(a,'PASSWORD','test-password')
    for path in ('/', '/api/tickets','/api/business','/api/analytics','/api/docs'):
        assert client.get(path).status_code == 401
    for path in ('/chat','/widget.js','/chat/config'):
        assert client.get(path).status_code == 200
    assert client.get('/chat/messages').status_code == 401
    assert send(client,'test').status_code == 200
    assert 'answers' not in client.get('/chat/config').json()


def test_widget_and_operator(client):
    assert client.put('/api/business',json=FAQ).status_code == 200
    for _ in range(2):
        assert send(client,'  как   ЗАКАЗАТЬ?!').status_code == 200
    assert send(client,'Как заказать? Хочу возврат',B).status_code == 200
    assert len(a.tickets())==2
    assert client.get('/chat/messages',headers=A).json()[0]['reply']=='Выберите букет.'
    assert client.get('/chat/messages',headers=B).json()==[
        dict(message='Как заказать? Хочу возврат',reply=None,closed=False)]
    ticket=a.tickets()[0]
    assert ticket['priority']=='high' and ticket['status']=='review'
    assert client.post(f"/api/tickets/{ticket['id']}/approve",json={'reply':'Уточните дату.'}).status_code==200
    assert client.get('/chat/messages',headers=B).json()[0]['reply']=='Уточните дату.'
    assert len(client.get('/chat/messages',headers=A).json())==1
    m=client.get('/api/analytics').json()
    assert (m['total'],m['automatic'],m['answered'],m['waiting'])==(2,1,2,0)
    assert m['avg_seconds'] is not None


@pytest.mark.parametrize('questions',[['Стоимость доставки?'],['Возврат'],['Курьер опоздал'],['Hi','hi?'],[' ']])
def test_invalid_rule(client,questions):
    assert client.put('/api/business',json=dict(FAQ,answers=[dict(questions=questions,reply='OK')])).status_code==422


def test_off_and_exact_only(client):
    send(client,'Как заказать?')
    assert a.tickets()[0]['status']=='review'
    client.put('/api/business',json=FAQ)
    send(client,'Как заказать и поменять размер?',ref='2')
    assert all(t['status']=='review' for t in a.tickets())


def test_preview_greetings_and_mixed_request(client):
    from preview import GREETINGS
    config = dict(FAQ, answers=GREETINGS)
    assert client.put('/api/business',json=config).status_code == 200
    for n, text in enumerate(('привет', '  ПРИВЕТ!!! ', 'Сәлеметсіз бе?', 'Привет, хочу возврат')):
        assert send(client, text, ref=str(n)).status_code == 200
    ru, kk = [item['reply'] for item in GREETINGS]
    assert [m['reply'] for m in client.get('/chat/messages', headers=A).json()] == [ru, ru, kk, None]
    assert a.tickets()[0]['priority'] == 'high'


def test_budget_and_handoff(client):
    config = dict(FAQ, products=[dict(name='A',price=12000),dict(name='B',price=16000)],
                  answers=[dict(questions=['Что посоветуете до {budget}?'],reply='Варианты')])
    assert client.put('/api/business', json=config).status_code==200
    send(client,'Что посоветуете до 15 000?')
    send(client,'Что посоветуете до 1000?',ref='2')
    send(client,'Что посоветуете до 15000? Доставка задерживается',ref='3')
    replies=client.get('/chat/messages',headers=A).json()
    assert [m['reply'] for m in replies]==['Варианты\n• A — 12 000 ₸',None,None]
    assert a.tickets()[0]['priority']=='high'


def test_backup_roundtrip(client,tmp_path):
    from scripts.backup import backup
    import sqlite3
    client.put('/api/business',json=FAQ)
    send(client,'Как заказать?')
    snapshot=backup(a.DB,tmp_path/'copies')
    with sqlite3.connect(snapshot) as db:
        assert db.execute('SELECT final_reply FROM tickets').fetchone()[0]=='Выберите букет.'
        assert db.execute('SELECT count(*) FROM business').fetchone()[0]==1


def test_web_limit(client):
    for n in range(15):
        assert send(client,'Hi',ref=str(n)).status_code==200
    assert send(client,'Hi',B).status_code==429


@pytest.mark.parametrize('channel',['telegram','whatsapp'])
@pytest.mark.parametrize('failed',[True,False])
def test_live_auto_once(client, monkeypatch, channel, failed):
    client.put('/api/business',json=FAQ)
    calls=[]
    def provider(url, **kw):
        calls.append(kw['json'])
        if failed:
            raise TimeoutError()
        return a.httpx.Response(200,json={'ok':True,'messages':[{'id':'ok'}]},request=a.httpx.Request('POST',url))
    monkeypatch.setattr(a.httpx,'post',provider)
    if channel=='telegram':
        monkeypatch.setenv('TELEGRAM_WEBHOOK_SECRET','abc')
        monkeypatch.setenv('TELEGRAM_BOT_TOKEN','token')
        headers={'X-Telegram-Bot-Api-Secret-Token':'abc'}
        payload={'update_id':1,'message':{'chat':{'type':'private','id':123},'text':'Как заказать?'}}
    else:
        for key in ['WHATSAPP_PHONE_ID','WHATSAPP_TOKEN','META_GRAPH_VERSION','META_APP_SECRET']:
            monkeypatch.setenv(key,'test')
        message=dict(type='text',id='wamid.1',timestamp=str(int(time.time())),text={'body':'Как заказать?'})
        message['from']='123'
        value={'metadata':{'phone_number_id':'test'},'messages':[message]}
        payload={'entry':[{'changes':[{'value':value}]}]}
        headers={'X-Hub-Signature-256':'sha256='+hmac.new(b'test',json.dumps(payload).encode(),hashlib.sha256).hexdigest()}
    for _ in range(2):
        assert client.post('/webhooks/'+channel,headers=headers,content=json.dumps(payload).encode()).status_code==200
    assert len(calls)==1
    assert calls[0].get('chat_id',calls[0].get('to'))=='123'
    assert 'Выберите букет.' in str(calls[0])
    assert a.tickets()[0]['status']==('send_uncertain' if failed else 'provider_accepted')
