import json

import httpx
import pytest

from test_business import A, B, FAQ, client, send, a


@pytest.fixture
def ai(client, monkeypatch):
    monkeypatch.setattr(a.ai_chat,'_live_calls',a.ai_chat.deque())
    monkeypatch.delenv('OPENAI_MODEL',raising=False)
    monkeypatch.setenv('ALLOW_EXTERNAL_LLM','true')
    monkeypatch.setenv('OPENAI_API_KEY','test-openai')
    monkeypatch.setenv('LLM_API_KEY','test-groq')
    monkeypatch.delenv('SUPPORTFLOW_PREVIEW',raising=False)
    config = dict(FAQ, conversational_ai=True,products=[dict(name='Розы',price=5000)])
    assert client.put('/api/business',json=config).status_code==200
    calls=[]
    def fake(url,headers,json,timeout):
        assert url=='https://api.openai.com/v1/chat/completions'
        assert headers['Authorization']=='Bearer test-openai'
        assert json['model']=='gpt-6-luna' and not json['store']
        assert json['reasoning_effort']=='none'
        calls.append(json)
        return httpx.Response(200,request=httpx.Request('POST',url),json={
            'choices':[dict(finish_reason='stop',message=dict(content=fake.content))],
            'usage':dict(prompt_tokens=500,completion_tokens=100)})
    fake.content=json.dumps(dict(action='chat',text='Какой у вас бюджет?'))
    monkeypatch.setattr(a.ai_chat.httpx,'post',fake)
    return calls,fake


def test_live_shared_budget(client,ai,monkeypatch):
    for i in range(5):
        send(client,'Посоветуй подарок',ref=str(i))
    monkeypatch.setenv('TELEGRAM_WEBHOOK_SECRET','test')
    result=client.post('/webhooks/telegram',headers={'X-Telegram-Bot-Api-Secret-Token':'test'},
        json={'update_id':29,'message':{'chat':{'type':'private','id':42},'text':'Подбери букет'}})
    assert result.status_code==200 and len(ai[0])==5
    assert a.tickets()[0]['metrics']['mode']=='rate_limit' and a.tickets()[0]['status']=='review'
    send(client,'Как заказать?',B)
    assert client.get('/chat/messages',headers=B).json()[0]['reply']=='Выберите букет.'
    a.ai_chat._live_calls[0]-=61
    send(client,'Посоветуй подарок',B,ref='2')
    assert len(ai[0])==6


def test_cached_pricing(monkeypatch):
    monkeypatch.delenv('SUPPORTFLOW_PREVIEW',raising=False)
    monkeypatch.setenv('OPENAI_MODEL','gpt-5.4-nano')
    assert a.ai_chat.model() == 'gpt-5.4-nano'
    assert a.ai_chat.cost(a.ai_chat.model(),1000,200,500)==pytest.approx(.00036)
    assert a.ai_chat.cost('gpt-5-nano',1000,200,0)==pytest.approx(.00013)
    assert a.ai_chat.cost('gpt-6-luna',1000,200,0)==pytest.approx(.0002)
    assert a.ai_chat.cost('gpt-6-luna',1000,200,500)==pytest.approx(.000155)


def test_history_and_local_routing(client,ai):
    calls,fake=ai
    send(client,'Как заказать?',B)
    send(client,'Курьер опоздал',A)
    assert not calls
    send(client,'Посоветуй подарок',A,'2')
    assert json.loads(calls[0]['messages'][1]['content'])['history']==[]
    fake.content=json.dumps(dict(action='products',text='Посмотрите этот вариант',product_indices=[0],budget=8000))
    send(client,'До 8000',A,'3')
    assert json.loads(calls[1]['messages'][1]['content'])['history']==[['Посоветуй подарок','Какой у вас бюджет?']]
    messages=client.get('/chat/messages',headers=A).json()
    assert messages[0]['reply'] is None
    assert messages[-1]['reply'].endswith('Розы — 5 000 ₸')
    fake.content=json.dumps(dict(action='faq',faq_index=0))
    send(client,'А как мне это купить?',A,'4')
    assert client.get('/chat/messages',headers=A).json()[-1]['reply']=='Выберите букет.'


def test_change_to_kazakh(client,ai):
    calls,fake=ai
    send(client,'Посоветуй букет')
    fake.content=json.dumps(dict(action='products',text='Предлагаю вариант',product_indices=[0],budget=None))
    send(client,'Ал ең арзаны қайсы?',ref='2')
    assert 'Kazakh' in calls[-1]['messages'][0]['content']
    assert client.get('/chat/messages',headers=A).json()[-1]['reply']=='Мына нұсқаны ұсынамын.\n• Розы — 5 000 ₸'


def test_cheapest_uses_only_last_offered_items(client,ai):
    calls,fake=ai
    items=[dict(name='A',price=1000),dict(name='B',price=8500),dict(name='C',price=12500)]
    client.put('/api/business',json=dict(FAQ,conversational_ai=True,products=items))
    fake.content=json.dumps(dict(action='products',text='Варианты',product_indices=[2,1],budget=14000))
    send(client,'Покажи варианты')
    send(client,'Ал ең арзаны қайсы?',ref='2')
    assert len(calls)==1
    assert client.get('/chat/messages',headers=A).json()[-1]['reply']=='Ең арзан нұсқа\n• B — 8 500 ₸'


@pytest.mark.parametrize('response',['bad', '{"action":"handoff"}',
    '{"action":"products","text":"OK","product_indices":[12],"budget":null}',
    '{"action":"products","text":"OK","product_indices":[0],"budget":100}',
    '{"action":"chat","text":"Доставка бесплатно"}'])
def test_unsafe_or_invalid_response(client,ai,response):
    ai[1].content=response
    send(client,'Посоветуй подарок')
    assert a.tickets()[0]['status']=='review'


def test_disabled_or_limit(client,ai,monkeypatch):
    monkeypatch.setenv('OPENAI_API_KEY','')
    send(client,'Помогите с букетом')
    assert not ai[0]
    monkeypatch.setenv('OPENAI_API_KEY','test-openai')
    def rate_limit(url,**kw):
        return httpx.Response(429,request=httpx.Request('POST',url))
    monkeypatch.setattr(a.ai_chat.httpx,'post',rate_limit)
    send(client,'Помогите с букетом',ref='2')
    assert a.tickets()[0]['metrics']['http_status']==429
    assert all(t['status']=='review' for t in a.tickets())


def test_telegram_company_polling(client,ai,monkeypatch):
    import threading
    import time
    tg = a.tg
    calls,_ = ai
    monkeypatch.setattr(tg,'COMPANY_DEMO',True)
    monkeypatch.setattr(tg,'DISCLAIMER','\n\nДемо SupportFlow')
    monkeypatch.setattr(tg,'STATUS',{})
    monkeypatch.setattr(a,'MODE','demo')
    monkeypatch.setenv('TELEGRAM_PUBLIC_ACCESS','false')
    monkeypatch.setenv('TELEGRAM_ALLOWED_CHAT_IDS','37')
    monkeypatch.setenv('TELEGRAM_PAIRING','false')
    for name in ('TELEGRAM_DEMO_ENABLED','TELEGRAM_AUTO_REPLY','TELEGRAM_DEMO_ALLOW_LLM'):
        monkeypatch.setenv(name,'true')
    monkeypatch.setenv('TELEGRAM_BOT_TOKEN','123:dummy')
    monkeypatch.setattr(tg,'enabled',lambda:True)
    stop=threading.Event()
    outgoing=[]
    messages=['/start','Как заказать?', 'Без согласия', '/agree','Нужен подарок',
              'Для мамы','/local','Снова локально','/agree','Новый разговор','Курьер опоздал']
    updates=[dict(update_id=i,message=dict(message_id=i,chat=dict(type='private',id=37),
                    text=text,date=int(time.time()))) for i,text in enumerate(messages,1)]
    def api(method,payload=None,timeout=None):
        if method=='getMe': return {'id':123,'username':'demo'}
        if method=='getWebhookInfo': return {}
        if method=='sendMessage':
            assert payload['chat_id']==37
            outgoing.append(payload['text'])
            return {}
        if 'offset' in payload:
            stop.set()
            return []
        return updates
    monkeypatch.setattr(tg,'api',api)
    monkeypatch.setattr(stop,'wait',lambda seconds:stop.set())
    tg.worker(a.receive,stop,lambda:'Приветствие компании')
    assert len(calls)==3
    assert len(outgoing)==len(messages)
    assert 'OpenAI' in outgoing[0] and 'Sulpak' not in outgoing[0]
    assert outgoing[1]==tg.with_disclaimer('Выберите букет.')
    assert json.loads(calls[0]['messages'][1]['content'])['history']==[]
    assert json.loads(calls[1]['messages'][1]['content'])['history']==[['Нужен подарок','Какой у вас бюджет?']]
    assert json.loads(calls[2]['messages'][1]['content'])['history']==[]
    assert a.tickets()[0]['priority']=='high' and a.tickets()[0]['status']=='review'
    assert outgoing[-1]==tg.with_disclaimer(a.autopilot.pending_notice(messages[-1]))
    tid=a.tickets()[0]['id']
    assert client.post(f'/api/tickets/{tid}/approve',json={'reply':tg.with_disclaimer('Проверим')}).json()['status']=='provider_accepted'
    assert outgoing[-1]==tg.with_disclaimer('Проверим')


def test_florist_scope(client,ai):
    client.put('/api/business',json=dict(FAQ,florist=True,conversational_ai=True,
        products=[dict(name='Рассвет · 9 роз',price=12500),dict(name='7 тюльпанов',price=8500)]))
    for i,text in enumerate(['привет. какие розы есть?', 'какая снейчас погода?', 'тараз',
                             'ла','погоду в таразе','ауа райы қандай?', 'write python code']):
        send(client,text,ref=str(i))
    messages=client.get('/chat/messages',headers=A).json()
    assert 'Рассвет · 9 роз — 12 500 ₸' in messages[0]['reply'] and 'тюльпан' not in messages[0]['reply']
    assert all(m['reply'] in a.business.FLOWER_REDIRECT.values() for m in messages[1:])
    assert not ai[0]
    send(client,'Подбери подарок для мамы',ref='8')
    assert json.loads(ai[0][0]['messages'][1]['content'])['history']==[]
    send(client,'Где доставка роз?',ref='9')
    assert len(ai[0])==1 and a.tickets()[0]['status']=='review'


def test_public_telegram_no_agree(client,ai,monkeypatch):
    import threading
    import time
    tg=a.tg
    monkeypatch.setattr(tg,'COMPANY_DEMO',True)
    monkeypatch.setattr(tg,'STATUS',{})
    monkeypatch.setattr(tg,'enabled',lambda:True)
    monkeypatch.setattr(tg,'DISCLAIMER','\n\nДемо')
    monkeypatch.setenv('TELEGRAM_PAIRING','false')
    monkeypatch.setenv('TELEGRAM_BOT_TOKEN','123:dummy')
    for name in ('TELEGRAM_PUBLIC_ACCESS','TELEGRAM_AUTO_REPLY','TELEGRAM_DEMO_ALLOW_LLM'):
        monkeypatch.setenv(name,'true')
    stop=threading.Event()
    responses=[]
    client.put('/api/business',json=dict(FAQ,florist=True,conversational_ai=True))
    sequence=[(1,'/start')]+[(1,'погода')]*6+[(1,'Нужен букет'),(2,'Хочу подарок'),(1,'/local'),
              (1,'/start'),(1,'Локальный вопрос'),(1,'/ai'),(1,'Помоги выбрать'),(-3,'Группа'),
              (3,'Подбери букет'),(4,'Подбери букет'),(5,'Подбери букет'),(5,'Как заказать?')]
    def api(method,payload=None,timeout=None):
        if method=='getMe': return {'id':123,'username':'demo'}
        if method=='getWebhookInfo': return {}
        if method=='sendMessage':
            responses.append((payload['chat_id'],payload['text']))
            return {}
        if 'offset' in payload:
            stop.set()
            return []
        return [dict(update_id=i,message=dict(message_id=i,chat=dict(type='private' if chat>0 else 'group',id=chat),
                    text=text,date=int(time.time()))) for i,(chat,text) in enumerate(sequence,1)]
    monkeypatch.setattr(tg,'api',api)
    monkeypatch.setattr(stop,'wait',lambda seconds:stop.set())
    tg.worker(a.receive,stop,lambda:'Тест')
    assert len(ai[0])==5
    assert responses[-1]==(5,tg.with_disclaimer('Выберите букет.'))
    assert all(json.loads(call['messages'][1]['content'])['history']==[] for call in ai[0])
    assert all('/agree' not in text and chat>0 for chat,text in responses)
    assert [chat for chat,text in responses if 'Какой у вас бюджет?' in text]==[1,2,1,3,4]
    assert a.telegram_status()['public'] and 'pair_url' not in a.telegram_status()


def test_pair_is_private_single_use_and_expires(client,monkeypatch):
    tg=a.tg
    monkeypatch.setattr(tg,'COMPANY_DEMO',True)
    monkeypatch.setattr(tg,'enabled',lambda:True)
    monkeypatch.setenv('TELEGRAM_PAIRING','true')
    monkeypatch.setenv('TELEGRAM_PUBLIC_ACCESS','true')
    monkeypatch.setattr(tg,'STATUS',dict(state='polling',username='test_bot'))
    monkeypatch.setattr(tg,'_pair_code',None)
    monkeypatch.setattr(tg,'_paired_chat',None)
    monkeypatch.setattr(tg,'_pair_until',0)
    assert not tg.permitted('11')
    def command():
        return '/start '+client.get('/api/telegram/status').json()['pair_url'].split('start=')[1]
    old=command()
    tg._pair_until=0
    assert not tg.accept_pair('11',old)
    current=command()
    assert not tg.accept_pair('11','/start')
    assert not tg.accept_pair('-12',current)
    assert tg.accept_pair('11',current)
    assert tg.permitted('11') and not tg.permitted('12')
    assert not tg.accept_pair('12',current)
    assert tg.pairing_status()=={'paired':True}
