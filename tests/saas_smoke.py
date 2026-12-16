"""Run inside the SaaS image with python -m tests.saas_smoke."""
import os
import secrets
import re
from unittest.mock import patch
import asyncio
from contextlib import contextmanager
import psycopg
from psycopg import sql
from fastapi.testclient import TestClient


@contextmanager
def disposable_database():
    source=os.environ['DATABASE_URL']
    name='check_'+secrets.token_hex(10)
    with psycopg.connect(source,autocommit=True) as c:
        c.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(name)))
        try:
            os.environ['DATABASE_URL']=source.rsplit('/',1)[0]+'/'+name
            yield
        finally:
            os.environ['DATABASE_URL']=source
            c.execute(sql.SQL('DROP DATABASE {} WITH (FORCE)').format(sql.Identifier(name)))


def checks():
    import saas
    origin=saas.ORIGIN
    headers={'Origin':origin}
    with TestClient(saas.app,base_url=origin,headers=headers) as client:
        assert client.get('/api/tickets').status_code==401
        assert client.get('/chat').status_code==404
        assert client.get('/manage/companies').status_code==403
        sessions=[]
        hashes=set()
        password=secrets.token_hex(4)
        short=client.post('/auth/register',json=dict(email='short@example.com',name='Тест',password=password[:7]))
        assert short.status_code==422 and '8 символов' in short.json()['detail']
        visitor={'X-Chat-Key':'a'*64}
        for i in range(3):
            client.cookies.clear()
            data=dict(email=f'local{i}@example.com',name=f'Магазин {i}',password=password)
            res=client.post('/auth/register',json=data)
            assert res.status_code==200,res.text
            company=re.search('data-shop="(.*?)"',client.get('/').text)[1]
            with saas.t.pool.connection() as c:
                encoded=c.execute('SELECT password FROM companies WHERE id=%s',(company,)).fetchone()['password']
            assert encoded.startswith('$argon2id$') and saas.hasher.verify(encoded,password)
            assert encoded not in hashes
            hashes.add(encoded)
            private={'X-Company':company}
            sessions.append((company,client.cookies.get('sf_session')))
            assert client.get('/api/business',headers=private).json()['name']==data['name']
            assert client.get('/manage/companies').status_code==403
            assert client.get('/api/tickets',headers=private).json()==[]
            assert client.get('/api/analytics',headers=private).json()['total']==0
            assert client.post('/api/docs',headers=private,json={'title':str(i),'body':'secret '+str(i)}).status_code==200
            url=f'/c/{company}/chat'
            assert client.get(url+'/config').json()['name']==data['name']
            assert client.get(url+'/messages',headers=visitor).json()==[]
            for text in ('Привет','Где доставка '+str(i)):
                res=client.post(url+'/messages',headers=visitor,json=dict(text=text,request_id=text[0].encode().hex()*4))
                assert res.status_code==200,res.text
            tickets=client.get('/api/tickets',headers=private).json()
            assert tickets[0]['id']==2 and tickets[0]['status']=='review',tickets
            assert tickets[1]['status']=='provider_accepted',tickets
            assert client.get('/api/analytics',headers=private).json()['total']==2
            assert client.post('/api/tickets/2/approve',headers=private,json={'reply':data['name']}).json()['status']=='provider_accepted'
            assert client.get(url+'/messages',headers=visitor).json()[-1]['reply']==data['name']
        for i,(company,cookie) in enumerate(sessions):
            client.cookies.clear()
            client.cookies.set('sf_session',cookie)
            private={'X-Company':company}
            other={'X-Company':sessions[i-1][0]}
            assert client.get('/api/tickets',headers=other).status_code==409
            assert client.delete('/api/docs/1',headers=other).status_code==409
            assert client.get('/api/docs',headers=private).json()[0]['body']=='secret '+str(i)
            assert client.get('/api/tickets/2/conversation',headers=private).json()[-1]['final_reply']==f'Магазин {i}'
            assert client.put('/api/business',headers={**private,'Origin':'https://other.example'},json={}).status_code==403
            assert client.post('/logout').status_code==200
            client.cookies.clear()
            client.cookies.set('sf_session',cookie)
            assert client.get('/api/tickets',headers=private).status_code==401
        client.cookies.clear()
        assert client.post('/auth/login',json=data).status_code==200
        assert client.post('/auth/owner',json={'password':saas.OWNER}).status_code==200
        assert len(client.get('/manage/companies').json())==3
        key=sessions[0][0]
        path='/manage/companies/'+key
        plan={'expires':'2099-01-01','blocked':True,'token_limit':15000}
        assert client.put(path,json=plan).status_code==200
        assert client.get(f'/c/{key}/chat').status_code==404
        assert client.get(f'/c/{sessions[1][0]}/chat').status_code==200
        p={'receipt':'test-1','amount':5000}
        assert client.post(path+'/payments',json=p).status_code==200
        assert client.post(path+'/payments',json=p).status_code==409
        assert client.get('/manage/companies').json()[-1]['paid_kzt']==5000
        assert client.put(path,json=dict(plan,blocked=False)).status_code==200
        saas.t.current.set(key)
        settle=saas.t.reserve(10000)
        assert settle and not saas.t.reserve(10000)
        settle(75)
        assert saas.t.info(key)['tokens']==75
        saas.t.current.set(sessions[1][0])
        assert not saas.t.reserve(10)
        assert saas.t.info(sessions[1][0])['tokens']==0
        client.cookies.clear()
        with patch.object(saas,'GOOGLE','test-client'), patch('google.oauth2.id_token.verify_oauth2_token') as verify:
            verify.return_value=dict(sub='google-1',email='verified@example.com',email_verified=True)
            response=client.post('/auth/google',json=dict(name='Google Test',credential='mock'))
            assert response.status_code==200
            assert verify.call_args.args[2]=='test-client'
            client.cookies.clear()
            assert client.post('/auth/google',json=dict(credential='mock')).status_code==200
            client.cookies.clear()
            verify.return_value=dict(sub='google-2',email=data['email'].upper(),email_verified=True)
            prompt=client.post('/auth/google',json=dict(credential='mock'))
            assert prompt.status_code==409 and prompt.json()==dict(link_required=True,email=data['email'])
            assert client.post('/auth/google',json=dict(credential='mock',password='wrong')).status_code==401
            assert not client.cookies.get('sf_session')
            assert client.post('/auth/google',json=dict(credential='mock',name='Other')).status_code==409
            assert client.post('/auth/google',json=dict(credential='mock',password=password)).status_code==200
            private={'X-Company':sessions[-1][0]}
            assert client.get('/api/business',headers=private).json()['name']==data['name']
            client.cookies.clear()
            assert client.post('/auth/google',json=dict(credential='mock')).status_code==200
            assert len(client.get('/api/tickets',headers=private).json())==2
            verify.return_value=dict(sub='google-3',email=data['email'],email_verified=True)
            assert client.post('/auth/google',json=dict(credential='mock',password=password)).status_code==409
        client.cookies.clear()
        assert client.post('/auth/login',json=data).status_code==200
        shop=sessions[-1][0]
        private={'X-Company':shop}
        token='234:'+'x'*32
        async def fake_bot(client,key,method,**options):
            assert key==token
            if method=='getMe': return {'id':234,'username':'demo'}
            if method=='getWebhookInfo': return {}
            if options['offset']: raise asyncio.CancelledError()
            return [dict(update_id=123,message=dict(chat=dict(type='private',id=456),text='Нужна помощь'))]
        with patch.object(saas,'telegram',fake_bot):
            assert client.put('/api/bot',headers=private,json={'token':token}).status_code==200
            assert '234:' not in client.get('/api/account',headers=private).text
            row=saas.active_bots()[0]
            assert token.encode() not in row['bot_key']
            try:
                asyncio.run(saas.poll(row))
            except asyncio.CancelledError:
                pass
            assert client.get('/api/tickets',headers=private).json()[0]['channel']=='telegram'
            assert client.delete('/api/bot',headers=private).status_code==200
        print('PASS: three independent companies, auth, chats, docs, replies, limits, suspension and payments')


if __name__=='__main__':
    with disposable_database():
        checks()
