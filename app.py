import os, sqlite3, json, hmac, hashlib, secrets, time
from pathlib import Path
from datetime import datetime, timezone, timedelta
from contextlib import asynccontextmanager, contextmanager
from io import BytesIO
from dotenv import load_dotenv
load_dotenv()
from fastapi import FastAPI, HTTPException, Request, UploadFile, File, Form
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from pypdf import PdfReader
import httpx
from agent import draft, CATEGORIES
from dialogue import handle as dialogue_handle, ORDERS
import base64
import telegram_demo as tg
import autopilot
import business
import ai_chat
ROOT=Path(__file__).parent
MODE=os.getenv('MODE','demo')
SAAS=os.getenv('SUPPORTFLOW_SAAS')=='1'
if SAAS:
    import tenancy
if MODE not in ('demo','live'): raise RuntimeError('Invalid MODE')
PASSWORD=os.getenv('OPERATOR_PASSWORD','')
if MODE=='live' and len(PASSWORD)<16 and not SAAS: raise RuntimeError('Live requires OPERATOR_PASSWORD of at least 16 characters')
DB=Path(os.getenv('DB_PATH',str(ROOT/('data/supportflow_'+MODE+'.sqlite3'))))
if not SAAS: DB.parent.mkdir(parents=True,exist_ok=True)
@asynccontextmanager
async def lifespan(application):
    if SAAS: raise RuntimeError('Use saas:app for the multi-company service')
    recover_interrupted()
    stop, thread = tg.start(receive, lambda: business_settings().greeting)
    try:
        yield
    finally:
        stop.set()
        if thread:
            thread.join(timeout=2)


app=FastAPI(title='SupportFlow AI MVP',version='0.6.0', lifespan=lifespan)

def now(): return datetime.now(timezone.utc).isoformat()
@contextmanager
def db():
    if SAAS:
        with tenancy.workspace() as c:
            yield c
        return
    c=sqlite3.connect(DB,timeout=15); c.row_factory=sqlite3.Row
    try:
        yield c; c.commit()
    except: c.rollback(); raise
    finally: c.close()

def init():
    with db() as c:
        c.executescript('''CREATE TABLE IF NOT EXISTS docs(id INTEGER PRIMARY KEY,title TEXT NOT NULL,category TEXT NOT NULL,keywords TEXT NOT NULL,body TEXT NOT NULL,reply_ru TEXT,reply_kk TEXT,reply_en TEXT);
CREATE TABLE IF NOT EXISTS tickets(id INTEGER PRIMARY KEY,channel TEXT NOT NULL,external_id TEXT NOT NULL,recipient TEXT NOT NULL,message TEXT NOT NULL,status TEXT NOT NULL,category TEXT,priority TEXT,draft TEXT,sources TEXT,metrics TEXT,final_reply TEXT,created_at TEXT NOT NULL,approved_at TEXT,sent_at TEXT,error TEXT,UNIQUE(channel,external_id));
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY,ticket_id INTEGER,event TEXT,at TEXT);''')
        c.executescript(business.SCHEMA)
        if MODE=='live' and c.execute("SELECT 1 FROM docs WHERE body LIKE 'DEMO%' LIMIT 1").fetchone(): raise RuntimeError('Live database contains demo documents; use a fresh database')
        if MODE=='demo' and not c.execute('SELECT 1 FROM docs LIMIT 1').fetchone():
            for d in json.loads((ROOT/'data/knowledge.json').read_text(encoding='utf-8')): insert_doc(c,d)

def insert_doc(c,d):
    return c.execute('INSERT INTO docs(title,category,keywords,body,reply_ru,reply_kk,reply_en) VALUES(?,?,?,?,?,?,?) RETURNING id',tuple(d.get(k) for k in ('title','category','keywords','body','reply_ru','reply_kk','reply_en'))).fetchone()['id']
if not SAAS: init()

@app.middleware('http')
async def auth(req,call_next):
    if req.url.path.startswith('/webhooks/') or req.url.path=='/health': return await call_next(req)
    if req.url.path in ('/chat','/widget.js','/chat/config','/chat/messages'):
        response = await call_next(req)
        response.headers['Cache-Control'] = 'no-store'
        return response
    if PASSWORD:
        try:
            scheme, token=req.headers.get('authorization','').split(' ',1); user,pw=base64.b64decode(token,validate=True).decode().split(':',1)
            ok=scheme.lower()=='basic' and secrets.compare_digest(user,'operator') and secrets.compare_digest(pw.encode(),PASSWORD.encode())
        except Exception: ok=False
        if not ok: return PlainTextResponse('Operator login required',401,headers={'WWW-Authenticate':'Basic realm="SupportFlow"'})
    # Browser cross-origin writes blocked; no CORS configured.
    if req.method not in ('GET','HEAD','OPTIONS') and req.headers.get('sec-fetch-site')=='cross-site': return PlainTextResponse('Cross-site request denied',403)
    r=await call_next(req)
    r.headers['Cache-Control']='no-store'
    r.headers['X-Frame-Options']='DENY'
    return r

def recover_interrupted():
    """Single-worker deployment. Never retry a send with unknown outcome."""
    with db() as c:
        for row in c.execute("SELECT id,status FROM tickets WHERE status IN ('processing','sending')").fetchall():
            sending = row['status'] == 'sending'
            status = 'send_uncertain' if sending else 'review'
            error = 'Interrupted sending; verify provider' if sending else 'Interrupted processing; manual review required'
            changed = c.execute("""UPDATE tickets SET status=?, error=?,
                priority='high', category=coalesce(category,'other')
                WHERE id=? AND status=?""", (status,error,row['id'],row['status']))
            if changed.rowcount:
                c.execute('INSERT INTO audit(ticket_id,event,at) VALUES(?,?,?)',
                          (row['id'], 'recovered_' + status, now()))


@app.get('/health')
def health(): return {'ok':True,'mode':MODE,'version':'0.6.0'}

@app.get('/api/telegram/status')
def telegram_status(): return {'enabled':tg.enabled(), 'autopilot':tg.auto_enabled(), 'public':tg.open_demo(), **tg.STATUS, **tg.pairing_status()}

@app.get('/')
def home(): return HTMLResponse((ROOT/'static/index.html').read_text(encoding='utf-8'))
@app.get('/catalog')
def catalog_page():
    if MODE!='demo' or os.getenv('SULPAK_CATALOG','false').lower()!='true': raise HTTPException(404,'Catalog demo disabled')
    return HTMLResponse((ROOT/'static/catalog.html').read_text(encoding='utf-8'))
@app.get('/api/catalog')
def catalog_list(q:str='',category:str=''):
    if MODE!='demo' or os.getenv('SULPAK_CATALOG','false').lower()!='true': raise HTTPException(404,'Catalog demo disabled')
    from catalog import search, stock_for, CITIES
    rows=search(q,category or None,limit=300)
    return {'price_city':'Алматы','stock_type':'simulated','products':[dict(r,stock_simulated={city:stock_for(r['url'],city) for city in CITIES}) for r in rows]}
app.mount('/static',StaticFiles(directory=ROOT/'static'),name='static')

def ticket_out(r):
    d=dict(r); d.pop('recipient',None); d.pop('external_id',None)
    for key in ('sources','metrics'): d[key]=json.loads(d[key] or ('[]' if key=='sources' else '{}'))
    return d

@app.get('/api/business')
def business_settings():
    with db() as c:
        return business.load(c)


@app.put('/api/business')
def save_business(profile: business.Profile):
    business.validate(profile)
    with db() as c:
        c.execute("INSERT INTO business VALUES (1,?) ON CONFLICT(id) DO UPDATE SET config=excluded.config", (profile.model_dump_json(),))
    return profile


@app.get('/api/analytics')
def analytics():
    with db() as c:
        return business.metrics(c)


@app.get('/chat')
def widget():
    return HTMLResponse((ROOT/'static/chat.html').read_text(encoding='utf-8'))


@app.get('/widget.js')
def embed():
    from fastapi.responses import FileResponse
    return FileResponse(ROOT/'static/widget.js', media_type='application/javascript')


@app.get('/chat/config')
def chat_config():
    with db() as c:
        company = business.load(c)
    try:
        selected_model = ai_chat.model()
    except ValueError:
        selected_model = None
    ready=company.conversational_ai and 'web' in company.channels and bool(selected_model and ai_chat.key())
    if ready and SAAS:
        usage=tenancy.info(tenancy.current.get())
        ready=usage['tokens']+usage['held']<usage['token_limit']
    return dict(name=company.name, greeting=company.greeting, demo=MODE=='demo',
                ai=ready,
                model=selected_model)


@app.post('/chat/messages')
def chat_post(request:Request, item:business.Message):
    recipient = business.visitor(request, writing=True)
    receive('web', recipient+':'+item.request_id, recipient, item.text)
    return {'ok': True}


@app.get('/chat/messages')
def chat_messages(request:Request):
    recipient = business.visitor(request)
    with db() as c:
        rows=c.execute("""SELECT message, status, final_reply FROM tickets
            WHERE channel='web' AND recipient=? ORDER BY id DESC LIMIT 50""",(recipient,)).fetchall()
    return [dict(message=r['message'], reply=r['final_reply'] if r['status']=='provider_accepted' else None,
                 closed=r['status']=='rejected') for r in reversed(rows)]


def business_channel(channel):
    return 'telegram' if channel == tg.CHANNEL and tg.COMPANY_DEMO else channel


def prepare_reply(channel, message, docs, state, telegram_llm_consent, recipient, tid, telegram_session, reserve_call=None):
    route = business_channel(channel)
    if route in business.CHANNELS:
        with db() as c:
            profile = business.load(c)
        polling = channel == tg.CHANNEL
        active = route in profile.channels and (not polling or tg.auto_enabled())
        reply = business.match(profile, route, message) if active else None
        if reply:
            return dict(category='other', priority='normal', draft=reply, sources=[],
                        mode='business', auto_reason='approved_answer', needs_review=False), reply
        if polling or (profile.conversational_ai and active):
            permitted = not polling or (telegram_llm_consent is True and telegram_session and tg.public_llm_enabled())
            secret = ai_chat.key() if profile.conversational_ai and active and permitted else ''
            meta = {}
            if secret and len(message)<=2000 and not business.risky(message):
                with db() as c:
                    history = c.execute("""SELECT message,final_reply,status,metrics FROM tickets
                        WHERE channel=? AND recipient=? AND id<? AND created_at>=?
                        ORDER BY id DESC LIMIT 4""",
                        (channel,recipient,tid,(datetime.now(timezone.utc)-timedelta(hours=24)).isoformat())).fetchall()
                if polling:
                    scoped = []
                    for turn in history:
                        if json.loads(turn['metrics'] or '{}').get('telegram_session') != telegram_session:
                            break
                        scoped.append(dict(turn,final_reply=(turn['final_reply'] or '').removesuffix(tg.DISCLAIMER)))
                    history = scoped
                if MODE=='live' and not polling:
                    reserve_call = None if SAAS else ai_chat.reserve_live_call
                reply, meta = ai_chat.respond(profile,message,history,secret,reserve_call,
                                              tenancy.reserve if SAAS else None)
                if reply:
                    return dict(category='availability' if meta['auto_reason']=='ai_products' else 'other',
                                priority='normal', draft=reply, sources=[], **meta), reply
            result = draft(message,docs,use_llm=False,allow_catalog=False)
            result.update(meta, needs_review=True)
            if autopilot.URGENT.search(message):
                result['priority']='high'
            return result, None
    if channel==tg.CHANNEL and message.split(' ',1)[0]=='/start':
        result={'category':'other','priority':'normal','draft':'Здравствуйте! Это учебный демонстрационный бот. Можно спросить о товарах, доставке или заказе DEMO-1001. Не отправляйте личные данные. Ответы проверяет оператор.','sources':[],'mode':'demo_intro'}
    else:
        use_llm = not SAAS and channel != 'web' and (channel != tg.CHANNEL or (
            tg.public_llm_enabled() and telegram_llm_consent is True if tg.public_mode()
            else os.getenv('TELEGRAM_DEMO_ALLOW_LLM','false').lower()=='true'))
        if channel == tg.CHANNEL and tg.public_mode():
            use_llm = use_llm and autopilot.allowed_llm_text(message)
            docs = autopilot.public_docs(docs)
        result=(dialogue_handle(message,state) if MODE=='demo' and channel!='web' else None) or draft(message,docs,use_llm=use_llm, allow_catalog=channel not in business.CHANNELS)
        if channel == tg.CHANNEL and tg.public_mode():
            result['telegram_llm_allowed'] = use_llm
    if autopilot.URGENT.search(message):
        result['priority'] = 'high'
        result['needs_review'] = True
    auto_reply=None
    if channel==tg.CHANNEL and tg.auto_enabled():
        auto_reply, reason=autopilot.decide(message,result,docs)
        if auto_reply is not None and len(auto_reply)+len(tg.DISCLAIMER)>2000:
            auto_reply,reason=None,'reply_too_long_for_auto'
        result['auto_reason']=reason
        if auto_reply is not None:
            if auto_reply!=result['draft']: result['model_draft_before_policy']=result['draft']
            result['draft']=auto_reply
            result['needs_review']=False
    return result, auto_reply


def receive(channel,external,recipient,message,received_at=None,*,telegram_llm_consent=False,telegram_session=None,reserve_call=None):
    if not message.strip() or len(message)>8000 or '\x00' in message: raise HTTPException(400,'Invalid message')
    with db() as c:
        created=c.execute('INSERT INTO tickets(channel,external_id,recipient,message,status,created_at) VALUES(?,?,?,?,?,?) ON CONFLICT(channel,external_id) DO NOTHING RETURNING id',(channel,external,recipient,message,'processing',received_at or now())).fetchone()
        if not created: return c.execute('SELECT id FROM tickets WHERE channel=? AND external_id=?',(channel,external)).fetchone()['id']
        tid=created['id']; docs=[dict(x) for x in c.execute('SELECT * FROM docs')]; c.execute('INSERT INTO audit(ticket_id,event,at) VALUES(?,?,?)',(tid,'received',now()))
        # Context is derived only from the latest actually approved, simulated reply.
        # Demo session and channel isolate customers; old shared demo rows are excluded.
        previous = c.execute("SELECT metrics, draft, final_reply FROM tickets WHERE channel=? AND recipient=? AND id<? AND status IN ('simulated','provider_accepted') AND sent_at>=? ORDER BY id DESC LIMIT 1", (channel,recipient,tid,(datetime.now(timezone.utc)-timedelta(hours=24)).isoformat())).fetchone() if MODE=='demo' and (recipient.startswith('demo:') or channel==tg.CHANNEL) else None
        state = json.loads(previous['metrics'] or '{}').get('dialog_state',{}) if previous and previous['draft']==previous['final_reply'] else {}
    try:
        result, auto_reply = prepare_reply(channel, message, docs, state, telegram_llm_consent, recipient, tid, telegram_session,reserve_call)
    except Exception as exc:
        result = dict(category='other', priority='high', draft='', sources=[],
                      mode='manual_review', needs_review=True, error=type(exc).__name__)
        auto_reply = None
    if channel == tg.CHANNEL and result['draft']:
        result['draft'] = tg.with_disclaimer(result['draft'])
    if channel == tg.CHANNEL and tg.COMPANY_DEMO and telegram_llm_consent and telegram_session:
        result['telegram_session'] = telegram_session
    metrics = {k:v for k,v in result.items() if k not in ('category','priority','draft','sources')}
    with db() as c:
        updated = c.execute("""UPDATE tickets SET status='review',category=?,priority=?,draft=?,sources=?,metrics=?
            WHERE id=? AND status='processing'""", (result['category'],result['priority'],result['draft'],
            json.dumps(result['sources'],ensure_ascii=False),json.dumps(metrics),tid))
        if not updated.rowcount:
            return tid
        event = 'draft_failed' if result.get('mode') == 'manual_review' else 'draft_ready'
        c.execute('INSERT INTO audit(ticket_id,event,at) VALUES(?,?,?)',(tid,event,now()))
    if auto_reply is not None:
        auto_dispatch(tid)
    elif channel==tg.CHANNEL and tg.auto_enabled():
        # Acknowledge handoff but leave the ticket in review; not a final answer.
        with db() as c:
            pending=c.execute("SELECT status FROM tickets WHERE id=?",(tid,)).fetchone()
        if pending and pending['status']=='review':
            try:
                tg.send(recipient,tg.with_disclaimer(autopilot.pending_notice(message)))
                event='handoff_notice_sent'
            except Exception:
                event='handoff_notice_failed'
            with db() as c: c.execute('INSERT INTO audit(ticket_id,event,at) VALUES(?,?,?)',(tid,event,now()))
    return tid
class DemoTicket(BaseModel):
    message:str=Field(min_length=1,max_length=8000)
    channel:str='demo'
    session_id:str=Field(default='customer-1',min_length=1,max_length=64,pattern=r'^[a-zA-Z0-9_-]+$')
@app.post('/api/demo')
def demo(x:DemoTicket):
    if MODE!='demo': raise HTTPException(403,'Demo endpoint disabled in live mode')
    if x.channel not in ('demo','telegram','whatsapp'): raise HTTPException(400,'Unsupported channel')
    return {'id':receive('demo-'+x.channel,secrets.token_hex(12),'demo:'+x.session_id,x.message)}
@app.get('/api/tickets')
def tickets():
    with db() as c: return [ticket_out(r) for r in c.execute("SELECT * FROM tickets ORDER BY CASE WHEN status='review' AND priority='high' THEN 0 WHEN status IN ('review','send_uncertain') THEN 1 ELSE 2 END, id DESC LIMIT 300")]
@app.get('/api/tickets/{tid}/conversation')
def conversation(tid:int):
    with db() as c:
        r=c.execute('SELECT channel,recipient FROM tickets WHERE id=?',(tid,)).fetchone()
        if not r: raise HTTPException(404,'Not found')
        if MODE=='demo' and not (r['recipient'].startswith('demo:') or r['channel'] in ('web',tg.CHANNEL)): return []
        return [dict(x) for x in c.execute("SELECT id,message,final_reply,status,created_at FROM tickets WHERE channel=? AND recipient=? AND id<=? ORDER BY id DESC LIMIT 20",(r['channel'],r['recipient'],tid))][::-1]
@app.get('/api/demo/orders')
def demo_orders():
    if MODE!='demo' or os.getenv('SULPAK_CATALOG','false').lower()!='true': raise HTTPException(404,'Demo CRM disabled')
    return {'stock_type':'simulated','orders':[dict(v,order_id=k) for k,v in ORDERS.items()]}
@app.get('/orders')
def orders_page():
    if MODE!='demo' or os.getenv('SULPAK_CATALOG','false').lower()!='true': raise HTTPException(404,'Demo CRM disabled')
    return HTMLResponse((ROOT/'static/orders.html').read_text(encoding='utf-8'))
@app.get('/api/docs')
def docs():
    with db() as c: return [dict(r) for r in c.execute('SELECT id,title,category,keywords,body FROM docs ORDER BY id DESC')]
class Document(BaseModel):
    title:str=Field(min_length=1,max_length=200); category:str='other'; keywords:str=Field(default='',max_length=1000); body:str=Field(min_length=1,max_length=80000)
@app.post('/api/docs')
def add_doc(x:Document):
    if x.category not in CATEGORIES: raise HTTPException(400,'Unknown category')
    with db() as c: return {'id':insert_doc(c,x.model_dump())}
@app.post('/api/docs/upload')
async def upload(file:UploadFile=File(...),category:str=Form('other'),keywords:str=Form('')):
    if category not in CATEGORIES: raise HTTPException(400,'Unknown category')
    raw=await file.read(3_000_001)
    if len(raw)>3_000_000: raise HTTPException(413,'Max 3 MB')
    try:
        if file.filename.lower().endswith('.pdf'):
            reader=PdfReader(BytesIO(raw)); body='\n'.join(p.extract_text() or '' for p in reader.pages[:30])
        elif file.filename.lower().endswith(('.txt','.md')): body=raw.decode('utf-8-sig')
        else: raise ValueError('Unsupported file')
        x=Document(title=file.filename[:200],category=category,keywords=keywords,body=body[:80000])
    except Exception: raise HTTPException(400,'Readable PDF/TXT/MD required')
    return add_doc(x)
@app.delete('/api/docs/{did}')
def delete_doc(did:int):
    with db() as c: c.execute('DELETE FROM docs WHERE id=?',(did,))
    return {'ok':True}
class Decision(BaseModel):
    reply:str=Field(default='',max_length=2000)

def send(r,reply):
    if r['channel']=='web': return 'provider_accepted'
    if r['channel']==tg.CHANNEL: return tg.send(r['recipient'],reply)
    if r['channel'].startswith('demo-'): return 'simulated'
    if MODE!='live': raise RuntimeError('Live sending disabled')
    if r['channel']=='telegram':
        token=tenancy.bot_token(r['recipient']) if SAAS else os.environ['TELEGRAM_BOT_TOKEN']
        chat=r['recipient'].split(':')[-1] if SAAS else r['recipient']
        resp=httpx.post(f'https://api.telegram.org/bot{token}/sendMessage',json={'chat_id':chat,'text':reply},timeout=15); resp.raise_for_status()
        if not resp.json().get('ok'): raise RuntimeError('Provider rejected request')
    elif r['channel']=='whatsapp':
        age=(datetime.now(timezone.utc)-datetime.fromisoformat(r['created_at'])).total_seconds()
        if age>=24*3600: raise RuntimeError('Customer service window expired')
        version=os.environ['META_GRAPH_VERSION']; phone=os.environ['WHATSAPP_PHONE_ID']; token=os.environ['WHATSAPP_TOKEN']
        resp=httpx.post(f'https://graph.facebook.com/{version}/{phone}/messages',headers={'Authorization':'Bearer '+token},json={'messaging_product':'whatsapp','to':r['recipient'],'type':'text','text':{'body':reply}},timeout=15); resp.raise_for_status()
        if not resp.json().get('messages'): raise RuntimeError('Provider rejected request')
    else: raise RuntimeError('Unknown channel')
    return 'provider_accepted'
def auto_dispatch(tid):
    # Atomic claim prevents operator approval and auto dispatch from both sending.
    with db() as c:
        if not SAAS: c.execute('BEGIN IMMEDIATE')
        r=c.execute('SELECT * FROM tickets WHERE id=?',(tid,)).fetchone()
        if not r or r['status']!='review' or r['priority']!='normal':
            return
        m=json.loads(r['metrics'] or '{}')
        if m.get('needs_review') is not False:
            return
        route = business_channel(r['channel'])
        if route in business.CHANNELS:
            polling = r['channel']==tg.CHANNEL
            if polling and not tg.auto_enabled():
                return
            profile = business.load(c)
            if m.get('auto_reason') in ('ai_chat','ai_faq','ai_products'):
                if polling and (not m.get('telegram_session') or not tg.public_llm_enabled()):
                    return
                if (not profile.conversational_ai or route not in profile.channels
                        or m.get('profile_version') != ai_chat.fingerprint(profile)
                        or business.risky(r['message']) or not ai_chat.key()):
                    return
            else:
                approved = business.match(profile, route, r['message'])
                if not approved or m.get('auto_reason')!='approved_answer':
                    return
                if (tg.with_disclaimer(approved) if polling else approved) != r['draft']:
                    return
        elif r['channel']!=tg.CHANNEL or not tg.auto_enabled() or m.get('auto_reason') not in (
                'catalog_structured','simulated_order_read_only','faq_verified_template_llm','faq_verified_template_local'):
            return
        if not c.execute("UPDATE tickets SET status='sending',final_reply=? WHERE id=? AND status='review'",(r['draft'],tid)).rowcount:return
        c.execute('INSERT INTO audit(ticket_id,event,at) VALUES(?,?,?)',(tid,'auto_approved',now()))
    try: status=send(r,r['draft']); err=None
    except Exception as e: status='send_uncertain'; err=type(e).__name__+'; verify provider before resending'
    with db() as c:
        c.execute('UPDATE tickets SET status=?,sent_at=?,error=? WHERE id=?',(status,now() if status=='provider_accepted' else None,err,tid))
        c.execute('INSERT INTO audit(ticket_id,event,at) VALUES(?,?,?)',(tid,status,now()))

@app.post('/api/tickets/{tid}/approve')
def approve(tid:int,x:Decision):
    if not x.reply.strip(): raise HTTPException(400,'Reply required')
    with db() as c:
        r=c.execute('SELECT * FROM tickets WHERE id=?',(tid,)).fetchone()
        if not r: raise HTTPException(404,'Not found')
        if r['channel']==tg.CHANNEL:
            if not tg.enabled(): raise HTTPException(409,'Telegram demo disabled')
            if not r['draft'] and not x.reply.endswith(tg.DISCLAIMER):
                if len(x.reply) + len(tg.DISCLAIMER) > 2000:
                    raise HTTPException(400, 'Reply too long for Telegram disclaimer')
                x.reply = tg.with_disclaimer(x.reply)
            if not x.reply.endswith(tg.DISCLAIMER) or not x.reply.removesuffix(tg.DISCLAIMER).strip(): raise HTTPException(400,'Keep the DEMO disclaimer at the end of the reply')
        if not c.execute("UPDATE tickets SET status='sending',approved_at=?,final_reply=? WHERE id=? AND status='review'",(now(),x.reply,tid)).rowcount: raise HTTPException(409,'Already decided or not ready')
        c.execute('INSERT INTO audit(ticket_id,event,at) VALUES(?,?,?)',(tid,'operator_approved',now()))
    try: status=send(r,x.reply); err=None
    except Exception as e: status='send_uncertain'; err=type(e).__name__+'; verify provider before resending'
    with db() as c:
        c.execute('UPDATE tickets SET status=?,sent_at=?,error=? WHERE id=?',(status,now() if status!='send_uncertain' else None,err,tid)); c.execute('INSERT INTO audit(ticket_id,event,at) VALUES(?,?,?)',(tid,status,now()))
    return {'status':status,'error':err}
@app.post('/api/tickets/{tid}/reject')
def reject(tid:int):
    with db() as c:
        if not c.execute("UPDATE tickets SET status='rejected',approved_at=? WHERE id=? AND status='review'",(now(),tid)).rowcount: raise HTTPException(409,'Not reviewable')
        c.execute('INSERT INTO audit(ticket_id,event,at) VALUES(?,?,?)',(tid,'operator_rejected',now()))
    return {'status':'rejected'}
@app.get('/api/tickets/{tid}/audit')
def audit(tid:int):
    with db() as c: return [dict(r) for r in c.execute('SELECT event,at FROM audit WHERE ticket_id=? ORDER BY id',(tid,))]

def check_live(secret,provided):
    if MODE!='live' or not secret or not secrets.compare_digest(secret,provided): raise HTTPException(403,'Webhook not authorized')
@app.post('/webhooks/telegram')
async def telegram(req:Request):
    check_live(os.getenv('TELEGRAM_WEBHOOK_SECRET',''),req.headers.get('X-Telegram-Bot-Api-Secret-Token',''))
    p=await req.json(); m=p.get('message') or {}
    if m.get('text') and m.get('chat',{}).get('type')=='private':
        from starlette.concurrency import run_in_threadpool
        await run_in_threadpool(receive,'telegram',str(p['update_id']),str(m['chat']['id']),m['text'])
    return {'ok':True}
@app.get('/webhooks/whatsapp')
def wa_verify(req:Request):
    q=req.query_params; check_live(os.getenv('WHATSAPP_VERIFY_TOKEN',''),q.get('hub.verify_token',''))
    if q.get('hub.mode')!='subscribe': raise HTTPException(403,'Invalid mode')
    return PlainTextResponse(q.get('hub.challenge',''))
@app.post('/webhooks/whatsapp')
async def whatsapp(req:Request):
    raw=await req.body(); secret=os.getenv('META_APP_SECRET',''); expected='sha256='+hmac.new(secret.encode(),raw,hashlib.sha256).hexdigest()
    if MODE!='live' or not secret or not secrets.compare_digest(expected,req.headers.get('X-Hub-Signature-256','')): raise HTTPException(403,'Invalid signature')
    from starlette.concurrency import run_in_threadpool
    p=json.loads(raw)
    for e in p.get('entry',[]):
        for ch in e.get('changes',[]):
            v=ch.get('value',{})
            if str(v.get('metadata',{}).get('phone_number_id'))!=os.getenv('WHATSAPP_PHONE_ID'): continue
            for m in v.get('messages',[]):
                if m.get('type')=='text': await run_in_threadpool(receive,'whatsapp',m['id'],m['from'],m['text']['body'],datetime.fromtimestamp(int(m['timestamp']),timezone.utc).isoformat())
    return {'ok':True}
