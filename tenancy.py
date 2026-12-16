"""Tenant context is selected from a session, a public chat ID or a registered bot."""
import os
import secrets
import hashlib
import time
from contextlib import contextmanager
from contextvars import ContextVar
from cryptography.fernet import Fernet
from psycopg import sql
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from fastapi import HTTPException
import business

pool = ConnectionPool(os.environ['DATABASE_URL'], min_size=1, max_size=8, open=False,
                      kwargs={'row_factory':dict_row})
cipher = Fernet(os.environ['BOT_ENCRYPTION_KEY'])
current = ContextVar('company')
ACCOUNT = """CREATE TABLE IF NOT EXISTS companies(
 id text PRIMARY KEY,email text UNIQUE NOT NULL, password text, google_id text UNIQUE,
 created timestamptz DEFAULT now(), expires date NOT NULL DEFAULT current_date+14,
 blocked boolean NOT NULL DEFAULT false, token_limit int NOT NULL DEFAULT 0,
 bot_id bigint UNIQUE, bot_name text, bot_key bytea, bot_offset bigint DEFAULT 0,
 bot_status text, paid_kzt bigint NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS sessions(
 digest text PRIMARY KEY, company text REFERENCES companies(id) ON DELETE CASCADE,
 expires timestamptz NOT NULL);
CREATE TABLE IF NOT EXISTS usage_month(
 company text REFERENCES companies(id) ON DELETE CASCADE, month date, tokens bigint DEFAULT 0,
 held bigint DEFAULT 0, attempts int DEFAULT 0, PRIMARY KEY(company,month));
CREATE TABLE IF NOT EXISTS payments(
 id bigserial PRIMARY KEY,company text REFERENCES companies(id) ON DELETE CASCADE,
 recorded timestamptz DEFAULT now(), amount int NOT NULL, receipt text UNIQUE NOT NULL);
"""
SCHEMA = """CREATE TABLE docs(id bigserial PRIMARY KEY,title text NOT NULL,category text NOT NULL,
 keywords text NOT NULL,body text NOT NULL,reply_ru text,reply_kk text,reply_en text);
CREATE TABLE tickets(id bigserial PRIMARY KEY,channel text NOT NULL,external_id text NOT NULL,
 recipient text NOT NULL,message text NOT NULL,status text NOT NULL,category text,priority text,
 draft text,sources text,metrics text,final_reply text,created_at text NOT NULL,approved_at text,
 sent_at text,error text,UNIQUE(channel,external_id));
CREATE TABLE audit(id bigserial PRIMARY KEY,ticket_id bigint,event text,at text);
CREATE INDEX audit_ticket ON audit(ticket_id,id);
""" + business.SCHEMA
STATUS = """SELECT c.id,c.email,c.expires,c.blocked,c.token_limit,c.bot_name,c.bot_status,c.paid_kzt,
 coalesce(u.tokens,0) AS tokens,coalesce(u.held,0) AS held,coalesce(u.attempts,0) AS attempts,
 (not c.blocked and c.expires>=current_date) AS active FROM companies c LEFT JOIN usage_month u
 ON c.id=u.company AND u.month=date_trunc('month',current_date)::date """


def schema(company):
    return sql.Identifier('shop_'+company)


def select_schema(c,company):
    c.execute(sql.SQL('SET LOCAL search_path TO {}').format(schema(company)))


class Workspace:
    postgres = True

    def __init__(self,conn):
        self.conn = conn

    def execute(self,statement,params=()):
        return self.conn.execute(statement.replace('?', '%s'),params)


@contextmanager
def workspace():
    with pool.connection() as c:
        select_schema(c,current.get())
        yield Workspace(c)


def create(c,email,name,password=None,google_id=None):
    company=secrets.token_hex(12)
    c.execute('INSERT INTO companies(id,email,password,google_id) VALUES (%s,%s,%s,%s)',
              (company,email,password,google_id))
    c.execute(sql.SQL('CREATE SCHEMA {}').format(schema(company)))
    select_schema(c,company)
    c.execute(SCHEMA)
    profile=business.Profile(name=name,channels=['web'],answers=[
        business.Answer(questions=['Привет','Здравствуйте'],reply='Здравствуйте! Чем можем помочь?')])
    c.execute('INSERT INTO business VALUES(1,%s)',(profile.model_dump_json(),))
    c.execute('SET LOCAL search_path TO public')
    return company


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def session(value):
    with pool.connection() as c:
        row=c.execute('SELECT company FROM sessions WHERE digest=%s AND expires>now()',
                      (digest(value),)).fetchone()
        if not row:
            return None
        return row['company'] or 'owner'


def info(company):
    with pool.connection() as c:
        return c.execute(STATUS+' WHERE c.id=%s',(company,)).fetchone()


def bot_token(recipient):
    with pool.connection() as c:
        row=c.execute('SELECT bot_key FROM companies WHERE id=%s AND bot_id=%s AND NOT blocked AND expires>=current_date',
                      (current.get(),int(recipient.split(':')[0]))).fetchone()
        if not row:
            raise RuntimeError('Bot disconnected')
        return cipher.decrypt(row['bot_key']).decode()


# One process. Hold a conservative allowance while each HTTP request is in flight.
from collections import deque
import threading
_calls={}
_lock=threading.Lock()


def reserve(bound):
    company=current.get()
    with _lock:
        now=time.monotonic()
        events=_calls.setdefault(company,deque())
        while events and events[0]<=now-60:
            events.popleft()
        if len(events)>=5:
            return None
        with pool.connection() as c:
            row=c.execute("""INSERT INTO usage_month(company,month,held,attempts)
                SELECT id,date_trunc('month',current_date)::date,%s,1 FROM companies
                WHERE id=%s AND NOT blocked AND expires>=current_date AND token_limit>=%s
                ON CONFLICT(company,month) DO UPDATE SET held=usage_month.held+excluded.held,
                attempts=usage_month.attempts+1
                WHERE usage_month.tokens+usage_month.held+excluded.held <=
                (SELECT token_limit FROM companies WHERE id=%s) RETURNING month""",
                (bound,company,bound,company)).fetchone()
        if not row:
            return None
        events.append(now)

    def settle(actual):
        with pool.connection() as c:
            c.execute('UPDATE usage_month SET held=held-%s,tokens=tokens+%s WHERE company=%s AND month=%s',
                      (bound,actual,company,row['month']))
    return settle
