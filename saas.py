"""Single-worker PostgreSQL service. No demo routes or shared messaging credentials."""
import asyncio
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
import os
import re
import secrets
import time
from collections import deque
from urllib.parse import urlsplit

import httpx
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import FastAPI, HTTPException, Request, Response, Depends, APIRouter
from fastapi.responses import HTMLResponse, RedirectResponse, PlainTextResponse
from fastapi.routing import APIRoute
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, SecretStr
from psycopg.errors import UniqueViolation
from starlette.concurrency import run_in_threadpool as run
import app as core
import tenancy as t

ORIGIN=os.environ['PUBLIC_ORIGIN'].rstrip('/')
SECURE=ORIGIN.startswith('https://')
GOOGLE=os.getenv('GOOGLE_CLIENT_ID','')
OWNER=os.environ['OWNER_PASSWORD']
if not core.SAAS or core.MODE!='live' or len(OWNER)<20 or (
        not SECURE and urlsplit(ORIGIN).hostname not in ('127.0.0.1','localhost')):
    raise RuntimeError('Check SaaS environment')
STATIC=Path(__file__).parent/'static'
hasher=PasswordHasher(memory_cost=19456,time_cost=2,parallelism=1)
dummy=hasher.hash(secrets.token_hex(32))
COOKIE='sf_session'
attempts={}
auth_slots=asyncio.Semaphore(3)


def startup():
    t.pool.open(wait=True)
    with t.pool.connection() as c:
        c.execute(t.ACCOUNT)
        c.execute('DELETE FROM sessions WHERE expires<=now()')
        rows=c.execute('SELECT id FROM companies').fetchall()
    for row in rows:
        token=t.current.set(row['id'])
        try:
            core.recover_interrupted()
        finally:
            t.current.reset(token)


@asynccontextmanager
async def lifespan(app):
    await run(startup)
    task=asyncio.create_task(bot_manager())
    try:
        yield
    finally:
        task.cancel()
        await asyncio.gather(task,return_exceptions=True)
        t.pool.close()


app=FastAPI(lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)
app.mount('/static',StaticFiles(directory=STATIC))


@app.exception_handler(RequestValidationError)
async def invalid_request(request,exc):
    return JSONResponse({'detail':'Проверьте формат и длину введённых данных'},status_code=422)


@app.middleware('http')
async def boundary(request:Request,call_next):
    path=request.url.path
    if path!='/health' and request.headers.get('host') != urlsplit(ORIGIN).netloc:
        return PlainTextResponse('Invalid host',400)
    if request.method not in ('GET','HEAD'):
        if request.headers.get('origin')!=ORIGIN and not path.startswith('/c/'):
            return PlainTextResponse('Invalid origin',403)
        length=request.headers.get('content-length') or '0'
        if not length.isdecimal() or len(length)>9 or int(length)>4_000_000:
            return PlainTextResponse('Too large',413)
        if path.startswith('/auth/'):
            ip=request.client.host
            now=time.monotonic()
            queue=attempts.setdefault(ip,deque())
            while queue and queue[0]<now-60:
                queue.popleft()
            if len(queue)>=20:
                return PlainTextResponse('Слишком много попыток. Подождите минуту.',429)
            queue.append(now)
    response=await call_next(request)
    response.headers['Cache-Control']='no-store'
    response.headers['X-Content-Type-Options']='nosniff'
    response.headers['Referrer-Policy']='no-referrer'
    if path=='/' and GOOGLE:
        response.headers['Referrer-Policy']='strict-origin-when-cross-origin' if SECURE else 'no-referrer-when-downgrade'
    if not path.startswith('/c/'):
        response.headers['X-Frame-Options']='DENY'
    return response


@app.get('/health')
def health():
    with t.pool.connection() as c:
        c.execute('SELECT 1')
    return {'ok':True,'mode':'saas'}


def identify(req):
    return t.session(req.cookies.get(COOKIE,''))


def page(name):
    return (STATIC/name).read_text(encoding='utf-8')


@app.get('/')
def home(request:Request):
    company=identify(request)
    if not company:
        return HTMLResponse(page('login.html'))
    if company=='owner':
        return RedirectResponse('/owner')
    return HTMLResponse(page('index.html').replace('<body>',f'<body data-shop="{company}">'))


@app.get('/owner')
def owner_page(request:Request):
    return HTMLResponse(page('owner.html') if identify(request)=='owner' else page('login.html'))


@app.get('/auth/config')
def config():
    return {'google':GOOGLE}


class Login(BaseModel):
    email:str=Field(default='',max_length=254)
    password:SecretStr=Field(min_length=1,max_length=256)
    name:str=Field(default='',max_length=80)


def issue(c,response,company):
    c.execute('DELETE FROM sessions WHERE expires<=now()')
    value=secrets.token_urlsafe(32)
    c.execute("INSERT INTO sessions VALUES(%s,%s,now()+interval '7 days')",(t.digest(value),company))
    response.set_cookie(COOKIE,value,httponly=True,secure=SECURE,samesite='lax',max_age=604800)
    return {'url':'/' if company else '/owner'}


def authenticate(action,data,response):
    password=data.password.get_secret_value()
    email=data.email.strip().lower()
    denied=HTTPException(401,'Проверьте данные для входа')
    if action=='owner':
        if not secrets.compare_digest(OWNER.encode(),password.encode()):
            raise denied
        with t.pool.connection() as c:
            return issue(c,response,None)
    if not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+',email):
        raise HTTPException(422,'Проверьте email')
    if action=='register':
        if not data.name.strip() or len(password)<8:
            raise HTTPException(422,'Нужны название компании и пароль от 8 символов')
        encoded=hasher.hash(password)
        try:
            with t.pool.connection() as c:
                return issue(c,response,t.create(c,email,data.name.strip(),password=encoded))
        except UniqueViolation:
            raise HTTPException(409,'Email уже зарегистрирован. Войдите в кабинет.')
    with t.pool.connection() as c:
        row=c.execute('SELECT id,password FROM companies WHERE email=%s',(email,)).fetchone()
    try:
        hasher.verify((row and row['password']) or dummy,password)
    except VerificationError:
        raise denied
    if not row or not row['password']:
        raise denied
    with t.pool.connection() as c:
        return issue(c,response,row['id'])


class Google(BaseModel):
    credential:SecretStr=Field(max_length=8192)
    name:str=Field(default='',max_length=80)
    password:SecretStr|None=Field(default=None,min_length=1,max_length=256)


@app.post('/auth/google')
async def google(data:Google,response:Response):
    async with auth_slots:
        return await run(google_sign_in,data,response)


def google_sign_in(data:Google,response:Response):
    if not GOOGLE:
        raise HTTPException(404,'Google не настроен')
    from google.oauth2.id_token import verify_oauth2_token
    from google.auth.transport.requests import Request as GoogleRequest
    try:
        claims=verify_oauth2_token(data.credential.get_secret_value(),GoogleRequest(),GOOGLE)
        if claims.get('email_verified') is not True:
            raise ValueError()
        email=claims['email'].strip().lower()
        sub=claims['sub']
        if not email or not isinstance(sub,str) or not sub:
            raise ValueError()
    except Exception:
        raise HTTPException(401,'Google не подтвердил вход')
    try:
        with t.pool.connection() as c:
            row=c.execute('SELECT id FROM companies WHERE google_id=%s',(sub,)).fetchone()
            if row:
                return issue(c,response,row['id'])
            existing=c.execute('SELECT id,password,google_id FROM companies WHERE email=%s FOR UPDATE',
                               (email,)).fetchone()
            if existing:
                if existing['google_id'] or not existing['password']:
                    raise HTTPException(409,'К кабинету уже привязан другой аккаунт Google')
                if data.password is None:
                    return JSONResponse({'link_required':True,'email':email},status_code=409)
                try:
                    hasher.verify(existing['password'],data.password.get_secret_value())
                except VerificationError:
                    raise HTTPException(401,'Неверный пароль кабинета SupportFlow')
                c.execute('UPDATE companies SET google_id=%s WHERE id=%s',(sub,existing['id']))
                return issue(c,response,existing['id'])
            if data.password is not None:
                raise HTTPException(409,'Не удалось привязать аккаунт. Повторите вход через Google.')
            if not data.name.strip():
                raise HTTPException(409,'Откройте регистрацию и укажите название компании')
            company=t.create(c,email,data.name.strip(),google_id=sub)
            return issue(c,response,company)
    except UniqueViolation:
        raise HTTPException(409,'Для этого адреса уже есть кабинет. Используйте исходный способ входа.')


@app.post('/auth/{action}')
async def auth(action:str,data:Login,response:Response):
    if action not in ('register','login','owner'):
        raise HTTPException(404)
    async with auth_slots:
        return await run(authenticate,action,data,response)


@app.post('/logout')
def logout(request:Request,response:Response):
    with t.pool.connection() as c:
        c.execute('DELETE FROM sessions WHERE digest=%s',(t.digest(request.cookies.get(COOKIE,'')),))
    response.delete_cookie(COOKIE)
    return {'ok':True}


async def operator(request:Request):
    company=await run(identify,request)
    if not company or company=='owner':
        raise HTTPException(401,'Войдите в кабинет компании')
    if request.headers.get('x-company')!=company:
        raise HTTPException(409,'Сменился кабинет. Обновите страницу.')
    status=await run(t.info,company)
    if not status['active'] and request.url.path!='/api/account':
        raise HTTPException(403,'Доступ приостановлен')
    token=t.current.set(company)
    try:
        yield
    finally:
        t.current.reset(token)


private=APIRouter(dependencies=[Depends(operator)])
for route in core.app.routes:
    if isinstance(route,APIRoute) and re.fullmatch(r'/api/(tickets(?:/.*)?|business|analytics|docs(?:/.*)?)',route.path):
        private.add_api_route(route.path,route.endpoint,methods=list(route.methods))


@private.get('/api/account')
def account():
    return dict(t.info(t.current.get()),ai_ready=bool(core.ai_chat.key()))


@private.get('/api/telegram/status')
def status():
    row=t.info(t.current.get())
    return {'enabled':bool(row['bot_name']),'username':row['bot_name'],'state':row['bot_status']}


async def public_shop(shop:str):
    if not re.fullmatch('[0-9a-f]{24}',shop):
        raise HTTPException(404)
    row=await run(t.info,shop)
    if not row or not row['active']:
        raise HTTPException(404)
    token=t.current.set(shop)
    try:
        yield
    finally:
        t.current.reset(token)


public=APIRouter(prefix='/c/{shop}',dependencies=[Depends(public_shop)])
public.get('/chat')(core.widget)
public.get('/widget.js')(core.embed)
public.get('/chat/config')(core.chat_config)
public.get('/chat/messages')(core.chat_messages)
public.post('/chat/messages')(core.chat_post)
app.include_router(public)


def owner(request:Request):
    if identify(request)!='owner':
        raise HTTPException(403)


admin=APIRouter(prefix='/manage',dependencies=[Depends(owner)])


@admin.get('/companies')
def companies():
    with t.pool.connection() as c:
        rows=c.execute(t.STATUS+' ORDER BY c.created DESC').fetchall()
        for row in rows:
            t.select_schema(c,row['id'])
            row['name']=core.business.load(t.Workspace(c)).name
            row.update(c.execute("SELECT count(*) AS total,count(*) FILTER(WHERE status='review') AS waiting FROM tickets").fetchone())
        return rows


class Plan(BaseModel):
    expires:date
    blocked:bool
    token_limit:int=Field(ge=0,le=100_000_000)


@admin.put('/companies/{company}')
def plan(company:str,data:Plan):
    with t.pool.connection() as c:
        if not c.execute('UPDATE companies SET expires=%s,blocked=%s,token_limit=%s WHERE id=%s',
                         (data.expires,data.blocked,data.token_limit,company)).rowcount:
            raise HTTPException(404)
    return {'ok':True}


class Payment(BaseModel):
    amount:int=Field(gt=0,le=100_000_000)
    receipt:str=Field(min_length=1,max_length=100)


@admin.post('/companies/{company}/payments')
def payment(company:str,data:Payment):
    if not data.receipt.strip():
        raise HTTPException(422)
    with t.pool.connection() as c:
        if not c.execute('UPDATE companies SET paid_kzt=paid_kzt+%s WHERE id=%s',(data.amount,company)).rowcount:
            raise HTTPException(404)
        if not c.execute('INSERT INTO payments(company,amount,receipt) VALUES(%s,%s,%s) ON CONFLICT DO NOTHING',
                         (company,data.amount,data.receipt.strip())).rowcount:
            raise HTTPException(409,'Платёж с таким номером уже учтён')
    return {'ok':True}


app.include_router(admin)


class Bot(BaseModel):
    token:SecretStr=Field(max_length=180)


async def telegram(client,key,method,**data):
    result=await client.post(f'https://api.telegram.org/bot{key}/{method}',json=data,timeout=30)
    result.raise_for_status()
    return result.json()['result']


@private.put('/api/bot')
async def connect_bot(data:Bot):
    key=data.token.get_secret_value().strip()
    if not re.fullmatch(r'\d+:[\w-]{20,}',key,re.ASCII):
        raise HTTPException(422,'Проверьте токен BotFather')
    try:
        async with httpx.AsyncClient() as client:
            bot=await telegram(client,key,'getMe')
            hook=await telegram(client,key,'getWebhookInfo')
    except Exception:
        raise HTTPException(400,'Telegram не подтвердил токен')
    if hook.get('url'):
        raise HTTPException(409,'У бота уже есть webhook. Используйте отдельного бота.')
    def save():
        try:
            with t.pool.connection() as c:
                c.execute("""UPDATE companies SET bot_offset=CASE WHEN bot_id=%s THEN bot_offset ELSE 0 END,
                    bot_id=%s,bot_name=%s,bot_key=%s,bot_status='connecting' WHERE id=%s""",
                    (bot['id'],bot['id'],bot['username'],t.cipher.encrypt(key.encode()),t.current.get()))
        except UniqueViolation:
            raise HTTPException(409,'Бот уже привязан')
    await run(save)
    return {'username':bot['username']}


@private.delete('/api/bot')
def disconnect():
    with t.pool.connection() as c:
        c.execute('UPDATE companies SET bot_id=NULL,bot_key=NULL,bot_name=NULL,bot_status=NULL,bot_offset=0 WHERE id=%s',
                  (t.current.get(),))
    return {'ok':True}


app.include_router(private)


def active_bots():
    with t.pool.connection() as c:
        return c.execute('SELECT id,bot_key,bot_id,bot_offset FROM companies WHERE bot_key IS NOT NULL AND NOT blocked AND expires>=current_date').fetchall()


def bot_event(row,offset,status):
    with t.pool.connection() as c:
        return c.execute("""UPDATE companies SET bot_status=%s,bot_offset=%s
            WHERE id=%s AND bot_key=%s AND NOT blocked AND expires>=current_date""",
            (status,offset,row['id'],row['bot_key'])).rowcount


async def poll(row):
    t.current.set(row['id'])
    offset=row['bot_offset']
    async with httpx.AsyncClient() as client:
        while True:
            try:
                key=t.cipher.decrypt(row['bot_key']).decode()
                batch=await telegram(client,key,'getUpdates',offset=offset,timeout=15,allowed_updates=['message'])
                if not await run(bot_event,row,offset,'polling'):
                    return
                for update in batch:
                    msg=update.get('message') or {}
                    chat=msg.get('chat',{})
                    text=msg.get('text')
                    if chat.get('type')=='private' and isinstance(text,str) and text.strip() and '\x00' not in text:
                        if not await run(bot_event,row,offset,'polling'):
                            return
                        recipient=f"{row['bot_id']}:{chat['id']}"
                        await run(core.receive,'telegram',f"{row['bot_id']}:{update['update_id']}",recipient,text)
                    offset=update['update_id']+1
                    await run(bot_event,row,offset,'polling')
            except Exception:
                await run(bot_event,row,offset,'retrying')
                await asyncio.sleep(10)


async def bot_manager():
    tasks={}
    try:
        while True:
            try:
                active={row['bot_key']:row for row in await run(active_bots)}
                for key in list(tasks):
                    if key not in active or tasks[key].done():
                        task=tasks.pop(key)
                        task.cancel()
                        await asyncio.gather(task,return_exceptions=True)
                for key,row in active.items():
                    if key not in tasks:
                        tasks[key]=asyncio.create_task(poll(row))
            except Exception:
                await asyncio.sleep(5)
            await asyncio.sleep(4)
    finally:
        for task in tasks.values():
            task.cancel()
        await asyncio.gather(*tasks.values(),return_exceptions=True)
