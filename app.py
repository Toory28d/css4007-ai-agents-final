import os, sqlite3, json, hmac, hashlib, secrets, time
from pathlib import Path
from datetime import datetime, timezone
from contextlib import contextmanager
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
import base64
ROOT=Path(__file__).parent
MODE=os.getenv('MODE','demo')
if MODE not in ('demo','live'): raise RuntimeError('Invalid MODE')
PASSWORD=os.getenv('OPERATOR_PASSWORD','')
if MODE=='live' and len(PASSWORD)<16: raise RuntimeError('Live requires OPERATOR_PASSWORD of at least 16 characters')
DB=Path(os.getenv('DB_PATH',str(ROOT/('data/supportflow_'+MODE+'.sqlite3'))))
DB.parent.mkdir(parents=True,exist_ok=True)
app=FastAPI(title='SupportFlow AI MVP')

def now(): return datetime.now(timezone.utc).isoformat()
@contextmanager
def db():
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
        if MODE=='live' and c.execute("SELECT 1 FROM docs WHERE body LIKE 'DEMO%' LIMIT 1").fetchone(): raise RuntimeError('Live database contains demo documents; use a fresh database')
        if MODE=='demo' and not c.execute('SELECT 1 FROM docs LIMIT 1').fetchone():
            for d in json.loads((ROOT/'data/knowledge.json').read_text(encoding='utf-8')): insert_doc(c,d)

def insert_doc(c,d):
    return c.execute('INSERT INTO docs(title,category,keywords,body,reply_ru,reply_kk,reply_en) VALUES(?,?,?,?,?,?,?)',tuple(d.get(k) for k in ('title','category','keywords','body','reply_ru','reply_kk','reply_en'))).lastrowid
init()

@app.middleware('http')
async def auth(req,call_next):
    if req.url.path.startswith('/webhooks/') or req.url.path=='/health': return await call_next(req)
    if PASSWORD:
        try:
            scheme, token=req.headers.get('authorization','').split(' ',1); user,pw=base64.b64decode(token,validate=True).decode().split(':',1)
            ok=scheme.lower()=='basic' and secrets.compare_digest(user,'operator') and secrets.compare_digest(pw,PASSWORD)
        except Exception: ok=False
        if not ok: return PlainTextResponse('Operator login required',401,headers={'WWW-Authenticate':'Basic realm="SupportFlow"'})
    # Browser cross-origin writes blocked; no CORS configured.
    if req.method not in ('GET','HEAD','OPTIONS') and req.headers.get('sec-fetch-site')=='cross-site': return PlainTextResponse('Cross-site request denied',403)
    r=await call_next(req); r.headers['Cache-Control']='no-store'; return r

@app.get('/health')
def health(): return {'ok':True,'mode':MODE}
@app.get('/')
def home(): return HTMLResponse((ROOT/'static/index.html').read_text(encoding='utf-8'))
app.mount('/static',StaticFiles(directory=ROOT/'static'),name='static')

def ticket_out(r):
    d=dict(r); d.pop('recipient',None); d.pop('external_id',None)
    for key in ('sources','metrics'): d[key]=json.loads(d[key] or ('[]' if key=='sources' else '{}'))
    return d

def receive(channel,external,recipient,message,received_at=None):
    if not message.strip() or len(message)>8000: raise HTTPException(400,'Invalid text length')
    with db() as c:
        cur=c.execute('INSERT OR IGNORE INTO tickets(channel,external_id,recipient,message,status,created_at) VALUES(?,?,?,?,?,?)',(channel,external,recipient,message,'processing',received_at or now()))
        if not cur.rowcount: return c.execute('SELECT id FROM tickets WHERE channel=? AND external_id=?',(channel,external)).fetchone()['id']
        tid=cur.lastrowid; docs=[dict(x) for x in c.execute('SELECT * FROM docs')]; c.execute('INSERT INTO audit(ticket_id,event,at) VALUES(?,?,?)',(tid,'received',now()))
    result=draft(message,docs); metrics={k:v for k,v in result.items() if k not in ('category','priority','draft','sources')}
    with db() as c:
        c.execute('UPDATE tickets SET status=?,category=?,priority=?,draft=?,sources=?,metrics=? WHERE id=?',('review',result['category'],result['priority'],result['draft'],json.dumps(result['sources'],ensure_ascii=False),json.dumps(metrics),tid)); c.execute('INSERT INTO audit(ticket_id,event,at) VALUES(?,?,?)',(tid,'draft_ready',now()))
    return tid
class DemoTicket(BaseModel):
    message:str=Field(min_length=1,max_length=8000)
    channel:str='demo'
@app.post('/api/demo')
def demo(x:DemoTicket):
    if MODE!='demo': raise HTTPException(403,'Demo endpoint disabled in live mode')
    if x.channel not in ('demo','telegram','whatsapp'): raise HTTPException(400,'Unsupported channel')
    return {'id':receive('demo-'+x.channel,secrets.token_hex(12),'demo',x.message)}
@app.get('/api/tickets')
def tickets():
    with db() as c: return [ticket_out(r) for r in c.execute('SELECT * FROM tickets ORDER BY id DESC LIMIT 300')]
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
    if r['channel'].startswith('demo-'): return 'simulated'
    if MODE!='live': raise RuntimeError('Live sending disabled')
    if r['channel']=='telegram':
        token=os.environ['TELEGRAM_BOT_TOKEN']; resp=httpx.post(f'https://api.telegram.org/bot{token}/sendMessage',json={'chat_id':r['recipient'],'text':reply},timeout=15); resp.raise_for_status()
        if not resp.json().get('ok'): raise RuntimeError('Provider rejected request')
    elif r['channel']=='whatsapp':
        age=(datetime.now(timezone.utc)-datetime.fromisoformat(r['created_at'])).total_seconds()
        if age>=24*3600: raise RuntimeError('Customer service window expired')
        version=os.environ['META_GRAPH_VERSION']; phone=os.environ['WHATSAPP_PHONE_ID']; token=os.environ['WHATSAPP_TOKEN']
        resp=httpx.post(f'https://graph.facebook.com/{version}/{phone}/messages',headers={'Authorization':'Bearer '+token},json={'messaging_product':'whatsapp','to':r['recipient'],'type':'text','text':{'body':reply}},timeout=15); resp.raise_for_status()
        if not resp.json().get('messages'): raise RuntimeError('Provider rejected request')
    else: raise RuntimeError('Unknown channel')
    return 'provider_accepted'
@app.post('/api/tickets/{tid}/approve')
def approve(tid:int,x:Decision):
    if not x.reply.strip(): raise HTTPException(400,'Reply required')
    with db() as c:
        r=c.execute('SELECT * FROM tickets WHERE id=?',(tid,)).fetchone()
        if not r: raise HTTPException(404,'Not found')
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
